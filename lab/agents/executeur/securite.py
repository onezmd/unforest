"""E9: review privileged accounts. E10: compare and harden DC02 security settings."""

from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import socket
import struct
import sys
import tempfile
import uuid
from xml.etree import ElementTree

from politiques import INVENTORY, sh
from runner import record_artifact, write_artifact
from samba import ADMIN, DC02, DOMAIN_DN, PODMAN, create_user, inbound_dc02, samba_tool

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "inventaire"))
from inventaire import make_findings, validate_inventory  # noqa: E402

DECISION = HERE / "decisions" / "admins.json"
ADMIN_GROUPS = ("Domain Admins", "Enterprise Admins", "Schema Admins", "Administrators")
DEFAULT_NESTING = {("administrators", "domain admins"), ("administrators", "enterprise admins")}
OTHER_PROTECTED_GROUPS = (
    "Account Operators", "Backup Operators", "Print Operators", "Server Operators", "Domain Controllers",
    "Read-only Domain Controllers", "Replicator", "Key Admins", "Enterprise Key Admins",
)
SPECIAL_ACCOUNTS = ("Administrator", "Guest", "krbtgt")
ACCOUNTDISABLE = 0x2
LOGIN = re.compile(r"[a-z][a-z0-9.\-]{1,19}")
CONF = "/etc/samba/smb.conf"
PARAMETERS = {
    "lanman auth": ("no", {"no"}),
    "ntlm auth": ("ntlmv2-only", {"ntlmv2-only", "disabled", "no"}),
    "server signing": ("mandatory", {"mandatory", "required"}),
    "server schannel": ("yes", {"yes"}),
    "ldap server require strong auth": ("yes", {"yes"}),
}


def write_json(runner, path, value):
    data = runner.redact(json.dumps(value, ensure_ascii=False, indent=2)) + "\n"
    write_artifact(runner, path, data.encode("utf-8"))


def approved_accounts(path):
    try:
        decision = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, {}
    if (not isinstance(decision, dict) or set(decision) != {"approuve_par", "comptes"}
            or not isinstance(decision["approuve_par"], str) or not decision["approuve_par"].strip()
            or not isinstance(decision["comptes"], list)):
        raise ValueError("decisions/admins.json doit renseigner approuve_par et une liste comptes.")
    accounts = {}
    reserved = {name.casefold() for name in SPECIAL_ACCOUNTS}
    for row in decision["comptes"]:
        if not isinstance(row, dict) or set(row) != {"login", "nom"}:
            raise ValueError("Chaque compte approuvé doit renseigner login et nom.")
        login, name = row["login"], row["nom"]
        if (not isinstance(login, str) or not LOGIN.fullmatch(login) or login in reserved or login in accounts):
            raise ValueError("Login invalide, réservé ou en double dans decisions/admins.json.")
        if not isinstance(name, str) or not name.strip() or not all(c.isprintable() for c in name):
            raise ValueError(f"Nom invalide pour le compte {login}.")
        accounts[login] = name.strip()
    return decision["approuve_par"].strip(), accounts


def parse_listmembers(stdout):
    """Index Samba's one-name-per-line listings by case-insensitive SAM name."""
    names = {}
    for line in stdout.splitlines():
        name = line.strip()
        if not name:
            continue
        key = name.casefold()
        if key in names or not all(c.isprintable() for c in name):
            raise ValueError("Nom de compte ou de groupe illisible ou en double dans la liste Samba.")
        names[key] = name
    return names


def account_attributes(stdout):
    """Read UAC and adminCount from the LDIF emitted by samba-tool user show."""
    attrs = {}
    for name in ("userAccountControl", "adminCount"):
        lines = re.findall(rf"(?mi)^{name}:[ \t]*([^\r\n]*)", stdout)
        if not lines and name == "adminCount":
            continue
        if len(lines) != 1 or not re.fullmatch(r"(?:0[xX][0-9a-fA-F]+|[0-9]+)", lines[0].strip()):
            raise ValueError(f"Attribut {name} absent ou illisible.")
        value = lines[0].strip()
        attrs[name] = int(value, 16 if value.lower().startswith("0x") else 10)
    return attrs["userAccountControl"], attrs.get("adminCount", 0)


def list_members(runner, name):
    return parse_listmembers(samba_tool(runner, "group", "listmembers", "--", name).stdout)


