# P2: where the time goes (B0)

Measured on the owner's machine (Ryzen 7 5800X, 8 cores / 16 threads, 32 GB, NVMe, Windows 11), benchmark
`core-combat-pod-v1` (four Bracket 2 precons, four Generalist agents, no LLM).

## Method

| Tool | What it measures |
|---|---|
| `scripts/perf_bench.py` | wraps `lab sim`; samples every lab process every 0.5 s with psutil (CPU seconds and peak memory by role: server, spectator, bridge, deck check, Python) |
| per-game `perf` block in `game.json` | timing marks from the runner (table ready, bridges launched, seats ready, first decision, game over detected, processes stopped) and per-seat stage timings in the seat controller (waiting for the engine, building the request, deterministic resolver, agent, loop guard, validation, recording) and in the HTTP client (encode, round trip, decode, bytes) |
| `scripts/profile_jfr.py` | Java Flight Recorder on the server, spectator and bridges (`settings=profile`), summarised with `jfr view` plus a stack-inclusive pass (share of CPU samples with a method anywhere on the stack) |
| `scripts/agent_replay.py` | replays recorded decisions through a fresh agent offline, with cProfile |

Runs: `runs/perf-b0-c1..c4` (B0 baseline, 21 games), `runs/perf-b0i-c1` (2 instrumented B0 games),
`runs/prof-b0` (1 game under JFR). Run directories are not committed (`runs/` is ignored); the numbers
below are copied from their `perf.json` and JFR summaries.

## 1. A B0 game is mostly engine time, plus about 28 s of fixed overhead

Instrumented B0 games (`perf-b0i-c1`, 105 s average):

| Phase | Seconds | Notes |
|---|---|---|
| Server start (every second game) | 15 | JVM start, card database copy and scan |
| Spectator start to table created | 13 | spectator JVM, login, table |
| Bridges start, log in and join | 7.2 | four JVMs at once |
| First decision | 1.7–2.5 | game start, mulligans |
| **Active play** | **72–77** | first to last decision |
| Game over detected to processes stopped | 6.3 | 2 s grace, stdin close, up to 3 s wait, `taskkill` |

Per seat and game, the Python side (request building, deterministic resolver, agent, loop guard, validation,
recording) takes **0.25–0.5 s**. The agent itself takes 0.04–0.2 s. The rest of each seat's 60–80 s is spent
blocked in `choose_action` waiting for the engine. HTTP encode and decode are about 50 ms per seat per game.

So the agent and the HTTP JSON-RPC layer are not bottlenecks. The engine's per-decision latency (about
60 ms on average) and the fixed per-game process overhead are.

## 2. The server spends about 65% of its CPU copying the game

JFR, server JVM, one game (`runs/prof-b0/jfr/*server.txt`), share of all CPU samples:

| Inclusive share | Method |
|---|---|
| 95% | the game thread (`GAME <uuid>`); the server is effectively single-threaded per game |
| 84.5% | `GameSessionWatcher.buildGameView`: building views for clients |
| **64.7%** | **`CommanderFreeForAll.copy()`**: a deep copy of the whole game |
| 21% | `GameView.<init>`: the view itself |
| 17% | `PlayerImpl.getPlayableObjects`: playable-card calculation for the priority player |
| 38% | `GameController.informOthers`: views for the other four sessions on every prompt |
| 28% | `GameController.updateGame`: views for all five sessions on every state update |

Every view is built from its own fresh copy of the game, on the game thread, before the game continues.
One state update makes six copies: one stable snapshot (a mage-bench addition for off-thread view builds)
plus one per player and one for the spectator. One prompt makes five: one for the prompted player and one
per other session. The copies exist because building a view may modify its source (for example
`StackAbility.newId`), and the playable calculation simulates plays on it. Stock XMage also copies per view;
mage-bench adds the snapshot.

GC is not a factor: young pauses of 2–12 ms, about 150 MB live heap against a 3 GB maximum.

### Patch 0005: one shared copy per event

Engine patch 0005 (`-Dxmage.views.sharedCopy=true`, `[perf] shared_view_copy`) makes the views built on the
game thread during one game-controller event (one state update, or one prompt plus `informOthers`) share a
single copy instead of taking one each. With the `playable` sub-switch, the priority player's view shares it
too, because `PlayerImpl.getPlayable` already simulates on its own copy (`createSimulationForPlayableCalc`).
Measured on the same seeded game (seed 777, 1,513 decisions, same outcome and decisions in all three):

| Run | Server CPU-s | Total CPU-s | Active play s | Active ms/decision | `copy()` share of server samples |
|---|---|---|---|---|---|
| seeded B0 (`p9s3-a`) | 155.8 | 408 | 86.2 | 57.0 | 64.7% (B0 profile) |
| + shared copy (`p9s3-shared`) | 139.8 | 399 | 82.5 | 54.5 | 51% (`prof-shared`) |
| + shared with playable view (`p9s3-sharedp`) | 138.0 | 390 | 70.7 | 46.7 | not profiled |

One game each, so treat the numbers as indicative: the P12 benchmark (B4 includes both switches) measures
them over many games. With copies cut, view construction itself (`GameView`, `CardView`, `PermanentView`,
`PlayerView`: 522 of 811 samples under `informOthers`) is the next cost; it is per-session by design
(each player sees different hidden information) and is left alone.

## 3. Spectator and bridges

* Spectator (78 CPU-s per game in B0): 77% on the Swing event thread updating game panels that are never
  shown (`ObserverGamePanel.updateGame`, card layers, `CardView` conversion).
* Bridges (about 27 CPU-s each per game): the callback processor projects each new `GameView` into the
  published state; about 30% goes to `logGameState`, the raw `bridge.jsonl` dump that only full recording
  needs.

## 4. Concurrency

B0 throughput rises sublinearly: 20.6, 36.6, 43.7 and 46.9 completed games per hour at 1, 2, 3 and 4
concurrent games, with the machine at 30%, 40%, 51% and 54% CPU. CPU per game rises with concurrency (411,
440, 490 and 523 CPU-seconds), and so do game durations (152, 170, 199 and 215 s). Memory is about 3.5 GB
per concurrent game: server about 0.9 GB, spectator about 0.9 GB, four bridges about 0.4 GB each.

## What this points to

1. Remove the fixed per-game overhead: keep server, spectator and bridges alive across games (P4, P5).
2. Cut the game copies on the server's game thread (P5/P6 engine change, patch 0005).
3. Cheaper recording when full diagnostics are not needed (P8): no `bridge.jsonl`.
4. Lifecycle waits (1 s monitor, 2 s grace, 0.5 s polls) are small next to these, but free to reduce (P3).
5. Memory per concurrent game limits P10; the server heap can be much smaller than 3 GB.
