# Forge and alternatives for a 4-seat Commander lab (research, 13 Dec 2026)

Method: `gh api` reads of READMEs, file trees, commits. Nothing cloned. Forge's play quality, and whether the stack runs end to end with 3 LLM seats, were not tested. Mage-bench was not examined.

## Verdict (short)
No alternative is materially easier. **Forge plus olaservo's bridge and MCP server is the only comparable path.** It is real, but it is a 2-player-tested, one-seat-per-process design. Its author says a Forge client as a player and a model on a seat have not been run on the draft host. It makes the human-in-GUI plus LLM-seats goal feasible, but not easier for headless self-play with recording. Anvil is valuable as a map of the traps, not as a harness. Commander AI Lab is a thin wrapper that adds little.

## 1. Forge (Card-Forge/forge)
- **Licence and activity:** GPL-3.0. Last commit 2026-12-13 (28260bef). Latest release forge-2.0.16, 2026-11-11. About 3k stars. Java, Maven, JDK 17+ per the README. The release is a Windows desktop jar. No Maven build was tried.
- **Commander:** `GameType.Commander` and `DuelCommander` exist. `SimulateMatch.java` calls `RegisteredPlayer.forCommander(d)`. `CommanderDeckGenerator` exists. Multi-player Commander is mainstream Forge (the lobby has LOCAL/AI/OPEN/REMOTE slots).
- **Headless sim:** `forge.exe sim -d deck1 ... deckX -n N -f commander -s <seed> -a <AI profile per player> -q -c <clock secs>`. This path is in `forge-gui-desktop/.../view/SimulateMatch.java` (last touched 2026-12-01, 692908ca). It has a seed, AI profiles, a draw clock (default 120 s) and a quiet mode. It is text only: no structured decision logging, and it is a JVM per invocation unless you embed it. Four decks in one sim is plausible from the `-d` list, but I did not verify that four-player non-tournament games work (`-P` is documented only for tournaments).
- **Native AI:** `forge-ai` (`AiController`, `PlayerControllerAi`) is a heuristic AI with profiles. It is the strongest open-source engine AI I know of, with optional flat Monte Carlo (`-mc`). Anvil measures against it (see below).
- **Plugging in an agent:** `forge-game/.../player/PlayerController.java` is an abstract class with about 113 `public abstract` methods. That is the exact decision surface: `PlayerControllerHuman`, `PlayerControllerAi` and Anvil's subclass all implement it. Real in-process control is therefore possible with Java work: subclass it, or wrap `PlayerControllerAi` and log each call. This gives true legal-option enumeration, which suits recording and high-throughput self-play.
- **Network play:** `FServerManager` and `ProtocolMethod` give host/join for network games. A remote seat is driven through the GUI protocol (clicks and prompts), not the engine API.
- **Windows:** the desktop release is a runnable jar. Build needs JDK 17 and Maven. Cards load in about 40 s per process.

## 2. forge-mcp-server (olaservo)
- **Licence and activity:** MIT, created recently, about 199 commits, 0 stars, last push 2026-12-13 (b5b68590). It is single-author and very fresh.
- **Architecture:** it does not use `PlayerController`. It spawns **forge-agent-bridge** (separate repo, GPL-3.0, last push 2026-12-13, 1 star). The bridge is a headless Forge *network client* with a loopback HTTP JSON API that joins a host lobby as an ordinary remote player. It runs on the unmodified Forge 2.0.16 jar and uses Forge's internal classes, so it is version-locked.
- **What it exposes:**
  - Tools: `forge_connect`, `forge_game_act`, `forge_game_decide`, `forge_game_state`, `forge_wait`, `forge_host`/`forge_host_stop`, `forge_lobby_deck`, `forge_deck_*`, `forge_draft_deck`, `forge_copilot_view`.
  - Events: `forge.your_move` and `forge.chat` over MCP Events, by poll or webhook.
  - Skills: `forge-player`, `forge-copilot` (first drafts).
  - A game view: prompt, buttons, life, hand, stack with targets, mana, combat, pending decision, with dedupe and `at` staleness guards.
- **Seat model:** one bridge is one seat. `forge_host` starts a windowless `MatchHost` with `seats` (default 2), `ai` seats given to Forge's AI, and a human joining from a Forge desktop client. A human GUI client with LLM seats is therefore a designed use case.
- **Maturity (README Status, quoted):** "Lobby, draft and full matches work end to end." The agent played 3 Constructed matches against a human host in the desktop client on 2026-11-11. "Not yet run across machines." For the draft host, "A Forge client as a player and a model on a seat have not been run." The README gives no evidence of anyone running 4 seats or Commander.
- **Real caveats:**
  - Play is by simulated GUI clicks, so it is click-level, not engine-decision-level (`selectCard`, `selectStack`). The bridge README admits Forge silently ignores bad clicks (it compares before and after to detect them).
  - Auto-pass can be unsafe: "`always` is not safe" because Forge's "no available actions" check misses graveyard abilities.
  - The agent is woken per turn by events or `forge_wait`. Latency is bounded by LLM calls, and each seat is its own JVM, about 40 s start and 2 GB heap.
  - Recording is yours to build. Structured game views exist, but no training-data logger or legal-action list in a schema.

