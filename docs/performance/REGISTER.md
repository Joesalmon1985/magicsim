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
| P-04 | 90% of the pilots' time in the longest game is the win search; half of that is `model.pay`, and nine in ten payments are ones it had just worked out | `model.pay` keeps each payment by everything it reads; hash and order text of a mana source kept on it; faster state copies | Kinnan's first 176 prompts of that game: 18.5 to 11.5 s | `pilot_replay.py perf-base`: 40,725 of 40,725 answers the same | the key misses something `_pay_plan` reads: add it there with the read |
| P-05 | Working out the mana a player could make was 60% of the server in combo turns: every simulated mana trigger applied all continuous effects twice to an unchanged copy | engine patch 0019, `mana_effects_once` | with P-04: play 1,973 to 1,624 s, longest game 682 to 465 s; its engine time a prompt about 92 to 45 ms | `ManaEffectsOnceTest`; `perf-all2`: 24 of 24 same winner, turn and plays | only in the playable calculation; any trigger that is not pure mana takes the old path |
| P-06 | Eight games at once ran Windows out of memory (34 GB limit, 3.8 GB a worker): 6 of 24 games failed (`perf-w8`) | `pool.workers_that_fit`: a round and the line bench never start more workers than memory can be promised to | 5 at once: 152.4 games/h against 146.4 with 4 | `perf-w5`: 24 of 24 exact against `perf-all2` | |
| P-07 | Mixed rounds started an engine for every game: kept sessions only served games of the same four decks | kept engines take any decks; the seats log in once (`reuse_seats`) | with P-08 to P-10: see "January 2027" | 32 seeded games: same winner and turn in all | a fault of one game could reach the next: a failed game ends its engine |
| P-08 | Every game checked its four decks in a JVM of its own, about 7 s | answers kept in `data/cache/decks` by list, card database and checker | 70 s in the first 32 games, then nothing | a changed list is checked anew | - |
| P-09 | Three JVMs a game: 3.8 GB each worker, the card database and compiled code three times | `LabNode`: server, spectator and seats in one JVM, still over loopback (`one_process`) | 2.1 GB a worker; 8 at once instead of 4 | `tests/test_one_process.py`; 16 games | - |
| P-10 | Joining a table took seconds of waiting | tables polled every 100 ms; the four seats join at once | as P-07 | engine patch 0034: decks load in seat order, so who joins first decides nothing | - |
| P-11 | A worker ran out of its 500 seat ports after 125 engine starts: 34 games of tr-w02n never began | a stopped engine gives its ports back | - | `tests/test_port_claims.py`; the 34 were played again | - |

P-02 and P-03 were measured together; `COMMANDER_LAB_PERF` and `COMMANDER_LAB_PARAMS="csi_skip_offer=0"` switch them off one at a time.

## Results

| 24-deal goldfish round | baseline | P-01 to P-03 | all, 4 at once | all, 5 at once |
|---|---|---|---|---|
| Wall time | 1,373 s | 748 s | 590 s | 567 s |
| Games per hour | 62.9 | 115.4 | **146.4 (2.3x)** | **152.4 (2.4x)** |
| Play time, all games | 3,809 s | 1,973 s | 1,624 s | 1,874 s |
| Median / longest game | 124 / 1,088 s | 53 / 682 s | 47 / 465 s | 55 / 489 s |
| Pilots | 797 s | 695 s | 540 s | 597 s |

Interactive games (12 deals of tr-r08, before P-04 and P-05, `perf-ia-old` with fresh engines and every switch off, `perf-ia-new`): 51.6 to 78.9
games/h, play 2,441 to 1,384 s, 12 of 12 with the same winner, turn and acts, 35,622 decisions on both sides.

The target of 5x is not reached. What is left in a round is its longest game: with 5 workers the other 23 games were done after 440 s, and
the last two minutes were one game (`fresh-03`: Sisay's blink engine, 5,728 prompts in one turn). That is also why small rounds take
nearly as long as large ones: no round is shorter than its longest game.

### January 2027: 32 seeded games of the wide round, quiet machine

| Engine | games at once | seconds | games/h | peak memory |
|---|---|---|---|---|
| classic (`--engine classic`, classes eng26) | 4 | 982 | 117 | +12 GB |
| fast | 4 | 701 | 164 | +8 GB |
| fast | 8 | 442 | **260 (2.2x)** | +13 GB |

The fast engine is the default of `train_round.py`; the classic one stays for reference and as a way back. All 32 games end the same on every engine.

## Recommended use

* **Rounds:** `train_round.py` as before; it uses the pool and the switches by itself. 4 at once (the default) while the machine is in use, `--max-games 5`
  when it is free. More does not fit 32 GB. Best size: 24 games or more; below about 8 games the longest one decides.
* **A pilot change, smallest check first:**
  1. unit tests: `scripts\run_tests.py` (whole suite, about 90 s) or the one test file;
  2. recorded games, no engine: `scripts\pilot_replay.py <round> [--only cell] [--seat Deck]` (24 games in under 3 minutes): the first prompt
     where the pilot now decides differently, per game;
  3. boards in XMage: `scripts\line_bench.py`;
  4. a full round, `train_round.py --replay-of`, then `compare_rounds.py old new`.
  Steps 1 to 3 choose what to play; only step 4 accepts a pilot.
* **A slow round:** `profile_live.py <round>` while it plays, `decision_audit.py <round>` after it.

## Considered and not done

* **Combo shortcuts** (Magic's loop rule: name a number of repetitions). Not done. The engine would have to prove that an iteration returns the same state,
  and these loops do not: Sisay's makes every player draw, Tithe triggers answer each draw, libraries run out, and the other seats hold
  priority with new cards. Declaring the result from the pilot's own model is what the brief forbids. Every iteration is still played.
* **Remembering searches the thinking budget cut short:** built, no hit in 388 searches, removed. The hand really changes between prompts.
* **Smaller, shrinking heaps:** no less memory promised (3.8 GB a worker), so not kept.

## Open

* The engine finds 5 mana on a board that makes 10 by hand (Kinnan, Forest, Sol Ring, Birds of Paradise, Mana Vault; Fellwar Stone makes none),
  with and without these patches: `ManaEffectsOnceTest.kinnanAndRocks`. If that is an undercount, spells a seat can pay for are not offered.
* The next cost in long turns is the win search over a hand of 30 cards or more, then the views' game copies.
* The live engine (`CommanderAILab/upstream`) does not have 0018 and 0019 yet; this worktree plays on its own build.
