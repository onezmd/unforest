"""E17: assemble the manager's handover from read-only evidence."""

from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import shutil

from common import llm
import conservation
import fichiers
import montage
from retour_arriere import BACKUPS, VIRSH, VM
from runner import write_artifact
from samba import DC01, DC02, PODMAN
from securite import EQUIVALENT, GAP, NOT_APPLICABLE
from testeur import check_fsmo

DECISIONS = Path(__file__).resolve().parent / "decisions"
MISSING = "non disponible"
SERVICES = {"dc02": ("Annuaire et résolution des noms", DC02),
            "fichiers": ("Partage des fichiers", fichiers.IP),
            "poste-test": ("Poste de contrôle", montage.IP)}
APPROVALS = {"go-E13.json": "Arrêt d’essai de DC01",
             "accord-retrait-E15.json": "Conservation avant retrait",
             "accord-retrait-E16.json": "Retrait de DC01",
             "admins.json": "Comptes administrateurs"}


def row(*cells):
    return "| " + " | ".join(" ".join(str(c).split()).replace("|", r"\|") for c in cells) + " |"


def collect(runner, name, read):
    try:
        value = read()
        if value is None or value == "":
            raise ValueError(MISSING)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        runner.record(name, False, MISSING)
        return None
    runner.record(name, True, "Lecture réussie.")
    return value


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def history(runner, state):
    steps = {p.parent.name for p in runner.out.glob("E*/resultat.json")}
    steps.update(state)
    steps.update(("E12", "E15", "E16"))
    results = {}
    lines = [row("Étape", "Titre", "Verdict", "Début", "Fin", "Contrôles réussis"),
             row(*(["---"] * 6))]
    for step in sorted((s for s in steps if re.fullmatch(r"E\d+", s) and s != "E17"),
                       key=lambda s: int(s[1:])):
        path = runner.out / step / "resultat.json"

        def summary():
            data = load(path)
            checks = data["checks"]
            passed = sum(c["ok"] is True for c in checks)
            files = sorted((a["chemin"], a["sha256"]) for a in data["artefacts"])
            if data["etape"] != step:
                raise ValueError
            line = row(step, data["titre"], data["verdict"], data["debut"], data["fin"],
                       f"{passed}/{len(checks)}")
            results[step] = data["verdict"], files
            return line

        lines.append(collect(runner, str(path), summary) or row(step, *([MISSING] * 5)))
    return results, lines


def decisions(runner):
    lines, dates = [], []
    for name, action in APPROVALS.items():
        path = DECISIONS / name
        if name == "admins.json" and not path.exists():
            continue

        def decision():
            data = load(path)
            when = data.get("date")
            if name == "admins.json":
                what = ", ".join(a["login"] for a in data.get("comptes", [])) or data.get("decision", "aucun compte")
                if not when:
                    stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
                    when = f"{stamp.date()} (date du fichier UTC, accord non daté)"
            else:
                what = {"go": "accord", "no-go": "refus"}[data["decision"]]
                if "periode_observation_minutes" in data:
                    what += f" pour {data['periode_observation_minutes']} min"
            if not data["approuve_par"].strip():
                raise ValueError
            date.fromisoformat(when.split()[0])
            return when, data["approuve_par"], what

        when, who, what = collect(runner, f"Décision {name}", decision) or (MISSING,) * 3
        lines.append(f"- {when} — {who} — {action} ({what}) — `{name}`")
        dates.append((name, when))
    return lines, dates


def gaps(path):
    entries = load(path)
    if not isinstance(entries, list):
        raise ValueError
    return [row(item["gpo"], item["reglage"]["name"], item["classement"], item["detail"])
            for item in entries if item["classement"] != EQUIVALENT]


def read_command(runner, *args, quiet=False):
    return runner.run(list(args), check=True, timeout=30, quiet=quiet).stdout.strip()


def containers(runner):
    items = json.loads(read_command(runner, *PODMAN, "ps", "--format", "json", quiet=True))
    found = {}
    for item in items:
        names = item["Names"]
        for name in [names] if isinstance(names, str) else names:
            if name in SERVICES:
                found[name] = item["State"], item["Image"]
    return found


