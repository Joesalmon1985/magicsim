# XMage performance and local integration: results

Programme brief: [`docs/briefs/xmage-performance-v1.md`](../briefs/xmage-performance-v1.md). Branch
`xmage-performance`, from main `c53c374`. Measured on the development machine: 8 cores / 16 threads,
32 GB RAM, Windows 11, JDK 21. Every number below comes from a run whose files are under `runs/`
(gitignored; the run ids are given so the tables can be regenerated). No LLM was used: every seat is the
Generalist agent, and the audit counts zero LLM requests in every benchmark run.

**December 2026, the cEDH rounds: see [REGISTER.md](REGISTER.md)** (2.3x on the 24-game round; how to test a pilot change, smallest check first). What follows is the
earlier programme.

**Headline.** On the same seeded games, the optimised architecture completes **2.95x** as many games per
hour as the original with one game at a time (86.4 against 29.3), and **4.65x** at its best concurrency (136
games/h at 4 concurrent games). CPU per game is 83 CPU-seconds against 284, and memory per concurrent game
2.2–2.6 GB against 3.5 GB. No illegal move was accepted and no hidden-information violation found in any run.
The only failures are a runaway-decision loop in the Generalist agent (about 4% of games, present in the
original too), now stopped at once and counted as timeouts. Sustained over 100 games: **165.5 completed games/h** at 4 concurrent games (96 of 100 completed; the 4 others were runaway-decision loops in the agent, counted as timeouts), **5.65x** the seeded baseline.

## Contents

