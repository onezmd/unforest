"""E6: join the Samba file server. E7: migrate the five DC01 shares."""

from configparser import ConfigParser, Error as ConfigError
import json
import os
from pathlib import Path
import re
import time

from common.dc01 import run_ps_in_memory
from samba import ADMIN, DC01, DC02, PODMAN, inbound_dc02, samba_tool
from common import noms

HERE = Path(__file__).resolve().parent
INVENTORY = HERE.parent / "inventaire" / "out" / "inventaire.json"
IMAGE_DIR = HERE.parents[1] / "target" / "fichiers"
IMAGE = noms.IMAGE_FICHIERS
NAME, IP, DOMAIN = "fichiers", "10.50.0.30", "pme.lan"
NETWORK, BRIDGE = noms.NETWORK, noms.BRIDGE
DATA = "/srv/labo/fichiers"
MOUNTS = {"etc": "/etc/samba", "lib": "/var/lib/samba", "partages": "/srv/partages"}
CONF = "/etc/samba/smb.conf"
MEMORY = 512 * 1024**2
USER = r"PME\julien.morel"
GROUPS = {
    "Commercial": "Commercial", "Commun": "Tous", "Compta": "Comptabilite",
    "Direction": "Direction", "Technique": "Technique",
}
DC01_HASHES = r"""
$root = 'C:\Partages'
$files = @(foreach ($share in ('Commercial', 'Commun', 'Compta', 'Direction', 'Technique')) {
  Get-ChildItem -LiteralPath (Join-Path $root $share) -Recurse -File | ForEach-Object {
    [pscustomobject]@{ p = $_.FullName.Substring($root.Length + 1).Replace('\', '/');
                       h = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant();
                       size = $_.Length }
  }
})
ConvertTo-Json -Compress -InputObject $files
"""


def in_container(runner, *args, authenticated=False, user=False, check=True, timeout=30):
    prefix = ["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD"] if authenticated else [*PODMAN, "exec"]
    options = {"user_secret": True} if user else {}
    return runner.run([*prefix, NAME, *args], env_secret=authenticated, check=check, timeout=timeout, **options)


def container_info(runner, *, name=NAME):
    exists = runner.run([*PODMAN, "container", "exists", name], timeout=15)
    if exists.returncode == 1:
        return None
    if exists.returncode:
        raise RuntimeError(f"podman container exists {name} : code {exists.returncode}.")
    result = runner.run([*PODMAN, "container", "inspect", name], check=True, timeout=15)
    info = json.loads(result.stdout)
    if not isinstance(info, list) or len(info) != 1 or not isinstance(info[0], dict):
        raise ValueError(f"Inspection Podman illisible pour {name}.")
    return info[0]


def owned_container(info, *, name=NAME, image=IMAGE, expected_mounts=None):
    actual_image = (info.get("ImageName") or "").removeprefix("localhost/").removesuffix(":latest")
    mounts = {(mount.get("Source"), mount.get("Destination")) for mount in info.get("Mounts") or []}
    if expected_mounts is None:
        mounts_ok = all((f"{DATA}/{directory}", target) in mounts for directory, target in MOUNTS.items())
    else:
        mounts_ok = mounts == expected_mounts
    return actual_image == image and info.get("Config", {}).get("Hostname") == name and mounts_ok


def memory_limit(stdout):
    """Podman inspect --format emits the limit in bytes."""
    value = stdout.strip()
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError(f"Limite mémoire Podman illisible : {value!r}.")
    return int(value)


def container_memory(runner, *, name=NAME):
    result = runner.run([*PODMAN, "container", "inspect", "--format", "{{.HostConfig.Memory}}", name],
                        check=True, timeout=15)
    return memory_limit(result.stdout)


