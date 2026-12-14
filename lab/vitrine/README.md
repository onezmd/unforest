# vitrine

Pixel-art open space of the eight unforest agents (built from the bureau-agents engine). Each agent's
status, its plan steps and the latest events come from the agents' real outputs.

```
cd lab && .venv/bin/python vitrine/exporter.py   # on the lab server: writes vitrine/donnees.js
```

Then open `vitrine/index.html`. `exporter.py` keeps only short status lines (start, done, error…):
check details and journals never leave the lab. `donnees.js` is generated and not committed.
