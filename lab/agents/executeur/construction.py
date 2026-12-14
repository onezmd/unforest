"""E1: read the Samba and Windows controllers before migration."""

import json
import re

from common.dc01 import run_ps_in_memory
from samba import DC01, DC02, PODMAN, compare_dns, dns_zone_records, host_name, inbound_dc02
from samba import replication_status, samba_tool

REPADMIN = """
$rows = @(repadmin /showrepl dc01 /csv | ConvertFrom-Csv |
    Select-Object 'Source DSA', 'Naming Context', 'Number of Failures')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
ConvertTo-Json -InputObject $rows -Compress
"""
FSMO_ROLES = {
    "SchemaMasterRole", "InfrastructureMasterRole", "RidAllocationMasterRole",
    "PdcEmulationMasterRole", "DomainNamingMasterRole", "DomainDnsZonesMasterRole",
    "ForestDnsZonesMasterRole",
}
BENIGN_DBCHECK_ERROR = re.compile(
    r"description not present on Deleted Objects container "
    r"CN=Deleted Objects,DC=(DomainDnsZones|ForestDnsZones),DC=pme,DC=lan",
)


def os_release(runner):
    result = runner.run([*PODMAN, "exec", "dc02", "cat", "/etc/os-release"], check=True, timeout=15)
    match = re.search(r"(?m)^PRETTY_NAME=(.+)$", result.stdout)
    return bool(match), match[1].strip().strip('"') if match else "PRETTY_NAME introuvable."


def samba_version(runner):
    result = runner.run([*PODMAN, "exec", "dc02", "samba", "--version"], check=True, timeout=15)
    version = result.stdout.strip()
    return bool(re.fullmatch(r"Version\s+\d+\.\d+\S*", version)), version or "Version introuvable."


def inbound_dc01(runner):
    runner.log("$ WinRM DC01 (PowerShell en mémoire)\n" + REPADMIN.strip())
    try:
        stdout, stderr, status = run_ps_in_memory(REPADMIN)
    except (OSError, RuntimeError, ValueError) as error:
        runner.output("indisponible", "", str(error))
        raise
    runner.output(status, stdout, stderr)
    if status:
        return False, f"repadmin a renvoyé le code {status}. Voir journal.txt."
    data = json.loads(stdout.decode("utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("La sortie repadmin JSON doit être un tableau.")
    rows = []
    for row in data:
        if not isinstance(row, dict) or not isinstance(row.get("Source DSA"), str):
            raise ValueError("Colonne repadmin Source DSA illisible.")
        if host_name(row["Source DSA"]) == "dc02":
            nc, failures = row.get("Naming Context"), row.get("Number of Failures")
            if not isinstance(nc, str) or not re.fullmatch(r"\d+", str(failures).strip()):
                raise ValueError("Contexte ou compteur repadmin illisible.")
            failures = int(failures)
            rows.append((nc, failures, failures == 0))
    return replication_status(rows)


def dbcheck(runner):
    result = samba_tool(runner, "dbcheck", "--cross-ncs", check=False, timeout=300)
    summary = re.search(r"(?m)^Checked (\d+) objects? \((\d+) errors?\)\.?\s*$", result.stdout)
    errors = [line.strip().removeprefix("ERROR:").strip()
              for line in (result.stdout + "\n" + result.stderr).splitlines()
              if line.lstrip().startswith("ERROR:")]
    detail = [summary[0].strip() if summary else "Résumé dbcheck introuvable.", f"Code {result.returncode}"]
    unexpected = []
    for error in errors:
        if BENIGN_DBCHECK_ERROR.fullmatch(error):
            detail.append(f"{error} — benign (Windows-created container, fix needs a human decision)")
        else:
            unexpected.append(error)
            detail.append(f"ERROR: {error}")
    if not summary:
        return False, "\n".join(detail)
    total = int(summary[2])
    if total != len(errors):
        detail.append(f"{total} erreur(s) annoncée(s), {len(errors)} ligne(s) ERROR relevée(s).")
    expected_codes = {0, 1, total} if total else {0}
    return not unexpected and total == len(errors) and result.returncode in expected_codes, "\n".join(detail)


def functional_levels(runner):
    result = samba_tool(runner, "domain", "level", "show")
    labels = ("Domain function level", "Forest function level", "Lowest function level of a DC")
    levels = dict(re.findall(r"(?m)^[ \t]*(" + "|".join(labels) + r"):[ \t]*([^\r\n]+)", result.stdout))
    expected = all(re.fullmatch(r"(?:\(Windows\)\s+)?2012\s+R2", levels.get(label, "").strip())
                   for label in labels[:2])
    detail = " | ".join(f"{label} : {levels.get(label, 'introuvable').strip()}" for label in labels)
    return expected, detail


def fsmo(runner, *, stdout=None):
    if stdout is None:
        stdout = samba_tool(runner, "fsmo", "show").stdout
    holders = dict(re.findall(r"(?mi)^[ \t]*(\w+Role)\s+owner:[ \t]*(CN=NTDS Settings,CN=[^\r\n]+)", stdout))
    missing = FSMO_ROLES - holders.keys()
    detail = [f"{role} = {owner}" for role, owner in sorted(holders.items())]
    if missing:
        detail.append("Rôles illisibles : " + ", ".join(sorted(missing)))
    return not missing, "\n".join(detail)


def dns(runner, zone):
    return compare_dns(*(dns_zone_records(runner, server, zone) for server in (DC01, DC02)))


def run_e1(runner, *, refaire):
    probes = (
        ("OS de dc02", os_release), ("Version Samba", samba_version),
        ("Réplication entrante DC02 depuis DC01", inbound_dc02),
        ("Réplication entrante DC01 depuis DC02", inbound_dc01),
        ("Intégrité de la base Samba", dbcheck), ("Niveaux fonctionnels", functional_levels),
        ("Détenteurs FSMO", fsmo),
    )
    for name, probe in probes:
        runner.inspect(name, lambda: probe(runner))
    for zone in ("pme.lan", "_msdcs.pme.lan"):
        runner.inspect(f"DNS {zone}", lambda: dns(runner, zone))
