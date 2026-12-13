# MVP requirements checklist

Status keys:

- **Outstanding**: not built yet.
- **Implemented**: code exists.
- **Auto-verified**: an automated test or run exercised it.
- **Manually verified**: the owner or the lead confirmed it by hand.
- **Blocked**: cannot proceed; the note says why.

Updated at each milestone. The source is [SPEC.md](SPEC.md) §15.

| # | Acceptance criterion | Status | Evidence / notes |
|---|---|---|---|
| A1 | Engine runs normal four-player Commander games | Outstanding | M1 |
| A2 | Owner can import their own Commander decklists | Outstanding | M1: `lab deck check` |
| A3 | One human plus three independent LLM opponents can be configured | Outstanding | M4 |
| A4 | Owner can play through a graphical Magic client | Outstanding | M4: manual acceptance test |
| A5 | LLM opponents make legal strategic decisions | Outstanding | M2 and M3 |
| A6 | AI opponents cannot see hidden information | Outstanding | M3: isolation tests |
| A7 | Subscription Claude inference available, or its absence documented | Outstanding | M2: `claude -p` provider |
| A8 | Automated headless games run | Outstanding | M5 |
| A9 | Meaningful decisions captured as structured training data | Outstanding | M5 |
| A10 | Game results and performance statistics available | Outstanding | M5: `lab report` |
| A11 | Installation and operating instructions documented | Outstanding | M6 |
| A12 | Automated tests run and results reported | Outstanding | M6 |
| A13 | All work committed and pushed | Outstanding | M6 |

## Supporting requirements

| Area | Requirement | Status |
|---|---|---|
| Deck validation | Card recognition, size, commander, colour identity, singleton, legality, engine availability | Outstanding |
| Efficiency | Deterministic layer, logged and separable from LLM decisions | Outstanding |
| Efficiency | Incremental observations and persistent per-seat sessions | Outstanding |
| Efficiency | Measured LLM share and latency per game | Outstanding |
| Player interface | Human, native AI, LLM, random legal; neural network fits | Outstanding |
| Recording | Per-decision schema v1 and game metadata | Outstanding |
| Recording | Strict split between privileged and visible data | Outstanding |
| Recording | Claude-sourced rows excluded from training export by default | Outstanding |
| Simulation | Seat rotation, limits, interruption, failed-game recovery | Outstanding |
| Billing safety | No API key passed to children; pause on limit; billed opt-in only | Outstanding |