def unique_ip(runner, info, *, name=NAME, ip=IP, attempts=10, pause=time.sleep):
    if not info or not info.get("State", {}).get("Running"):
        ping = runner.run(["ping", "-c1", "-W1", ip], timeout=5)
        if ping.returncode != 1:
            return False, f"{ip} : ping code {ping.returncode}, attendu 1."
        dad = runner.run(["sudo", "-n", "arping", "-D", "-q", "-I", BRIDGE, "-c", "2", "-w", "3", ip], timeout=8)
        return dad.returncode == 0, f"{ip} : détection de doublon ARP, code {dad.returncode}."

    network = (info.get("NetworkSettings", {}).get("Networks") or {}).get(NETWORK, {})
    mac = (network.get("MacAddress") or "").casefold()
    if network.get("IPAddress") != ip or not mac:
        return False, f"IP ou MAC de {name} absente ou incorrecte sur {NETWORK}."
    # A container that has just started may not answer ARP yet: retry while nothing answers,
    # but stop at the first reply so a foreign MAC still fails at once.
    for attempt in range(attempts):
        if attempt:
            pause(2)
        arp = runner.run(["sudo", "-n", "arping", "-b", "-I", BRIDGE, "-c", "2", "-w", "3", ip], timeout=8)
        replies = {address.casefold() for address in re.findall(
            rf"(?im)\breply from {re.escape(ip)}\s+\[([0-9a-f:]{{17}})\]", arp.stdout)}
        if replies:
            break
    return arp.returncode == 0 and replies == {mac}, f"{ip} : MAC attendue {mac}, réponses {', '.join(sorted(replies)) or 'aucune'}."


def ensure_image(runner, image, directory):
    exists = runner.run([*PODMAN, "image", "exists", image], timeout=15)
    if exists.returncode == 1:
        runner.run([*PODMAN, "build", "-t", image, "-f", str(directory / "Containerfile"), str(directory)],
                   check=True, timeout=900)
    elif exists.returncode:
        raise RuntimeError(f"podman image exists {image} : code {exists.returncode}.")


def setup_e6(runner, info, *, refaire):
    runner.run(["sudo", "-n", "mkdir", "-p", *(f"{DATA}/{name}" for name in MOUNTS)], check=True, timeout=15)
    runner.run(["sudo", "-n", "install", "-d", "-m", "0700", f"{DATA}/lib/private"], check=True, timeout=15)
    conf = f"{DATA}/etc/smb.conf"
    source = str(IMAGE_DIR / "smb.conf")
    # Winbind's default expansion depth (0) gives NSS group rows without members.
    config = runner.run(["sudo", "-n", "sh", "-ec", r"""
        if [ -e "$1" ]; then cp -an -- "$1" "$1.avant-E6"; else cp -a -- "$2" "$1"; fi
        if ! grep -qiE '^[[:space:]]*winbind expand groups[[:space:]]*=[[:space:]]*[1-9][0-9]*[[:space:]]*$' "$1"; then
            tmp=$(mktemp "$1.E6.XXXXXX")
            trap 'rm -f -- "$tmp"' EXIT
            cp -a -- "$1" "$tmp"
            sed -E -e '/^[[:space:]]*winbind expand groups[[:space:]]*=/Id' \
                   -e '/^[[:space:]]*\[global\][[:space:]]*$/Ia\    winbind expand groups = 1' "$1" > "$tmp"
            mv -- "$tmp" "$1"
            printf 'updated\n'
        fi
    """, "sh", conf, source], check=True, timeout=15)
    ensure_image(runner, IMAGE, IMAGE_DIR)

    if info and refaire:
        if not info.get("State", {}).get("Running"):
            runner.run([*PODMAN, "start", NAME], check=True, timeout=90)
        if in_container(runner, "net", "ads", "testjoin", check=False).returncode == 0:
            in_container(runner, "net", "ads", "leave", "-U", ADMIN, "-S", f"dc02.{DOMAIN}",
                         authenticated=True, timeout=90)
        runner.run([*PODMAN, "rm", "-f", NAME], check=True, timeout=90)
        info = None

    if info is None:
        volumes = [arg for directory, target in MOUNTS.items() for arg in ("-v", f"{DATA}/{directory}:{target}:Z")]
        runner.run([*PODMAN, "run", "-d", "--name", NAME, "--hostname", NAME, "--init", "--restart", "unless-stopped",
                    "--memory", "512m", "--privileged", "--network", NETWORK, "--ip", IP, "--dns", DC02,
                    "--dns-search", DOMAIN, *volumes, IMAGE], check=True, timeout=90)
    elif not info.get("State", {}).get("Running"):
        runner.run([*PODMAN, "start", NAME], check=True, timeout=90)

    live = container_info(runner)
    if not live or not live.get("State", {}).get("Running"):
        raise RuntimeError("Le conteneur fichiers n’a pas démarré.")
    if not runner.inspect("IP de fichiers avant la jonction", lambda: unique_ip(runner, live)):
        return False
    joined = in_container(runner, "net", "ads", "testjoin", check=False).returncode == 0
    if not joined:
        in_container(runner, "net", "ads", "join", "--no-dns-updates", "-U", ADMIN, "-S", f"dc02.{DOMAIN}",
                     authenticated=True, timeout=120)
    if not joined or config.stdout.strip() == "updated" or in_container(runner, "wbinfo", "-p", check=False).returncode != 0:
        runner.run([*PODMAN, "restart", NAME], check=True, timeout=90)
    return True