def review_memberships(runner, groups, roots, cache):
    """Follow nested groups once per root, including unexpected groups and cycles."""
    members = {}
    nested = set()
    for root in roots:
        visited = set()
        pending = [root.casefold()]
        members[root] = {}
        while pending:
            parent = pending.pop()
            if parent in visited:
                continue
            visited.add(parent)
            if parent not in cache:
                cache[parent] = list_members(runner, groups[parent])
            for key, name in cache[parent].items():
                if key in groups:
                    nested.add((parent, key))
                    pending.append(key)
                else:
                    members[root][key] = name
    return members, nested


def provision_accounts(runner, approved, users, direct_admins):
    missing = approved.keys() - users.keys()
    if missing and (not runner.user_password or "\n" in runner.user_password or "\r" in runner.user_password):
        raise ValueError("LAB_USER_PASSWORD doit contenir un mot de passe sur une seule ligne.")
    for login, name in approved.items():
        if login in missing:
            create_user(runner, login, f"--given-name={name}")
            users[login] = login
        if login not in direct_admins:
            samba_tool(runner, "group", "addmembers", "Domain Admins", login)


def run_e9(runner, *, refaire):
    approver, approved = approved_accounts(DECISION)
    if approver is None:
        runner.record("Comptes nominatifs", True, "En attente de la décision du client.")
    else:
        runner.record("Comptes nominatifs", True, f"Décision de {approver} | {len(approved)} compte(s) approuvé(s).")

    groups = parse_listmembers(samba_tool(runner, "group", "list").stdout)
    users = parse_listmembers(samba_tool(runner, "user", "list").stdout)
    missing = [group for group in ADMIN_GROUPS if group.casefold() not in groups]
    if missing:
        raise ValueError("Groupes d’administration absents : " + ", ".join(missing))
    if groups.keys() & approved.keys():
        raise ValueError("Un login approuvé désigne déjà un groupe.")

    cache = {}
    members, nested = review_memberships(runner, groups, ADMIN_GROUPS, cache)
    allowed = (users.keys() & approved.keys()) | {"administrator"}
    unexpected = [f"{root} → {name}" for root, values in members.items()
                  for key, name in sorted(values.items()) if key not in allowed]
    unexpected.extend(f"{groups[parent]} → {groups[child]} (groupe imbriqué)"
                      for parent, child in sorted(nested - DEFAULT_NESTING))
    runner.record("Membres autorisés des groupes d’administration", not unexpected,
                  " | ".join(unexpected) if unexpected else "Tous les membres et groupes imbriqués sont autorisés.")
    if approved and not unexpected:
        provision_accounts(runner, approved, users, cache["domain admins"])
        cache["domain admins"] = list_members(runner, "Domain Admins")
        members, _ = review_memberships(runner, groups, ADMIN_GROUPS, cache)
    if approved:
        absent = sorted(approved.keys() - cache["domain admins"].keys())
        runner.record("Comptes approuvés dans Domain Admins", not absent,
                      "Absents : " + ", ".join(absent) if absent else ", ".join(sorted(approved)))

    for name in SPECIAL_ACCOUNTS:
        users.setdefault(name.casefold(), name)
    attrs = {}
    for key, name in sorted(users.items()):
        result = samba_tool(runner, "user", "show", "--attributes=userAccountControl,adminCount", "--", name)
        attrs[key] = account_attributes(result.stdout)
    for name in SPECIAL_ACCOUNTS:
        uac, _ = attrs[name.casefold()]
        disabled = bool(uac & ACCOUNTDISABLE)
        runner.record(f"État de {name}", name == "Administrator" or disabled,
                      f"{'Désactivé' if disabled else 'Activé'} | userAccountControl = {uac} (0x{uac:x}).")

    others = [name for name in OTHER_PROTECTED_GROUPS if name.casefold() in groups]
    other_members, _ = review_memberships(runner, groups, others, cache)
    protected = {key for values in (members | other_members).values() for key in values}
    flagged = [users[key] for key, (_, count) in attrs.items() if count == 1 and key not in protected]
    runner.record("Revue adminCount = 1", True,
                  f"{sum(count == 1 for _, count in attrs.values())} compte(s) | sans appartenance actuelle : "
                  + (", ".join(flagged) or "aucun"))
    listed = set(approved) | {name.casefold() for name in SPECIAL_ACCOUNTS}
    listed.update(key for values in members.values() for key in values)
    listed.update(key for key, (_, count) in attrs.items() if count == 1)
    display = {key: name for values in members.values() for key, name in values.items()}
    rows = []
    for key in sorted(listed):
        uac, count = attrs.get(key, (None, None))
        rows.append({"login": users.get(key, display.get(key, key)), "nom": approved.get(key),
                     "userAccountControl": uac, "desactive": bool(uac & ACCOUNTDISABLE) if uac is not None else None,
                     "adminCount": count, "groupes_administration": [g for g in ADMIN_GROUPS if key in members[g]],
                     "adminCount_sans_groupe_protege": count == 1 and key not in protected})
    write_json(runner, runner.out / "E9" / "comptes-privilegies.json", rows)


