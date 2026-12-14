# P0: execution architecture as found (B0, commit `c53c374`)

This is how one benchmark game runs today, read from the code rather than assumed. File references are to
`commander_lab/` unless they start with `upstream/` (the pinned mage-bench checkout).

## Processes for one four-seat game

| Process | Started by | Lifetime | Heap | What it does |
|---|---|---|---|---|
| `lab sim` (Python) | you | whole batch | – | one thread per worker; per game: one runner loop and one `SeatController` thread per seat |
| Deck check JVMs | `prepare_seats` → `decks.prepare_for_engine` | once per distinct deck per batch | JVM default | runs XMage's Commander validator (`engine-tools` `DeckCheck`) and writes `.dck` files |
| XMage server (`mage.server.Main`) | `sim.worker` → `runner.Server.start` → `engine.start_server` | `games_per_server` games (default 2) | `-Xmx3072m` | the rules engine; one per worker |
| Spectator (`ObserverMain`) | `runner.run_game` → `engine.start_spectator` | one game | `-Xmx1536m` | creates the Commander table, watches with all hands visible, writes `privileged/` logs; exits at game end |
| Bridge × 4 (`BridgeClient`) | `engine.start_bridge` | one game | `-Xmx1024m` | one headless XMage client per seat; exposes the seat's pending decision over HTTP JSON-RPC (MCP) on `127.0.0.1:190xx/mcp` |

So a game starts 5 JVMs, plus 1 more every second game (the server), plus 4 per batch for deck checks.

## Lifecycle of one game

1. **Server** (`engine.start_server`): writes `server_config.xml` (port from `free_port(17171)`, secondary
   bind port +8, stock `serverAddress="0.0.0.0"`, so it listens on every interface). It copies the 55 MB
   card database (`Mage.Server/db/cards.h2.mv.db`) into `runs/<run>/server-<port>/db/` (retrying on a file
   lock), starts the JVM and polls the port every 0.5 s.
2. **Table** (`runner.run_game`): starts the spectator with the players config in an environment variable.
   The runner re-reads the whole `spectator.log` every 0.5 s until the line "waiting for N bridge client(s)
   to join table <uuid>" appears.
3. **Bridges**: all four JVMs start at once with `-Dxmage.bridge.tableId=<uuid>`. Each logs in, loads its
   deck (client-side card database, `Mage.Client.Bridge/db`), and polls the lobby every 1 s
   (`BridgeClient.tryJoinTable`) until it joins. The runner calls MCP `initialize` on each (retry every 1 s)
   and starts a `SeatController` thread per seat.
4. **Game start**: the server starts the game when the four seats are filled; the bridges receive
   `START_GAME`/`GAME_INIT`.
5. **Decisions** (per seat, `seat.SeatController.run`): a blocking `pass_priority` HTTP call returns when the
   seat has a pending decision (the bridge auto-passes priority when the seat has nothing playable and
   auto-taps simple mana). `decisions.build_request` builds the seat-visible `DecisionRequest`;
   `deterministic.try_resolve` answers forced choices; otherwise the `Player` (`GeneralistPlayer.decide`)
   answers. `decisions.validate` checks the answer against the legal spec, then `choose_action` (HTTP)
   sends it. That call blocks until this seat's next pending state arrives, so the loop is event-driven.
   `recorder.GameRecorder.decision` appends one JSON line, opening and closing the seat's file each time.
6. **Engine side of a decision**: the bridge answers the server with a JBoss Remoting invocation
   (`Session.sendPlayer*`). The server's `HumanPlayer` wakes the game thread (`response.notifyAll`), and the
   game proceeds to the next priority. Every state change is pushed to all five clients (four bridges and the
   spectator) as callbacks: a `GameView` built per player, compressed (`ClientCallback.setData(...,
   useCompress)`), then sent by each session's single writer thread (`Session.fireCallback`) as a JBoss
   `handleCallbackOneway` over the bisocket transport.
