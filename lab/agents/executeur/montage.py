"""E8: translate the department drive GPO and check Kerberos access from Linux."""

import json
from pathlib import Path
import re
import tempfile
from uuid import UUID
from xml.etree import ElementTree as ET

from fichiers import DOMAIN, IP as FILES_IP, NETWORK
from fichiers import container_info, container_memory, ensure_image, owned_container, unique_ip
from politiques import INVENTORY, SYSVOL
from runner import write_artifact
from samba import DC02, PODMAN
from common import noms

NAME, IP = "poste-test", "10.50.0.31"
IMAGE = noms.IMAGE_POSTE
IMAGE_DIR = Path(__file__).resolve().parents[2] / "target" / NAME
MEMORY = 256 * 1024**2
REALM = DOMAIN.upper()
SOURCE, SERVER = f"dc01.{DOMAIN}", f"fichiers.{DOMAIN}"
GPO_NAME = "PME - Department drive P"
DEPARTMENT_COUNT = 4
COMMON_SHARE = "Commun"
PAM_OPTIONS = "sec=krb5,cruid=%(USERUID),vers=3.1.1"
LOGIN = re.compile(r"[a-z][a-z0-9.-]{0,19}", re.IGNORECASE | re.ASCII)


def parse_xml(data):
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise ValueError(f"XML de la GPO illisible : {error}.") from None
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    return root


def drive_mapping(letter, path, filters):
    unc = re.fullmatch(r"\\\\([^\\/]+)\\([^\\/]+)", path)
    if not unc or unc[1].casefold() != SOURCE or not unc[2].isprintable():
        raise ValueError(f"Le lecteur {letter}: doit pointer vers un partage de {SOURCE}.")
    if filters.tag != "Filters" or len(filters) != 1 or filters[0].tag != "FilterGroup":
        raise ValueError(f"Un seul filtre FilterGroup est attendu pour {unc[2]}.")
    group = filters[0]
    domain, _, name = group.get("name", "").partition("\\")
    if (domain.casefold() != "pme" or not name.strip() or "\\" in name or not name.isprintable()
            or any(group.get(flag, "0") != "0" for flag in ("not", "localGroup", "primaryGroup"))
            or group.get("userContext", "1") != "1"):
        raise ValueError(f"Le filtre de {unc[2]} doit cibler un groupe utilisateur PME sans négation.")
    return {"lettre": letter, "partage": unc[2], "groupe": name}


def parse_drives_xml(data):
    """Extract the P: share names and group filters from the Windows Drives.xml."""
    root = parse_xml(data)
    if root.tag != "Drives":
        raise ValueError("Élément Drives manquant dans Drives.xml.")
    mappings = []
    for drive in root.findall("Drive"):
        props = drive.find("Properties")
        if props is None:
            raise ValueError("Élément Properties manquant dans Drives.xml.")
        if props.get("letter", "").upper() != "P" or drive.get("disabled") == "1":
            continue
        filters = drive.find("Filters")
        if (filters is None or props.get("useLetter", "1") != "1"
                or props.get("action", "R") not in {"C", "R", "U"}):
            raise ValueError("Le lecteur P: doit être affecté à un groupe.")
        mappings.append(drive_mapping("P", props.get("path", ""), filters))
    return mappings


def inventory_mappings(gpo):
    """Read the Drive Maps settings normalized by collect.ps1."""
    values = [setting.get("value") for setting in gpo.get("settings", [])
              if setting.get("scope") == "User" and setting.get("extension") == "Drive Maps"]
    drives = [value for value in values if isinstance(value, dict) and str(value.get("letter")).upper() == "P"]
    if len(drives) != DEPARTMENT_COUNT:
        return []
    if not all(isinstance(drive.get(key), str) and drive[key] for drive in drives
               for key in ("path", "targetingXml", "action")):
        return []
    if any(drive["action"] not in {"C", "R", "U"} for drive in drives):
        return []
    return [drive_mapping("P", drive["path"], parse_xml(drive["targetingXml"])) for drive in drives]


