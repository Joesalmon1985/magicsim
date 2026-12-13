# Examples from the M5 runs

Produced on the development PC on 13 Dec 2026. The full recordings stay in `runs/` (not committed, about 1 GB).

| File | What it is |
|---|---|
| [m5-native20-report.md](m5-native20-report.md) | `lab report` for 20 games of four XMage native AI seats (`configs/native-4.toml`, seats rotated, 3 at a time). 19 completed; 1 timed out after its server ran out of memory (fixed since) |
| [m5-bridge6-report.md](m5-bridge6-report.md) | `lab report` for 6 games of 2 heuristic and 2 random-legal seats (`configs/bridge-4.toml`) driven through the full decision pipeline. All 6 completed |
| [dataset-sample/](dataset-sample/) | 40 rows, chosen at random, from `lab export runs/m5-bridge6c` (3,176 rows in full), plus the export manifest |

Commands to reproduce:

```powershell
.\lab.cmd sim --config configs\native-4.toml --games 20 --concurrency 3
.\lab.cmd sim --config configs\bridge-4.toml --games 6 --concurrency 2
.\lab.cmd export runs\<bridge run id> --out datasets\example
```

Row format: [docs/DATA_SCHEMA.md](../docs/DATA_SCHEMA.md) (`commander-lab/train/v1`). Each row holds:

- the seat-visible observation
- the legal options
- the chosen action and its source
- the game outcome from that seat's point of view

These rows come from heuristic and random players, so they test the pipeline. They are not good play to learn from.
