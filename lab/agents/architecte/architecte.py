#!/usr/bin/env python3
"""Architect agent: turn the inventory hand-off into a target plan, checked by deterministic guards.

Claude proposes services, network and ordered steps. Python checks coverage of every work item, the dependency
graph, IP addresses and the RAM budget; on failure the errors go back to Claude (up to 2 repairs). The plan then
waits for a human: `--approuver` records the plan's SHA-256, and executing agents must refuse any other plan.
"""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import llm  # noqa: E402
sys.path.insert(0, str(HERE.parent / "inventaire"))
from analyse import compact  # noqa: E402

AGENT = "architecte"
AGENTS = {"construction", "migrateur", "testeur", "securite", "retour-arriere", "redacteur"}
LAB = {
    "reseau": "10.50.0.0/24, isolé, sans Internet ; passerelle et hôte Fedora = 10.50.0.1",
    "existant": {"dc01": "10.50.0.10, Windows Server 2022 (source, à retirer à la fin)",
                 "dc02": "10.50.0.20, Samba AD DC 4.22 en conteneur, déjà joint et répliqué (garder cette IP)"},
    "plateforme": "hôte MacBook Pro 2012 (i5 2c/4t, 7,6 Go RAM), KVM/libvirt + podman ; ~2 Go RAM libres avec DC01 allumé",
    "budget_ram_mb_nouveaux_services": 2048,
    "ip_reservees": ["10.50.0.1", "10.50.0.10", "10.50.0.20"],
    "hors_perimetre_v1": "messagerie, postes Windows réels",
}
SUBNET = ipaddress.ip_network("10.50.0.0/24")
RAM_BUDGET_MB = LAB["budget_ram_mb_nouveaux_services"]

SYSTEM = """Tu es « Architecte », agent d’unforest (migration d'une PME de Microsoft vers le libre).
Tu reçois : la passation de l'agent Inventaire (services, tâches W*, questions), l'inventaire compacté, et les
contraintes du labo. Tu conçois la cible et l'ordre d'exécution pour les agents suivants :
construction, migrateur, testeur, securite, retour-arriere, redacteur.
Règles :
- Couvre CHAQUE tâche W* de la passation par au moins une étape, ou mets-la dans "reportes" avec une raison.
- Garde DC02 (10.50.0.20) comme futur DC principal ; DC01 est retiré en dernier, après tests et retour arrière prêt.
- Avant tout changement irréversible (transfert FSMO, arrêt de DC01), une étape retour-arriere (instantané) le précède.
- Chaque étape a une vérification concrète et un retour arrière concret ; "outils" = outils déterministes
  (samba-tool, smbclient, ldbsearch, podman, virsh, nft, rsync, setfacl…), jamais l'IA elle-même.
- Nouveaux services dans 10.50.0.0/24, IP uniques, jamais 10.50.0.1/.10/.20 (sauf hote "dc02" en .20) ;
  somme des ram_mb des nouveaux services ≤ budget. Préfère des conteneurs légers.
- N'invente pas de besoin absent de l'inventaire ; les questions ouvertes vont dans "decisions_humaines".
Réponds UNIQUEMENT avec un objet JSON valide :
{"resume": "3 phrases",
 "services": [{"id": "...", "role": "...", "logiciel": "...", "hote": "...", "ip": "10.50.0.x", "ram_mb": 0,
               "nouveau": true, "remplace": "..."}],
 "reseau": {"segments": [{"nom": "...", "cidr": "...", "usage": "..."}],
            "regles_parefeu": [{"de": "...", "vers": "...", "ports": "...", "pourquoi": "..."}]},
 "etapes": [{"id": "E1", "titre": "...", "agent": "construction", "work_items": ["W1"], "depend_de": [],
             "outils": ["..."], "verification": "...", "retour_arriere": "...", "risque": "faible|moyen|eleve"}],
 "reportes": [{"work_item": "W6", "raison": "..."}],
 "decisions_humaines": ["..."],
 "plan_markdown": "# Plan cible ... (lisible par le gérant : cible, schéma réseau en texte, étapes, décisions)"}"""