def load_mappings(runner, inventory):
    gpos = [gpo for gpo in inventory["gpos"] if gpo.get("displayName") == GPO_NAME]
    if len(gpos) != 1 or gpos[0].get("userEnabled") is False:
        raise ValueError(f"Une seule GPO utilisateur active « {GPO_NAME} » est attendue dans l’inventaire.")
    gpo = gpos[0]
    mappings = inventory_mappings(gpo)
    source = "réglages Drive Maps de l’inventaire"
    if not mappings:
        guid = str(UUID(str(gpo.get("id")))).upper()
        source = f"{SYSVOL}/Policies/{{{guid}}}/User/Preferences/Drives/Drives.xml"
        # Preserve the XML bytes and keep raw GPP attributes out of the journal.
        with tempfile.TemporaryDirectory() as work:
            snapshot = Path(work) / "Drives.xml"
            command = 'sudo -n podman exec dc02 cat -- "$1" > "$2"'
            runner.run(["sh", "-ec", command, "sh", source, str(snapshot)], check=True, timeout=30)
            mappings = parse_drives_xml(snapshot.read_bytes())
    shares = {row["partage"].casefold() for row in mappings}
    groups = {row["groupe"].casefold() for row in mappings}
    if (len(mappings) != DEPARTMENT_COUNT or len(shares) != len(mappings)
            or len(groups) != len(mappings) or COMMON_SHARE.casefold() in shares):
        raise ValueError(f"La GPO doit contenir {DEPARTMENT_COUNT} lecteurs P: avec partages et groupes distincts.")
    return sorted(mappings, key=lambda row: row["groupe"].casefold()), source


def pam_mount_xml(mappings):
    root = ET.Element("pam_mount")
    for row in mappings:
        ET.SubElement(root, "volume", sgrp=row["groupe"], fstype="cifs", server=SERVER, path=row["partage"],
                      mountpoint=f"~/{row['lettre']}", options=PAM_OPTIONS)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def autofs_config(mappings):
    master = "/mnt/pme /etc/auto.pme-cifs\n"
    options = "-fstype=cifs,sec=krb5,cruid=${UID},vers=3.1.1,multiuser"
    lines = []
    for row in mappings:
        share = row["partage"]
        if not re.fullmatch(r"[\w-][\w.-]*", share):
            raise ValueError(f"Nom de partage incompatible avec la carte autofs du labo : {share!r}.")
        lines.append(f"{share} {options} ://{SERVER}/{share}\n")
    return master, "".join(lines)


def select_users(inventory, mappings):
    group_names = {row["groupe"].casefold() for row in mappings}
    group_dns = {group["dn"].casefold(): group["sam"].casefold() for group in inventory["groups"]
                 if group.get("sam", "").casefold() in group_names}
    selected = {}
    for user in sorted(inventory["users"], key=lambda row: (row.get("sam") or "").casefold()):
        login = user.get("sam") or ""
        if user.get("enabled") is not True or user.get("adminCount") or not LOGIN.fullmatch(login):
            continue
        memberships = group_dns.keys() & {dn.casefold() for dn in user.get("directGroups", [])}
        if len(memberships) == 1:
            selected.setdefault(group_dns[next(iter(memberships))], login)
    missing = group_names - selected.keys()
    if missing:
        raise ValueError("Comptes de test ordinaires manquants dans l’inventaire : " + ", ".join(sorted(missing)))
    return selected


def setup_container(runner, info, *, refaire):
    ensure_image(runner, IMAGE, IMAGE_DIR)
    if info is not None and refaire:
        runner.run([*PODMAN, "rm", "-f", NAME], check=True, timeout=90)
        info = None
    if info is None:
        runner.run([*PODMAN, "run", "-d", "--name", NAME, "--hostname", NAME, "--init",
                    "--memory", "256m", "--network", NETWORK, "--ip", IP, "--dns", DC02,
                    "--dns-search", DOMAIN, IMAGE], check=True, timeout=90)
    elif not info.get("State", {}).get("Running"):
        runner.run([*PODMAN, "start", NAME], check=True, timeout=90)


def validate_xml(runner, path):
    command = 'sudo -n podman exec -i poste-test xmllint --noout - < "$1"'
    result = runner.run(["sh", "-ec", command, "sh", str(path)], timeout=30)
    return result.returncode == 0, (f"xmllint dans poste-test : code {result.returncode}. "
                                    "Montage CIFS réel non testé en conteneur.")


def classify_smb(result):
    output = result.stdout + "\n" + result.stderr
    statuses = set(re.findall(r"\bNT_STATUS_[A-Z0-9_]+\b", output))
    if result.returncode == 0 and not statuses:
        return "réussite"
    share_denial = re.search(r"(?im)^\s*(?:tree connect failed:\s*)?NT_STATUS_ACCESS_DENIED(?:\s+listing\b|[ \t]*$)",
                             output)
    if result.returncode > 0 and statuses == {"NT_STATUS_ACCESS_DENIED"} and share_denial:
        return "refus NT_STATUS_ACCESS_DENIED"
    return "erreur SMB, Kerberos ou réseau"


