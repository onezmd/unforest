#!/usr/bin/env python3
"""LLM half of the inventory agent: turn inventaire.json + findings.json into a report and an architect hand-off.

Claude (headless `claude -p`, no tools, no user settings) only reads and writes text. Every work item it proposes
must cite finding ids that exist; anything else is rejected, so the report cannot invent migration work.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
MODEL = os.environ.get("N9LA_MODEL", "sonnet")

SYSTEM = """Tu es « Inventaire », le premier agent de n9la, une équipe d'agents qui fait passer une PME de Microsoft \
(Active Directory, partages Windows, GPO) à des logiciels libres (Samba AD, partages Samba, Nextcloud, postes Linux).
Tu reçois l'inventaire en lecture seule du domaine Windows de la PME (JSON) et des constats déterministes, chacun avec un id.
Règles :
- N'invente rien : chaque fait vient de l'inventaire ou des constats. Si une donnée manque, dis-le.
- Chaque tâche de travail cite au moins un id de constat existant, recopié exactement.
- Écris en français simple, pour le gérant de la PME et pour l'agent Architecte qui suit.
- Pas de mot de passe, pas de secret, même si tu en voyais un.
Réponds UNIQUEMENT avec un objet JSON valide, sans texte autour, de la forme :
{"report_markdown": "...",
 "handoff": {"services": [{"microsoft": "...", "libre": "...", "notes": "..."}],
             "work_items": [{"id": "W1", "titre": "...", "finding_ids": ["..."], "effort": "S|M|L", "pourquoi": "..."}],
             "questions_client": ["..."]}}
Le rapport Markdown contient, dans cet ordre : # Inventaire de <domaine>, ## En bref (5 lignes max),
## Ce que contient le SI (tableau chiffré), ## Ce qui migre tout seul, ## Ce qui demande du travail (renvoie aux W*),
## Points de sécurité vus au passage, ## Questions pour le client."""


def compact(inventory):
    """Drop bulky fields the analysis does not need (raw GPO XML, file hashes, DNS record lists)."""
    data = json.loads(json.dumps(inventory))
    for gpo in data.get("gpos", []):
        gpo.pop("rawXml", None)
        gpo.pop("rawXmlBase64", None)
    for folder in data.get("sysvol", []):
        files = folder.pop("files", [])
        folder["fileCount"] = len(files)
        folder["paths"] = sorted(f.get("path", "") for f in files)[:20]
    for zone in data.get("dns", []):
        records = zone.pop("records", [])
        zone["recordCount"] = len(records)
    return data


def ask_claude(prompt):
    if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise RuntimeError("Set CLAUDE_CODE_OAUTH_TOKEN: source ~/.config/n9la/claude.env")
    command = ["claude", "-p", "--model", MODEL, "--tools", "", "--setting-sources", "",
               "--no-session-persistence", "--output-format", "json", "--system-prompt", SYSTEM]
    with tempfile.TemporaryDirectory() as empty:  # no project CLAUDE.md can leak in
        result = subprocess.run(command, input=prompt.encode("utf-8"), capture_output=True,
                                cwd=empty, timeout=900, check=False)
    try:
        envelope = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude -p failed (exit {result.returncode}): {result.stderr.decode()[-500:]}") from None
    if envelope.get("is_error"):
        raise RuntimeError(f"claude -p error: {envelope.get('result', '')[:500]}")
    return envelope["result"], envelope.get("usage", {})


def parse_answer(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("No JSON object in the answer.")
    answer = json.loads(text[start:end + 1])
    if not isinstance(answer.get("report_markdown"), str) or not isinstance(answer.get("handoff"), dict):
        raise ValueError("Answer lacks report_markdown or handoff.")
    return answer


def check_grounding(answer, finding_ids):
    """Keep only work items whose cited findings all exist; return the rejected ones."""
    kept, rejected = [], []
    for item in answer["handoff"].get("work_items", []):
        cited = item.get("finding_ids") or []
        if cited and all(fid in finding_ids for fid in cited):
            kept.append(item)
        else:
            rejected.append(item)
    answer["handoff"]["work_items"] = kept
    return rejected


def event(out, state, message):
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "agent": "inventaire",
            "state": state, "message": message}
    with open(out / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "out")
    args = parser.parse_args(argv)
    out = args.out
    inventory = json.loads((out / "inventaire.json").read_text(encoding="utf-8"))
    findings = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    findings = findings if isinstance(findings, list) else findings.get("findings", [])
    finding_ids = {f["id"] for f in findings}

    prompt = ("INVENTAIRE (JSON compacté) :\n" + json.dumps(compact(inventory), ensure_ascii=False)
              + "\n\nCONSTATS (JSON) :\n" + json.dumps(findings, ensure_ascii=False))
    event(out, "analysing", f"Claude lit l'inventaire ({len(findings)} constats)")
    last_error = None
    for attempt in (1, 2):
        try:
            text, usage = ask_claude(prompt if attempt == 1 else
                                     prompt + f"\n\nTa réponse précédente était invalide ({last_error}). "
                                              "Renvoie uniquement l'objet JSON demandé.")
            answer = parse_answer(text)
            break
        except (ValueError, json.JSONDecodeError) as error:
            last_error = error
    else:
        event(out, "error", f"Réponse invalide : {last_error}")
        raise SystemExit(f"Invalid answer after 2 attempts: {last_error}")

    rejected = check_grounding(answer, finding_ids)
    (out / "rapport-inventaire.md").write_text(answer["report_markdown"].rstrip() + "\n", encoding="utf-8")
    handoff = {"source": "inventaire", "model": MODEL, "rejected_work_items": rejected, **answer["handoff"]}
    (out / "handoff-architecte.json").write_text(
        json.dumps(handoff, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    kept = len(answer["handoff"]["work_items"])
    event(out, "done", f"Rapport écrit : {kept} tâches pour l'architecte, {len(rejected)} rejetées")
    print(f"Report: {out / 'rapport-inventaire.md'}")
    print(f"Hand-off: {kept} work items kept, {len(rejected)} rejected (ungrounded); "
          f"tokens in/out: {usage.get('input_tokens', 0) + usage.get('cache_read_input_tokens', 0) + usage.get('cache_creation_input_tokens', 0)}"
          f"/{usage.get('output_tokens', 0)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