def firewall(runner):
    bridge = fichiers.BRIDGE
    try:
        network = json.loads(read_command(runner, *PODMAN, "network", "inspect", fichiers.NETWORK))
        bridge = network[0]["network_interface"]
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError):
        pass
    rules = read_command(runner, "sudo", "-n", "nft", "list", "ruleset", quiet=True)
    table = chain = ""
    lines = []
    for line in rules.splitlines():
        line = line.strip()
        if line.startswith("table "):
            table, chain = line.split("{", 1)[0].strip(), ""
        elif line.startswith("chain "):
            chain = line.rstrip(" {")
        elif line == "}":
            chain = ""
        elif line and not line.startswith("#"):
            rule = line.split(' comment "', 1)[0]
            if re.search(r"(?<![\d.])10\.50\.0\.", rule) or (bridge and f'"{bridge}"' in rule):
                rule = re.sub(r"\b(?:counter )?packets \d+ bytes \d+\s*", "", rule)
                lines.append(" / ".join(filter(None, (table, chain, rule.strip()))))
    return lines


def backup_dir(runner, step, files):
    def listing(path):
        return read_command(runner, "sudo", "-n", "ls", "-1", str(path)).splitlines()

    if step == "E12":
        directory = BACKUPS / max(Path(p).name for p in listing(BACKUPS)
                                  if re.fullmatch(r"E12-[\w.-]+", Path(p).name))
    else:
        directory, = {Path(p).parent for p, _ in files if Path(p).parent.parent == conservation.ROOT
                      and re.fullmatch(r"E15-[\w.-]+", Path(p).parent.name)}
    if not listing(directory):
        raise ValueError
    return str(directory)


def introduction(runner, facts):
    try:
        prompt = runner.redact(json.dumps(facts, ensure_ascii=False))
        answer, _ = llm.ask_claude("Introduis ce bilan en français simple pour le gérant, en 1 à 8 lignes "
                                   "de texte sans titre. Utilise uniquement les faits fournis.", prompt)
        text = runner.redact(answer).strip()
        if not 1 <= len(text.splitlines()) <= 8:
            raise ValueError
        detail = "Introduction rédigée par Claude."
    except Exception:
        text = "Ce bilan présente les services du laboratoire, les décisions prises et les moyens de restauration."
        detail = "Réponse absente ou invalide, introduction standard utilisée."
    runner.record("Introduction du bilan", True, detail)
    return text