def ensure_dns(runner):
    query = samba_tool(runner, "dns", "query", DC02, DOMAIN, NAME, "A", authenticated=True, check=False)
    if query.returncode:
        missing = ("WERR_DNS_ERROR_NAME_DOES_NOT_EXIST", "WERR_DNS_ERROR_RECORD_DOES_NOT_EXIST")
        if not any(code in query.stdout + query.stderr for code in missing):
            return False, f"Requête DNS : code {query.returncode}."
    else:
        addresses = re.findall(r"(?m)^\s*A:\s*(\S+)", query.stdout)
        if addresses:
            return addresses == [IP], "Enregistrements A existants : " + ", ".join(addresses)
        if not re.search(r"(?m)^\s*Name=.*\bRecords=0\b", query.stdout):
            return False, "Requête DNS sans réponse A ni compteur vide reconnu."
    added = samba_tool(runner, "dns", "add", DC02, DOMAIN, NAME, "A", IP, authenticated=True, check=False)
    return added.returncode == 0, f"Ajout de l’enregistrement A {IP} : code {added.returncode}."


def dns_resolves(runner, *, attempts=10, pause=time.sleep):
    # E6 restarts the container just before: its network may not be up for a few seconds.
    for attempt in range(attempts):
        if attempt:
            pause(2)
        result = in_container(runner, "dig", f"@{DC02}", "+short", f"{NAME}.{DOMAIN}", "A", check=False)
        addresses = result.stdout.split()
        if addresses == [IP]:
            break
    return addresses == [IP], f"{NAME}.{DOMAIN} : {', '.join(addresses) or 'aucune réponse'}."


def domain_groups(runner):
    result = in_container(runner, "wbinfo", "-g")
    names = {line.strip().casefold().removeprefix("pme\\") for line in result.stdout.splitlines()}
    missing = [group for group in GROUPS.values() if group.casefold() not in names]
    return not missing, "Groupes manquants : " + ", ".join(missing) if missing else "Les cinq groupes sont présents."


def direction_members(runner):
    result = in_container(runner, "getent", "group", r"PME\Direction")
    fields = result.stdout.strip().split(":")
    members = fields[3] if len(fields) == 4 else ""
    return bool(members), f"Membres de Direction : {members or 'aucun'}."


def trust(runner, *, attempts=1):
    for attempt in range(attempts):
        if attempt:
            time.sleep(2)
        result = in_container(runner, "wbinfo", "-t", check=False)
        if result.returncode == 0:
            return True, "wbinfo -t a réussi."
    return False, f"wbinfo -t : code {result.returncode}."


def run_e6(runner, *, refaire):
    if not runner.inspect("Réplication DC02", lambda: inbound_dc02(runner)):
        return
    info = container_info(runner)
    ours = info is None or owned_container(info)
    runner.record("Conteneur fichiers", ours, "Absent ou conforme aux montages et à l’image du labo." if ours
                  else "Ce conteneur fichiers ne correspond pas à celui du labo.")
    if not ours or not runner.inspect("Disponibilité de l’IP", lambda: unique_ip(runner, info)):
        return
    if not os.environ.get("LAB_ADMIN_PASSWORD"):
        raise ValueError("LAB_ADMIN_PASSWORD doit être défini.")

    if not setup_e6(runner, info, refaire=refaire):
        return
    runner.inspect("Enregistrement DNS", lambda: ensure_dns(runner))
    runner.inspect("Résolution DNS", lambda: dns_resolves(runner))
    computer = samba_tool(runner, "computer", "show", NAME.upper(), check=False)
    runner.record("Compte machine FICHIERS", computer.returncode == 0, f"Code {computer.returncode}.")
    runner.inspect("Relation d’approbation", lambda: trust(runner, attempts=15))
    runner.inspect("Groupes du domaine", lambda: domain_groups(runner))
    runner.inspect("Membres de Direction", lambda: direction_members(runner))
    running = container_info(runner)
    if running and running.get("State", {}).get("Running"):
        runner.inspect("IP unique de fichiers", lambda: unique_ip(runner, running))
    else:
        runner.record("IP unique de fichiers", False, "Le conteneur fichiers est arrêté ou absent.")
    size = container_memory(runner)
    runner.record("Plafond mémoire de fichiers", size == MEMORY, f"{size} octets (attendu : {MEMORY}).")


