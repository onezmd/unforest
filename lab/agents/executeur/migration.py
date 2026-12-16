"""E3: transfer the FSMO roles from DC01 (Windows) to dc02 (Samba). High risk: gated on the E2 rollback point."""

import json
import re
import time

from common.dc01 import run_ps_in_memory
from construction import FSMO_ROLES, fsmo, inbound_dc01
from samba import ADMIN, inbound_dc02, samba_tool
from common import noms

SNAPSHOT = "avant-fsmo"
VIRSH = ["sudo", "-n", "virsh", "-c", "qemu:///system"]
# How DC01 itself sees the five classic roles once replication has caught up.
DC01_ROLES = """
$d = Get-ADDomain -Server dc01.pme.lan
$f = Get-ADForest -Server dc01.pme.lan
[ordered]@{ SchemaMaster = $f.SchemaMaster; DomainNamingMaster = $f.DomainNamingMaster;
  PDCEmulator = $d.PDCEmulator; RIDMaster = $d.RIDMaster; InfrastructureMaster = $d.InfrastructureMaster } |
  ConvertTo-Json -Compress
"""


CLASSIC = {"RidAllocationMasterRole": "rid", "PdcEmulationMasterRole": "pdc", "DomainNamingMasterRole": "naming",
           "InfrastructureMasterRole": "infrastructure", "SchemaMasterRole": "schema"}
DNS_ROLES = {"DomainDnsZonesMasterRole": "DomainDnsZones", "ForestDnsZonesMasterRole": "ForestDnsZones"}
DC02_NTDS = "CN=NTDS Settings,CN=DC02,CN=Servers,CN=Default-First-Site-Name,CN=Sites,CN=Configuration,DC=pme,DC=lan"
# Windows refuses both a Samba-initiated transfer of the DNS partition roles (WILL_NOT_PERFORM) and a hand-over
# written on DC01 itself. Samba's documented way out is to seize these two minor roles, then replicate to DC01.
DC01_DNS_ROLE_OWNER = """
(Get-ADObject -Identity 'CN=Infrastructure,DC={partition},DC=pme,DC=lan' -Server dc01.pme.lan -Properties fSMORoleOwner).fSMORoleOwner
"""
SEIZE_NAMES = {"DomainDnsZones": "domaindns", "ForestDnsZones": "forestdns"}


def holders(runner, *, stdout=None):
    """Map role -> holder short name (dc01/dc02) as dc02 sees it."""
    if stdout is None:
        stdout = samba_tool(runner, "fsmo", "show").stdout
    found = dict(re.findall(r"(?mi)^[ \t]*(\w+Role)\s+owner:[ \t]*CN=NTDS Settings,CN=([^,\r\n]+)", stdout))
    return {role: dc.casefold() for role, dc in found.items()}


def all_on(roles, dc):
    return set(roles) == FSMO_ROLES and all(owner == dc for owner in roles.values())


def snapshot_ready(runner):
    names = runner.run([*VIRSH, "snapshot-list", noms.VM, "--name"], check=True, timeout=30).stdout.split()
    return SNAPSHOT in names, f"Instantané {SNAPSHOT} {'présent' if SNAPSHOT in names else 'ABSENT'} ({', '.join(names)})"


def dc01_view(runner):
    """Poll DC01 until it reports dc02 for all five roles (replication delay), max ~3 min."""
    detail = ""
    for _ in range(18):
        runner.log("$ WinRM DC01 (PowerShell en mémoire)\n" + DC01_ROLES.strip())
        stdout, stderr, status = run_ps_in_memory(DC01_ROLES)
        runner.output(status, stdout, stderr)
        if status == 0:
            roles = json.loads(stdout.decode("utf-8-sig"))
            owners = {role: str(host).split(".")[0].casefold() for role, host in roles.items()}
            detail = " | ".join(f"{role} = {roles[role]}" for role in roles)
            if len(owners) == 5 and all(owner == "dc02" for owner in owners.values()):
                return True, detail
        time.sleep(10)
    return False, detail or "DC01 n'a pas répondu."


