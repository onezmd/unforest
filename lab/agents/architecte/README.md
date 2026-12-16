# Architecte agent

Reads the inventory hand-off (`../inventaire/out/handoff-architecte.json` + `inventaire.json`) and the lab constraints,
and asks Claude for a target plan: services, network and firewall, ordered steps for the next agents, deferrals and
decisions for the client.

Deterministic guards (`check_plan`) reject the plan, and send the errors back to Claude (up to 3 attempts), when:
a work item is neither covered nor deferred with a reason; a step cites an unknown work item, an unknown agent or a
missing dependency; dependencies form a cycle; a step has no tool, verification or rollback; an IP is invalid,
outside 10.50.0.0/24, reserved or reused; new services exceed the RAM budget (2048 MB).

```bash
cd unforest/lab
source ~/.config/unforest/claude.env
python3 agents/architecte/architecte.py             # writes out/plan-cible.{json,md}, status a_valider
python3 agents/architecte/architecte.py --approuver <name>
```

Approval stores the plan's SHA-256 in `out/approbation.json`. Executing agents call `is_approved(out)`: any change to
the plan after approval, or a new plan, voids it.