1. [Architecture: original and optimised](#1-architecture-original-and-optimised)
2. [Baseline (B0)](#2-baseline-b0)
3. [Where the time went (P2)](#3-where-the-time-went-p2)
4. [The controlled benchmark (P12, B0–B7)](#4-the-controlled-benchmark-p12-b0b7)
5. [Every optimisation, measured on its own](#5-every-optimisation-measured-on-its-own)
6. [Parallel workers and the best concurrency (P10, B7)](#6-parallel-workers-and-the-best-concurrency-p10-b7)
7. [Memory stability (P4)](#7-memory-stability-p4)
8. [Correctness (P11) and reproducibility (P9)](#8-correctness-p11-and-reproducibility-p9)
9. [Recording modes (P8)](#9-recording-modes-p8)
10. [Your XMage client and card images (P1)](#10-your-xmage-client-and-card-images-p1)
11. [Two operating modes: commands (P13)](#11-two-operating-modes-commands-p13)
12. [Capacity planning (P14)](#12-capacity-planning-p14)
13. [Reproducing every number](#13-reproducing-every-number)
14. [Known limitations](#14-known-limitations)
15. [Recommended next priorities](#15-recommended-next-priorities)

Phase write-ups: [P0 architecture](p0-architecture.md), [P1 local XMage](p1-local-xmage.md),
[P2 profile](p2-profile.md), [P7 direct integration](p7-direct-integration.md),
[P9 reproducibility](p9-reproducibility.md). Engine patches: [`patches/mage-bench/README.md`](../../patches/mage-bench/README.md).

## 1. Architecture: original and optimised

**Original (B0).** Per game: a new spectator JVM and four new bridge JVMs; a new server JVM every second
game; the 55 MB card database copied per server; the runner polls log files (1 s), waits fixed grace
periods (2 s, 1 s) and re-parses the whole privileged event log each tick. Each decision crosses Python →
HTTP → bridge JVM → JBoss Remoting → server; every state change is pushed to five clients, each view built
from its own deep copy of the game on the game thread and gzip-compressed there. Details:
[P0](p0-architecture.md).

**Optimised (B7).** Per worker, started once and reused for every game:

| Process | Original (per game) | Optimised (per worker, for all its games) |
|---|---|---|
| XMage server | new every 2 games, 3 GB heap, parallel GC | one, 1 GB heap, serial GC |
| Spectator (table creation, game-end signal) | new every game, 1.5 GB heap | one (keep-alive mode, JSON commands on stdin, long-poll health server), 768 MB |
| Bridges (one headless client per seat) | four new JVMs every game, 1 GB each | four seats in one JVM (`MultiSeatBridge`), each seat its own session and MCP port |
| Python seat controllers | new HTTP connection per call | one persistent HTTP connection per seat |

Server side: one shared game copy per controller event for the views it sends (engine patch 0005),
uncompressed callbacks on loopback, `TCP_NODELAY` (patch 0003). Lab side: event-driven game end (the
spectator's long poll instead of log polling), shorter readiness polls, incremental outcome reading,
benchmark recording (results and counts, no per-decision files, no raw bridge or event logs). Agents,
observation and decision contracts are unchanged: the same `Player` implementations run in both modes.

## 2. Baseline (B0)

The original implementation at main `c53c374`, unseeded, Generalist agents on the four benchmark precons
(`configs/core-combat-pod-v1.toml`). With one game at a time over 10 games (`bench-b0-c1`): 9 completed,
**1 failed** (an engine stall at turn 47, stopped by the 10-minute stall guard), 14.8 completed games/h
(the stall cost 10 minutes), mean 138.6 s per completed game. At 1–4 concurrent games (`perf-b0-c1`..`c4`,
3–8 games each, all completed): 20.6, 36.6, 43.7 and 46.9 games/h, 411–523 CPU-s per game, about 3.5 GB per
concurrent game.

Unseeded games differ in length from run to run (mean 1,600 decisions in `bench-b0-c1` against 1,264 for the
seeded set), which makes small speed differences meaningless. So the controlled comparison uses **B0s**: the
original implementation with the engine seeded per game (engine patch 0004, P9), which plays the same games
as every optimised level.

## 3. Where the time went (P2)

Full write-up: [p2-profile.md](p2-profile.md). In short, with JFR on every JVM:

* A B0 game had about 28 s of fixed overhead (server start 15 s, bridges 7 s, shutdown 6 s) around 72–77 s of
  play, and the Python side used 0.25–0.5 s per seat per game: the agents were never the bottleneck.
* The server spent **about 65% of its CPU deep-copying the game** (`CommanderFreeForAll.copy()`), one copy
  per client view, all on the game thread, plus compression of each view there.
* The spectator spent 77% of its CPU updating Swing panels nobody sees; the bridges about 30% writing the
  raw `bridge.jsonl` dump.
* Concurrency scaled sublinearly from the start (1.0x, 1.8x, 2.1x, 2.3x at 1–4 games).

## 4. The controlled benchmark (P12, B0–B7)

10 games per level, one game at a time, same decks, agents and per-game seeds (`--seed 2026`); failures
counted. Run ids `bench-<level>-c1`. "Same games as ref." compares each game with the seeded baseline game of
the same seed (see section 8 for why about half match decision for decision).

| Config | Conc. | Games | Done | Fail % | Mean s | Median s | p95 s | Active mean s | Active median s | Startup s | Overhead s/game | Active ms/decision | Games/h | Decisions/s | Turns/s | CPU-s/game | MB/conc. game | Disk MB/game | Games/h vs base | Refused answers | Unaccepted | Engine errors | LLM requests | Hidden-info violations | Same games as ref. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 c1 | 1 | 10 | 9 | 10.0 | 138.6 | 126.1 | 196.7 | 108.0 | 96.0 | 22.6 | 134.9 | 67.5 | 14.8 | 11.5 | 0.298 | 373.9 | 3659.0 | 70.4 | 0.51x | 2 | 0 | 1 | 0 | 0 (10/10 games) | 0/10 |
| B0s c1 | 1 | 10 | 10 | 0.0 | 109.7 | 107.8 | 156.7 | 79.8 | 77.8 | 21.9 | 43.0 | 63.2 | 29.3 | 11.5 | 0.331 | 284.2 | 3526.0 | 52.8 | 1.00x | 2 | 0 | 0 | 0 | 0 (10/10 games) |  |
| B1 c1 | 1 | 10 | 10 | 0.0 | 105.7 | 104.5 | 150.7 | 77.3 | 76.3 | 21.9 | 38.1 | 61.2 | 31.2 | 11.9 | 0.343 | 276.8 | 3515.0 | 52.8 | 1.06x | 2 | 0 | 0 | 0 | 0 (10/10 games) | 6/10 |
| B2 c1 | 1 | 10 | 10 | 0.0 | 103.2 | 98.5 | 146.7 | 74.5 | 70.3 | 22.2 | 33.3 | 58.7 | 33.4 | 12.3 | 0.352 | 242.4 | 3579.0 | 53.1 | 1.14x | 2 | 0 | 0 | 0 | 0 (10/10 games) | 6/10 |
| B3 c1 | 1 | 10 | 10 | 0.0 | 76.0 | 71.7 | 117.8 | 70.4 | 66.4 | 4.8 | 11.8 | 55.5 | 43.8 | 16.7 | 0.478 | 158.3 | 3432.0 | 40.7 | 1.49x | 2 | 0 | 0 | 0 | 0 (10/10 games) | 5/10 |
| B4 c1 | 1 | 10 | 10 | 0.0 | 40.4 | 38.8 | 60.0 | 34.9 | 33.6 | 4.8 | 11.5 | 27.5 | 77.7 | 31.4 | 0.899 | 111.6 | 3637.0 | 40.7 | 2.65x | 2 | 0 | 0 | 0 | 0 (10/10 games) | 6/10 |
| B6* c1 | 1 | 10 | 10 | 0.0 | 36.8 | 34.8 | 55.1 | 31.3 | 29.9 | 4.8 | 10.8 | 24.6 | 85.6 | 34.5 | 0.989 | 100.7 | 3698.0 | 0.0 | 2.92x | 0 | 0 | 0 | 0 | not run | 9/10 (outcome) |
| B7 c1 | 1 | 10 | 10 | 0.0 | 36.2 | 34.4 | 54.0 | 30.9 | 29.6 | 4.6 | 10.7 | 24.5 | 86.4 | 34.9 | 1.002 | 83.1 | 2511.0 | 0.0 | 2.95x | 0 | 0 | 0 | 0 | not run | 10/10 (outcome) |

("Games/h vs base" is against B0s. Also in [`results-p12-c1.md`](results-p12-c1.md).)

* **B5 and B6 (direct headless integration) were not built.** The investigation and the route are in
  [p7-direct-integration.md](p7-direct-integration.md). **B6\*** applies B6's other half, optimised
  logging (benchmark recording), to B4.
* B0 is the unseeded original, with its own (longer) games and one failure; compare levels against B0s.
* "Disk MB/game" of 0.0 means about 24 KB (benchmark recording keeps `game.json`, events and agent stats).
* Hidden-information audits need the spectator's privileged snapshots, which benchmark recording deletes,
  so B6\* and B7 show "not run"; the same components were audited under full recording (B4 here, and
  `p5-sharedbr-c4`, `p10-serial-c4` in section 6) with zero violations.

## 5. Every optimisation, measured on its own

Each row adds one option to the previous level, or (ablations, `abl-*`) one option alone to B3; 10 seeded games
at one game at a time unless stated. All completed, with 0 unaccepted answers, 0 engine errors, 0 LLM requests and
0 hidden-information violations wherever audited. Engine-bound "active ms/decision" is the cleanest measure of
the engine path; games/h includes start-up and shutdown.

| Phase | Optimisation | Measured against | Active ms/decision | Games/h | CPU-s/game | Effect |
|---|---|---|---|---|---|---|
| P3 | reduced polling and waiting (monitor 0.25 s, grace 0.5 s, readiness 0.1 s, incremental outcome reading) | B0s → B1 | 63.2 → 61.2 | 29.3 → 31.2 | 284 → 277 | +6% |
| P4 | persistent server (no restart every 2 games, no database copy) | B1 → B2 | 61.2 → 58.7 | 31.2 → 33.4 | 277 → 242 | +7% |
| P5 | persistent spectator and bridges (keep-alive sessions; start-up 22 s → 4.8 s per game) | B2 → B3 | 58.7 → 55.5 | 33.4 → 43.8 | 242 → 158 | +31% |
| P6 | persistent HTTP connection per seat, alone | B3 → `abl-p6-b3-keepalive` | 55.5 → 56.1 | 43.8 → 43.2 | 158 → 163 | none |
| P6 | uncompressed engine callbacks (loopback), alone | B3 → `abl-p6-b3-nocompress` | 55.5 → 39.1 | 43.8 → 58.5 | 158 → 130 | +34% |
| P5 | one shared game copy per server event (patch 0005), alone | B3 → `abl-p5-b3-sharedviews` | 55.5 → 51.9 | 43.8 → 46.0 | 158 → 164 | +5% |
| P5/P6 | all three together | B3 → B4 | 55.5 → 27.5 | 43.8 → 77.7 | 158 → 112 | **+77%** |
| P8 | benchmark recording (no decision files, no raw logs) | B4 → B6\* | 27.5 → 24.6 | 77.7 → 85.6 | 112 → 101 | +10% |
| P5 | four bridge seats in one JVM | B4 → `p5-sharedbr-c4` (4 concurrent, 12 games) | 68.2 → 55.6 | 108.3 → 125.7 | 282 → 233 | +16%, −37% memory |
| P10 | smaller heaps | B4 → `p10-heaps-c4` (4 concurrent) | 68.2 → 67.2 | 108.3 → 108.6 | 282 → 279 | none |
| P10 | smaller heaps + serial GC | B4 → `p10-serial-c4` (4 concurrent) | 68.2 → 64.5 | 108.3 → 112.1 | 282 → 252 | +4%, −12% memory |
| P4 | stop a game at once when a seat hits its decision cap | sustained 100 at c4, same seeds | – | 123.2 → 165.5 | – | +34% on this batch |
| P2 | `app_version()` once per process (was `git status` per game) | – | – | – | – | removes a per-game cost seen once at 31.6 CPU-s/game |
| P9 | engine seeding, fixed seat order, deterministic hashes, ordered subtype sets | – | – | – | no measurable cost | reproducible deals (section 8) |

Why the three B4 options are worth more together than apart: compression and the per-view game copies both run
on the game thread for every view of every event. Removing either one leaves the other as the bottleneck; removing
both halves the engine time per decision. Keepalive alone does nothing measurable (loopback connections are
cheap) and stays because it costs nothing.

The last P4 row deserves a note. About 4% of games with these decks and agents end in a runaway loop: the
Generalist agent answers "yes" to XMage's repeated "Pay N times Multikicker {1}{W}?" prompt until it reaches the
3,000-decision cap (also seen once in B0, so it predates this work). The original runner then waited for the
10-minute stall watchdog with a worker idle. With `[perf] stop_on_seat_limit` the game ends at once as a timeout;
it is still counted as a failure. The agent behaviour itself is left alone (the brief preserves the existing
agents) and is listed as a next priority.

## 6. Parallel workers and the best concurrency (P10, B7)

**Heap, GC and bridge consolidation at 4 concurrent games** (12 games each, full recording, B4 base;
`results-p10-c4.md`):

| Variant | Games/h | CPU-s/game | MB per concurrent game | Failures | Hidden-info violations |
|---|---|---|---|---|---|
| B4 (heaps 3 GB / 1.5 GB / 4 × 1 GB, default G1) | 108.3 | 282 | 3,593 | 0 | 0 |
| smaller heaps (1 GB / 768 MB / 4 × 512 MB) | 108.6 | 279 | 3,530 | 0 | 0 |
| smaller heaps + serial GC | 112.1 (+4%) | 252 | 3,157 (−12%) | 0 | 0 |
| four bridge seats in one JVM | 125.7 (+16%) | 233 | 2,264 (−37%) | 0 | 0 |

Smaller heaps alone change nothing (the JVMs never used them). The serial collector stops six JVMs per game
from each running parallel GC threads. One bridge JVM instead of four saves three JVMs' worth of memory,
JIT and threads. B7 combines all three with benchmark recording.

**B7 concurrency sweep** (`bench-b7-c1`..`c6`; 10–12 games each, all completed):

| Config | Conc. | Games | Done | Fail % | Mean s | p95 s | Active ms/decision | Games/h | CPU-s/game | MB/conc. game | Games/h vs base | Engine errors | LLM requests |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B7 c1 | 1 | 10 | 10 | 0.0 | 36.2 | 54.0 | 24.5 | 86.4 | 83.1 | 2511.0 | 2.95x | 0 | 0 |
| B7 c2 | 2 | 12 | 12 | 0.0 | 48.2 | 71.0 | 31.3 | 121.3 | 115.1 | 2440.0 | 4.14x | 0 | 0 |
| B7 c3 | 3 | 12 | 12 | 0.0 | 60.4 | 83.1 | 40.0 | 134.0 | 153.0 | 2341.0 | 4.57x | 0 | 0 |
| B7 c4 | 4 | 12 | 12 | 0.0 | 76.2 | 113.3 | 51.4 | 136.3 | 197.6 | 2295.0 | 4.65x | 0 | 0 |
| B7 c6 | 6 | 12 | 12 | 0.0 | 110.7 | 159.3 | 75.7 | 130.2 | 267.1 | 2184.0 | 4.44x | 0 | 0 |
| B7 c4 sustained 100 | 4 | 100 | 96 | 4.0 | 68.0 | 124.9 | 42.3 | 123.2 | 129.6 | 2585.0 | 4.20x | 4 | 0 |
| B7 c4 sustained 100, stop on seat limit | 4 | 100 | 96 | 4.0 | 76.0 | 131.1 | 47.6 | 165.5 | 144.6 | 2605.0 | 5.65x | 0 | 0 |

Full columns: [`results-b7-sweep.md`](results-b7-sweep.md).

Throughput rises to 3–4 concurrent games and falls beyond. At 4 games the 8 physical cores are saturated
(mean machine use 60% of the 16 hardware threads over the batch, start-up and tail included; 75% for B4 at 4
games), and every role's CPU time per game rises about 2.4x from one game to four (shared cores, lower turbo
clocks). **Best concurrency on this machine: 4** (136 games/h); 3 is within 2% using 23%
less CPU per game, the better choice if the machine is also used for other work. Memory is not the limit:
2.2–2.5 GB per concurrent game, so 4 games use about 10 GB of 32.

Short batches understate higher concurrency slightly (each worker's start-up, about 5 s plus deck checks, is
spread over fewer games); the sustained 100-game batch (section 7) measures it over a realistic run.

## 7. Memory stability (P4)

Two sustained batches of 100 games at 4 concurrent games (`bench-b7-sustained-c4`, and
`bench-b7-sustained2-c4` with `stop_on_seat_limit`), memory sampled per role every second
(`scripts/perf_stability.py`, which compares the first and last fifth of the period when all four workers were
playing, from 2 minutes in):

| Role (4 of each, or 4 combined bridge JVMs) | First fifth (MB) | Last fifth (MB) | Change |
|---|---|---|---|
| servers | 4,040 | 4,022 | flat |
| spectators | 3,770 | 4,299 | +14% |
| bridge JVMs (four seats each) | 1,286 | 1,744 | +36% |
| Python | 160 | 220 | +60 MB |
| all processes | 9,278 | 10,255 | +10.5% |

(second batch; the first gave the same picture: servers flat, total +7%.) Speed did not degrade: active time per
decision was 51.2 ms over the first 25 games and 47.2 ms over the last 25. No failure was memory-related; peak
total memory 10.4 GB of 32 GB.

The servers, which carry the rules engine and the per-game copies, show no growth over 100 games. Spectators and
bridges grow by about 130 MB and 115 MB per process over 33 minutes. Both have fixed heap limits (768 MB and
2 GB), so this may be the heap settling at its working size rather than a leak; a batch of several thousand
games would tell. Until then, `[perf] session_max_games` (for example 500) replaces a worker's processes
periodically at a cost of about 5 s.

Servers, spectators and bridges live for the whole batch (`games_per_server = 1000`, persistent sessions). A
session is replaced after any failed game; `[perf] session_max_games` and `session_max_server_rss_mb` are
there as safety valves and were not needed.

## 8. Correctness (P11) and reproducibility (P9)

Checked on every benchmark run with `scripts/perf_audit.py` (results in each run's `audit.json`, columns in
the tables above):

* **Illegal decisions.** No illegal answer was ever accepted ("Unaccepted" 0 everywhere). "Refused answers"
  are answers the engine rejected and the agent then replaced with a legal one (invalid blocker declarations):
  2 per 10-game level in every level including B0, so they come from the agent, not the optimisations.
* **Engine errors.** Only stall-watchdog stops: the one B0 game and the 4 games of the first sustained batch,
  all the agent's multikicker loop (section 5). With `stop_on_seat_limit` those games end as timeouts instead.
  No other engine error in any run.
* **Hidden information.** `commander_lab.audit` replays each seat's observations against the spectator's
  all-hands snapshots: 0 violations in 176 audited games (every full-recording run: B0, B0s and its repeat,
  B1–B4, the three ablations, the P5/P10 variants, two determinism runs; plus the failed games of the
  sustained batches, which keep their logs in any mode).
* **LLM requests.** 0 in every run.
* **Same games.** Seeded games give the same deal, starting player and random events. Outcomes (winner,
  turns, elimination order) matched the seeded baseline in 59 of 60 game pairs; full decision paths in about
  half, which is exactly how often the seeded baseline matches a repeat of itself (5/10). The remaining
  differences come from XMage's random object ids (orders of lists keyed by id), not from the
  optimisations. Details and what was tried: [p9-reproducibility.md](p9-reproducibility.md).
* **Regression tests.** `pytest`: 138 passed (120 that existed before this work plus 18 new: recording modes, retention, configuration defaults, incremental outcome reading, client profile and image isolation, Java preference decoding, keep-alive connection, seeding flags, simulation mode), 5 deselected (need a built engine and are run by the benchmarks themselves).

## 9. Recording modes (P8)

`[perf] recording` chooses what a game keeps. Failed, timed-out and interrupted games always keep
everything, whatever the mode.

| Mode | Keeps | Disk per completed game (measured) | Engine cost |
|---|---|---|---|
| `full` (original) | everything: per-seat decision rows with observation, legal options, answer, rationale and next observation; privileged event logs; bridge logs; summary | 40.7 MB (`bench-b4-c1`) | baseline |
| `training` | decision rows without `next_observation`, rationale and plan; privileged event logs gzipped (kept for audits) | 13.3 MB (`p8-training-c1`, 5 games) | about the same as full (26.8 against 27.5 ms/decision) |
| `benchmark` | `game.json` (result, turns, eliminations, decision counts, runtime, errors, agent versions), events, agent stats, summary | 23 KB (`bench-b6x-c1`) | −10% engine time per decision against full (24.6 against 27.5 ms) |
| `minimal` | `game.json` and events only | 20 KB (`p8-minimal-c1`, 5 games) | within noise (27.5 ms/decision over 5 games) |

`buffered_recording = true` keeps each seat's decision file open instead of reopening it per decision. Failed,
timed-out and interrupted games keep everything (12–23 MB each), so with a 4% failure rate the average disk per
game in benchmark mode is about 0.8 MB. The hidden-information audit needs the privileged logs: it runs on
`full` and `training` games, and on failed games in any mode. The 5-game training and minimal runs are too short
for a games/h comparison (start-up dominates); their engine time per decision is within noise of the others.

## 10. Your XMage client and card images (P1)

Full write-up and the manual acceptance test: [p1-local-xmage.md](p1-local-xmage.md).

* Your installed client (1.4.63) cannot connect to Magicsim's server (1.4.61, the pinned mage-bench fork):
  XMage refuses mismatched client versions, and the serialised view classes differ between releases.
* Magicsim's own client (same build as its server) now uses **your image collection in place, read-only**:
  engine patch 0002 adds a read-only fallback folder to the image cache; downloads, temp files and the
  client's start-up clean-up (which deletes files it thinks are broken) stay in a private folder
  (`data\xmage-client`). Your client preferences are copied once into a private store, so the lab can no
  longer overwrite your saved server, port or user name. Nothing in your XMage install or image folder is
  written. Every card of the four benchmark decks has an image at the exact printing the engine uses.
* `.\lab.cmd xmage` reports what was found (read-only).

**Checked on 14 Dec 2026 with your real collection:** a snapshot of your image folder (96,502 files,
18.44 GB: names, sizes and modification times) before and after a real `.\lab.cmd play --deck eowyn` session.
The lab's client started, connected to the lab server (window title "XMage Client: 1.4.61-V1 … Server:
1.4.61-V1") with the read-only fallback active, and ran its start-up image clean-up. After closing: **all 96,502
entries identical**, nothing added or removed; the private image folder holds only the 13 MB of symbols and
default images copied once. Whether card art renders in a game was not checked by eye: that is step 2 of the
manual acceptance test in [p1-local-xmage.md](p1-local-xmage.md), which needs you (about 10 minutes).

## 11. Two operating modes: commands (P13)

Both modes run the same agents through the same observation and decision contracts.

**Interactive mode** (XMage client with your card images, local server, normal pacing, full recording):

```powershell
.\lab.cmd play --deck eowyn --name Joe
```

You play Eowyn's deck against three heuristic (Generalist) opponents from the benchmark pod; pick other
opponents with `--opponents kinnan,pantlaza,eowyn`. Claude opponents (your subscription, through
`claude -p`):

```powershell
.\lab.cmd play --config configs\human-vs-3-claude.toml
```

**Simulation mode** (genuine XMage rules, no client, no images, no LLM, persistent parallel workers,
benchmark recording, 4 concurrent games):

```powershell
.\lab.cmd sim --config configs\simulation.toml --games 1000
```

Change the seats in `configs\simulation.toml` for your experiment; `--concurrency`, `--seed` and
`recording` as needed. `lab sim` refuses LLM seats unless `--yes-llm` is given.

## 12. Capacity planning (P14)

From the measured sustained rate: **165.5 completed games per hour** at 4 concurrent games on this machine
(`bench-b7-sustained2-c4`: 100 games over 34.8 minutes, failures counted), with these decks and agents. It is a
measured batch rate, not single-game latency multiplied by workers. Games of other decks will differ: longer
games, slower rate.

| Games | Time on this machine | Disk, benchmark recording (about 0.8 MB/game with failures kept) | Disk, training recording (13.3 MB/game) | Disk, full recording (40.7 MB/game) |
|---|---|---|---|---|
| 100 | 36 minutes | 80 MB | 1.3 GB | 4.1 GB |
| 1,000 | 6.0 hours | 0.8 GB | 13 GB | 41 GB |
| 10,000 | 2.5 days | 8 GB | 133 GB | 407 GB |
| 100,000 | 25 days | 80 GB | 1.3 TB | 4.1 TB |
| 1,000,000 | 252 days (8.3 months) | 0.8 TB | 13 TB | 41 TB |

Machines are independent (each runs its own workers), so N similar machines divide the time by N. Training
data would take about the same time per game as benchmark recording (the engine dominates).

**Recommended configurations**

| Purpose | Command | Notes |
|---|---|---|
| Small diagnostic test | `.\lab.cmd sim --config configs\perf\b4-communication.toml --games 10` | full recording, one game at a time (~8 minutes), audit-ready: `.\lab.cmd audit runs\<run id>` |
| Overnight experiment | `.\lab.cmd sim --config configs\simulation.toml --games 1600` | about 10 hours at 4 concurrent games, benchmark recording, ~1.3 GB |
| Large evolutionary tournament | `.\lab.cmd sim --config configs\simulation.toml --games 10000` per machine | about 2.5 days per 10,000 games per machine; give each machine its own `--seed` |
| Neural-network training data | `simulation.toml` with `recording = "training"` | 13.3 MB/game: 100,000 games need 1.3 TB; decision rows are what `lab export` reads |

## 13. Reproducing every number

From the repository root in PowerShell, after `.\scripts\setup.ps1` (applies the six engine patches and
rebuilds the patched modules). Each command writes `runs\<run id>\perf.json`; nothing here uses an LLM.

The P12 matrix, its audit and table (about 2 hours):

```powershell
.venv\Scripts\python scripts\run_benchmark_matrix.py --games 10 --concurrency 1 --seed 2026 --prefix bench --only "B0,B0s,B1,B2,B3,B4,B6*,B7"
```

```powershell
.venv\Scripts\python scripts\perf_audit.py --reference runs\bench-b0s-c1 runs\bench-b0-c1 runs\bench-b1-c1 runs\bench-b2-c1 runs\bench-b3-c1 runs\bench-b4-c1
```

```powershell
.venv\Scripts\python scripts\run_benchmark_matrix.py --table-only --prefix bench --only "B0,B0s,B1,B2,B3,B4,B6*,B7"
```

The B7 concurrency sweep (repeat with 2, 3, 4 and 6):

```powershell
.venv\Scripts\python scripts\run_benchmark_matrix.py --games 12 --concurrency 4 --prefix bench --only B7
```

The sustained batch and its memory stability:

```powershell
.venv\Scripts\python scripts\perf_bench.py --config configs\perf\b7-parallel.toml --games 100 --concurrency 4 --seed 2026 --run-id bench-b7-sustained-c4 --label "B7 c4 sustained 100"
```

```powershell
.venv\Scripts\python scripts\perf_stability.py runs\bench-b7-sustained-c4
```

Any single configuration (the files in `configs\perf\` are commented):

```powershell
.venv\Scripts\python scripts\perf_bench.py --config configs\perf\p5-shared-bridge.toml --games 12 --concurrency 4 --seed 2026 --run-id p5-sharedbr-c4 --label "p5-sharedbr c4"
```

Comparing two games decision by decision, and profiling:

```powershell
.venv\Scripts\python scripts\compare_games.py runs\<run a>\<game id> runs\<run b>\<game id>
```

```powershell
.venv\Scripts\python scripts\profile_jfr.py --help
```

## 14. Known limitations

* **No direct headless integration (B5, B6).** Investigated and documented, not built: it is a change to the
  engine fork larger than the rest of this work, and needs your go-ahead ([P7](p7-direct-integration.md)).
* **The spectator still renders hidden Swing panels.** It costs 16 CPU-s per game in B7 at one game at a time
  (a fifth of the total). Its event log reads state from those panels, so removing the rendering needs care.
* **Exact replay holds for about half the seeded games**; outcomes almost always repeat (P9).
* **Bracket 2 precons only.** The brief asks for cEDH decks too "where their strategic agents are ready";
  they are not yet (CCA-001 has not started).
* **Your own 1.4.63 client cannot be used** against the 1.4.61 engine; Magicsim's client uses your images.
* **One machine.** The best concurrency (4) is for this 8-core machine; on another, rerun the sweep.
* Short batches (10–12 games) carry noise of a few per cent; differences below about 5% between
  configurations should not be read as real.

## 15. Recommended next priorities

1. **Fix the Generalist's multikicker loop** (agent owners): it answers "yes" to every repeated "Pay N times
   Multikicker?" prompt until the 3,000-decision cap; about 4% of games with these decks are lost to it. A
   bounded answer (pay what it can afford) would recover them. Left alone here because the brief preserves
   the existing agents.
2. **Direct integration, smallest version** ([P7](p7-direct-integration.md) route B): the bridge's existing
   decision code on an in-process callback channel inside the server JVM, proven equivalent on seeded
   games. Removes the bridge JVM and a network hop per decision.
3. **A headless spectator**: table creation and game-end signal without Swing rendering, or a server-side
   recorder; about a fifth of B7's CPU.
4. **Deterministic object ids** for exact replay of every seeded game (P9), if exact replay matters for
   datasets.
5. **cEDH benchmark pod** once its agents exist, to check the throughput numbers on faster, more complex
   games.
6. Rerun the B7 sweep on any new machine before large experiments.