7. **Completion**: the runner wakes every 1 s. It re-parses all of `privileged/server_game_events.jsonl`
   (several MB by the end of a game) to follow turns and spot `game_over`, then sleeps 2 s and stops every
   process. A spectator exit also counts as completion. Stall (10 min with no new turn), server crash,
   spectator disconnect, seat error and runtime limit are checked on the same tick.
8. **Shutdown and recording**: each process gets stdin closed and up to 3 s, then `taskkill /T /F`. The
   runner writes `game.json` (outcome from the privileged log), `agents.json` and `summary.md`. Every second
   game the server is stopped, the runner waits a fixed 1 s for Windows to release file handles, and the
   private card database copy is deleted.

## Answers to the P0 questions

| Question | Answer |
|---|---|
| How servers start and stop | `runner.Server` per worker; recycled after `sim.games_per_server` (2) games, after any failed game, or if it died |
| How games and tables are created | the spectator creates a table per game (`ObserverMageFrame.createGameTable`); bridges join by table id |
| How the spectator works | a full Swing XMage client with no window, permitted to see all hands; writes `game_events.jsonl` (state snapshots with all hands, hash-deduplicated) and `server_game_events.jsonl` |
| How bridges work | a headless client per seat; callbacks feed a single-threaded processor; MCP tools read published state; `pass_priority`/`choose_action` block on flows with a 200 ms safety tick |
| How observations are generated | in the bridge, from the `GameView` the server sent that seat (`BridgeGameStateBuilder`: own hand only, opponents' hand sizes), then reshaped in Python (`decisions.build_request`) |
| How legal decisions are exposed | the bridge's `choices[]` with ids, `response_type`, min/max, required/can-cancel, combat options; Python's `LegalSpec` |
| How agents submit decisions | `choose_action` JSON-RPC over HTTP (`urllib`, a new TCP connection per call) |
| How game completion is detected | polling the privileged event log every 1 s, plus spectator exit |
| How card databases are loaded | server: a private copy of the 55 MB H2 file per server start. Bridges and spectators open `Mage.Client.Bridge/db` and `Mage.Client.Observer/db`, one file each shared by every game on the machine, in H2 `AUTO_SERVER` mode (the first JVM to open it serves it to the others over TCP) |
| How Java processes are recycled | server every 2 games; every client JVM every game |
| How logging and recording work | per seat: `decisions/seatN.jsonl` (seat-visible observation, legal options, decision, next observation); `events.jsonl`; `privileged/` (spectator logs, per-seat `bridge.jsonl` raw callback dump, `bridge.log`, server log). About 60–75 MB per game in total |
| Shared files, preferences, databases | the client card databases above (shared across concurrent games); spectators use private in-memory Java preferences (`MemoryPreferencesFactory`); the bridges do not open Swing preferences; the human GUI client (`lab play`) used the default preferences, i.e. the same registry node (`HKCU\Software\JavaSoft\Prefs\mage\client`) as the owner's own XMage client, so it could change the owner's saved server, port and user name. P1 fixes this |

## Assumptions in the brief, checked

| Brief's assumption | Finding |
|---|---|
| "a spectator JVM; four separate bridge client JVMs" | Confirmed, plus deck-check JVMs at batch start. |
| "HTTP JSON-RPC communication; polling" | Confirmed. The decision path itself is event-driven (blocking calls); polling is in lifecycle management (port, table, join, game-over detection) and as the bridge's 200 ms safety tick. |
| "Servers are recycled after two games due to historical memory exhaustion" | Confirmed in `SimConfig.games_per_server = 2`; P4 tests whether this is still needed. |
| "The Generalist Combat Agent takes approximately 2 ms per decision" | Confirmed and refined: median 1.1–1.2 ms per agent call. Replaying a recorded 1,029-decision game offline takes 0.9 s in total (P2), and 776 of those decisions are forced choices answered without the agent. |
| "6–8k decisions per seat per game" (from the session brief) | Not what the recordings show: about 250–470 recorded decisions per seat (about 1,000–1,900 per game). The larger figures counted bridge callbacks. |