SECTION = re.compile(r"[ \t]*\[([^]]+)\][ \t]*(?:[#;].*)?")
ASSIGNMENT = re.compile(r"([ \t]*)([^#;=\s][^=]*?)[ \t]*=[ \t]*(.*)")
INLINE_COMMENT = re.compile(r"(?:^|[ \t]+)([#;].*)")


def config_lines(text):
    """Yield physical lines joined only for identifying Samba continuations."""
    parts = []
    for line in text.splitlines(keepends=True):
        parts.append(line)
        if not (line.rstrip("\r\n").endswith("\\") and not parts[0].lstrip().startswith(("#", ";"))):
            yield "".join(parts), "".join(part.rstrip("\r\n")[:-1] for part in parts[:-1]) + line.rstrip("\r\n")
            parts.clear()
    if parts:
        raise ValueError("Dernière ligne de smb.conf incomplète.")


def global_options(text):
    # Samba treats options before the first section as global.
    global_section = True
    for _, line in config_lines(text):
        if section := SECTION.fullmatch(line):
            global_section = section[1].strip().casefold() == "global"
        elif global_section and (assignment := ASSIGNMENT.fullmatch(line)):
            yield " ".join(assignment[2].casefold().split())


def edit_smbconf(text, changes):
    """Set each requested option once, keeping the other sections and comments."""
    if not changes:
        return text
    edited = []
    written = set()
    in_global = True
    explicit_global = False
    insert_at = 0
    newline = "\r\n" if "\r\n" in text else "\n"
    for raw, line in config_lines(text):
        if section := SECTION.fullmatch(line):
            in_global = section[1].strip().casefold() == "global"
            explicit_global |= in_global
        assignment = ASSIGNMENT.fullmatch(line) if in_global else None
        name = " ".join(assignment[2].casefold().split()) if assignment else None
        if name in changes:
            if comment := INLINE_COMMENT.search(assignment[3]):
                # Samba treats inline text as part of the value. Keep it as a comment line.
                edited.append(f"{assignment[1]}{comment[1]}{newline}")
            if name not in written:
                edited.append(f"{assignment[1]}{name} = {changes[name]}{newline}")
                written.add(name)
        else:
            edited.append(raw)
        if in_global:
            insert_at = len(edited)
    added = [f"\t{name} = {value}{newline}" for name, value in changes.items() if name not in written]
    if added:
        if insert_at and not edited[insert_at - 1].endswith(("\r", "\n")):
            edited[insert_at - 1] += newline
        edited[insert_at:insert_at] = added
    if not explicit_global:
        edited.insert(0, "[global]" + newline)
    return "".join(edited)


def parameter_values(runner):
    values = {}
    for name in PARAMETERS:
        result = sh(runner, f"testparm -sv --section-name=global --parameter-name='{name}' {CONF}", timeout=30)
        value = result.stdout.strip().casefold()
        if result.returncode or not value or "\n" in value:
            raise ValueError(f"Valeur testparm illisible pour {name} (code {result.returncode}).")
        values[name] = value
    return values


def config_changes(config, current):
    options = set(global_options(config))
    changes = {name: target for name, (target, accepted) in PARAMETERS.items() if current[name] not in accepted}
    # Leave existing NTLM settings for review, including settings potentially defined by an include.
    if options & {"ntlm auth", "include", "config backend"}:
        changes.pop("ntlm auth", None)
    return changes


SNAPSHOT = f"""umask 077
{shlex.join(PODMAN)} exec dc02 cat {CONF} > "$1"
"""

