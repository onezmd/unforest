#!/usr/bin/env python3
"""Exercice du labo : cacher des failles de configuration connues sur des comptes leurres, puis les retirer.

Sert à mesurer l'auditeur (agents/auditeur) : semer, auditer, noter, retirer.
"""

import argparse
import base64
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import secrets
import shlex
import string
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path[:0] = [str(LAB / "agents"), str(LAB / "agents" / "executeur"), str(LAB / "agents" / "auditeur")]
from auditeur import SAM, SYSVOL, first, parse_ldif, parse_password_settings  # noqa: E402
from runner import Runner  # noqa: E402
from samba import PODMAN, create_user  # noqa: E402
from securite import CONF, INSTALL_CONFIG, STREAM_CONFIG, edit_smbconf  # noqa: E402

KEY_DIR = Path("/srv/labo/failles")
KEY = KEY_DIR / "corrige.json"
OUT = HERE / "out"
DOMAIN_ADMINS = "CN=Domain Admins,CN=Users,DC=pme,DC=lan"
GPP_GPO = "{31B2F340-016D-11D2-945F-00C04FB984F9}"
GPP_DIRS = ("MACHINE/Preferences", "MACHINE/Preferences/Groups")
GPP_FILE = "MACHINE/Preferences/Groups/Groups.xml"
DECOYS = ("svc-sauvegarde", "c.lambert", "stagiaire.compta", "svc-imprimante", "m.roux.admin",
          "test.migration", "svc-intranet", "j.perrin", "l.faure")
SHARE = "Commun"
EVERYONE_FULL = "S-1-1-0:ALLOWED/0/FULL"

# faille -> (control id expected from the auditor, needs a decoy account)
CATALOG = {
    "F1": ("asrep", True), "F2": ("spn_privilegie", True), "F3": ("mdp_non_requis", True),
    "F4": ("chiffrement_reversible", True), "F5": ("mdp_sans_expiration_privilegie", True),
    "F6": ("delegation_non_contrainte", True), "F7": ("gpp_cpassword", False),
    "F8": ("acl_groupe_privilegie", True), "F9": ("politique_mdp", False), "F10": ("smb_conf_dc02", False),
    "F11": ("dns_maj_non_securisees", False), "F12": ("invite_actif", False),
    "F13": ("partage_tout_le_monde", False),
}
UAC_FLAGS = {"F1": 0x400000, "F3": 0x20, "F4": 0x80, "F6": 0x80000}
SMB_CHANGES = {"F10": ("ntlm auth", "ntlmv1-permitted"), "F11": ("allow dns updates", "nonsecure")}


def draw(seed, count):
    """Pick `count` failles, the same ones for the same seed, with a decoy login for each account faille."""
    if not 1 <= count <= len(CATALOG):
        raise ValueError(f"--nombre doit être entre 1 et {len(CATALOG)}.")
    rng = random.Random(seed)
    chosen = sorted(rng.sample(sorted(CATALOG), count), key=lambda f: int(f[1:]))
    logins = rng.sample(DECOYS, len(DECOYS))
    return [(faille, logins.pop() if CATALOG[faille][1] else None) for faille in chosen]


def expected_object(faille, login):
    if login:
        return login
    return {"F7": f"pme.lan/Policies/{GPP_GPO}/{GPP_FILE}", "F9": "politique de mots de passe",
            "F10": "ntlm auth", "F11": "allow dns updates", "F12": "Guest", "F13": SHARE}[faille]


def decoy_password():
    alphabet = string.ascii_letters + string.digits + "-_.:!"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(24))
        if (any(c.islower() for c in password) and any(c.isupper() for c in password)
                and any(c.isdigit() for c in password) and any(c in "-_.:!" for c in password)):
            return password


def gpp_xml(login):
    cpassword = base64.b64encode(secrets.token_bytes(32)).decode()
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<Groups clsid="{3125E937-EB16-4b4c-9934-544FC6D24D26}">'
            f'<User clsid="{{DF5F1855-51E5-4d24-8B1A-D9BDE98BA1D1}}" name="{login}" image="2" changed="2024-03-11 09:14:02" '
            f'uid="{{{str(secrets.token_hex(16)).upper()}}}"><Properties action="U" newName="" fullName="" '
            f'description="Compte local de sauvegarde" cpassword="{cpassword}" changeLogon="0" noChange="1" '
            f'neverExpires="1" acctDisabled="0" userName="{login}"/></User></Groups>\n')


