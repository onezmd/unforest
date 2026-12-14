# The unforest village

The showcase follows a small company moving from the Microsoft forest to a Samba village. The pixel world in `index.html` and the technical map in `traversee.html` use the same exported domain inventory and migration state. Both pages open directly from disk. The pixel art is drawn on canvas using local JavaScript, with no external assets or fonts.

## Open offline

From the repository root, export a snapshot and open `lab/vitrine/index.html` in a browser. Keep `donnees.js` and `village-art.js` alongside both HTML files.

```sh
python3 lab/vitrine/exporter.py --demo --fait E1,E2,E3,E4,E5
```

The demonstration uses the PME Dupont test fixture. `--fait` marks the listed steps as complete by hand. Omit it to start at the forest, or pass later step IDs to preview other milestones. Demo steps have no recorded checks. Git ignores the generated snapshot.

On the lab host, collect the inventory and run the relevant steps before exporting the real snapshot.

```sh
python3 lab/vitrine/exporter.py
```

The export reads the inventory, the approved plan, the executor state and the latest per-step results. A step recorded as complete needs a matching result with passing checks before it is exported as complete. Both pages use matching event timestamps for replay order where available. Other steps keep their plan order.

## Explore the village

- E1 moves the inventoried employees into the village. Each crate represents one group, FSMO role, GPO, policy, share or drive mapping. The technical map also shows DNS and organisational units.
- E6 finishes the file warehouse, E8 opens the test hut, E13 darkens DC01, and E16 retires it. E11 and E14 light the homes of relocated employees as symbols of the completed test milestones. The export only has step-level results, so the lights do not represent individual test records.
- Select a step or move the slider to inspect that point in the plan. **Rejouer** plays the recorded progress in about 40 seconds. With reduced motion enabled, it jumps directly to the exported state. Scroll the canvas horizontally on screens narrower than the 480-pixel map.
- Hover over a character or crate for its name. Click it to open the corresponding record. The agent and resident lists open the same records with the keyboard. Escape closes the panel. **Vue technique** opens La Traversée to inspect object relationships and trace access via groups and ACLs.

The snapshot contains allowlisted inventory data, check names and outcomes, and short status events. It excludes check details, executable commands, server paths, hashes, raw DNS payloads and full SIDs. Real exports still include account and group names and should be treated as internal lab data.

## Offline tests

```sh
python3 -m unittest discover -s lab/vitrine/tests -v
python3 -m unittest discover -s lab/agents/executeur/tests -v
```