# These scripts read the config over stdin so its contents stay out of argv and the journal.
INSTALL_CONFIG = """conf=/etc/samba/smb.conf
if [ -n "$1" ]; then
    current=$(sha256sum -- "$conf")
    if [ "$current" != "$1  $conf" ]; then
        echo 'smb.conf a changé depuis sa sauvegarde.' >&2
        exit 1
    fi
fi
tmp=$(mktemp "$conf.E10.XXXXXX")
before=
trap 'rm -f -- "$tmp"; if [ -n "$before" ]; then rm -f -- "$before"; fi' EXIT
before=$(mktemp "$conf.E10.XXXXXX")
cp -a -- "$conf" "$before"
cp -a -- "$conf" "$tmp"
cat > "$tmp"
testparm -s "$tmp" >/dev/null
mv -f -- "$tmp" "$conf"
if ! testparm -s "$conf" >/dev/null || ! smbcontrol all reload-config; then
    mv -f -- "$before" "$conf"
    echo 'Ancien smb.conf restauré sur dc02.' >&2
    smbcontrol all reload-config
    exit 1
fi
"""

STREAM_CONFIG = f"""{shlex.join(PODMAN)} exec -i dc02 sh -ec "$1" sh "$2" < "$3"
"""


def restore_script(digest):
    return f"""#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
sha256sum --check <<'SHA256'
{digest}  smb.conf.avant
SHA256
{shlex.join(PODMAN)} exec -i dc02 sh -ec "$(cat <<'INSTALL'
{INSTALL_CONFIG.rstrip()}
INSTALL
)" sh '' < smb.conf.avant
"""


def configure_dc02(runner, out):
    with tempfile.TemporaryDirectory(dir=out) as directory:
        snapshot = Path(directory) / "smb.conf"
        runner.run(["sh", "-ec", SNAPSHOT, "sh", str(snapshot)], check=True, timeout=30)
        original = snapshot.read_bytes()
        config = original.decode("utf-8", errors="surrogateescape")
        changes = config_changes(config, parameter_values(runner))
        before = out / "smb.conf.avant"
        restore = out / "restaurer-smbconf.sh"
        if changes or not before.exists():
            write_artifact(runner, before, original)
            write_artifact(runner, restore, restore_script(sha256(original).hexdigest()).encode(), mode=0o700)
        else:
            # Keep the rollback point from the last change when a re-run has no edits.
            data = before.read_bytes()
            record_artifact(runner, before, data)
            if restore.exists():
                record_artifact(runner, restore, restore.read_bytes())
            else:
                write_artifact(runner, restore, restore_script(sha256(data).hexdigest()).encode(), mode=0o700)
        if changes:
            snapshot.write_bytes(edit_smbconf(config, changes).encode("utf-8", errors="surrogateescape"))
            runner.run(["sh", "-ec", STREAM_CONFIG, "sh", INSTALL_CONFIG, sha256(original).hexdigest(), str(snapshot)],
                       check=True, timeout=120)
        runner.record("Configuration Samba", True,
                      "Paramètres modifiés : " + ", ".join(changes) if changes else "Aucun paramètre à modifier.")


SMB2_SIGNING_ENABLED_REQUIRED = 0x03


def smb2_security_mode(ip, *, port=445, timeout=5):
    """Send a bare SMB2 NEGOTIATE and return the server's SecurityMode field."""
    dialects = (0x0202, 0x0210, 0x0300, 0x0302)  # no 3.1.1: it needs negotiate contexts
    header = b"\xfeSMB" + struct.pack("<HHIHHIIQIIQ16s", 64, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, b"\0" * 16)
    body = (struct.pack("<HHHHI16sQ", 36, len(dialects), 1, 0, 0, uuid.uuid4().bytes, 0)
            + struct.pack(f"<{len(dialects)}H", *dialects))
    packet = header + body
    data = b""
    with socket.create_connection((ip, port), timeout) as connection:
        connection.sendall(struct.pack(">I", len(packet)) + packet)
        while len(data) < 4 + 64 + 4:
            chunk = connection.recv(4096)
            if not chunk:
                break
            data += chunk
    if len(data) < 4 + 64 + 4 or data[4:8] != b"\xfeSMB":
        raise ValueError(f"{ip} : réponse SMB2 NEGOTIATE illisible.")
    return struct.unpack_from("<H", data, 4 + 64 + 2)[0]


