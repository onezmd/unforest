"""E14: repeat acceptance with DC01 off and review security settings."""

from difflib import unified_diff
import json
import re

import arret
from retour_arriere import BACKUPS, container_running
from runner import write_artifact
from samba import DC01, PODMAN
import securite
import testeur

CONTAINERS = ("dc02", "fichiers", "poste-test")
DNS_CHECK = "Enregistrements DNS citant DC01 (à nettoyer en E16)"
PATTERN = r"dc01|(^|[^0-9.])10\.50\.0\.10([^0-9.]|$)"
CONFIG = "/etc/samba/smb.conf /etc/krb5.conf /etc/resolv.conf /etc/hosts"
CLIENT_CONFIG = " /etc/security/pam_mount.conf.xml /etc/auto.*"


def save(runner, step, name, text):
    write_artifact(runner, runner.out / step / name, runner.redact(text).encode("utf-8"))


def dc01_records(zones):
    return [{"zone": zone, "nom": name, "type": kind, "valeur": value}
            for zone, records in zones.items() for name, kind, value in sorted(records)
            if "dc01" in (name + " " + value).casefold() or (kind == "A" and value == DC01)]


def dependencies(runner, zones, step="E14"):
    if not zones or not all(zones.get(zone) for zone in testeur.DNS_MINIMUM):
        return False, "Inventaire DNS incomplet."
    rows = dc01_records(zones)
    title = DNS_CHECK if step == "E14" else "Enregistrements DNS citant DC01"
    data = {"action": "à nettoyer en E16" if step == "E14" else "absence exigée", "enregistrements": rows}
    save(runner, step, "dependances-dc01.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    lines = [f"# {title}", "", f"{len(rows)} enregistrement(s).", ""]
    lines.extend("- `{zone} {nom} {type} {valeur}`".format(**row) for row in rows)
    save(runner, step, "dependances-dc01.md", "\n".join(lines) + "\n")
    return step == "E14" or not rows, f"{len(rows)} enregistrement(s)."


def configuration(runner, host):
    files = CONFIG + (CLIENT_CONFIG if host == "poste-test" else "")
    # Print only the matched token, never the rest of a configuration line.
    script = f"""set --
for file in {files}; do
    case "$file" in *.avant-*|*.bak|*.old|*.orig|*.save|*.rpmnew|*.rpmsave|*~) continue ;; esac
    if [ -f "$file" ]; then set -- "$@" "$file"; fi
done
exec grep -iEnHo '{PATTERN}' /dev/null "$@"
"""
    result = runner.run([*PODMAN, "exec", host, "sh", "-c", script], timeout=15)
    if result.returncode == 1:
        return True, "Aucune dépendance."
    if result.returncode == 0:
        return False, result.stdout.strip()
    return False, f"Erreur grep (code {result.returncode}) : {result.stderr.strip()}"


def normalize(text):
    return [re.sub(r"\bcounter packets [0-9]+ bytes [0-9]+\b", "counter", line)
            for line in text.splitlines() if not line.startswith("# Warning:")]


def compare_nft(runner, step="E14"):
    def read(*args):
        return runner.run(["sudo", "-n", *args], check=True, timeout=30).stdout

    paths = read("sh", "-c", f"ls -1d {BACKUPS}/E12-*/").splitlines()
    if not paths:
        return False, "Sauvegarde E12 introuvable."
    path = max(paths).rstrip("/") + "/nft-ruleset.txt"
    saved = normalize(read("cat", path))
    live = normalize(read("nft", "list", "ruleset"))
    if live == saved:
        return True, "identiques"
    diff = list(unified_diff(saved, live, "E12", step, lineterm=""))
    save(runner, step, "nft-differences.txt", "\n".join(diff) + "\n")
    count = sum(line.startswith(("+", "-")) for line in diff[2:])
    return True, f"{count} ligne(s) ajoutée(s) ou supprimée(s)."


def clear_review(runner, step):
    out = runner.out / step
    for name in ("nft-differences.txt", "revue-securite.md", "dependances-dc01.json", "dependances-dc01.md",
                 "matrice-acces.json", "matrice-acces.md"):
        (out / name).unlink(missing_ok=True)


def run_e14(runner, *, refaire):
    runner.container_locale = "C"
    clear_review(runner, "E14")
    if not runner.password:
        runner.record("LAB_ADMIN_PASSWORD défini", False, "LAB_ADMIN_PASSWORD doit être défini.")
        return
    runner.record("LAB_ADMIN_PASSWORD défini", True, "Variable présente.")
    if not runner.inspect("DC01 doit être éteint pour E14", lambda: arret.dc01_off(runner)):
        return
    for host in CONTAINERS:
        if not runner.inspect(f"Conteneur {host} en service", lambda: container_running(runner, host)):
            return
    if not runner.inspect(arret.DNS_INDEPENDENCE, lambda: arret.dc02_dns_independent(runner)):
        return

    review_offline(runner, refaire=refaire, step="E14")


def dc01_removed(runner):
    # E14 can be replayed after E16 (rollback test on 16/12): DC01's DNS records are gone by then.
    try:
        state = json.loads((runner.out / "etat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    steps = state.get("etapes", state) if isinstance(state, dict) else {}
    entry = steps.get("E16")
    return entry == "fait" or isinstance(entry, dict) and entry.get("etat") == "fait"


def review_offline(runner, *, refaire, step):
    start = len(runner.checks)
    zones = testeur.run_acceptance(runner, refaire=refaire, step=step, dc01_online=False,
                                   dc01_removed=step == "E16" or dc01_removed(runner))
    acceptance = runner.checks[start:]
    review = len(runner.checks)
    name = DNS_CHECK if step == "E14" else "Aucun enregistrement DNS citant DC01"
    runner.inspect(name, lambda: dependencies(runner, zones, step))
    for host in CONTAINERS:
        runner.inspect(f"Configuration de {host} sans DC01", lambda: configuration(runner, host))
    try:
        securite.review_signing(runner)
    except (OSError, RuntimeError, ValueError) as error:
        runner.record("Lecture des paramètres Samba", False, str(error))
    runner.inspect("Règles nft = sauvegarde E12", lambda: compare_nft(runner, step))

    passed = sum(check["ok"] for check in acceptance)
    lines = [f"# Revue de sécurité {step}", "", "DC01 est éteint.",
             f"Contrôles E11 refaits sans DC01 : {passed}/{len(acceptance)} réussis.",
             "Exception historique admise : le chemin de Drives.xml dans SYSVOL.", ""]
    for check in runner.checks[review:]:
        status = "OK" if check["ok"] else "ÉCHEC"
        lines.append(f"- {status} — {check['nom']} : {check['detail']}")
    save(runner, step, "revue-securite.md", "\n".join(lines) + "\n")