def read_inventory():
    rows = json.loads(INVENTORY.read_text(encoding="utf-8-sig")).get("shares", [])
    shares = {row.get("name"): row for row in rows if not row.get("system")}
    if shares.keys() != GROUPS.keys():
        raise ValueError("Les cinq partages PME attendus sont requis dans l’inventaire.")
    for name, group in GROUPS.items():
        row = shares[name]
        acl = row.get("rootAcl") or {}
        if (row.get("path", "").casefold() != rf"C:\Partages\{name}".casefold()
                or row.get("folderEnumerationMode") != "AccessBased"
                or not acl.get("inheritanceProtected") or row.get("explicitAces")
                or not any(ace.get("account", "").casefold() == f"PME\\{group}".casefold()
                           and ace.get("right") == "Change" and ace.get("type") == "Allow"
                           for ace in row.get("shareAcl", []))):
            raise ValueError(f"Le chemin ou les ACL de {name} diffèrent de l’inventaire attendu.")


def source_hashes(runner):
    runner.log("$ WinRM DC01 (PowerShell en mémoire)\n" + DC01_HASHES.strip())
    stdout, stderr, status = run_ps_in_memory(DC01_HASHES)
    runner.output(status, stdout, stderr)
    if status:
        raise RuntimeError(f"Lecture SHA-256 sur DC01 : code {status}.")
    rows = json.loads(stdout.decode("utf-8-sig"))
    paths = {row["p"]: row["h"] for row in rows}
    roots = [row["p"].partition("/")[0] for row in rows]
    if len(paths) != len(GROUPS) or sorted(roots) != sorted(GROUPS) or sum(row["size"] for row in rows) != 130:
        raise ValueError("DC01 doit contenir un fichier par partage, pour un total de 130 octets.")
    return paths


def smbclient(runner, *args, user=False, check=True):
    return in_container(runner, "smbclient", *args, "-U", USER if user else ADMIN, "--use-kerberos=off",
                        authenticated=True, user=user, check=check, timeout=120)


def disk_shares(stdout):
    return {name.casefold() for name in re.findall(r"(?m)^Disk\|([^|\r\n]+)\|", stdout)}


def visibility(stdout, expected):
    visible = disk_shares(stdout)
    wanted = {name.casefold() for name in expected}
    missing, extra = sorted(wanted - visible), sorted(visible - wanted)
    return not (missing or extra), f"Manquants : {', '.join(missing) or 'aucun'} | inattendus : {', '.join(extra) or 'aucun'}."


def dacl(sddl):
    """Extract the flags and ACEs of the discretionary ACL, independently of owner, group and SACL."""
    part = re.search(r"D:((?:P|AI|AR)*)((?:\([^()]+\))+)(?=[OGS]:|$)", sddl.strip())
    if not part:
        raise ValueError("DACL SDDL absente ou illisible.")
    return f"D:{part[1]}{part[2]}"


def same_dacl(source, target):
    def normalized(sddl):
        flags, _, entries = dacl(sddl)[2:].partition("(")
        aces = re.findall(r"\(([^()]+)\)", "(" + entries)
        # Reordering allow-only ACEs leaves the effective permissions unchanged.
        if all(ace.startswith("A;") for ace in aces):
            aces.sort()
        # Only P (protected) changes access. AI/AR are auto-inheritance markers that Samba does not keep.
        return "P" in re.findall(r"P|AI|AR", flags), aces

    return normalized(source) == normalized(target)


def group_sids(runner):
    sids = {}
    for share, group in GROUPS.items():
        qualified = f"PME\\{group}"
        result = in_container(runner, "wbinfo", "-n", qualified)
        sid = re.match(r"^\s*(S-1-5-21-(?:[0-9]+-){3}[0-9]+)\s", result.stdout)
        if not sid:
            raise ValueError(f"SID illisible pour {qualified}.")
        sids[share] = sid[1]
    if len({sid.rpartition("-")[0] for sid in sids.values()}) != 1:
        raise ValueError("Les groupes de partage doivent appartenir au même domaine.")
    return sids