def check_smb_signing(runner, *, kerberos=False, probe=smb2_security_mode):
    # smbclient cannot prove the requirement: over SMB2/3 "client signing = disabled" is not honoured and the
    # client signs anyway (seen in the lab). Read the server's own NEGOTIATE answer instead.
    server, user, mode = ("dc02.pme.lan", "administrator@PME.LAN", "required") if kerberos else (DC02, ADMIN, "off")
    signed = sh(runner, f"smbclient //{server}/netlogon -U '{user}' --use-kerberos={mode} "
                        f"-m SMB3 --option='client signing=required' -t 8 -c ls", secret=True, timeout=20)
    try:
        security = probe(DC02)
    except (OSError, ValueError) as error:
        return False, f"Signature requise : code {signed.returncode} | NEGOTIATE SMB2 : {error}"
    required = security == SMB2_SIGNING_ENABLED_REQUIRED
    return signed.returncode == 0 and required, (
        f"Connexion signée : code {signed.returncode} | NEGOTIATE SMB2 SecurityMode = 0x{security:x}"
        f" | signature exigée par le serveur : {'oui' if required else 'non'}.")


def check_ldap_signing(runner):
    if not runner.password:
        raise ValueError("LAB_ADMIN_PASSWORD doit être défini.")
    # ldapsearch is installed on the Fedora lab host, not in the dc02 image.
    with tempfile.NamedTemporaryFile() as password_file:
        password_file.write(runner.password.encode("utf-8"))
        password_file.flush()
        result = runner.run(["ldapsearch", "-LLL", "-x", "-H", f"ldap://{DC02}", "-D", "administrator@pme.lan",
                             "-y", password_file.name, "-o", "nettimeout=5", "-l", "8",
                             "-b", DOMAIN_DN, "-s", "base", "(objectClass=*)", "1.1"], timeout=20)
    refused = result.returncode == 8 or bool(re.search(
        r"(?im)^\s*ldap_bind:\s*(?:stronger authentication required|strongAuthRequired)\b",
        result.stderr + "\n" + result.stdout))
    return result.returncode != 0 and refused, (
        f"Code {result.returncode} | strongAuthRequired : {'oui' if refused else 'non'}.")


DEFAULT_GPO_IDS = {
    "31b2f340-016d-11d2-945f-00c04fb984f9", "6ac1786c-016f-11d2-945f-00c04fb984f9",
}
EQUIVALENT, NOT_APPLICABLE, GAP = "équivalent Samba", "sans objet", "écart à traiter"
GPO_SETTINGS = {
    **{("security", name): (EQUIVALENT, "samba-tool domain passwordsettings show (E5)")
       for name in ("cleartextpassword", "lockoutbadcount", "lockoutduration", "lockoutthreshold",
                    "maximumpasswordage", "minimumpasswordage", "minimumpasswordlength",
                    "passwordcomplexity", "passwordhistorysize", "resetlockoutcount")},
    ("security", "maxticketage"): (EQUIVALENT, "kdc:user ticket lifetime (E5)"),
    ("security", "maxserviceage"): (EQUIVALENT, "kdc:service ticket lifetime (E5)"),
    ("security", "maxrenewage"): (EQUIVALENT, "kdc:renewal lifetime (E5)"),
    ("security", "maxclockskew"): (EQUIVALENT, "Tolérance fixe de 5 min du KDC Samba (E5)"),
}
PLAN_GPO_FINDINGS = 33
REGISTRY_SETTINGS = {
    r"system\currentcontrolset\control\lsa\nolmhash": "lanman auth = no",
    r"system\currentcontrolset\services\lanmanserver\parameters\requiresecuritysignature":
        "server signing = mandatory",
    r"system\currentcontrolset\services\lanmanserver\parameters\enablesecuritysignature":
        "server signing = mandatory (plus strict)",
    r"system\currentcontrolset\services\netlogon\parameters\requiresignorseal": "server schannel = yes",
    r"system\currentcontrolset\services\ntds\parameters\ldapserverintegrity": "ldap server require strong auth = yes",
}


