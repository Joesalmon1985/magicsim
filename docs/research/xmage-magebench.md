# XMage + Mage-bench feasibility for a 4-player Commander lab (research, 13 Dec 2026)

Verdict: viable foundation. Mage-bench already does 4-LLM Commander FFA headless, per-decision JSONL logging, MCP tools. Gaps: no documented human-seat mode (but the protocol allows it), Windows is unsupported/untested, and logs are LLM-oriented (not a clean RL/SFT schema).

## 1. Mage-bench architecture (GregorStocks/mage-bench, default branch master, HEAD cbc30e40, 9 Dec 2026)
- Java 21 (Maven) + Python >=3.11 (uv). Repo is a full XMage fork (size ~2.2 GB, 51k commits, base 1.4.61; upstream is 1.4.63).
- doc/architecture.md: "Games run on a nearly-stock XMage server" (changes only logging/error handling plus a monotonic `game_seq` in GameImpl).
- Each seat = one headless Java client (`Mage.Client.Bridge/.../BridgeCallbackHandler.java`) joined through the normal XMage client API, "just another player at the table". It exposes MCP tools over HTTP JSON-RPC at `127.0.0.1:{port}/mcp` (`McpServer.java`, `tools/McpToolRegistry.java`).
- Tools: pass_priority, get_action_choices, choose_action, get_game_state, get_game_log, get_oracle_text, send_chat_message, concede (+ join_table for multi-game keepAlive).
- Each LLM seat = its own bridge JVM + own Python `pilot.py` subprocess (`src/magebench/pilot/pilot.py`), i.e. independent processes/sessions. Orchestrator: `src/magebench/orchestration/orchestrator.py` (compile, start server, start spectator which creates the table, spawn bridges, spawn pilots, monitor, merge logs). Parallel games via `GAMES=n`.
- Player types (README): pilot (LLM), sleepwalker (MCP auto-player, no LLM), cpu (XMage COMPUTER_MAD).
- Decisions are submitted via `choose_action` (ChooseActionTool.java): `choice` (id "p3", index, yes/no), `amount`, `amounts[]` (multi-amount), `pile`, `text` (named choice), `mana_plan` ("p1,p5:1" permanents to tap, auto_tap default true), batch `attackers` ("p1,p2"/"all") and `blockers` ("p5:p1,..."). Auto-tap, auto-pass, and filtering of unplayable actions are done in the bridge.
- LLM providers: pilot uses `AsyncOpenAI` against OpenAI-compatible HTTP APIs (`src/magebench/common/llm_cost.py`): openrouter (default, OPENROUTER_API_KEY), openai, anthropic (https://api.anthropic.com/v1 OpenAI-compat endpoint), gemini; keys from env vars. No CLI-agent mode. Local models would need an extra base_url entry (small patch; any OpenAI-compatible server such as Ollama/vLLM fits the client). Presets in `puppeteer/presets.json`, `models.json`.

## 2. Human with Swing GUI + 3 agents
- No docs or code for a mixed human/agent game. README only offers pilot/sleepwalker/cpu plus a read-only observer.
- Protocol evidence that it is feasible: pilots/bridges occupy ordinary `PlayerType.HUMAN` seats (`AiPuppeteerConfig.java` header: pilot "creates HUMAN slot"). `BridgeClient.tryJoinTable` (~L295-310) polls rooms for any WAITING table with an empty HUMAN seat and calls `joinTable(..., PlayerType.HUMAN, ...)`; `join_table` accepts an optional `table_id`. So: human creates a 4-seat Commander FFA table in the stock Swing client (3 seats open), then 3 bridge+pilot pairs join. Needs a small harness wrapper (orchestrator currently always creates the table via the Observer, `ObserverMageFrame.java` ~L451-501, and waits for "all players joined" with a 600 s timeout); also the observer's all-hands view must not be shown to the human. Estimate: modest glue work, untested.
- Stock XMage alternative: write our own bridge client against upstream Mage.Common session API (same pattern).

## 3. Commander / 4-player FFA
- Yes. `configs/round-robin-commander.json`: `"gameType": "Commander Free For All"`, `"deckType": "Variant Magic - Freeform Commander"`, 4 pilots, 60 min limit; Observer sets 1 free mulligan for commander, attack option MULTIPLE, range ALL. Leaderboard site has a commander format. Decks are `.dck` files, passed as `deck_path`. XMage also has CommanderFreeForAll, FreeformCommanderFreeForAll, Brawl, Oathbreaker plugins (Mage.Server.Plugins/Mage.Game.*).

## 4. Observation / hidden info / legal actions
- Observation is JSON from `GetActionChoicesTool`/`PassPriorityTool`/`GetGameStateTool` (examples in-file): `action_pending`, `action_type` (GAME_SELECT, GAME_ASK, ...), `response_type`, `message`, `context` ("T3 PRECOMBAT_MAIN (Player1) YOUR_MAIN"), `board[]` (name, life, library_size, hand_size, is_you, is_active, battlefield with id/tapped/power/toughness/rules, graveyard, exile, mana_pool, commanders), `stack`, `combat`, `board_cursor` (delta-compression), `untapped_lands`, `game_seq`.
- Legal actions: `choices: [{index, name, action: cast|land|..., mana_cost}]` and `playable` flags on hand cards; tool descriptions advertise allowed `until` values.
- Hidden info: `BridgeGameStateBuilder.java` L47-65 emits `hand` only when `isMe`; opponents get `hand_size` only. A pilot never sees opponent hands. The spectator, however, requests permission to see all hands and snapshots them (doc/logging.md: "state_snapshot ... all hands visible").

## 5. Recording / replay
Per game dir `~/.mage-bench/logs/game_YYYYMMDD_HHMMSS/` (doc/logging.md, architecture.md):
- `game_meta.json` (decks, models, prompts, git, harness epoch), `config.json`.
- `server_game_events.jsonl` / `game_events.jsonl` (Observer `ObserverGameEventLogger.java`): game_action, player_chat, state_snapshot (full state at every decision, hash-deduped), game_over, each tagged with server `game_seq`.
- `{name}_llm.jsonl` (reasoning, tool_call + full result, cost, stalls), `{name}_llm_trace.jsonl` (full API request/response pairs, replayable), `{name}_bridge.jsonl` (raw callback dump), per-player errors/cost.
- `game.jsonl` merged and sorted by game_seq.
- Export to website JSON: `src/magebench/game/export_game.py`, schema `game-export-v9.schema.json`; builds canonical "decisions" (snapshot + choices + chosen + subsequent actions) = near-ready ML records. `doc/export-schema.md`. Video via FFmpeg (needs xvfb on headless Linux). Golden-test replay pilot (`pilot/replay.py`) replays scripted tool calls.
- Caveat: no single clean (observation, action, reward) dataset; opponent-hidden vs spectator all-hands snapshots must be separated by us.

## 6. Throughput / native AI
- XMage server has PlayerType HUMAN, COMPUTER_MAD, COMPUTER_MONTE_CARLO, COMPUTER_DRAFT_BOT (`Mage/.../PlayerType.java`); config.xml `maxGameThreads=10`, `maxAiOpponents=15`, default port 17171, `authenticationActivated=false`. MAD (ComputerPlayer6, minimax-ish) is the standard; MCTS is weak/legacy. Mage-bench configs use cpu=COMPUTER_MAD in Commander (`BridgeClient` supports it; upstream AI plays Commander FFA but weakly; not benchmarked by us).
- Headless AI-vs-AI: `Mage.Tests` (JUnit, `org.mage.test.AI`, `.multiplayer`, `.commander`, `.load`, `.performance`) and a server with CPU seats and no GUI. Mage-bench `make run` default (2 CPU Jumpstart duel) needs no keys. Throughput of LLM games is bound by API latency (120 s per-request timeout, stall detection, 40-message context). Each seat is ~1.5 GB JVM (`-Xmx1536m`) plus server 1 GB.

## 7. Build
- Upstream magefree/mage master 964d8487 (13 Dec 2026), latest release tag `xmage_1.4.63V2` (17 Nov 2026, ~255 MB zip, pre-built, runs launcher/Java 8+). Source build: Maven multi-module, `java.version=8`, CI on JDK 17 (JDK 26 fails: javac no longer accepts release 8; JDK 21 commented out as known good). Full build is large and slow (28k cards in Mage.Sets; expect many minutes and several GB). Windows is first-class for upstream (startServer.bat/startClient.bat).
- Mage-bench: needs JDK 21 + Maven + Python 3.11+ + uv + FFmpeg. No release tags, so pin the commit (cbc30e40). Makefile uses `flock`, `xvfb`, shell and macOS AppleScript; `doc/linux-setup.md` only. No .bat/.ps1, no Docker. Expect to use WSL2/Linux or port the orchestrator for Windows. Python test deps include mcp, openai.

## 8. Licences
- XMage: MIT (GitHub SPDX MIT). Mage-bench: MIT for its code plus the XMage MIT text (LICENSE.txt), though GitHub reports NOASSERTION because of the dual header. MTG card data/images are Wizards IP; images downloaded by the user via the client (README), not redistributed.

## 9. Red flags
- Active (daily commits both repos), but Mage-bench is a single-maintainer, 72-star project in a 2.2 GB fork that lags upstream (1.4.61 vs 1.4.63); README claims upstream server "unmodified" while architecture.md says "nearly-stock" and `game_seq`/logging patches are in the fork. Rebasing onto upstream means carrying those patches.
- Linux/macOS-oriented tooling; harness epoch churn (HARNESS_EPOCH 37) means interfaces change often; Swing/JavaFX observer needs a display (xvfb on headless).
- Hidden-info leak risk is only in logs, not agents. Legal-action coverage for exotic prompts (many-target, X, ordering) is handled by generic action types but tested mostly in 1v1/Commander only via OpenRouter models. No human-seat mode documented. LLM API cost: Commander 4-pilot games run long.
- Recommendation: use mage-bench's bridge (Mage.Client.Bridge + pilot) as a reference/starting fork, run under WSL2 or a Linux box, add a human-seat table launcher, and write our own observation/action logger writing (obs, legal actions, chosen, reasoning) from `{name}_llm.jsonl` + `server_game_events.jsonl` per `game_seq`.