def give_dns_role(runner, partition):
    result = samba_tool(runner, "fsmo", "seize", f"--role={SEIZE_NAMES[partition]}", authenticated=True,
                        check=False, timeout=120)
    if result.returncode:
        return False, f"samba-tool fsmo seize --role={SEIZE_NAMES[partition]} : code {result.returncode}"
    nc = f"DC={partition},DC=pme,DC=lan"
    # Push the new owner to DC01 now (destination dc01, source dc02).
    samba_tool(runner, "drs", "replicate", "dc01.pme.lan", "dc02.pme.lan", nc, authenticated=True,
               check=False, timeout=120)
    detail = ""
    for _ in range(12):
        script = DC01_DNS_ROLE_OWNER.format(partition=partition)
        runner.log("$ WinRM DC01 (PowerShell en mémoire)\n" + script.strip())
        stdout, stderr, status = run_ps_in_memory(script)
        runner.output(status, stdout, stderr)
        owner = stdout.decode("utf-8-sig").strip()
        detail = f"saisi par dc02 ; DC01 voit fSMORoleOwner = {owner.split(',')[1] if ',' in owner else owner}"
        if status == 0 and owner == DC02_NTDS:
            return True, detail
        time.sleep(10)
    return False, detail


def smb_logon(runner, target, *, kerberos):
    """Authenticated SMB session to dc02's NETLOGON share (NTLM or Kerberos)."""
    mode = "required" if kerberos else "off"
    command = ["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD", "dc02",
               "smbclient", f"//{target}/netlogon", "-U",
               "administrator@PME.LAN" if kerberos else ADMIN.replace("\\", "/"),
               f"--use-kerberos={mode}", "-c", "ls"]
    result = runner.run(command, env_secret=True, timeout=60)
    kind = "Kerberos" if kerberos else "NTLM"
    return result.returncode == 0, f"Session {kind} sur //{target}/netlogon : code {result.returncode}"


def run_e3(runner, *, refaire):
    # Gates: never touch the roles without the E2 rollback point and healthy replication.
    gates = (("Point de retour avant-fsmo", lambda: snapshot_ready(runner)),
             ("Réplication DC02 avant transfert", lambda: inbound_dc02(runner)),
             ("Réplication DC01 avant transfert", lambda: inbound_dc01(runner)))
    if not all([runner.inspect(name, probe) for name, probe in gates]):
        runner.record("Transfert FSMO", False, "Non lancé : une condition préalable a échoué.")
        return

    before = holders(runner)
    if all_on(before, "dc02"):
        runner.record("Transfert FSMO", True, "Les 7 rôles étaient déjà sur dc02 : rien à transférer.")
    for role, name in CLASSIC.items():
        if before.get(role) != "dc02":
            result = samba_tool(runner, "fsmo", "transfer", f"--role={name}", authenticated=True,
                                check=False, timeout=300)
            runner.record(f"Transfert {role}", result.returncode == 0, f"samba-tool fsmo transfer --role={name} : "
                          f"code {result.returncode}")
    for role, partition in DNS_ROLES.items():
        if before.get(role) != "dc02":
            runner.inspect(f"Transfert {role}", lambda partition=partition: give_dns_role(runner, partition))

    after = holders(runner)
    runner.record("Rôles vus par dc02", all_on(after, "dc02"),
                  " | ".join(f"{role} = {owner}" for role, owner in sorted(after.items())))
    runner.inspect("Rôles vus par DC01", lambda: dc01_view(runner))
    runner.inspect("Réplication DC02 après transfert", lambda: inbound_dc02(runner))
    runner.inspect("Réplication DC01 après transfert", lambda: inbound_dc01(runner))
    runner.inspect("Ouverture de session NTLM sur dc02", lambda: smb_logon(runner, "10.50.0.20", kerberos=False))
    runner.inspect("Ouverture de session Kerberos sur dc02", lambda: smb_logon(runner, "dc02.pme.lan", kerberos=True))
    runner.inspect("Détail FSMO (samba-tool fsmo show)", lambda: fsmo(runner))