def smbcacls(runner, ip, share, domain_sid, *args):
    return in_container(runner, "smbcacls", f"//{ip}/{share}", "", "--sddl", f"--domain-sid={domain_sid}",
                        "--use-kerberos=off", "-m", "SMB3", "-U", ADMIN, *args, authenticated=True, timeout=120)


def read_dacl(runner, ip, share, domain_sid):
    result = smbcacls(runner, ip, share, domain_sid)
    return dacl(result.stdout)


def share_acl(runner, name, sid):
    expected = {"S-1-5-18": "FULL", "S-1-5-32-544": "FULL", sid: "CHANGE"}
    aces = ",".join(f"{trustee}:ALLOWED/0/{right}" for trustee, right in expected.items())
    in_container(runner, "sharesec", name, f"--replace={aces}")
    result = in_container(runner, "sharesec", name, "--view")
    actual = re.findall(r"(?m)^ACL:(S-[\d-]+):ALLOWED/(?:0|0x0)/([^\s]+)\s*$", result.stdout)
    masks = {"0x001f01ff": "FULL", "0x001301bf": "CHANGE"}
    rights = {trustee: masks.get(right.lower(), right) for trustee, right in actual}
    ok = rights == expected and len(re.findall(r"(?m)^ACL:", result.stdout)) == len(actual) == len(expected)
    return ok, f"{name} : {len(actual)} ACE lues, contrôle total et Change attendus."


def copy_hashes(runner, root):
    dirs = " ".join(f"./{name}" for name in GROUPS)
    result = in_container(runner, "sh", "-ec", f'cd "$1" && find {dirs} -type f -exec sha256sum --zero -- {{}} +',
                          "sh", root)
    return {path.removeprefix("./"): digest for digest, path in
            (line.split("  ", 1) for line in result.stdout.split("\0") if line)}


def verify_hashes(runner, source, root):
    actual = copy_hashes(runner, root)
    differences = sorted(path for path in source.keys() | actual.keys() if source.get(path) != actual.get(path))
    return not differences, f"{len(actual)} fichier(s) sur {len(source)} attendus" + (
        f" | différences : {', '.join(differences)}" if differences else ", SHA-256 identiques.")


def configure_shares(runner):
    current = in_container(runner, "cat", CONF).stdout
    config = ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    try:
        config.read_string(current)
    except ConfigError as error:
        raise ValueError(f"smb.conf illisible : {error}") from None
    existing = {name.casefold(): name for name in config.sections()}
    additions = []
    for name in GROUPS:
        path = f"{MOUNTS['partages']}/{name}"
        if name.casefold() in existing:
            if config[existing[name.casefold()]].get("path") != path:
                raise ValueError(f"Chemin inattendu dans la section [{name}].")
        else:
            additions.append(f"\n[{name}]\n\tpath = {path}\n\tread only = no\n"
                             "\taccess based share enum = yes\n\thide unreadable = yes\n")
    if additions:
        in_container(runner, "sh", "-ec", """
            cp -an -- "$1" "$1.avant-E7"
            tmp=$(mktemp "$1.E7.XXXXXX")
            trap 'rm -f -- "$tmp"' EXIT
            cp -p -- "$1" "$tmp"
            printf '\\n%s' "$2" >> "$tmp"
            testparm -s "$tmp"
            mv -- "$tmp" "$1"
        """, "sh", CONF, "".join(additions))
    in_container(runner, "testparm", "-s")


