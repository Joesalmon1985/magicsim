# MVP 1 evaluation report

13 December 2026. Covers milestones M0–M6 of [SPEC.md](SPEC.md). Every number below comes from a run or test that actually executed on the development PC. Anything not executed is listed as not verified.

## Summary

The lab works end to end on the real rules engine, without Claude:

- XMage runs four-player Commander games headless.
- Every AI seat decides from its own seat-visible view, through one Player interface.
- Every decision is validated and recorded.
- Batches run in parallel, and reports and training exports come out of the recordings.
- An automated audit found no hidden-information leaks.

Three things are not yet verified, and they are why `v0.1.0-mvp` is **not tagged**:

1. **Real Claude play (A5 strategic quality, A7 live).** The Claude provider is built and unit-tested, but the standalone Claude Code CLI on this PC is logged out (`claude auth status` shows `loggedIn: false`). No live call has been made, so there is no measured latency, token use or play quality yet.
2. **You playing through the GUI (A4).** The client opens and auto-connects as your seat, and the table waits for you. Joining and playing a game is the [manual acceptance test](MANUAL_ACCEPTANCE.md).
3. **Setup on a clean machine.** `scripts/setup.ps1` ran successfully here, but it skipped steps that were already done.

## What was run

| Run | Seats | Games | Result |
|---|---|---|---|
| `m1-smoke` | 4 × XMage native AI | 1 | Completed, 48 turns, 447 s |
| `dev-bridge1` | 2 heuristic, 2 random-legal (bridge seats) | 1 | Completed, 46 turns, 432 s; 1,268 decisions recorded, 0 rejected |
| `dev-mockllm1` | 4 LLM-pipeline seats with a mock model | 1 | Completed, 43 turns, 313 s; 1,134 decisions, 331 model calls, 1 fallback |
| `m5-native20b` | 4 × native AI, seats rotated, 3 games at a time | 20 | 19 completed, 1 timed out (server ran out of memory) |
| `m5-bridge4`, `m5-bridge4b`, `m5-bridge6`, `m5-bridge6b` | 2 heuristic, 2 random-legal | 4, 4, 6, 1 | Debugging runs: they exposed the loop, optional-target, huge-X, log-reading and database problems below. Each was fixed before the next run |
| `m5-bridge6c` | 2 heuristic, 2 random-legal, 2 at a time | 6 | **6 of 6 completed**, 28–72 turns; 7,712 decisions recorded and audited, 0 leaks, 0 loop interventions needed; heuristic seats won 5 of 6. Report: [examples/m5-bridge6-report.md](../examples/m5-bridge6-report.md) |

The batch report is [examples/m5-native20-report.md](../examples/m5-native20-report.md). In summary:

- Mean game length was 42.4 turns and 351 s.
- The four precon commanders won 16–32% of games each. With 19 games the intervals are far too wide to rank decks.
- Seat-position win rates were 16–32%, also within noise.

### Hidden-information audit

`lab audit` compares every LLM prompt and every recorded observation with the engine's own all-hands snapshots. It flags any opponent hand card that had not yet been seen in public.

| Game | Prompts checked | Observations checked | Engine snapshots | Leaks |
|---|---|---|---|---|
| `dev-mockllm1` | 331 | 1,134 | 695 | 0 |
| `dev-bridge1` | 0 | 1,268 | 685 | 0 |
| `m5-bridge6c` (6 games) | 0 | 7,712 | 4,625 | 0 |

Tests plant a leak in a prompt and in an observation. The audit catches both.

### Training export

`lab export runs/m5-bridge6c` kept 3,176 of 7,712 decisions. The other 4,536 were made by the deterministic layer, which `--include-deterministic` would add. A 40-row sample and the manifest are in [examples/dataset-sample/](../examples/dataset-sample/).

### Efficiency (mock-LLM game)

- The deterministic layer resolved 803 of 1,134 decisions (71%) with no model call. These are only cases with no strategic content: a single forced option, a fixed amount, or priority with nothing playable.
- The remaining 331 decisions went to the model.
- The mock's choices are random, so this split will differ with Claude, which will often use the standing "pass until my turn" preference.

### Tests

- `pytest -q`: 80 passed (unit and mocked: decisions, deterministic layer, players, Claude provider arguments and environment, seat controller loop, audit, deck parsing, reports, export).
- `pytest -q -m engine`: 5 passed in 145 s (deck validation against the built engine).

