#!/usr/bin/env python3
"""Audit de durcissement en lecture seule du domaine Samba (dc02 et fichiers)."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shlex
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "executeur")]
from common import llm  # noqa: E402
from runner import Runner, write_artifact  # noqa: E402
from samba import DOMAIN_DN, PODMAN  # noqa: E402
from securite import PARAMETERS  # noqa: E402

OUT = HERE / "out"
SAM = "/var/lib/samba/private/sam.ldb"
SYSVOL = "/var/lib/samba/sysvol"
PRIVILEGED = ("Domain Admins", "Enterprise Admins", "Schema Admins", "Administrators",
              "Account Operators", "Backup Operators", "Server Operators", "Print Operators")
DISABLED, PASSWD_NOTREQD, REVERSIBLE = 0x2, 0x20, 0x80
SERVER_TRUST, DONT_EXPIRE, TRUSTED_FOR_DELEGATION, DONT_REQ_PREAUTH = 0x2000, 0x10000, 0x80000, 0x400000
GRAVITES = ("critique", "haute", "moyenne", "faible")
INACTIVE = timedelta(days=90)

# Trustees that legitimately hold write rights on privileged groups and on the domain root.
ACL_ALLOWED = {"SY", "DA", "EA", "BA", "SA", "PS", "CO", "ED", "DD", "ER",
               "S-1-5-18", "S-1-5-32-544", "S-1-5-9", "S-1-5-10", "S-1-3-0"}
ACL_ALLOWED_RIDS = {"512", "516", "518", "519", "498"}
ACL_ALIASES = {"WD": "Everyone", "AU": "Authenticated Users", "AN": "Anonymous", "RU": "Pre-Windows 2000",
               "DU": "Domain Users", "DG": "Domain Guests", "AO": "Account Operators", "BO": "Backup Operators",
               "SO": "Server Operators", "PO": "Print Operators", "CA": "Cert Publishers", "BU": "Users",
               "IU": "Interactive", "NU": "Network", "BG": "Guests"}
RIGHT_BITS = {"GA": 0x10000000, "GW": 0x40000000, "WD": 0x40000, "WO": 0x80000, "WP": 0x20, "CR": 0x100}
GET_CHANGES = "1131f6aa-9c07-11d1-f79f-00c04fc2dcd2"
MEMBER_ATTRIBUTE = "bf9679c0-0de6-11d0-a285-00aa003049e2"
REPLICATION_RIGHTS = {"1131f6aa-9c07-11d1-f79f-00c04fc2dcd2", "1131f6ad-9c07-11d1-f79f-00c04fc2dcd2",
                      "89e95b76-444d-4c62-991a-0facbeda640c"}
ACE = re.compile(r"\(([^()]*)\)")
SHARE_OPEN = {"S-1-1-0": ("FULL", "CHANGE"), "S-1-5-7": ("FULL", "CHANGE", "READ"), "S-1-5-11": ("FULL",)}


def finding(cid, gravite, objet, constat, correctif, reference):
    return {"id": cid, "gravite": gravite, "objet": objet, "constat": constat,
            "correctif": correctif, "reference": reference}


# ---------- parsers ----------

def parse_ldif(text):
    """Return ldbsearch records as {attribute (lowercase): [values]} dicts, joining folded lines."""
    lines = []
    for raw in text.splitlines():
        if raw.startswith(" ") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    records, current = [], None
    for line in lines + [""]:
        if not line.strip():
            if current and "dn" in current:
                records.append(current)
            current = None
            continue
        if line.startswith("#"):
            continue
        name, sep, value = line.partition(":")
        if not sep:
            continue
        if value.startswith(":"):
            value = base64.b64decode(value[1:].strip()).decode("utf-8", errors="replace")
        else:
            value = value.strip()
        if name.lower() == "dn":
            current = {}
        if current is not None:
            current.setdefault(name.lower(), []).append(value)
    return records


def first(record, name, default=""):
    return record.get(name, [default])[0]


def dn_key(dn):
    return ",".join(part.strip().casefold() for part in dn.split(","))


def uac(record):
    return int(first(record, "useraccountcontrol", "0"))


def filetime(value):
    """Convert an AD FILETIME (100 ns since 1601) to an aware datetime, None for 0 or absent."""
    try:
        ticks = int(value)
    except (TypeError, ValueError):
        return None
    if ticks <= 0:
        return None
    return datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ticks // 10)


def generalized_time(value):
    try:
        return datetime.strptime(value.split(".")[0], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except (AttributeError, ValueError):
        return None


def privileged_members(groups):
    """Map each account DN key to the privileged groups it belongs to, following group nesting."""
    by_dn = {dn_key(first(g, "dn")): g for g in groups}
    result = {}
    for name in PRIVILEGED:
        group = next((g for g in groups if first(g, "samaccountname").casefold() == name.casefold()), None)
        if group is None:
            continue
        seen, stack = set(), [dn_key(first(group, "dn"))]
        while stack:
            key = stack.pop()
            if key in seen:
                continue
            seen.add(key)
            for member in by_dn.get(key, {}).get("member", []):
                member_key = dn_key(member)
                if member_key in by_dn:
                    stack.append(member_key)
                else:
                    result.setdefault(member_key, set()).add(name)
    return result


def account_findings(users, groups, now):
    """C1-C6, C12, C14: flags on user and computer accounts."""
    privileged = privileged_members(groups)
    found = []
    for user in users:
        login = first(user, "samaccountname")
        flags = uac(user)
        classes = {value.casefold() for value in user.get("objectclass", [])}
        computer = "computer" in classes
        enabled = not flags & DISABLED
        groups_of = sorted(privileged.get(dn_key(first(user, "dn")), ()))
        if login.casefold() == "guest":
            if enabled:
                found.append(finding("invite_actif", "haute", login, "Le compte Invité est activé.",
                                     "samba-tool user disable Guest", "vuln_guest"))
            continue
        if not enabled:
            continue
        if flags & DONT_REQ_PREAUTH:
            found.append(finding("asrep", "haute", login,
                                 "La pré-authentification Kerberos est désactivée sur ce compte.",
                                 f"Retirer DONT_REQ_PREAUTH (0x400000) de userAccountControl de {login}.",
                                 "vuln_kerberos_properties_preauth"))
        if flags & PASSWD_NOTREQD:
            found.append(finding("mdp_non_requis", "haute", login, "Ce compte accepte un mot de passe vide.",
                                 f"Retirer PASSWD_NOTREQD (0x20) de userAccountControl de {login}.",
                                 "vuln_password_not_required"))
        if flags & REVERSIBLE:
            found.append(finding("chiffrement_reversible", "haute", login,
                                 "Le mot de passe de ce compte est stocké de façon réversible.",
                                 f"Retirer ENCRYPTED_TEXT_PWD_ALLOWED (0x80) de {login} puis changer son mot de passe.",
                                 "vuln_reversible_password"))
        if flags & TRUSTED_FOR_DELEGATION and not flags & SERVER_TRUST:
            found.append(finding("delegation_non_contrainte", "critique", login,
                                 "Ce compte peut se faire passer pour n’importe quel utilisateur auprès de tout service.",
                                 f"Retirer TRUSTED_FOR_DELEGATION (0x80000) de {login}.",
                                 "vuln_delegation_unconstrained"))
        if computer or login.casefold() == "krbtgt":
            continue
        if user.get("serviceprincipalname"):
            if groups_of:
                found.append(finding("spn_privilegie", "critique", login,
                                     f"Compte de service privilégié ({', '.join(groups_of)}) exposé par un SPN.",
                                     f"Sortir {login} des groupes privilégiés ou retirer son SPN (samba-tool spn delete).",
                                     "vuln_spn_priv"))
            else:
                found.append(finding("spn", "faible", login, "Compte utilisateur avec un SPN.",
                                     f"Vérifier le besoin et imposer un mot de passe long à {login}.", "vuln_spn"))
        if groups_of and flags & DONT_EXPIRE:
            admin = login.casefold() == "administrator"
            found.append(finding("mdp_sans_expiration_privilegie", "faible" if admin else "haute", login,
                                 f"Compte privilégié ({', '.join(groups_of)}) dont le mot de passe n’expire jamais.",
                                 f"samba-tool user setexpiry {login} --days=365", "vuln_dont_expire_priv"))
        if groups_of:
            last = filetime(first(user, "lastlogontimestamp", "0"))
            created = generalized_time(first(user, "whencreated"))
            if (last is None or now - last > INACTIVE) and created and now - created > INACTIVE:
                found.append(finding("compte_privilegie_inactif", "faible", login,
                                     "Compte privilégié inutilisé depuis plus de 90 jours.",
                                     f"samba-tool user disable {login}", "vuln_privileged_inactive"))
    return found


def parse_sddl_dacl(sddl):
    """Return the DACL ACEs of an SDDL string as tuples (type, flags, rights, object, inherited, sid)."""
    dacl = sddl.split("D:", 1)[1] if "D:" in sddl else ""
    dacl = dacl.split("S:", 1)[0]
    aces = []
    for body in ACE.findall(dacl):
        fields = body.split(";")
        if len(fields) >= 6:
            aces.append(tuple(fields[:5]) + (fields[5],))
    return aces


def right_mask(rights):
    if rights.lower().startswith("0x"):
        return int(rights, 16)
    return sum(RIGHT_BITS.get(rights[i:i + 2], 0) for i in range(0, len(rights), 2))


def risky_ace(ace, domain_sid):
    kind, _, rights, guid, _, sid = ace
    if kind not in ("A", "OA"):
        return False
    if sid in ACL_ALLOWED or (sid.startswith(domain_sid + "-") and sid.rsplit("-", 1)[1] in ACL_ALLOWED_RIDS):
        return False
    mask, guid = right_mask(rights), guid.casefold()
    if mask & (RIGHT_BITS["GA"] | RIGHT_BITS["GW"] | RIGHT_BITS["WD"] | RIGHT_BITS["WO"]):
        return True
    if not guid:
        return bool(mask & (RIGHT_BITS["WP"] | RIGHT_BITS["CR"]))
    if guid == MEMBER_ATTRIBUTE:
        return bool(mask & RIGHT_BITS["WP"])
    if guid not in REPLICATION_RIGHTS or not mask & RIGHT_BITS["CR"]:
        return False
    read_only_dc = sid == "RO" or (sid.startswith(domain_sid + "-") and sid.rsplit("-", 1)[1] == "521")
    return not (read_only_dc and guid == GET_CHANGES)


def acl_findings(target, sddl, domain_sid, names):
    found = []
    for ace in parse_sddl_dacl(sddl):
        if risky_ace(ace, domain_sid):
            sid = ace[5]
            who = names.get(sid) or ACL_ALIASES.get(sid, sid)
            found.append(finding("acl_groupe_privilegie", "critique", who,
                                 f"{who} a un droit d’écriture ({ace[2]}) sur {target} : il peut se rendre administrateur.",
                                 f"samba-tool dsacl delete --objectdn='{target}' --sddl='({';'.join(ace)})'",
                                 "vuln_privileged_acl"))
    return found


def parse_password_settings(text):
    values = {}
    for line in text.splitlines():
        name, sep, value = line.partition(":")
        if sep:
            values[name.strip().casefold()] = value.strip().casefold()
    return values


def policy_findings(text):
    values = parse_password_settings(text)
    problems = []
    try:
        length = int(values["minimum password length"])
        lockout = int(values["account lockout threshold (attempts)"])
    except (KeyError, ValueError):
        raise ValueError("Politique de mots de passe illisible.") from None
    if length < 12:
        problems.append(f"longueur minimale {length} (< 12)")
    if values.get("password complexity") != "on":
        problems.append("complexité désactivée")
    if lockout == 0:
        problems.append("aucun verrouillage après des échecs")
    found = []
    if problems:
        found.append(finding("politique_mdp", "haute", "politique de mots de passe",
                             "Politique de mots de passe faible : " + ", ".join(problems) + ".",
                             "samba-tool domain passwordsettings set --min-pwd-length=12 --complexity=on "
                             "--account-lockout-threshold=5", "vuln_password_policy"))
    if values.get("store plaintext passwords") == "on":
        found.append(finding("chiffrement_reversible", "haute", "politique de mots de passe",
                             "Le domaine stocke les mots de passe de façon réversible.",
                             "samba-tool domain passwordsettings set --store-plaintext=off", "vuln_reversible_password"))
    return found


def smb_findings(values):
    """C10 and C11 from dc02 testparm values keyed by parameter name."""
    found = []
    for name, (target, accepted) in PARAMETERS.items():
        value = values.get(name, "")
        if value not in accepted:
            found.append(finding("smb_conf_dc02", "haute", name, f"dc02 : « {name} = {value} » affaiblit le domaine.",
                                 f"Mettre « {name} = {target} » dans [global] de dc02.", "vuln_smb_hardening"))
    protocol = values.get("server min protocol", "")
    if protocol in ("nt1", "lanman1", "lanman2", "core", "coreplus"):
        found.append(finding("smb_conf_dc02", "haute", "server min protocol", f"dc02 accepte SMB1 ({protocol}).",
                             "Mettre « server min protocol = SMB2_10 » dans [global] de dc02.", "vuln_smb_hardening"))
    # Samba reads "nonsecure" back as "nonsecure and secure".
    if values.get("allow dns updates", "").startswith("nonsecure"):
        found.append(finding("dns_maj_non_securisees", "haute", "allow dns updates",
                             "N’importe qui peut modifier les enregistrements DNS du domaine.",
                             "Mettre « allow dns updates = secure only » dans [global] de dc02.",
                             "vuln_dns_insecure_updates"))
    return found


def parse_sharesec(text):
    shares, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            shares[current] = []
        elif current and line.startswith("ACL:"):
            sid, _, rest = line[4:].partition(":")
            kind, _, right = rest.split("/", 2) if rest.count("/") == 2 else (rest, "", "")
            shares[current].append((sid, kind.upper(), right.upper()))
    return shares


def guest_shares(testparm_text):
    shares, current = [], None
    for line in testparm_text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
        elif current and current.casefold() != "global":
            name, sep, value = line.partition("=")
            if sep and " ".join(name.split()).casefold() in ("guest ok", "public") \
                    and value.strip().casefold() in ("yes", "true", "1"):
                shares.append(current)
    return shares


def share_findings(sharesec_text, testparm_text):
    found = []
    for share, aces in parse_sharesec(sharesec_text).items():
        for sid, kind, right in aces:
            if kind == "ALLOWED" and right in SHARE_OPEN.get(sid, ()):
                found.append(finding("partage_tout_le_monde", "haute", share,
                                     f"Le partage {share} donne {right} à {sid}.",
                                     f"sharesec {shlex.quote(share)} --remove={sid}:ALLOWED/0/{right}",
                                     "vuln_share_everyone"))
    for share in guest_shares(testparm_text):
        found.append(finding("partage_tout_le_monde", "haute", share, f"Le partage {share} accepte les invités.",
                             f"Retirer « guest ok » du partage {share}.", "vuln_share_everyone"))
    return found


def cpassword_findings(paths):
    return [finding("gpp_cpassword", "critique", path,
                    "Un mot de passe GPP (chiffré avec une clé publiée par Microsoft) est stocké dans SYSVOL.",
                    f"Supprimer {path} et changer le mot de passe du compte concerné.", "vuln_gpp_cpassword")
            for path in paths]


# ---------- collection on the lab host ----------

def dc02(*args):
    return [*PODMAN, "exec", "dc02", *args]


def ldb(runner, expression, *attributes, base=None, scope=None):
    command = dc02("ldbsearch", "-H", SAM)
    if base:
        command += ["-b", base]
    if scope:
        command += ["-s", scope]
    result = runner.run(command + [expression, *attributes], check=True, timeout=60, quiet=True)
    return parse_ldif(result.stdout)


def collect_directory(runner):
    users = ldb(runner, "(objectClass=user)", "sAMAccountName", "userAccountControl", "servicePrincipalName",
                "lastLogonTimestamp", "whenCreated", "objectSid", "objectClass")
    groups = ldb(runner, "(objectClass=group)", "sAMAccountName", "member", "objectSid")
    root = ldb(runner, "(objectClass=*)", "objectSid", base=DOMAIN_DN, scope="base")
    domain_sid = first(root[0], "objectsid") if root else ""
    if not users or not groups or not domain_sid.startswith("S-1-5-21-"):
        raise ValueError("Annuaire illisible : comptes, groupes ou SID du domaine absents.")
    return users, groups, domain_sid


def collect_acls(runner, groups, domain_sid, names):
    found = []
    targets = [first(g, "dn") for g in groups if first(g, "samaccountname") in PRIVILEGED] + [DOMAIN_DN]
    for target in targets:
        result = runner.run(dc02("samba-tool", "dsacl", "get", f"--objectdn={target}"), check=True,
                            timeout=60, quiet=True)
        sddl = next((line.strip() for line in result.stdout.splitlines() if line.strip().startswith("O:")), "")
        if "D:" not in sddl:
            raise ValueError(f"ACL illisible pour {target}.")
        found += acl_findings(target, sddl, domain_sid, names)
    return found, len(targets)


def testparm_value(runner, container, name):
    result = runner.run([*PODMAN, "exec", container, "testparm", "-s", "--suppress-prompt",
                         f"--parameter-name={name}"], timeout=30, quiet=True)
    value = result.stdout.strip().casefold()
    if result.returncode or not value or "\n" in value:
        raise ValueError(f"Valeur testparm illisible pour {name}.")
    return value


def collect_cpasswords(runner):
    script = f"find {SYSVOL} -type f -iname '*.xml' -exec grep -lE 'cpassword=\"[^\"]+\"' {{}} + || true"
    result = runner.run(dc02("sh", "-c", script), check=True, timeout=60)
    return sorted(line.strip().removeprefix(SYSVOL + "/") for line in result.stdout.splitlines() if line.strip())


def audit(runner, now=None):
    now = now or datetime.now(timezone.utc)
    state = {}
    constats = []

    def step(name, probe):
        try:
            found = probe()
            constats.extend(found)
            runner.record(name, True, f"{len(found)} constat(s).")
        except (OSError, RuntimeError, ValueError, IndexError) as error:
            runner.record(name, False, str(error) or type(error).__name__)

    def directory():
        state["users"], state["groups"], state["sid"] = collect_directory(runner)
        state["names"] = {first(r, "objectsid"): first(r, "samaccountname") for r in state["users"] + state["groups"]}
        return account_findings(state["users"], state["groups"], now)

    def acls():
        if "groups" not in state:
            raise ValueError("Annuaire non lu.")
        found, count = collect_acls(runner, state["groups"], state["sid"], state["names"])
        return found

    names = [*PARAMETERS, "server min protocol", "allow dns updates"]
    step("Comptes et groupes privilégiés (C1-C6, C12, C14)", directory)
    step("ACL des groupes privilégiés et du domaine (C8)", acls)
    step("Politique de mots de passe (C9)", lambda: policy_findings(runner.run(
        dc02("samba-tool", "domain", "passwordsettings", "show"), check=True, timeout=30).stdout))
    step("Paramètres Samba de dc02 (C10, C11)",
         lambda: smb_findings({name: testparm_value(runner, "dc02", name) for name in names}))
    step("Mots de passe GPP dans SYSVOL (C7)", lambda: cpassword_findings(collect_cpasswords(runner)))
    step("Partages du serveur de fichiers (C13)", lambda: share_findings(
        runner.run([*PODMAN, "exec", "fichiers", "sharesec", "--view-all"], check=True, timeout=30).stdout,
        runner.run([*PODMAN, "exec", "fichiers", "testparm", "-s", "--suppress-prompt"], check=True,
                   timeout=30).stdout))
    constats.sort(key=lambda f: (GRAVITES.index(f["gravite"]), f["id"], f["objet"].casefold()))
    return constats


# ---------- report ----------

def render(result):
    """Deterministic French report, also the fallback when the model report is rejected."""
    constats = result["constats"]
    counts = {g: sum(f["gravite"] == g for f in constats) for g in GRAVITES}
    lines = ["# Audit de durcissement du domaine", "", "## En bref", ""]
    if result["verdict"] != "complet":
        lines.append("- Audit incomplet : certains contrôles n’ont pas pu être menés (voir le journal).")
    if constats:
        lines.append(f"- {len(constats)} point(s) à corriger : "
                     + ", ".join(f"{n} {g}" for g, n in counts.items() if n) + ".")
        lines.append("- Commencer par les points critiques : ils permettent de prendre le contrôle du domaine.")
    else:
        lines.append("- Aucun point faible trouvé par les contrôles effectués.")
    for gravite in GRAVITES:
        group = [f for f in constats if f["gravite"] == gravite]
        if group:
            lines += ["", f"## Gravité {gravite}", ""]
            lines += [f"- **{f['objet']}** ({f['id']}) : {f['constat']} Correctif : `{f['correctif']}`" for f in group]
    lines += ["", f"Contrôles effectués : {len(result['controles'])}, constats : {len(constats)}.", ""]
    return "\n".join(lines)


def report_is_complete(text, constats):
    return all(f["objet"] in text for f in constats) and f"constats : {len(constats)}" in text


def write_report(runner, out, result):
    path = out / "rapport-audit.md"
    text = None
    system = ("Tu es l’auditeur sécurité d’une PME. Rédige en français, pour le gérant, un rapport en Markdown : "
              "un titre, une section « En bref » de trois lignes, puis les constats regroupés par gravité "
              "(critique, haute, moyenne, faible) avec, pour chacun, l’objet en gras, le constat et le correctif. "
              "N’ajoute aucun constat absent des données. Termine par la ligne exacte "
              "« Contrôles effectués : N, constats : M. » avec les nombres fournis.")
    prompt = runner.redact(json.dumps(result, ensure_ascii=False))
    runner.log("$ claude -p (common.llm.ask_claude)")
    try:
        answer, _ = llm.ask_claude(system, prompt)
        answer = runner.redact(answer).strip() + "\n"
        if report_is_complete(answer, result["constats"]):
            text = answer
        else:
            runner.log("Rapport du modèle incomplet : rendu déterministe utilisé.")
    except (OSError, RuntimeError) as error:
        runner.log(f"Rapport du modèle indisponible : {error}")
    write_artifact(runner, path, (text or render(result)).encode("utf-8"))
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sortie", type=Path, default=OUT)
    parser.add_argument("--rapport", action="store_true", help="rapport pour le gérant rédigé par Claude")
    args = parser.parse_args(argv)
    out = args.sortie
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (out / "journal.txt").open("w", encoding="utf-8") as journal:
        runner = Runner(journal, out, "Auditeur")
        runner.event("start", "Audit de durcissement")
        constats = audit(runner)
        verdict = "complet" if all(check["ok"] for check in runner.checks) else "incomplet"
        result = {"genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "verdict": verdict,
                  "controles": runner.checks, "constats": constats}
        data = runner.redact(json.dumps(result, ensure_ascii=False, indent=2)) + "\n"
        write_artifact(runner, out / "constats.json", data.encode("utf-8"))
        if args.rapport:
            write_report(runner, out, result)
        else:
            write_artifact(runner, out / "rapport-audit.md", render(result).encode("utf-8"))
        runner.event("done" if verdict == "complet" else "error", f"Audit {verdict} : {len(constats)} constat(s)")
    print(f"Audit {verdict} : {len(constats)} constat(s) — {out / 'constats.json'}")
    for f in constats:
        print(f"  [{f['gravite']}] {f['id']} · {f['objet']} — {f['constat']}")
    return 0 if verdict == "complet" else 1


if __name__ == "__main__":
    raise SystemExit(main())
