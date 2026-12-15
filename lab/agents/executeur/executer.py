#!/usr/bin/env python3
"""Exécuter un runbook du plan unforest approuvé."""

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "architecte"))

import architecte
from arret import run_e13
from common import llm
from conservation import run_e15
from construction import run_e1
from fichiers import run_e6, run_e7
from montage import run_e8
from retour_arriere import run_e2, run_e12
from migration import run_e3
from politiques import run_e4, run_e5
from redaction import run_e17
from retrait import run_e16
from revue import run_e14
from runner import Runner
from securite import run_e9, run_e10
from testeur import run_e11

PLAN_OUT = HERE.parent / "architecte" / "out"
OUT = HERE / "out"
RUNBOOKS = {
    "E1": run_e1, "E2": run_e2, "E3": run_e3, "E4": run_e4, "E5": run_e5, "E6": run_e6, "E7": run_e7,
    "E8": run_e8, "E9": run_e9, "E10": run_e10, "E11": run_e11, "E12": run_e12, "E13": run_e13,
    "E14": run_e14, "E15": run_e15, "E16": run_e16, "E17": run_e17,
}


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json_atomic(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_state(out):
    try:
        state = json.loads((out / "etat.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(state, dict) or not all(isinstance(value, str) for value in state.values()):
        raise ValueError("etat.json doit associer chaque étape à son état.")
    return state


def plan_steps():
    return json.loads((PLAN_OUT / "plan-cible.json").read_text(encoding="utf-8"))["etapes"]


def report(runner, path, verification, result):
    system = ("Rédige en français un compte rendu factuel de cinq lignes au plus, sans titre ni introduction. "
              "Compare la vérification prévue aux contrôles. Respecte le verdict fourni.")
    prompt = runner.redact(json.dumps({"verification": verification, "resultat": result}, ensure_ascii=False))
    runner.log("$ claude -p (common.llm.ask_claude)")
    try:
        answer, _ = llm.ask_claude(system, prompt)
        lines = [line.strip() for line in runner.redact(answer).splitlines() if line.strip()]
        if not 1 <= len(lines) <= 8:
            raise ValueError(f"Compte rendu de {len(lines)} lignes (attendu : 1 à 8).")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        runner.output(0, "\n".join(lines), "")
    except Exception as error:
        runner.output("rapport indisponible", "", str(error))


def execute(step, state, *, refaire, rapport):
    step_id = step["id"]
    previously_done = state.get(step_id) == "fait"
    step_out = OUT / step_id
    step_out.mkdir(mode=0o700, exist_ok=True)
    report_path = step_out / "compte-rendu.md"
    report_path.unlink(missing_ok=True)
    state[step_id] = "en cours"
    write_json_atomic(OUT / "etat.json", state)

    with (step_out / "journal.txt").open("w", encoding="utf-8") as journal:
        runner = Runner(journal, OUT, step["agent"])
        start = now()
        runner.event("start", f"{step_id} — {step['titre']}")
        runner.log(f"{step_id} | {start} | {step['titre']}")
        trial_started = None
        try:
            trial_started = RUNBOOKS[step_id](runner, refaire=refaire)
        except (OSError, RuntimeError, ValueError, KeyboardInterrupt) as error:
            runner.record("Exécution du runbook", False, str(error) or type(error).__name__)
        if not runner.checks:
            runner.record("Exécution du runbook", False, "Aucun contrôle effectué.")

        verdict = "fait" if all(check["ok"] for check in runner.checks) else "echec"
        result = {
            "etape": step_id, "agent": runner.redact(step["agent"]), "titre": runner.redact(step["titre"]),
            "debut": start, "fin": now(), "verdict": verdict,
            "checks": runner.checks, "artefacts": runner.artefacts,
        }
        write_json_atomic(step_out / "resultat.json", result)
        # A refused repeat must preserve the shutdown recorded for demarrer-labo.sh.
        state[step_id] = "fait" if step_id == "E13" and previously_done and trial_started is False else verdict
        write_json_atomic(OUT / "etat.json", state)
        runner.log(f"Verdict : {verdict} | {result['fin']}")
        runner.event("done" if verdict == "fait" else "error", f"{step_id} — {verdict}")
        if rapport and not report_path.exists():
            report(runner, report_path, step["verification"], result)
    print(f"{step_id}\t{verdict}\t{step_out / 'resultat.json'}")
    return 0 if verdict == "fait" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--etape", metavar="ID")
    action.add_argument("--etat", action="store_true")
    parser.add_argument("--refaire", action="store_true")
    parser.add_argument("--rapport", action="store_true")
    args = parser.parse_args(argv)
    if args.etat and (args.refaire or args.rapport):
        parser.error("--refaire et --rapport nécessitent --etape.")

    try:
        if args.etat:
            state = read_state(OUT)
            print("Étape\tÉtat")
            for step in plan_steps():
                print(f"{step['id']}\t{state.get(step['id'], 'à faire')}")
            return 0
        if not architecte.is_approved(PLAN_OUT):
            raise ValueError("Le plan courant n’a pas été approuvé.")
        step = next((step for step in plan_steps() if step["id"] == args.etape), None)
        if step is None:
            raise ValueError(f"Étape {args.etape} absente du plan.")
        if args.etape not in RUNBOOKS:
            raise ValueError(f"L’étape {args.etape} n’a pas encore de runbook.")

        OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (OUT / ".lock").open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Une étape est déjà en cours d’exécution.") from None
            state = read_state(OUT)
            missing = [sid for sid in step["depend_de"] if state.get(sid) != "fait"]
            if missing:
                raise ValueError("Dépendances à terminer : " + ", ".join(missing))
            if state.get(args.etape) == "fait" and not args.refaire:
                raise ValueError(f"L’étape {args.etape} est déjà faite. Utiliser --refaire.")
            return execute(step, state, refaire=args.refaire, rapport=args.rapport)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Exécuteur : {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
