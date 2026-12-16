# BlueFarm-Reference-v1: the frozen reference pilot

CSI-001 (`docs/briefs/csi-001-card-centric-intelligence.md`) is measured against this pilot. It is frozen: its
code, configuration, lines and decklist are listed with their SHA-256 in `data/csi/reference-v1-manifest.json`,
and `tests/test_reference_freeze.py` fails if any of them changes. Fixes for CSI-001 go in
`commander_lab/agents/csi/`, never in the frozen files.

| Item | Value |
|---|---|
| Commit | `f667aed97a07691aba479a4c8bd5f1d299f5d4bc` (branch `cedh-agent-v1`), git tag `BlueFarm-Reference-v1` |
| Agent | CCA-001 with SCS-001 (`commander_lab/agents/competitive`, `commander_lab/agents/staple`, GCA-001 generalist specialists) |
| Configuration | `configs/agents/cca-001-scs.toml` (generated from `cca-001.toml` + `staple-v1.toml`) |
| Lines | `data/cedh/lines.toml` |
| Decklist | `decks/benchmark/cedh-pod-v1/bluefarm.txt` (Kraum, Ludevic's Opus + Tymna the Weaver), unchanged |
| Engine | mage-bench `cbc30e403a6795b3da2ebca4b250f80774afad1a` with `patches/mage-bench/0001`–`0010` (hashes in the manifest), applied by `scripts/setup.ps1` |
| Goldfish config | `configs/cedh/goldfish-bluefarm.toml` via `scripts/goldfish_gate.py --agent-config configs/agents/cca-001-scs.toml` |
| LLM requests | 0 in every run |

## Validation results at freeze time

From `docs/cedh/bluefarm/03-graduation-evidence.md` (goldfish: Blue Farm against three inert seats, a win
counts within ten own turns):

| Run | Code | Run seed | Games | Won by own turn 10 | Median win turn | Won by own turn 5 | Ready lines converted | Self-inflicted losses |
|---|---|---|---|---|---|---|---|---|
| gate-bf-final50b | e6582b6 | 27182 | 50 | 39 (78%) | 7 | 10 (20%) | 39/40 (97.5%) | 0 |
| gate-bf-final50 | ca3ffb4 | 31415 | 49 | 33 (67%) | 7 | 3 (6%) | 32/38 | 2 (fixed in 8c95505, e6582b6) |
| gate-bf-val50 | 41ec655 | 20261215 | 50 | 31 (62%) | 6 | 10 (20%) | 31/40 | 1 (fixed in be002b1) |

f667aed adds only 7bb4979 (LED colour) after final50b; the reference benchmark on the CSI-001 development seeds
(below) is run at f667aed itself.

## Running it

```powershell
.\.venv\Scripts\python.exe scripts\goldfish_gate.py --decks bluefarm --games 10 --seed 7100 --agent-config configs/agents/cca-001-scs.toml --label ref-dev10
```

## Seed sets for CSI-001

The gate derives each game's engine seed from the run seed by index, and rotates seats by index, so a run seed
plus a game count defines a fixed set of games, the same for both pilots.

| Set | Run seed | Games | Use |
|---|---|---|---|
| dev10 | 7100 | 10 | quick development batch (its first game is the brief's demonstration hand) |
| dev40 | 31415 | 40 | development benchmark, reference and CSI-001 |
| fresh | 5001, 5002, ... | 10 each | fresh development batches, each used once, so development is not tuned to fixed seeds |
| **held-out** | **86420** | **100** | validation only (brief section 17): never run, replayed or inspected before the final comparison |
