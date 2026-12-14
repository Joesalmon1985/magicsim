# Architecture

Status: M0 decision, 13 Dec 2026. Evidence: [research/xmage-magebench.md](research/xmage-magebench.md), [research/forge-alternatives.md](research/forge-alternatives.md), [research/claude-auth.md](research/claude-auth.md).

## Decision

**Rules engine: XMage, using the Mage-bench fork pinned at commit `cbc30e40`.** Both are MIT-licensed.

Mage-bench is a nearly-stock XMage (1.4.61 base). Its server changes are limited to logging and a monotonic `game_seq` counter. On top of XMage it adds two things we reuse unchanged:

- **Bridge** (`Mage.Client.Bridge`): a headless XMage client, one JVM per seat. It joins a table like any player and exposes the seat's pending decision over local HTTP JSON-RPC (MCP tools such as `pass_priority`, `choose_action` and `get_game_state`). It sends only what that seat may see: its own hand, and opponents' hand sizes only.
- **Spectator** (`Mage.Client.Observer`): creates the Commander table, with any mix of server-side native AI seats and reserved human-type seats. It writes a privileged event log (`server_game_events.jsonl`, with all hands visible) for auditing.

**Forge was not chosen.** No Forge route offers both "human in the GUI plus independent agent seats" and structured recording in one integration. The Forge MCP bridge is click-level, tested only with 2-player Constructed, and needs its own JVM per seat. High-throughput Forge play needs a separate in-process `PlayerController` integration. Forge's native AI is stronger, so it stays a candidate baseline for Stage 5. One engine only, for now.

**Our code** (`commander_lab`, Python, Windows-native) replaces Mage-bench's Linux/macOS Python orchestrator. That orchestrator assumes `flock`, xvfb and OpenAI-style API keys, and is built for leaderboard runs. Ours does the following:

- launches the server, spectator and seat bridges
- runs a seat controller per automated seat behind one `Player` interface
- implements the deterministic decision layer
- implements the Claude Code provider
- records every decision in our own versioned schema
- runs batches of simulations
- writes reports and training exports

Mage-bench's Java side is used as-is. Its Python is read for reference, not imported.

## Component view

```
Windows PC
├── XMage server (fork, JVM, port 17171)            ← authoritative rules: stack, priority,
│                                                     triggers, combat, Commander rules, SBA
├── Spectator (fork, JVM)  creates the table; privileged log → runs/<game>/privileged/
├── Seat bridge × N (fork, JVM each, 127.0.0.1:190xx/mcp)   seat-visible state only
│     └── SeatController (commander_lab, one thread per seat)
│           ├── DeterministicLayer  auto-resolves forced choices (source = "deterministic")
│           ├── Player implementation
│           │     ├── LLMPlayer → ClaudeCodeProvider (`claude -p`, one session per seat)
│           │     ├── RandomLegalPlayer / HeuristicPlayer (tests, filler, data)
│           │     └── NeuralNetworkPlayer (Stage 3, same interface)
│           └── DecisionRecorder → runs/<game>/decisions/<seat>.jsonl
├── Native AI seats: XMage COMPUTER_MAD, inside the server (NativeEngineAIPlayer)
└── Human seat: the stock XMage Swing client (fork build) joins a reserved seat
```

## Answers to the brief's investigation questions

| Question | Answer | Evidence |
|---|---|---|
| Can a human on the XMage GUI play with three agents? | Yes, by protocol. The spectator reserves human-type seats, and any client, the Swing GUI included, can join an empty one. Not yet demonstrated; M4 proves it. | `ObserverMageFrame.createGameTable`, `AiPuppeteerConfig` (`bridge` type reserves a HUMAN slot) |
| Independent LLM seats in one Commander game? | Yes. Mage-bench runs 4-pilot "Commander Free For All". Each seat is its own JVM bridge and its own session. | `configs/round-robin-commander.json` |
| Enough structured state and legal actions for ML? | Yes. JSON board, `choices[]` with ids, typed `response_type` (select, boolean, index, amount, pile, multi_amount), min/max, required/can_cancel, combat batch syntax and mana plans. | `website/src/data/mcp-tools.json5` |
| Reuse recording and replay? | Partly. The spectator's privileged event log is reused for auditing. Mage-bench's per-decision log is LLM-oriented, so we write our own seat-visible decision records. The replay/export viewer is tied to their website and is not reused in the MVP. | `doc/logging.md`, `export_game.py` |
| High-throughput local simulation? | Yes for native-AI seats (server-side, no bridge). Bridge seats cost one JVM each, about 0.5-1.5 GB. Stage 5 at thousands of games will want an in-process player in the server; noted as a later engine extension. | `game_processes.py` heap settings |
| Is Forge materially easier? | No (see above). | forge-alternatives.md |

## Player interface

One interface serves every automated seat. Bridge seats call it once per pending engine decision.

