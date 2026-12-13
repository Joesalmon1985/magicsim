# MVP requirements checklist

Status keys:

- **Outstanding**: not built yet.
- **Implemented**: code exists but nothing has exercised it end to end.
- **Auto-verified**: an automated test or a recorded run exercised it. The evidence column says which.
- **Manually verified**: the owner confirmed it by hand.
- **Blocked**: cannot proceed; the note says why.

The source is [SPEC.md](SPEC.md) §15. Updated 13 Dec 2026 (M6).

| # | Acceptance criterion | Status | Evidence / notes |
|---|---|---|---|
| A1 | Engine runs normal four-player Commander games | Auto-verified | XMage (mage-bench fork), Commander Free For All, strict Commander deck rules. Runs: `m1-smoke` (4 native AI, 48 turns), `dev-bridge1` (4 bridge seats, 46 turns), `dev-mockllm1` (4 LLM-pipeline seats, 43 turns), `m5-native20b` (20 games, 19 completed), `m5-bridge6c` (6 of 6 completed). See [MVP_REPORT.md](MVP_REPORT.md) |
| A2 | Owner can import their own Commander decklists | Auto-verified | `lab deck check`: text formats and `.dck`, checked with XMage's own validator. `pytest -m engine` passes 5 tests against the built engine. Your own decks (Licia, Morcant, The Ur-Dragon, Oloro) are not added yet, by design |
| A3 | One human plus three independent LLM opponents can be configured | Auto-verified (set-up only) | `lab play --config configs/human-vs-3-mock.toml` ran: the server started, the XMage client auto-connected as the human, and three LLM seats joined the table. The game itself needs the manual test |
| A4 | Owner can play through a graphical Magic client | Implemented, awaiting manual test | Stock XMage Swing client, auto-connected. Joining the table and playing a game is [MANUAL_ACCEPTANCE.md](MANUAL_ACCEPTANCE.md) |
| A5 | LLM opponents make legal strategic decisions | Partly verified | Legality: the engine is the only authority, every answer is validated against the listed options, engine rejections fall back. *Real Claude*: smoke game 1 (13 Dec 2026, `examples/smoke-claude1-report.md`): one Haiku seat played a full 44-turn game against three XMage native AIs and won; 78 Claude decisions, 299 deterministic, 1 fallback, 0 hidden-information violations in the audit. One game is not evidence of strategic quality |
| A6 | AI opponents cannot see hidden information | Auto-verified | Observations come only from each seat's own bridge. `lab audit` cross-checks every prompt and observation against the engine's all-hands snapshots: `dev-mockllm1` gave 331 prompts, 1134 observations and 0 leaks; `dev-bridge1` gave 1268 observations and 0 leaks; `m5-bridge6c` gave 7712 observations and 0 leaks. Tests show the audit catches planted leaks, and two LLM seats sharing one provider never see each other's hand |
| A7 | Subscription Claude inference available, or its absence documented | Verified live (2 games) | `claude -p` on the owner's Claude subscription login (`claude auth status`: claude.ai), API-key variables stripped, pause on usage limit or auth failure, no paid fallback. Model pinned to `claude-haiku-4-5` with thinking off (`MAX_THINKING_TOKENS=0`): on a recorded game prompt this cut output from 2,698 to 628 tokens (single measurement). Smoke game 1 ran with thinking still on: 73,963 output tokens over 78 decisions, median 592, median latency 9.9 s. Smoke game 2 (thinking off, `examples/smoke-claude2-report.md`): completed in 40 turns (won by a native AI), 151 Claude decisions, 41,219 output tokens, median 224 per decision, median latency 7.5 s, audit clean |
| A8 | Automated headless games run | Auto-verified | `lab sim` with seat rotation, seeds, concurrency (one server per worker), limits, interruption and failed-game recovery. Batches `m5-native20b` and `m5-bridge6c`. A stall watchdog, a loop guard and server recycling were added after earlier batches exposed engine loops and memory exhaustion |
| A9 | Meaningful decisions captured as structured training data | Auto-verified | `decisions/seatN.jsonl` (schema `commander-lab/decision/v1`) for every AI seat driven through the Player interface. `lab export` produced 3176 training rows from `m5-bridge6c` (sample in `examples/dataset-sample/`). Native-AI and human decisions are not decision points in the MVP (see limits) |
| A10 | Game results and performance statistics available | Auto-verified | `lab report`: win rates with Wilson intervals, by seat and commander; turns; duration; decision sources; LLM tokens and latency where measured. Missing telemetry is shown as not measured, never estimated |
| A11 | Installation and operating instructions documented | Done | [README.md](../README.md) and `scripts/setup.ps1`. The script was re-run on this PC, skipping completed steps; it has not been run on a clean machine |
| A12 | Automated tests run and results reported | Auto-verified | 80 unit and mocked tests pass (`pytest -q`); 5 engine tests pass (`pytest -m engine`). See [MVP_REPORT.md](MVP_REPORT.md) |
| A13 | All work committed and pushed | Done | github.com/Joesalmon1985/magicsim, `main` |

## Supporting requirements

| Area | Requirement | Status |
|---|---|---|
| Deck validation | Card recognition, size, commander, colour identity, singleton, legality, engine availability | Auto-verified (engine validator plus local checks) |
| Efficiency | Deterministic layer, logged and separable from LLM decisions | Auto-verified: it resolved 803 of 1134 decisions in the mock-LLM game, all tagged `source: deterministic` |
| Efficiency | Incremental observations and persistent per-seat sessions | Implemented and unit-tested (unchanged board reused, one session per seat rotated after 30 decisions). Not yet measured with real Claude |
| Efficiency | Measured LLM share and latency per game | Implemented (`game.json` telemetry); real values await the live smoke test |
| Player interface | Human, native AI, LLM, random legal, heuristic; neural network fits | Auto-verified for native, random, heuristic and LLM (mock); human set-up verified; neural network is an interface slot only |
| Recording | Per-decision schema v1 and game metadata | Auto-verified |
| Recording | Strict split between privileged and visible data | Auto-verified (`lab audit`, tests) |
| Recording | Claude-sourced rows excluded from training export by default | Auto-verified (tests; `--include-restricted` to override) |
| Simulation | Seat rotation, limits, interruption, failed-game recovery | Rotation and limits auto-verified in the batch; interruption covered by a unit test of the stop event (Ctrl+C on a live run not yet exercised); failed-game recovery exercised: in `m5-bridge6` one game stalled and one crashed, both were recorded as failed, their servers were replaced and the batch carried on |
| Billing safety | No API key passed to children; pause on limit; billed opt-in only | Unit-tested; `lab sim` needs `--yes-llm`; play and sim refuse to start Claude seats when not logged in |