def classify_gpo(setting):
    extension = setting.get("extension", "").casefold()
    name = setting.get("name", "").casefold()
    value = setting.get("value")
    if extension == "security" and name == "blocked" and str(value).strip().casefold() == "false":
        return NOT_APPLICABLE, "Indicateur d’extension GPO non bloquée."
    if (extension, name) in GPO_SETTINGS:
        return GPO_SETTINGS[extension, name]
    key = ""
    if extension == "registry":
        key = setting.get("raw_path", "").casefold() + "\\" + name
    elif extension == "security" and isinstance(value, str) and value.startswith("<"):
        try:
            xml = ElementTree.fromstring(value)
        except ElementTree.ParseError:
            pass
        else:
            if name == "blocked" and xml.tag.rsplit("}", 1)[-1] == "Blocked" and (xml.text or "").strip() == "false":
                return NOT_APPLICABLE, "Indicateur d’extension GPO non bloquée."
            keys = [node.text for node in xml if node.tag.rsplit("}", 1)[-1] == "KeyName" and node.text]
            if len(keys) == 1:
                key = keys[0].strip().casefold()
    hive, _, path = key.partition("\\")
    if hive in {"machine", "hklm", "hkey_local_machine"} and path in REGISTRY_SETTINGS:
        return EQUIVALENT, REGISTRY_SETTINGS[path]
    return GAP, "Correspondance non établie."


def gpo_correspondence(runner, out):
    try:
        inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, f"Inventaire absent : {INVENTORY}. Lancer l’inventaire du laboratoire."
    validate_inventory(inventory)
    default_gpos = {gpo["id"] for gpo in inventory["gpos"]
                    if gpo["id"].strip("{}").casefold() in DEFAULT_GPO_IDS}
    findings = [item for item in make_findings(inventory)
                if item["category"] == "gpo" and item["evidence"]["gpoId"] in default_gpos]
    rows = []
    table = ["# Correspondance des GPO par défaut", "",
             "| GPO | Constat | Réglage | Chemin relevé | Classement | Détail |",
             "| --- | --- | --- | --- | --- | --- |"]
    for item in findings:
        setting = item["evidence"]
        category, detail = classify_gpo(setting)
        rows.append({"constat": item["id"], "gpo": item["object"], "reglage": setting,
                     "classement": category, "detail": detail})
        cells = (item["object"], item["id"], setting["name"], setting.get("raw_path", ""), category, detail)
        table.append("| " + " | ".join(" ".join(cell.split()).replace("|", r"\|") for cell in cells) + " |")
    write_json(runner, out / "correspondance-gpo.json", rows)
    write_artifact(runner, out / "correspondance-gpo.md", runner.redact("\n".join(table) + "\n").encode())
    covered = {item["evidence"]["gpoId"] for item in findings}
    # The plan's "33" came from the inventory LLM summary, not from the deterministic findings
    # (the real lab has 47): count what the inventory holds and report any difference.
    complete = len(default_gpos) == 2 and covered == default_gpos and len(rows) == len(findings) > 0
    note = "" if len(findings) == PLAN_GPO_FINDINGS else (
        f" | le plan en annonçait {PLAN_GPO_FINDINGS} (compte approximatif de l’analyse d’inventaire)")
    return complete, f"{len(rows)}/{len(findings)} constats rangés sur {len(covered)} GPO{note}."


def password_policy(runner):
    result = samba_tool(runner, "domain", "passwordsettings", "show")
    detail = result.stdout.strip()
    return bool(detail), detail or "Aucune politique dans la sortie Samba."


def run_e10(runner, *, refaire):
    out = runner.out / "E10"

    def compare_gpos():
        try:
            return gpo_correspondence(runner, out)
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError(f"Structure de l’inventaire GPO invalide : {error}") from None

    if not runner.inspect("Correspondance des GPO par défaut", compare_gpos):
        return
    if not runner.password:
        raise ValueError("LAB_ADMIN_PASSWORD doit être défini.")
    configure_dc02(runner, out)
    review_signing(runner)
    runner.inspect("Politique de mots de passe du domaine", lambda: password_policy(runner))
    runner.inspect("Réplication depuis DC01 après E10", lambda: inbound_dc02(runner))


def review_signing(runner):
    after = parameter_values(runner)
    for name, (target, accepted) in PARAMETERS.items():
        expected = "ntlmv2-only ou disabled" if name == "ntlm auth" else target
        runner.record(f"Paramètre {name}", after[name] in accepted, f"Lu : {after[name]} | attendu : {expected}.")
    runner.inspect("Signature SMB exigée sur NETLOGON",
                   lambda: check_smb_signing(runner, kerberos=after["ntlm auth"] == "disabled"))
    runner.inspect("Liaison LDAP simple sans TLS refusée", lambda: check_ldap_signing(runner))