## 3. Anvil (Tyrathalis/anvil)
- **What it is:** a neural MTG agent trained on Forge. The code is Python (10 MB) plus a Forge fork. It is GPL-3.0, last commit 2026-12-11 (1c513ba4), about 1,741 commits, 4 stars, and works through 14 closed milestones (M0 to M13).
- **Scope:** **1v1** Commander (40 life) over a 1 to 2K card pool. The rules engine is Forge. Its own agent is `PlayerControllerAnvil`, wired over gRPC with six answer shapes (SELECT_ONE, SELECT_K, INT_IN_RANGE, BOOL, ORDER_N, CONSTRUCT). It reports a 109-method decision surface (`docs/design/callback-census-results.md`), tags every decision, seeds games, and covers about 47 KB of observations per game. It claims "bridge tax 2.6% at w=16" and a 113k-game corpus. The RL net plays 61.3% against Forge's AI (2026-12-07).
- **Usefulness:** it is not a harness for us. It has no GUI, no LLM seat and no 4-player support. Its `docs/forge-ai-field-guide.md` is an excellent checklist of traps: state-copy fidelity (fixed upstream in Forge PR #11203), determinism, silent-fallback corpus poisoning, winner-label poisoning, information-set enforcement. It also holds a survey of other Forge-AI projects (`discord-ai-plotting-survey.md`) and a proof that the PlayerController route gives high-throughput self-play. It depends on a Forge fork or pin.

## 4. Commander AI Lab (KoalaTrapLord)
- **What it is:** a Python FastAPI app, Java Maven batch runner, React and HTML clients, a Unity client and Ollama tools. Last commit 2026-04-06, about 692 commits, 4 stars.
- **Licence:** none. There is no LICENSE file, and the README says "See repository for license details." Treat it as all-rights-reserved.
- **Engine:** its own Forge fork (`KoalaTrapLord/Forge-Repo`, 2.0.12-SNAPSHOT, hard-coded `D:\ForgeCommander`) plus a Python Monte Carlo engine with no stack or instants.
- **Implemented:** batch Forge sims (one JVM per game, README says about 0.04 sims/s), 163 precon .dck files, deck import and an LLM deck builder, an LLM coach (Claude or Ollama), a ChromaDB RAG index, PPO on decision logs, and a 4-seat "LAN battlefield" web UI.
- **Reality of the "LAN" client:** it is largely a life, commander-damage and counter tracker. Its "AI Bridge" is an ML policy over REST with a local heuristic fallback, not LLM seats playing rules-engine Magic. The Forge-driven live-game path is `/api/game/*` ("Forge IPC"), with no evidence of 4 independent LLM seats. No LLM player seat is documented.
- **Red flags:** known limitations include winner life not captured in quiet mode, EDHREC search a stub, repo clutter (`patch_*.py`, `fix_paths.py`), hard-coded paths, no licence. Reusable parts: the `.dck` precons and deck-import ideas only.

## 5. Red flags summary
- **Forge:** GPL-3.0. Anything linked in-process (a PlayerController subclass) must be GPL if distributed. Internal API churn is high. Java-only integration.
- **MCP server and bridge:** fresh and single-author. The bridge is pinned to Forge 2.0.16. Version lock. Unauthenticated loopback HTTP (it guards against browser `Origin`). Click-level semantics.
- **Anvil:** research project, 1v1 only, tied to its own fork.
- **Commander AI Lab:** no licence, hard-coded paths, mostly glue.

## 6. Does anything beat XMage plus Mage-bench?
Compared against the goal "human in GUI plus 3 independent LLM seats in one Commander game, structured state and legal actions, recording":

| Need | Forge route | Gap |
|---|---|---|
| Human GUI plus Commander | Forge desktop client or host. Mature. | none |
| 3 LLM seats | 3 bridge instances (3 JVMs, 3 MCP servers or sessions) joining a 4-slot host | Untested beyond 2 seats and Constructed. `forge_host` defaults to 2 seats, and 4 is not demonstrated. Commander deck and command-zone handling through the click UI is unproven. |
| Structured legal actions | Bridge view lists `actionable`, selections and prompts | Not a clean engine-level legal-action list. You read prompts and buttons. |
| Recording as ML data | Anything beyond logs is custom | You would write the logger. Anvil shows the right schema, but only for the in-process route. |
| High-throughput self-play | In-process `PlayerController` (Anvil proves it) or `forge sim` | Needs Java work and a fork or custom jar. It is mutually exclusive with the bridge route, which has about 40 s start per seat and a GUI protocol. |

Concretely missing for Forge: a tested 4-seat Commander game with any non-Forge-AI agent, an engine-level decision recorder, and one stack that serves both "human GUI plus LLM" and "headless fast self-play". The honest Forge plan is two separate integrations: the bridge for GUI play, and a custom `PlayerController` for self-play. That is not easier than XMage plus Mage-bench unless Mage-bench lacks 4-player Commander or recording. I could not judge that. Forge's one clear edge is the strongest native AI as a baseline opponent and the Forge AI seats (`ai` argument) for free filler.

**Recommendation:** stay with XMage plus Mage-bench. Keep Forge as a fallback or baseline engine, and read Anvil's field guide for pitfalls whichever engine you choose. Spend no time on Commander AI Lab.