def run_e17(runner, *, refaire):
    out = runner.out / "E17"
    out.mkdir(exist_ok=True)
    state = collect(runner, "etat.json", lambda: dict(load(runner.out / "etat.json"))) or {}
    results, log = history(runner, state)
    approvals, dates = decisions(runner)
    comparison = "E10/correspondance-gpo.json"
    differences = collect(runner, comparison, lambda: gaps(runner.out / comparison))
    count = MISSING if differences is None else (
        f"{len(differences)} (dont {sum(GAP in line for line in differences)} écart(s) à traiter "
        f"et {sum(NOT_APPLICABLE in line for line in differences)} sans objet)")
    notes = {}
    for name in ("E14/revue-securite.md", "E15/conservation.md", "E16/retour-arriere.md", "E16/compte-rendu.md"):
        path = runner.out / name
        if path.exists():
            notes[name] = collect(runner, name, lambda: path.read_text(encoding="utf-8").strip())

    def link(name):
        return f"[{name}](../{name})" if notes.get(name) else f"{name} ({MISSING})"

    active = collect(runner, "Liste des conteneurs", lambda: containers(runner)) or {}
    vm = collect(runner, "État de DC01", lambda: read_command(runner, *VIRSH, "domstate", VM))
    status = {"shut off": "éteint", "running": "en marche", "paused": "en pause"}.get(vm, vm or MISSING)
    roles = runner.inspect("Sept rôles FSMO sur dc02", lambda: check_fsmo(runner))
    rules = collect(runner, "Lecture du pare-feu", lambda: firewall(runner))
    backups = []
    for step in ("E12", "E15"):
        files = results.get(step, (None, []))[1]
        directory = collect(runner, f"Dossier de sauvegarde {step}", lambda: backup_dir(runner, step, files))
        backups.append(f"- {step} — `{directory or MISSING}`")

    verdict = results.get("E16", (MISSING,))[0]
    intro = introduction(runner, {"état de DC01": status, "retrait E16": verdict,
                                  "services détectés": sorted(active), "nombre d’écarts": count})
    lines = ["# Bilan du laboratoire", "", intro, "", "## État final", "",
             f"État de DC01 — {status}. Retrait de l’ancien contrôleur (E16) — {verdict} "
             f"(suivi dans etat.json — {state.get('E16', MISSING)}).",
             "dc02 détient les sept rôles de gestion de l’annuaire (FSMO)." if roles else
             "La répartition des sept rôles de gestion de l’annuaire reste à vérifier.",
             f"Voir le bilan du retrait dans {link('E16/compte-rendu.md')}.",
             "", "## Services et adresses IP", "",
             row("Serveur", "Fonction", "Adresse IP", "État", "Image"), row(*(["---"] * 5)),
             row("DC01", "Ancien contrôleur Windows", DC01, status, "Machine virtuelle")]
    for name, (service, ip) in SERVICES.items():
        current, image = active.get(name, (MISSING, MISSING))
        runner.record(f"État et image de {name}", name in active, current)
        lines.append(row(name, service, ip, "en service" if current == "running" else current, image))
    lines += ["", "## Règles de pare-feu (nft)", "",
              "Seules les règles qui citent le réseau du laboratoire ou son interface figurent ici.",
              "", "```", *(rules or [MISSING if rules is None else "Aucune règle correspondante."]), "```",
              "", "## Écarts de sécurité retenus", "",
              f"Réglages des stratégies par défaut (GPO) sans équivalent Samba — {count}.", "",
              row("GPO", "Réglage", "Classement", "Détail"), row(*(["---"] * 4)), *(differences or []),
              "", "### Observations de la revue E14 (avant le retrait)", "",
              (notes.get("E14/revue-securite.md") or MISSING).removeprefix("# Revue de sécurité E14").strip(),
              "", "## Décisions humaines", "", *approvals, "", "## Procédure de restauration", "",
              "Confier cette opération à l’administrateur. Conserver les sauvegardes et les données actuelles.", "",
              "1. Pour retrouver l’état avant l’arrêt, vérifier la sauvegarde E12 avec "
              "`./restaurer.sh --verifier`, puis utiliser `./restaurer.sh` après validation.",
              f"2. Pour la copie de conservation E15, consulter {link('E15/conservation.md')}. "
              "Dans son dossier, vérifier l’image de DC01 et l’archive de dc02 avec `sha256sum -c SHA256SUMS`.",
              f"3. Pour annuler le retrait, suivre {link('E16/retour-arriere.md')}. "
              "La restauration de l’archive E15 peut nécessiter un nouveau nom de contrôleur.",
              "", "## Sauvegardes", "", *backups, "",
              "Empreintes SHA-256 consignées lors des étapes, sans nouveau calcul.", ""]
    for step in ("E12", "E15"):
        files = results.get(step, (None, []))[1]
        if not files:
            lines.append(f"- Empreintes {step} — {MISSING}")
        lines.extend(f"- {step} — `{p}` — `{digest}`" for p, digest in files)
    lines += ["", "## Historique des étapes", "", *log, "", "### Autres fichiers et empreintes SHA-256", ""]
    for step, (_, files) in results.items():
        if step not in ("E12", "E15"):
            lines.extend(f"- {step} — `{p}` — `{digest}`" for p, digest in files)
    publish(runner, out, lines, dates)


def publish(runner, out, lines, dates):
    document = runner.redact("\n".join(lines) + "\n")
    for name, when in dates:
        dated = when != MISSING and any(name in line and when in line for line in document.splitlines())
        runner.record(f"Décision datée dans le bilan — {name}", dated, when)
    path = out / "document-gerant.md"
    write_artifact(runner, path, document.encode())
    runner.record("Bilan du gérant enregistré", True, f"{path} — SHA-256 {runner.artefacts[-1]['sha256']}")
    path.with_suffix(".html").unlink(missing_ok=True)
    pandoc = shutil.which("pandoc")
    if pandoc:
        html = collect(runner, "Conversion HTML", lambda: read_command(
            runner, pandoc, "--standalone", "--metadata", "title=Bilan du laboratoire",
            "--from=markdown-raw_html", "--to=html", str(path), quiet=True))
        if html:
            write_artifact(runner, path.with_suffix(".html"), runner.redact(html).encode())