def kinit(runner, login, cache, *, password=None):
    # printf is a shell builtin. kinit reads stdin and inherits no password variable.
    command = 'printf "%s\\n" "$PASSWD" | env -u PASSWD timeout 20s kinit "$1"'
    secret = {"password": password} if password is not None else {"env_secret": True, "user_secret": True}
    result = runner.run(["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD",
                         "-e", f"KRB5CCNAME={cache}", NAME, "sh", "-ec", command, "sh", f"{login}@{REALM}"],
                        **secret, timeout=30)
    return result.returncode == 0, f"kinit : code {result.returncode}."


def kdestroy(runner, cache):
    command = 'if [ -e "$1" ]; then kdestroy || { rm -f -- "$1"; exit 1; }; fi'
    result = runner.run([*PODMAN, "exec", "-e", f"KRB5CCNAME={cache}", NAME, "sh", "-ec", command,
                         "sh", cache.removeprefix("FILE:")], timeout=15)
    return result.returncode == 0, f"kdestroy : code {result.returncode}."


def kerberos_smbclient(runner, cache, *args):
    return runner.run([*PODMAN, "exec", "-e", f"KRB5CCNAME={cache}", NAME, "smbclient",
                       "--use-kerberos=required", f"--use-krb5-ccache={cache}", "-t", "8", *args], timeout=30)


def smb_probe(runner, cache, share, expected=None):
    """Return the observed classification, or its match against an expected status."""
    result = kerberos_smbclient(runner, cache, f"//{SERVER}/{share}", "-c", "ls")
    status = classify_smb(result)
    detail = f"Code {result.returncode} | {status}"
    if expected is None:
        return status, detail
    return status == expected, f"{detail} | attendu : {expected}."


def check_user(runner, login, share, other):
    cache = f"FILE:/tmp/krb5cc_{login}"
    try:
        if not runner.inspect(f"Ticket Kerberos de {login}", lambda: kinit(runner, login, cache)):
            return
        for target, expected in ((share, "réussite"), (other, "refus NT_STATUS_ACCESS_DENIED"),
                                 (COMMON_SHARE, "réussite")):
            runner.inspect(f"{login} → {target}", lambda: smb_probe(runner, cache, target, expected))
    finally:
        runner.inspect(f"Destruction du cache Kerberos de {login}", lambda: kdestroy(runner, cache))


def run_e8(runner, *, refaire):
    out = runner.out / "E8"
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8-sig"))
    try:
        mappings, source = load_mappings(runner, inventory)
        users = select_users(inventory, mappings)
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"Inventaire E8 illisible : {error}.") from None
    runner.record("Lecteurs P: et filtres de groupe", True, f"{len(mappings)} services | {source}.")
    master, auto_map = autofs_config(mappings)
    pam = out / "pam_mount.conf.xml"
    write_artifact(runner, pam, pam_mount_xml(mappings))
    write_artifact(runner, out / "auto.master", master.encode("utf-8"))
    write_artifact(runner, out / "auto.pme-cifs", auto_map.encode("utf-8"))

    if not runner.user_password or "\n" in runner.user_password or "\r" in runner.user_password:
        raise ValueError("LAB_USER_PASSWORD doit contenir un mot de passe sur une seule ligne.")
    info = container_info(runner, name=NAME)
    ours = info is None or owned_container(info, name=NAME, image=IMAGE, expected_mounts=set())
    runner.record("Conteneur poste-test", ours, "Absent ou conforme à l’image cliente du labo, sans volume."
                  if ours else "Le conteneur existant ne correspond pas au poste d’essai du labo.")
    if not ours or not runner.inspect("Disponibilité de l’IP", lambda: unique_ip(runner, info, name=NAME, ip=IP)):
        return
    setup_container(runner, info, refaire=refaire)
    live = container_info(runner, name=NAME)
    if not live or not live.get("State", {}).get("Running"):
        raise RuntimeError("Le conteneur poste-test n’a pas démarré.")
    if not runner.inspect("IP unique de poste-test", lambda: unique_ip(runner, live, name=NAME, ip=IP)):
        return
    size = container_memory(runner, name=NAME)
    runner.record("Plafond mémoire de poste-test", size == MEMORY, f"{size} octets (attendu : {MEMORY}).")
    runner.inspect("Syntaxe de pam_mount.conf.xml", lambda: validate_xml(runner, pam))
    dns = runner.run([*PODMAN, "exec", NAME, "dig", "+short", SERVER, "A"], check=True, timeout=15)
    addresses = dns.stdout.split()
    runner.record("Résolution DNS de fichiers depuis poste-test", addresses == [FILES_IP],
                  f"{SERVER} → {', '.join(addresses) or 'aucune réponse'} (attendu : {FILES_IP}).")
    if addresses != [FILES_IP]:
        return
    shares = [row["partage"] for row in mappings]
    for index, row in enumerate(mappings):
        check_user(runner, users[row["groupe"].casefold()], row["partage"], shares[(index + 1) % len(shares)])