```python
class Player(Protocol):
    def decide(self, request: DecisionRequest) -> Decision: ...
    def on_game_start(self, info: SeatInfo) -> None: ...
    def on_game_end(self, result: GameResult) -> None: ...
```

- **`DecisionRequest`** holds:
  - the seat-visible `observation` (board, hand, stack, combat, the `context` string with turn and step)
  - the `decision_type` (the XMage callback, such as `GAME_SELECT`, `GAME_TARGET` or `GAME_PLAY_MANA`)
  - the `response_type`
  - the `legal` spec: the `choices`, numeric bounds, piles, whether the choice is required or can be cancelled, and the combat attackers and blockers available
  - the engine `message`
- **`Decision`** is structured. Its fields mirror `choose_action`: `choice`, `amount`, `amounts`, `pile`, `text`, `attackers`, `blockers`, `mana_plan`. A pass is its own decision kind. Each decision also carries `source`, `rationale`, `model`, `latency_ms` and `usage`.
- **Validation:** every decision is checked against the legal spec before it is sent.
  - On an invalid answer the LLM player gets one corrective retry. After that a conservative fallback applies: pass if that is legal, otherwise the first legal option.
  - Every invalid attempt and every fallback is logged.
  - The engine still has the final word on legality.
- **Native AI and human seats** do not go through the interface. The server and the Swing client control them. Their actions are recorded from the game log; per-decision records for them are a known MVP gap (see Limitations).

## Programmatic agents

Two LLM-free agents implement the player interface:

- **GCA-001**, the Generalist Combat Agent (`commander_lab/agents/generalist/`, seat type `generalist`): specialists scored by a deterministic arbiter; frozen at commit `9797b3b`. See [agents/generalist-v1.md](agents/generalist-v1.md).
- **CCA-001**, the Competitive Commander Agent (`commander_lab/agents/competitive/`, seat type `competitive`): GCA-001 plus cEDH specialists, card advisers, a combination catalogue and exact mana planning. See [agents/competitive-v1.md](agents/competitive-v1.md).

An `inert` seat (`commander_lab/players/inert.py`) never acts; it is the opponent in goldfish runs.

## Deterministic decision layer

A request is auto-resolved, with source `deterministic`, only when it is provably forced:

- there is exactly one legal option and no cancel or pass alternative
- the decision is an acknowledgement with no alternatives
- numeric bounds have min equal to max

Everything else goes to the player, including "only one playable spell" (casting versus holding is strategic) and attacker or blocker choices.

The bridge already auto-passes priority when the seat has no playable action, and auto-taps simple lands. Those happen inside the Java bridge and are counted from its log as source `bridge_auto`. They are never attributed to the LLM.

## Claude provider

The provider shells out to `claude -p` (see [research/claude-auth.md](research/claude-auth.md)):

```
claude -p --model haiku --session-id <uuid per seat per game> --system-prompt <seat prompt>
       --tools "" --strict-mcp-config --setting-sources "" --output-format json
       --json-schema <decision schema>
```

- **First call:** the deck summary and commander strategy go in once. Later calls `--resume` the same session and send only the new observation delta and the legal spec.
- **Session size:** a session is reset with a fresh summary once it passes a configurable turn or size budget.
- **Environment:** the child process environment has `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_BASE_URL` removed. Billed providers stay off unless `allow_billed_inference = true` is set explicitly.
- **Errors:** responses are classified as `ok`, `rate_limited`, `auth`, `invalid` or `timeout`. On a usage limit or auth error the game **pauses**: the seat stops answering and the runner records the pause. It never switches provider.
- **Seat isolation:** each seat's prompt is built only from its own `DecisionRequest`. There is no shared state between seats, and session ids are distinct.

## Recording

- **Schema:** `commander-lab/decision/v1` (see [DATA_SCHEMA.md](DATA_SCHEMA.md)).
- **Layout:** one directory per game: `runs/<run>/<game_id>/`
  - `game.json`: metadata, decks, seats, engine and app versions, seed, outcome, elimination order, errors
  - `decisions/<seat>.jsonl`: seat-visible only
  - `privileged/`: spectator log, server and bridge logs. Never read by players or exports.
  - `summary.md`
- **Training export:** produces `observation`, `legal`, `decision` and `outcome` rows from the seat-visible records only. Rows with source `llm:claude*` are excluded unless `--include-restricted` is passed (owner's decision, 13 Dec 2026).

## Limitations accepted for the MVP

1. **Native AI decisions** (COMPUTER_MAD) are not visible as decision points. Native-AI games give outcomes, action logs and privileged snapshots, but no per-decision records. A server-side hook is a Stage 2 task.
2. **Human decisions** made in the Swing client are not captured as decision records. Their actions appear in the game log.
3. **Seeds:** XMage has no exposed global RNG seed. Runs record a run seed that drives our own choices: seating rotation, random players and deck order. Engine shuffles are not reproducible.
4. **Each bridge seat** is a JVM: start-up is about 30-60 s and memory about 1 GB. This is fine for the MVP but not for Stage 5 volume.