class Lab:
    """Thin layer over Runner for the dc02 and fichiers commands used by the exercise."""

    def __init__(self, runner):
        self.runner = runner

    def run(self, *command, container="dc02", check=True):
        return self.runner.run([*PODMAN, "exec", container, *command], check=check, timeout=60)

    def say(self, text):
        print(text, flush=True)
        self.runner.log(f"# {text}")

    def account(self, login):
        result = self.run("ldbsearch", "-H", SAM, f"(sAMAccountName={login})", "userAccountControl",
                          "objectSid", "servicePrincipalName", "memberOf")
        records = parse_ldif(result.stdout)
        return records[0] if records else None

    def set_uac(self, login, value):
        record = self.account(login)
        if record is None:
            raise ValueError(f"Compte {login} introuvable.")
        ldif = (f"dn: {first(record, 'dn')}\nchangetype: modify\nreplace: userAccountControl\n"
                f"userAccountControl: {value}\n")
        self.run("sh", "-ec", 'printf "%s" "$1" | ldbmodify -H "$2"', "sh", ldif, SAM)

    def uac(self, login):
        record = self.account(login)
        return int(first(record, "useraccountcontrol", "0")) if record else None

    def sddl(self, dn):
        result = self.run("samba-tool", "dsacl", "get", f"--objectdn={dn}")
        return next((line.strip() for line in result.stdout.splitlines() if line.strip().startswith("O:")), "")

    def password_settings(self):
        return parse_password_settings(self.run("samba-tool", "domain", "passwordsettings", "show").stdout)

    def smbconf(self):
        return self.run("cat", CONF).stdout.encode("utf-8", errors="surrogateescape")

    def install_smbconf(self, data, expected_digest):
        path = OUT / "smb.conf.candidat"
        path.write_bytes(data)
        try:
            self.runner.run(["sh", "-ec", STREAM_CONFIG, "sh", INSTALL_CONFIG, expected_digest, str(path)],
                            check=True, timeout=120)
        finally:
            path.unlink(missing_ok=True)

    def testparm(self, name):
        return self.run("testparm", "-s", "--suppress-prompt", f"--parameter-name={name}").stdout.strip().casefold()


# ---------- applying and undoing ----------

def apply_faille(lab, faille, login, undo):
    """Apply one faille, appending the undo actions in the order they become necessary, then verify it."""
    if login:
        password = decoy_password()
        lab.runner.add_secret(password)
        if lab.account(login) is not None:
            raise ValueError(f"Le compte leurre {login} existe déjà.")
        create_user(lab.runner, login, password=password)
        undo.append({"action": "supprimer_compte", "login": login})
    if faille in UAC_FLAGS:
        lab.set_uac(login, lab.uac(login) | UAC_FLAGS[faille])
        return bool(lab.uac(login) & UAC_FLAGS[faille])
    if faille == "F2":
        lab.run("samba-tool", "group", "addmembers", "Domain Admins", login)
        lab.run("samba-tool", "spn", "add", f"HTTP/intranet.pme.lan", login)
        record = lab.account(login)
        return bool(record.get("serviceprincipalname")) and any(
            "domain admins" in value.casefold() for value in record.get("memberof", []))
    if faille == "F5":
        lab.run("samba-tool", "group", "addmembers", "Backup Operators", login)
        lab.run("samba-tool", "user", "setexpiry", login, "--noexpiry")
        return bool(lab.uac(login) & 0x10000)
    if faille == "F7":
        base = f"{SYSVOL}/pme.lan/Policies/{GPP_GPO}"
        created = [d for d in GPP_DIRS if lab.run("test", "-d", f"{base}/{d}", check=False).returncode]
        lab.run("sh", "-ec", 'mkdir -p "$1" && printf "%s" "$2" > "$3"', "sh",
                f"{base}/{GPP_DIRS[-1]}", gpp_xml("adm.sauvegarde"), f"{base}/{GPP_FILE}")
        undo.append({"action": "supprimer_fichier", "chemin": f"{base}/{GPP_FILE}",
                     "dossiers": [f"{base}/{d}" for d in reversed(created)]})
        return "cpassword=" in lab.run("cat", f"{base}/{GPP_FILE}").stdout
    if faille == "F8":
        sid = first(lab.account(login), "objectsid")
        ace = f"(A;;WP;;;{sid})"
        lab.run("samba-tool", "dsacl", "set", f"--objectdn={DOMAIN_ADMINS}", f"--sddl={ace}")
        undo.append({"action": "retirer_ace", "objet": DOMAIN_ADMINS, "ace": ace})
        return ace in lab.sddl(DOMAIN_ADMINS)
    if faille == "F9":
        before = lab.password_settings()
        undo.append({"action": "politique_mdp",
                     "longueur": int(before["minimum password length"]),
                     "seuil": int(before["account lockout threshold (attempts)"])})
        lab.run("samba-tool", "domain", "passwordsettings", "set", "--min-pwd-length=7",
                "--account-lockout-threshold=0")
        after = lab.password_settings()
        return after["minimum password length"] == "7" and after["account lockout threshold (attempts)"] == "0"
    if faille in SMB_CHANGES:
        name, value = SMB_CHANGES[faille]
        original = lab.smbconf()
        digest = sha256(original).hexdigest()
        edited = edit_smbconf(original.decode("utf-8", errors="surrogateescape"), {name: value})
        data = edited.encode("utf-8", errors="surrogateescape")
        lab.install_smbconf(data, digest)
        undo.append({"action": "smbconf", "avant": base64.b64encode(original).decode(),
                     "apres_sha256": sha256(data).hexdigest()})
        return lab.testparm(name).startswith(value)  # Samba reads "nonsecure" back as "nonsecure and secure"
    if faille == "F12":
        lab.run("samba-tool", "user", "enable", "Guest")
        undo.append({"action": "desactiver_invite"})
        return not lab.uac("Guest") & 0x2
    if faille == "F13":
        lab.run("sharesec", SHARE, f"--add={EVERYONE_FULL}", container="fichiers")
        undo.append({"action": "retirer_partage", "partage": SHARE, "ace": EVERYONE_FULL})
        view = lab.run("sharesec", SHARE, "--view", container="fichiers").stdout
        return "ACL:S-1-1-0:ALLOWED/0x0/FULL" in view
    raise ValueError(f"Faille inconnue : {faille}")


