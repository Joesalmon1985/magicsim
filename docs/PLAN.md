# Implementation plan

Milestones follow [SPEC.md](SPEC.md) §14. Architecture is in [ARCHITECTURE.md](ARCHITECTURE.md).

| Milestone | Work | Done when |
|---|---|---|
| M0 | Research, architecture, checklist, plan | These docs are committed and pushed |
| M1 | `scripts/setup.ps1`: JDK 21, Maven, fork at pinned commit, build. `commander_lab` launcher starts the server and spectator. Deck import and validation through XMage's own Commander validator. Run a 4 × COMPUTER_MAD Commander game to completion with logs. | One native-AI Commander game completes on this PC with `game.json` and the logs written |
| M2 | Bridge client (stdlib HTTP JSON-RPC), `DecisionRequest` / `Decision`, validation, deterministic layer, `RandomLegalPlayer`, `ClaudeCodeProvider` with mocked tests. One live Haiku smoke call. | Mock suite green. A live call returns a valid decision. |
| M3 | Four bridge seats in one Commander game (random players first, then LLM). Session-independence and hidden-information tests. Efficiency counters. | A 4-seat bridge game completes. Isolation tests pass. |
| M4 | Human mode: three bridge seats plus one reserved human seat. Swing client launched pre-pointed at the local server. Manual acceptance test written. | The owner can join and play. Their test checklist is in docs. |
| M5 | `lab sim` batch runner (rotation, limits, interruption, recovery), `lab report`, `lab export`. At least 20 native-AI games. A small LLM smoke run (at most about 3 short games, Haiku). | Reports and an example dataset are committed |
| M6 | README and operating guide, full test run, evaluation report, tag `v0.1.0-mvp` if the criteria are met | Pushed |

**Owner limits for this cycle:**

- At most about 3 short live Haiku games.
- No paid API use.
- The repository is public, so nothing secret is ever committed.
