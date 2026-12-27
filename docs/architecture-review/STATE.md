# Architecture review: where it stands (27 December 2026, 23:47)

Brief: `docs/briefs/architecture-review-v11.md`. Branch `arch-review`, folder `CommanderAILab-v11`. Rounds and single repairs are paused; round 25 was not played.

Reference: tag `v11-reference` (main, dbbcc737, every check passed). Tag `v11-round24-stop` (ff190aee) and `wip/arch-mig` (9b725e7b): round 24's repairs. Suite there: 7617 passed, 1 failed, its test setup mended since; speed, goldfish and forced tactics not checked, so not in main. Left over: `docs/cedh/training/round-24/UNFINISHED.md`.

| Step | State |
|---|---|
| Failures in three types | done: `evidence/1-failures.md`, `failure-types.jsonl` |
| Decision flow, state machines, simplification | `evidence/2-decision-map.md`; its own text says what is not done |
| Interface to XMage | done: `evidence/3-interface.md`; its tests are designed, not built |
| Instructions, tests, properties | done: `evidence/4-instructions-and-tests.md`, `check_properties.py`; documentation experiment designed, not run |
| Profiling | begun and stopped without a result: `python docs/architecture-review/tools/profile_pilots.py <checkout> <runs> <out> 5` on a quiet machine, COMMANDER_LAB_CHOICE=explore, PYTHONHASHSEED=0, COMMANDER_LAB_DETERMINISTIC=1. Shares of agent and engine time: field `perf.seats.*` of each game.json |
| Greenfield design, three approaches | not begun |
| Prototype (first choice R24-078 tactical, R24-077 interface) | not begun |
| Review with recommendation | not begun; nothing is replaced without the owner's approval |

First views to test, not findings: one owner for each decision; plans carry their targets as data; each action gets a receipt from the engine; short plans checked after each step rather than long exact ones; the bridge improves whichever approach is chosen.