def undo_action(lab, action):
    kind = action["action"]
    if kind == "supprimer_compte":
        lab.run("samba-tool", "user", "delete", action["login"])
        lab.say(f"  compte leurre {action['login']} supprimé")
    elif kind == "supprimer_fichier":
        lab.run("rm", "-f", "--", action["chemin"])
        for directory in action["dossiers"]:
            lab.run("rmdir", "--", directory, check=False)
        lab.say("  fichier GPP retiré de SYSVOL")
    elif kind == "retirer_ace":
        lab.run("samba-tool", "dsacl", "delete", f"--objectdn={action['objet']}", f"--sddl={action['ace']}")
        lab.say("  droit caché retiré de Domain Admins")
    elif kind == "politique_mdp":
        lab.run("samba-tool", "domain", "passwordsettings", "set", f"--min-pwd-length={action['longueur']}",
                f"--account-lockout-threshold={action['seuil']}")
        lab.say("  politique de mots de passe rétablie")
    elif kind == "smbconf":
        current = lab.smbconf()
        lab.install_smbconf(base64.b64decode(action["avant"]), sha256(current).hexdigest())
        lab.say("  smb.conf de dc02 rétabli")
    elif kind == "desactiver_invite":
        lab.run("samba-tool", "user", "disable", "Guest")
        lab.say("  compte Invité désactivé")
    elif kind == "retirer_partage":
        lab.run("sharesec", action["partage"], f"--remove={action['ace']}", container="fichiers")
        lab.say(f"  partage {action['partage']} refermé")
    else:
        raise ValueError(f"Action d'annulation inconnue : {kind}")


def undo_all(lab, actions):
    """Undo in reverse order; keep going after an error and report every failure."""
    errors = []
    for action in reversed(actions):
        try:
            undo_action(lab, action)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            errors.append(f"{action['action']}: {error}")
    return errors


# ---------- answer key (root-only, outside the repository) ----------

def read_key(path=KEY):
    result = subprocess.run(["sudo", "-n", "cat", str(path)], capture_output=True, text=True, check=False)
    if result.returncode:
        return None
    return json.loads(result.stdout)


def write_key(data, path=KEY):
    subprocess.run(["sudo", "-n", "install", "-d", "-m", "700", "-o", "root", "-g", "root", str(path.parent)],
                   check=True)
    subprocess.run(["sudo", "-n", "sh", "-ec", 'umask 077; cat > "$1"', "sh", str(path)],
                   input=json.dumps(data, ensure_ascii=False, indent=2) + "\n", text=True, check=True)


def rollback_point(name="failles"):
    result = subprocess.run(["bash", str(LAB / "point-retour.sh"), name], capture_output=True, text=True,
                            check=False)
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if result.returncode or not lines or not lines[-1].startswith("/srv/labo/sauvegardes/"):
        raise RuntimeError("Point de retour impossible : " + (result.stderr.strip() or "sortie inattendue"))
    return lines[-1]


# ---------- commands ----------

