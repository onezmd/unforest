"""Build vitrine/donnees.js for the unforest open space from the agents' real outputs (run on the lab server)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

LAB = Path(__file__).resolve().parents[1]
AGENTS = LAB / "agents"
sys.path.insert(0, str(AGENTS / "architecte"))
from architecte import is_approved  # noqa: E402

OUT_DIRS = [AGENTS / "inventaire" / "out", AGENTS / "architecte" / "out", AGENTS / "executeur" / "out"]
# Only short, public status lines leave the lab: these states, cut to one line.
KEEP = {"start", "done", "error", "analysing", "collecting"}


def events():
    rows = []
    for out in OUT_DIRS:
        path = out / "events.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("state") in KEEP:
                ts = datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).astimezone(timezone.utc)
                rows.append({"ts": ts.isoformat(timespec="seconds"), "agent": row["agent"],
                             "state": row["state"], "message": str(row["message"]).splitlines()[0][:160]})
    return sorted(rows, key=lambda row: row["ts"])


def build():
    plan = json.loads((AGENTS / "architecte" / "out" / "plan-cible.json").read_text(encoding="utf-8"))
    state_path = AGENTS / "executeur" / "out" / "etat.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    return {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "sorties réelles des agents, labo unforest",
        "inventaire_fait": (AGENTS / "inventaire" / "out" / "inventaire.json").exists(),
        "plan_approuve": is_approved(AGENTS / "architecte" / "out"),
        "etapes": [{"id": s["id"], "titre": s["titre"], "agent": s["agent"]} for s in plan["etapes"]],
        "etat": state,
        "evenements": events(),
    }


def main():
    data = build()
    target = Path(__file__).with_name("donnees.js")
    target.write_text("window.N9LA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print(f"{target} : {len(data['etapes'])} étapes, {len(data['evenements'])} événements")


if __name__ == "__main__":
    main()
