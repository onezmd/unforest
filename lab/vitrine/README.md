# La Traversée

La Traversée maps the objects of the source Active Directory domain across two shores, from DC01 (Windows Server 2022) to dc02 (Samba). Each point comes from the source inventory. The `fichiers` and `poste-test` services appear on the target shore once their steps pass.

## Open offline

From the repository root, export a snapshot and open `lab/vitrine/index.html` directly in a browser. Keep `donnees.js` next to it. Both export and viewing work offline with Python 3 and a browser. The generated snapshot is ignored by Git.

```sh
python3 lab/vitrine/exporter.py --demo --fait E1,E2,E3,E4,E5
```

The demonstration uses the PME Dupont test fixture. `--fait` marks the listed steps as complete by hand. Omit it to start with every step pending. Use different step IDs to preview later milestones, including E11 or E14 for **Lundi matin**. Demo steps contain no recorded checks.

For a real snapshot, use the same command without options on the lab host after collecting the inventory and running the relevant steps.

```sh
python3 lab/vitrine/exporter.py
```

The real export reads the inventory, the approved plan, the executor state and per-step results. A step recorded as complete needs a matching result with passing checks before its objects appear on the Samba shore. A failed step stops its objects in the passage. Events determine the replay order for steps with recorded timestamps. Other steps keep their plan order. The snapshot uses the latest result for each step.

## Read the map

- Hover over a point or focus it with Tab to highlight its links. Click or press Enter to inspect it. Press Escape to close the panel.
- Pick a step or use the slider to inspect the migration at that point. **Rejouer** plays the recorded progress in about 30 seconds. With reduced motion enabled, it jumps to the current snapshot and shows completed access routes without animation.
- **Lundi matin** traces enabled users through the inventoried groups and the share and root ACLs. The animation uses those relationships to illustrate the tested migration milestone. It excludes recorded root or share denials and does not infer file-level access.

The snapshot contains allowlisted inventory data, check names and outcomes, and short status events. It excludes check details, executable commands, server paths, hashes, raw DNS payloads and full SIDs. It still contains account and group names. Treat real exports as internal lab data.

## Offline tests

```sh
python3 -m unittest discover -s lab/vitrine/tests -v
python3 -m unittest discover -s lab/agents/executeur/tests -v
```