def check_plan(plan, work_items):
    """Return a list of human-readable errors; empty means the plan passes every guard."""
    errors = []
    for key, kind in (("services", list), ("reseau", dict), ("etapes", list), ("reportes", list),
                      ("decisions_humaines", list), ("plan_markdown", str), ("resume", str)):
        if not isinstance(plan.get(key), kind):
            errors.append(f"champ '{key}' manquant ou du mauvais type")
    if errors:
        return errors

    steps = plan["etapes"]
    ids = [step.get("id") for step in steps]
    if len(set(ids)) != len(ids):
        errors.append("identifiants d'étapes en double")
    known = set(ids)
    for step in steps:
        sid = step.get("id", "?")
        if step.get("agent") not in AGENTS:
            errors.append(f"{sid} : agent inconnu '{step.get('agent')}' (autorisés : {', '.join(sorted(AGENTS))})")
        for field in ("verification", "retour_arriere"):
            if not str(step.get(field, "")).strip():
                errors.append(f"{sid} : '{field}' vide")
        if not step.get("outils"):
            errors.append(f"{sid} : aucun outil déterministe")
        for dep in step.get("depend_de", []):
            if dep not in known:
                errors.append(f"{sid} dépend de '{dep}' qui n'existe pas")
        for wid in step.get("work_items", []):
            if wid not in work_items:
                errors.append(f"{sid} cite '{wid}' qui n'est pas dans la passation")
    order, cycle = topological_order(steps)
    if cycle:
        errors.append(f"dépendances circulaires entre : {', '.join(sorted(cycle))}")

    covered = {wid for step in steps for wid in step.get("work_items", [])}
    deferred = {item.get("work_item") for item in plan["reportes"] if str(item.get("raison", "")).strip()}
    missing = sorted(set(work_items) - covered - deferred)
    if missing:
        errors.append(f"tâches non couvertes ni reportées : {', '.join(missing)}")

    seen_ips, ram = {}, 0
    for service in plan["services"]:
        name, host, raw_ip = service.get("id", "?"), service.get("hote", ""), service.get("ip", "")
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            errors.append(f"{name} : IP invalide '{raw_ip}'")
            continue
        if ip not in SUBNET:
            errors.append(f"{name} : {ip} hors de {SUBNET}")
        reserved = str(ip) in LAB["ip_reservees"]
        allowed_reuse = (str(ip) == "10.50.0.20" and host == "dc02") or (str(ip) == "10.50.0.10" and host == "dc01")
        if reserved and not allowed_reuse:
            errors.append(f"{name} : {ip} est réservée")
        if str(ip) in seen_ips and seen_ips[str(ip)] != host:
            errors.append(f"{name} : {ip} déjà utilisée par l'hôte {seen_ips[str(ip)]}")
        seen_ips.setdefault(str(ip), host)
        if service.get("nouveau") and host not in {"dc01", "dc02"}:
            try:
                ram += int(service.get("ram_mb", 0))
            except (TypeError, ValueError):
                errors.append(f"{name} : ram_mb invalide")
    if ram > RAM_BUDGET_MB:
        errors.append(f"RAM des nouveaux services {ram} Mo > budget {RAM_BUDGET_MB} Mo")
    plan["_ordre"] = order
    plan["_ram_nouveaux_mb"] = ram
    return errors


def topological_order(steps):
    """Kahn's algorithm; returns (order, ids left in a cycle)."""
    deps = {step.get("id"): set(step.get("depend_de", [])) for step in steps}
    order, ready = [], sorted(sid for sid, d in deps.items() if not d)
    deps = {sid: set(d) for sid, d in deps.items()}
    while ready:
        sid = ready.pop(0)
        order.append(sid)
        for other, d in deps.items():
            if sid in d:
                d.discard(sid)
                if not d and other not in order and other not in ready:
                    ready.append(other)
        ready.sort()
    cycle = {sid for sid in deps if sid not in order}
    return order, cycle


