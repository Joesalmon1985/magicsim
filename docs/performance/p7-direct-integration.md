# P7: direct headless integration (B5, B6): investigated, not built

**Result:** not built in this exercise. The B5 and B6 rows of the P12 table are marked not implemented.
B6's other half, optimised logging, is measured on top of B4 as "B6*". This page records what direct
integration would involve, what it could gain (bounded by measurement), what blocks a quick proof of
concept, and the route that is safe to take.

## What runs today (B4)

Per worker, six JVMs: the XMage server, a spectator (observer) client that creates the table and records
the privileged event logs, and four bridge clients, one per seat. Each bridge logs in to the server like a
human client, receives that seat's views over JBoss Remoting (bisocket transport on loopback), turns them
into the seat-visible observation and legal options, and serves them to the Python seat controller over
HTTP (MCP). B3 and B4 keep all six alive across games. `[perf] shared_bridge_jvm` runs the four bridges
in one JVM (`MultiSeatBridge`), each seat still with its own session.

## Two meanings of "direct", and what each takes

### A. One JVM for server, spectator and bridges

JBoss Remoting can call a server in the same JVM through a local invoker instead of a socket. Blockers found
in the code:

* **Hidden information would no longer be enforced by the process boundary.** Today a seat can only ever
  see what the server serialises for that seat. In one JVM, a bridge holding a reference to server objects
  could read the whole game. That is not a bug in itself, but the guarantee would then rest on code review
  rather than on construction.
* **The local invoker passes objects by reference.** Views built for one session would be shared, live
  objects. The server reuses and mutates objects between calls (patch 0005 had to be careful about exactly
  this on the server side), so pass-by-reference needs its own audit.
* **The client side has global state.** The observer is the Swing client (`MageFrame`, static panels, one
  `SessionHandler`), the card repository is one H2 database per JVM, and `RandomUtil` is one generator per
  JVM. The bridge package itself has no mutable static state, which is why four bridges can share a JVM.
* **Limited gain.** The remoting cost that would go away is small next to the engine: B0's profile puts
  serialisation and compression at a few per cent of server samples once views are shared (P2), and
  loopback TCP with `TCP_NODELAY` (patch 0003) is fast.

### B. A Java player adapter inside the server (the real B5)

Replace the bridge with a `Player` implementation inside the server process, as XMage's own `HumanPlayer`
and AI players are, which asks the Python seat for each decision. This removes the four bridge JVMs, the
remoting hops and probably the spectator, which would be replaced by a recorder in the server.

* **Size.** The bridge is about 12,400 lines of Java (`Mage.Client.Bridge`): callback handling, the
  decision flows (`BridgeDecisionFlowService`, 1,734 lines), the published query builder (1,086 lines)
  and prompt formatting. It is written against client callbacks (`ClientCallbackMethod.GAME_ASK`,
  `GAME_TARGET`, `GAME_SELECT`, ...). The server already raises those callbacks for each player
  (`GameSessionPlayer`), so the adapter could feed the existing decision code from an in-process
  callback channel instead of a network one. That is the smallest version: the same code, a different
  transport.
* **Correctness.** Every observation, legal option and accepted answer must stay byte-for-byte what the
  current bridge produces, or agents and their recorded data change. Seeded games (P9) now make this
  testable: the same seed must give the same decisions, compared with `scripts/compare_games.py`.
* **Hidden information.** The adapter must build each seat's observation only from that seat's
  `GameView` (`new GameView(state, game, playerId, null)`), never from the `Game`. An audit test should
  check that the adapter never receives the `Game` object.

## Upper bound on the gain

From the measured per-role CPU of B4 (`bench-b4-c1`, CPU-seconds per game): server 49.8, bridges 30.9,
spectator 19.3, Python 3.2, of 111.6 in all. If direct integration removed every bridge and spectator
CPU-second and all remoting, CPU per game would fall by at most 45%, so throughput on a saturated machine
could rise by at most about 1.8x. Part of the bridges' work (turning views into observations and legal
options) would move into the server, so the real gain would be smaller. The server's own game-thread work (copies and views for each seat) stays, because
each seat still needs its own view. Single-game wall time would gain only the remoting latency per
decision, since the game thread waits for each answer either way.

## Why it was not built here

A proof of concept that is correctness-preserving (route B with the existing decision code) means moving
the bridge's callback entry point to an in-process channel inside `Mage.Server`, plus a recorder to
replace the spectator. That is a change to the engine fork larger than everything else in this exercise
together. It needs the owner's go-ahead as its own piece of work. A quick version that skipped the
equivalence and hidden-information checks would break the brief's own rules (preserve hidden-information
boundaries, legal-action enforcement and recording).

## Recommended route, if wanted

1. Run the bridge's existing decision code on an in-process callback channel in the server JVM (route B,
   smallest version). Keep the MCP HTTP endpoint so the Python side is unchanged.
2. Prove equivalence on seeded games at every step: identical decisions over the P11 audit set.
3. Replace the spectator with a server-side recorder only after step 2 holds.