## Problems found and fixed during M5

| Problem | Effect | Fix |
|---|---|---|
| XMage clients share server, port and user settings in the Windows registry and re-read them on reconnect | Spectators of parallel games logged into each other's servers, so the first batch stalled | Spectators run with private in-memory preferences (`engine-tools/MemoryPreferencesFactory`) |
| A server reused for three native-AI games ran out of its 2 GB heap | One game hung until its 45-minute limit | 3 GB heap, the server exits on out-of-memory, the runner fails the game straight away, and servers are recycled every 2 games |
| Bridges started one by one, each waiting for the previous | Slow table fill | All bridges start together and join the table by id |
| The bridge silently auto-answers every question once a seat passes 25 interactions in one turn | Some decisions never reached the player (27 and 31 such auto-answers in the first two bridge games); in a long Commander turn this would bypass Claude | Limit raised to 500. Our seat controller has its own loop guard instead |
| A card asks "end the selection?" where "no" means *continue* (Slaughter the Strong in the Abzan precon), and the bridge's guard kept answering "no" | Two bridge games looped forever | Loop guard: the same question in the same state, answered the same way 8 times in a turn, gets the other answer once (never applied to priority passes). A stall watchdog fails any game with no new turn for 10 minutes |
| Optional targets ("up to one") were treated as forced | The deterministic layer kept re-picking the only creature, toggling it on and off | Index choices the engine marks optional can be declined; only truly forced ones are auto-picked |
| The engine offers X up to 2,147,483,647; the random player chose X = 949,223,458 | XMage hung trying to pay it | Validation rejects X over 1,000 (with a corrective message to LLM seats); prompts say "no fixed limit, choose what your mana can pay"; random and heuristic players choose small X |
| Logs were read while another process was writing them | One game crashed on a half-written line | The reader skips incomplete lines |
| All servers and deck checks shared one H2 card database file (XMage's AUTO_SERVER mode), and servers are force-stopped | The card database was corrupted after many runs, so servers could not start | Each server runs in its own folder with a private copy of the card database, deleted when it stops. The corrupt file was kept aside and the database rebuilt (91,458 cards). The spectator and bridge clients still share their own small client databases, a known risk |

## Limitations (accepted for the MVP)

- Native-AI and human decisions are not decision points. XMage drives those seats internally, so only bridge seats (LLM, heuristic, random) produce training rows. Outcomes and the public game log are recorded for every seat.
- Engine shuffles are not seeded. Per-game seeds drive our players, not XMage's library order, so games are not exactly reproducible.
- Each bridge seat is one JVM (about 1 GB). Four LLM seats plus a server and a spectator is roughly 7–8 GB of RAM per game.
- Native AI is CPU-heavy. Three parallel native games saturated all 16 cores.
- Claude-made decisions are recorded but excluded from training exports by default (`--include-restricted` overrides). See [research/claude-auth.md](research/claude-auth.md).

## What you need to do next

1. Log Claude Code in: run `claude`, use `/login`, then exit. `.\lab.cmd doctor` should then show `login : logged in`.
2. Say go for the agreed live smoke test: at most about 3 short Haiku games (for example `one-claude-three-native.toml`). That verifies A5 and A7 and gives the first real latency and token figures.
3. Play the [manual acceptance test](MANUAL_ACCEPTANCE.md), using `configs/human-vs-3-mock.toml` first if you want to try the GUI without using your subscription.
4. Add your decklists (Licia, Morcant, The Ur-Dragon, Oloro) when you are ready. Run `lab deck check` on each.

## Roadmap after MVP 1

- Live Claude evaluation: play quality against native AI, cost per game, and tuning of observations and the deterministic layer from real transcripts.
- Record native-AI decisions by having a bridge-hosted XMage AI choose through the same decision interface. That gives training rows from cheap games.
- Seeded engine shuffles, for exact replays.
- A lighter bridge (several seats per JVM) to cut memory per game.
- Show yes/no button labels to players (the bridge currently passes only the question text, so a question like "Creature selection" does not say what yes and no mean). This needs a small patch to the bridge.
- First learned policy (imitation from heuristic and native rows) plugged in as the `NeuralNetwork` player type.