def plan_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def approve(out, who):
    plan = out / "plan-cible.json"
    if not plan.exists():
        raise SystemExit("No plan to approve; run architecte.py first.")
    approval = {"plan_sha256": plan_digest(plan), "approuve_par": who,
                "le": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out / "approbation.json").write_text(json.dumps(approval, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    llm.event(out, AGENT, "done", f"Plan approuvé par {who}")
    print(f"Approved plan {approval['plan_sha256'][:12]} for execution.")


def is_approved(out):
    """For executing agents: True only if approbation.json matches the current plan byte for byte."""
    try:
        approval = json.loads((out / "approbation.json").read_text(encoding="utf-8"))
        return approval["plan_sha256"] == plan_digest(out / "plan-cible.json")
    except (OSError, KeyError, json.JSONDecodeError):
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventaire", type=Path, default=HERE.parent / "inventaire" / "out")
    parser.add_argument("--out", type=Path, default=HERE / "out")
    parser.add_argument("--approuver", metavar="NOM", help="approve the current plan for execution")
    args = parser.parse_args(argv)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    if args.approuver:
        return approve(out, args.approuver)

    handoff = json.loads((args.inventaire / "handoff-architecte.json").read_text(encoding="utf-8"))
    inventory = json.loads((args.inventaire / "inventaire.json").read_text(encoding="utf-8"))
    work_items = {item["id"]: item for item in handoff.get("work_items", [])}
    base = ("CONTRAINTES DU LABO :\n" + json.dumps(LAB, ensure_ascii=False)
            + "\n\nPASSATION DE L'INVENTAIRE :\n" + json.dumps(handoff, ensure_ascii=False)
            + "\n\nINVENTAIRE (compacté) :\n"
            + json.dumps(compact(inventory), ensure_ascii=False))

    llm.event(out, AGENT, "start", f"Conception du plan cible ({len(work_items)} tâches à couvrir)")
    prompt, attempts, used = base, [], (0, 0)
    for attempt in range(1, 4):
        text, usage = llm.ask_claude(SYSTEM, prompt)
        used = tuple(a + b for a, b in zip(used, llm.tokens(usage)))
        try:
            plan = llm.json_object(text)
            errors = check_plan(plan, work_items)
        except (ValueError, json.JSONDecodeError) as error:
            plan, errors = None, [f"réponse non JSON : {error}"]
        attempts.append({"tentative": attempt, "erreurs": errors})
        if not errors:
            break
        llm.event(out, AGENT, "analysing", f"Garde-fous : {len(errors)} erreur(s), Claude corrige (essai {attempt + 1})")
        prompt = (base + "\n\nTON PLAN PRÉCÉDENT :\n" + (json.dumps(plan, ensure_ascii=False) if plan else text[:20000])
                  + "\n\nIL A ÉCHOUÉ AUX CONTRÔLES SUIVANTS, corrige-les tous et renvoie le plan complet :\n- "
                  + "\n- ".join(errors))
    else:
        (out / "tentatives.json").write_text(json.dumps(attempts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        llm.event(out, AGENT, "error", "Plan refusé par les garde-fous après 3 essais")
        raise SystemExit("Plan still fails the guards after 3 attempts; see out/tentatives.json")

    markdown = plan.pop("plan_markdown").rstrip() + "\n"
    plan.update({"statut": "a_valider", "source": "architecte", "modele": llm.DEFAULT_MODEL, "tentatives": attempts})
    (out / "plan-cible.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                         encoding="utf-8")
    (out / "plan-cible.md").write_text(markdown, encoding="utf-8")
    (out / "approbation.json").unlink(missing_ok=True)  # a new plan always needs a new approval
    llm.event(out, AGENT, "done", f"Plan prêt : {len(plan['etapes'])} étapes, en attente de validation humaine")
    print(f"Plan: {len(plan['services'])} services, {len(plan['etapes'])} steps, order {' > '.join(plan['_ordre'])}")
    print(f"New-service RAM {plan['_ram_nouveaux_mb']} MB / {RAM_BUDGET_MB}; attempts {len(attempts)}; "
          "tokens in/out %d/%d" % used)
    print(f"Waiting for approval: architecte.py --approuver <nom>  ({out / 'plan-cible.md'})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