def migrate_shares(runner, stage, source, dacl_by_share, sids, domain_sid):
    for name in GROUPS:
        in_container(runner, "mkdir", "-p", f"{stage}/{name}")
        # The SMB command interpreter receives only the fixed share names and a local mktemp path.
        smbclient(runner, f"//{DC01}/{name}", "-c", f"lcd {stage}/{name}; recurse ON; prompt OFF; mget *")
    if not runner.inspect("SHA-256 de la copie de DC01", lambda: verify_hashes(runner, source, stage)):
        return False

    for name in GROUPS:
        path = f"{MOUNTS['partages']}/{name}"
        in_container(runner, "sh", "-ec", '[ -d "$1" ] || install -d -o "$2" -g "$3" -m 2770 -- "$1"',
                     "sh", path, ADMIN, r"PME\Domain Admins")
    configure_shares(runner)
    in_container(runner, "net", "rpc", "rights", "grant", r"PME\Domain Admins", "SeDiskOperatorPrivilege",
                 "-U", ADMIN, "-S", "127.0.0.1", "--use-kerberos=off", authenticated=True, timeout=90)
    if not all([runner.inspect(f"ACL de partage {name}", lambda name=name: share_acl(runner, name, sids[name]))
                for name in GROUPS]):
        return False
    in_container(runner, "smbcontrol", "smbd", "reload-config")

    for name, acl in dacl_by_share.items():
        # smbcacls refuses to propagate from a root that still inherits ("Inheritance enabled at \"):
        # first install the protected DACL on the root, then propagate it to existing children.
        smbcacls(runner, IP, name, domain_sid, f"--set={acl}", "--set-security-info=4")
        smbcacls(runner, IP, name, domain_sid, f"--set={acl}", "--set-security-info=4", "--propagate-inheritance")
        live_acl = read_dacl(runner, IP, name, domain_sid)
        equal = same_dacl(acl, live_acl)
        runner.record(f"DACL NTFS {name} = DC01", equal, f"DC01 : {acl} | fichiers : {live_acl}")
        if not equal:
            return False
        # A file written through Samba inherits the Windows ACL of its directory.
        smbclient(runner, f"//{IP}/{name}", "-c", f"lcd {stage}/{name}; recurse ON; prompt OFF; mput *")
    runner.inspect("SHA-256 sur fichiers", lambda: verify_hashes(runner, source, MOUNTS["partages"]))
    return True


def run_e7(runner, *, refaire):
    info = container_info(runner)
    running = bool(info and owned_container(info) and info.get("State", {}).get("Running"))
    runner.record("Conteneur E6 en service", running, f"État de {NAME} : {'en service' if running else 'indisponible'}.")
    if not running or not runner.inspect("Relation d’approbation", lambda: trust(runner)):
        return
    if not runner.inspect("IP unique de fichiers", lambda: unique_ip(runner, info)):
        return
    if not all(os.environ.get(var) for var in ("LAB_ADMIN_PASSWORD", "LAB_USER_PASSWORD")):
        raise ValueError("LAB_ADMIN_PASSWORD et LAB_USER_PASSWORD doivent être définis.")

    read_inventory()
    source = source_hashes(runner)
    sids = group_sids(runner)
    domain_sid = next(iter(sids.values())).rpartition("-")[0]
    acls = {name: read_dacl(runner, DC01, name, domain_sid) for name in GROUPS}
    if not all("P" in acl[2:].partition("(")[0] for acl in acls.values()):
        raise ValueError("Chaque DACL source doit avoir l’héritage désactivé (P).")

    stage = in_container(runner, "mktemp", "-d", "/tmp/unforest-shares.XXXXXXXX").stdout.strip()
    if not re.fullmatch(r"/tmp/unforest-shares\.[a-zA-Z0-9]{8}", stage):
        raise RuntimeError("Répertoire temporaire de migration inattendu.")
    try:
        migrated = migrate_shares(runner, stage, source, acls, sids, domain_sid)
    finally:
        cleanup = in_container(runner, "rm", "-rf", "--", stage, check=False)
        if cleanup.returncode:
            runner.record("Nettoyage de la copie de travail", False, f"Code {cleanup.returncode}.")
    if not migrated:
        return

    runner.inspect("Partages visibles pour administrator",
                   lambda: visibility(smbclient(runner, "-g", "-L", f"//{IP}").stdout, GROUPS))
    runner.inspect("Partages visibles pour julien.morel",
                   lambda: visibility(smbclient(runner, "-g", "-L", f"//{IP}", user=True).stdout,
                                      ("Commercial", "Commun")))
    commercial = smbclient(runner, f"//{IP}/Commercial", "-c", "ls", user=True, check=False)
    runner.record("Commercial accessible à julien.morel", commercial.returncode == 0, f"Code {commercial.returncode}.")
    compta = smbclient(runner, f"//{IP}/Compta", "-c", "ls", user=True, check=False)
    denied = bool(re.search(r"\bNT_STATUS_ACCESS_DENIED\b", compta.stdout + compta.stderr))
    runner.record("Compta interdit à julien.morel", compta.returncode != 0 and denied,
                  f"Code {compta.returncode} | NT_STATUS_ACCESS_DENIED : {'oui' if denied else 'non'}.")
