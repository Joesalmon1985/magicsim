# Performance improvement register

One row per optimisation: what was slow, the evidence, what changed, what it brought when measured, and how it was checked.
Opened 22 December 2026 on `wip/arch-mig` (718e679). The benchmark is the 24-deal goldfish round `tr-r09si3`, replayed:

    .venv\Scripts\python.exe scripts\perf_round.py -- --round <new id> --replay-of tr-r09si3 --port-base 46000
    .venv\Scripts\python.exe scripts\compare_rounds.py perf-base <new id>

## Baseline (718e679, quiet machine, `runs/perf-base-round.json`)

| | |
|---|---|
| Wall time, 24 games, 4 at a time | 1,373 s: **62.9 games/h** |
| Play time (first decision to game over) | 3,809 s in all; median 124 s, longest 1,088 s |
| Pilots (Python) | 797 s of the play time |
| Server, spectator and bridge start-up | 808 s in all, 34 s a game; table and join another 7 s |
| Bridge calls | 40,918; 93 ms of play each |
| CPU | server 3,956 s, spectator 2,165 s, bridges 1,417 s, Python 932 s; machine at 51% |
| Memory | mean 7.9 GB, peak 11.4 GB |
| Replay check | 24 of 24 games identical to `tr-r09si3`, all 40,726 decisions |
| Full test suite, one process | 244 s (2,028 passed, 2 skipped) |

The source round itself took 50 minutes (29 games/h): other work was running on the machine then. Compare with `perf-base`, not with it.

## Register

| Id | Bottleneck and evidence | Change | Measured | Checked | Risk |
|---|---|---|---|---|---|
| P-01 | A new server, spectator and bridge for every game: 808 s of start-up in 24 games, and every game on cold JVMs | `commander_lab/pool.py`: four long-lived workers keep their engine sessions; longest known game first; the pilots' module caches are cleared before each game. `--fresh-engines` is the old way | start-up 808 to 147 s; play 3,809 to 3,028 s; median game 124 to 87 s. No clean wall time: the scheduler crashed near the end of that run (fixed, with a test) | `perf-p01`: 24 of 24 exact, 40,726 decisions | state leaking from game to game: that is what the exact replay checks |
| P-02 | 84% of the game thread builds board views; three deep copies a prompt; 16% in regexes over rule text; the spectator spends 77% drawing | engine patch 0018 and its four `[perf]` switches | with P-03: play 3,028 to 1,973 s; median 87 to 53 s; server CPU 3,956 to 1,554 s, spectator 2,165 to 518 s, bridges 1,417 to 332 s | with P-03: see below | a view a pilot needs is not sent: its prompts always carry one |
| P-03 | Idle goldfish seats are asked again whenever anything on the table changes (14,384 passes on others' turns) | guard `offer` in place of `cards` for the `idle` skip | 40,726 to 37,597 decisions | `perf-all1`: 24 of 24 same winner, turn and plays; only passes are fewer, and short ids are numbered differently | |

P-02 and P-03 were measured together; `COMMANDER_LAB_PERF` and `COMMANDER_LAB_PARAMS="csi_skip_offer=0"` switch them off one at a time.

**State after P-03 (`perf-all1`): 748 s for the round, 115.4 games/h, 1.8 times the baseline.** Machine at 34%; the longest game is 682 s.