def semer(lab, seed, count, *, make_rollback=rollback_point, key_reader=read_key, key_writer=write_key):
    if key_reader() is not None:
        raise ValueError("Des failles sont déjà semées : lancer « retirer » d'abord.")
    plan = draw(seed, count)
    lab.say(f"Point de retour avant l'exercice…")
    point = make_rollback()
    lab.say(f"  {point}")
    lab.say(f"Je cache {count} faille(s) dans le domaine (graine {seed}).")
    undo, entries = [], []
    try:
        for faille, login in plan:
            control = CATALOG[faille][0]
            if not apply_faille(lab, faille, login, undo):
                raise RuntimeError(f"{faille} appliquée mais non relue sur le labo.")
            entries.append({"faille": faille, "id_controle_attendu": control, "objet": expected_object(faille, login)})
            lab.say(f"  faille {len(entries)}/{count} cachée")
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        lab.say(f"Échec : {error}. J'annule ce qui a été fait.")
        errors = undo_all(lab, undo)
        if errors:
            lab.say("Annulation incomplète : " + " | ".join(errors) + f". Restaurer avec {point}/restaurer.sh")
        raise RuntimeError(str(error)) from None
    try:
        key_writer({"cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "graine": seed,
                    "nombre": count, "point_de_retour": point, "failles": entries, "annulation": undo})
    except (OSError, subprocess.CalledProcessError) as error:
        # Without a key nothing could undo the failles later: undo them now.
        lab.say(f"Corrigé impossible à écrire ({error}). J'annule ce qui a été fait.")
        errors = undo_all(lab, undo)
        if errors:
            lab.say("Annulation incomplète : " + " | ".join(errors) + f". Restaurer avec {point}/restaurer.sh")
        raise RuntimeError("corrigé non écrit, failles annulées") from None
    lab.say(f"Fait. Le corrigé est rangé hors de portée de l'auditeur ({KEY}).")
    return entries


def retirer(lab, *, key_reader=read_key):
    key = key_reader()
    if key is None:
        raise ValueError("Aucune faille semée.")
    lab.say(f"Je retire les {len(key['failles'])} faille(s) cachée(s)…")
    errors = undo_all(lab, key["annulation"])
    if errors:
        raise RuntimeError("Annulation incomplète : " + " | ".join(errors)
                           + f". Restaurer avec {key['point_de_retour']}/restaurer.sh")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    subprocess.run(["sudo", "-n", "mv", str(KEY), str(KEY_DIR / f"corrige-{stamp}.retire.json")], check=True)
    lab.say("Labo revenu à l'état d'avant l'exercice.")


def noter(key, constats, reference=None):
    expected = {(e["id_controle_attendu"], e["objet"].casefold()): e for e in key["failles"]}
    found = {(c["id"], c["objet"].casefold()) for c in constats["constats"]}
    baseline = {(c["id"], c["objet"].casefold()) for c in (reference or {}).get("constats", [])}
    rows = [{"faille": e["faille"], "controle": e["id_controle_attendu"], "objet": e["objet"],
             "trouvee": pair in found} for pair, e in expected.items()]
    extra = sorted(f"{cid} · {obj}" for cid, obj in found - set(expected) - baseline)
    hits = sum(row["trouvee"] for row in rows)
    return {"trouvees": hits, "cachees": len(rows), "rappel": round(hits / len(rows), 3) if rows else None,
            "detail": rows, "en_trop": extra}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="commande", required=True)
    sow = commands.add_parser("semer")
    sow.add_argument("--graine", type=int, required=True)
    sow.add_argument("--nombre", type=int, default=6)
    commands.add_parser("retirer")
    grade = commands.add_parser("noter")
    grade.add_argument("--constats", type=Path, required=True)
    grade.add_argument("--reference", type=Path)
    args = parser.parse_args(argv)

    if args.commande == "noter":
        key = read_key()
        if key is None:
            print("Aucun corrigé lisible.", file=sys.stderr)
            return 1
        reference = json.loads(args.reference.read_text(encoding="utf-8")) if args.reference else None
        score = noter(key, json.loads(args.constats.read_text(encoding="utf-8")), reference)
        for row in score["detail"]:
            print(f"{'TROUVÉE' if row['trouvee'] else 'RATÉE '}  {row['faille']:>3}  {row['controle']} · {row['objet']}")
        for line in score["en_trop"]:
            print(f"EN TROP  {line}")
        print(f"Score : {score['trouvees']}/{score['cachees']} failles trouvées, {len(score['en_trop'])} en trop.")
        OUT.mkdir(mode=0o700, exist_ok=True)
        (OUT / "score.json").write_text(json.dumps(score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0

    OUT.mkdir(mode=0o700, exist_ok=True)
    with (OUT / f"journal-{args.commande}.txt").open("w", encoding="utf-8") as journal:
        lab = Lab(Runner(journal, OUT, "Failles"))
        try:
            if args.commande == "semer":
                semer(lab, args.graine, args.nombre)
            else:
                retirer(lab)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
            print(f"Failles : {error}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
