> Owner's brief, saved verbatim as pasted on 14 Dec 2026. The pasted text ends mid-sentence in Phase P12
> ("Do not hide failures by reporting"); the owner has been asked whether phases follow P12.

Magicsim — XMage Performance Optimisation and Local Integration

1. Project context
Continue development of: https://github.com/Joesalmon1985/magicsim
Review the latest repository state before beginning, including any recently completed cEDH development.
Create a dedicated branch: "xmage-performance"
Preserve the existing implementation as a reference for performance and behavioural comparisons.
The long-term objective is to run hundreds of thousands of entirely LLM-free Commander games for: deck testing; heuristic strategy evaluation; Axelrod-style AI tournaments; evolutionary optimisation of heuristic agents; future neural network training; reinforcement learning and self-play.
I want to retain XMage as the authoritative Magic rules engine. Do not migrate to Forge.

2. Current performance
Previously recorded results include: four native XMage AI players, personal decks: 209.6 seconds mean game duration; four Generalist Combat Agents, benchmark precons: 269 seconds; four native XMage AI players, earlier precons: 351 seconds.
The Generalist Combat Agent takes approximately 2 milliseconds to make an individual decision. This suggests that the principal bottleneck may be outside the strategic decision-making layer.
The current architecture uses: an XMage server JVM; a spectator JVM; four separate bridge client JVMs; Python-based decision agents; HTTP JSON-RPC communication; polling; structured game-state and decision logging.
Servers are currently recycled after two games due to historical memory exhaustion.
Investigate these assumptions against the latest code rather than treating them as established performance findings.

3. Objectives
Objective A — Interactive gameplay. I already have XMage installed locally on my Windows computer, including downloaded card images. When playing against Magicsim's AI opponents, a separate XMage client launches without those images. I want to be able to play against the existing heuristic and LLM opponents using my familiar XMage graphical client, with card images available.
Objective B — High-throughput simulation. I want automated games to execute as quickly as possible, without unnecessary graphical clients, network communication, artificial delays or repeated process initialisation.
Suggested performance targets: initial target below 60 seconds per completed four-player game; secondary target below 10 seconds; long-term ambition approximately 1 second. These are engineering targets, not guaranteed achievable requirements. Prioritise measured improvements over speculative architectural complexity.

4. Non-negotiable requirements
Retain XMage as the authoritative rules engine. Preserve the existing Python heuristic agents. Preserve existing cEDH combination planning, where implemented. Preserve the common player interface. Preserve legal-action enforcement. Preserve player-specific hidden-information boundaries. Preserve deterministic strategic decision-making. Preserve game recording and analytical capabilities. Preserve the ability to play against AI through a graphical client. No LLM inference during automated performance benchmarks. No random strategic substitutions to improve speed. No simplified alternative Magic rules engine. No artificial game termination to improve completion times. No silent omission of strategically important decisions. A faster simulator that plays materially different or incorrect games is not an acceptable optimisation.

5. Phase P0 — Establish the baseline
Before changing anything, inspect the complete execution architecture. Identify: how servers are started and stopped; how games and tables are created; how spectator clients operate; how bridge clients operate; how observations are generated; how legal decisions are exposed; how Python agents submit decisions; how game completion is detected; how card databases are loaded; how Java processes are recycled; how logging and recording operate; which processes share files, preferences or databases.
Record the development machine's: CPU model; physical and logical core counts; available RAM; Java version; Python version; storage characteristics where relevant.
Freeze the existing four-precon benchmark "core-combat-pod-v1" (Pantlaza, Lathril, Wilhelt, Éowyn). Use the same frozen Generalist Combat Agent configuration for all optimisation comparisons.
If the competitive agents are ready, also establish a separate cEDH benchmark. Do not substitute cEDH results for the precon baseline.
Run representative baseline games with concurrency levels of 1, 2, 3 and 4, subject to available memory. Record completed games, failed games, duration and throughput.

6. Phase P1 — Integrate my existing XMage installation
Locate my existing XMage installation using appropriate local configuration and installation discovery. Do not unnecessarily scan unrelated personal files.
Identify: installed XMage client version; Magicsim's XMage fork version; client/server protocol compatibility; existing card image directory; existing client preferences; deck storage locations; relevant Java settings.
Investigate these solutions in order:
Option 1 — Existing client. Connect my existing XMage graphical client directly to Magicsim's local XMage server. Verify that: client and server versions are compatible; the local server can host games containing heuristic players; the local server can host games containing Claude players; I can join an appropriate Commander table; card images display normally; existing decks can be loaded.
Option 2 — Shared image cache. If the existing client is incompatible, configure Magicsim's graphical client to reuse my existing card image cache. Prefer a supported configuration setting or safe filesystem link rather than copying the entire image collection. Do not modify, delete or overwrite my original image collection. Do not inadvertently change my normal XMage installation or its configuration.
Acceptance test: launch a game containing one human seat and three existing Generalist Combat Agents. Verify the configuration and connection automatically where possible. Provide a short manual acceptance test for anything that requires my physical participation. Support Claude opponents as an optional alternative, but do not consume my Claude allowance during this optimisation exercise.

7. Phase P2 — Profile the current implementation
Instrument the current simulator to determine where wall-clock time is actually spent. Measure separately:
Startup: server JVM startup; card database loading; spectator startup; bridge client startup; table creation; player connection; game initialisation.
Gameplay: XMage rules processing; legal-action generation; observation construction; observation serialisation; HTTP communication; Python deserialisation; deterministic decision processing; heuristic specialist processing; combat search; decision arbitration; action validation; action submission; polling and waiting; engine-side delays; game-event processing; logging and file writes.
Shutdown: game result detection; data export; client shutdown; server shutdown; JVM recycling; database cleanup.
Where possible, use Java Flight Recorder, JVM profiling and Python profiling tools.
Report: total elapsed time; time to first decision; active gameplay duration; time spent waiting; time spent computing; CPU utilisation; CPU-seconds per game; peak memory per process; aggregate memory per game; garbage collection activity; disk usage; decision throughput; communication requests per game.
Distinguish overlapping timings from mutually exclusive timings. Do not sum concurrent process durations and misrepresent them as wall-clock time. Identify the largest measured bottlenecks before proceeding.

8. Phase P3 — Remove unnecessary waiting
Review the entire codebase and relevant upstream XMage and Mage-bench components for: fixed sleep calls; polling intervals; artificial gameplay pacing; network retry delays; observer update delays; UI-related delays; automatic priority passing delays; unnecessary synchronisation waits; redundant game-state requests.
The current implementation contains polling and sleeping in parts of its Python orchestration. Investigate whether these occur during gameplay or only during process lifecycle management.
Replace inefficient polling with event-driven notification where practical. Where polling remains necessary, use appropriate configurable intervals or adaptive waiting. Do not create busy-wait loops that consume an entire CPU core. Do not bypass priority windows, triggers or opportunities for strategic interaction. Benchmark this change independently before proceeding.

9. Phase P4 — Persistent XMage server
Investigate running multiple successive games on a persistent local XMage server. The current implementation recycles each server after a small number of games because earlier tests experienced memory exhaustion.
Determine whether this was caused by: memory leaks; retained completed games; retained tables; retained players or sessions; native AI search allocations; excessive game history; logging; card database handling; insufficient heap allocation; other factors.
Test different server reuse policies: restart every game; every 2 games; every 10; every 25; every 100; memory-based recycling.
Test both sequential games and multiple simultaneous tables hosted by one server.
Compare: 1. one persistent server hosting all games; 2. one persistent server per simulation worker; 3. the current architecture.
A single server may be faster, but it may also introduce lock contention, memory pressure or a shared failure domain. Select the approach using measured evidence. Ensure completed games and tables are properly released. Run a sustained memory stability test. Record heap usage, retained objects where practical, garbage collection and failed games.

10. Phase P5 — Persistent headless clients
Investigate whether the four bridge clients and the spectator need to restart for every game. Where possible: reuse existing JVMs; reuse authenticated local client sessions; reuse loaded card metadata; reuse established communication channels; reset player-specific strategic memory between games; join new tables without restarting processes; reuse spectator functionality safely.
Verify that no state leaks between successive games. In particular, ensure: deck state is reset; player memory is reset; observations are correctly associated with each game; combo plans are cleared; temporary reservations are cleared; decision identifiers remain unique; hidden information cannot leak between games or seats.
Investigate whether multiple bridge-controlled seats can safely operate within one JVM. Measure the memory and runtime improvements before proceeding.

11. Phase P6 — Optimise communication
Investigate the cost of the existing HTTP JSON-RPC decision interface. Potential improvements include: persistent connections; event-driven decision notifications; reduced redundant state transfer; incremental observations; shared immutable card metadata; more efficient serialisation; local sockets or named pipes; batching where strategically valid.
Avoid sending full card text repeatedly when a stable catalogue identifier is sufficient. Avoid repeatedly rebuilding large observations when the game state has not changed. Maintain an explicit game-state version or sequence number. Never allow the agent to act on an outdated observation. Preserve all information required by the existing generalist and competitive agents. Do not eliminate decision points merely to reduce communication volume. Benchmark communication improvements independently.

12. Phase P7 — Direct headless XMage integration
This is the principal longer-term architectural objective. Investigate running XMage directly as a Java rules engine without requiring: the network game server; four separate bridge clients; a spectator client; graphical interfaces; the existing network protocol.
Study the existing XMage native AI and game test infrastructure. Determine how XMage: constructs games programmatically; registers players; requests player decisions; executes priority and combat decisions; records game events; determines game completion.
Investigate implementing a custom server-side or in-process player adapter that delegates strategic decisions to our existing Python agents. Potential architectures include:
A — Embedded Java engine with persistent Python worker: one Java process hosts the complete game and communicates directly with a persistent Python process containing all four independent agents.
B — Java/Python interoperability: investigate suitable approaches such as JPype, Py4J or another maintained interoperability mechanism. Evaluate callback overhead, threading, deployment complexity and compatibility with XMage.
C — Lightweight dedicated Java player adapter: implement a Java player type inside XMage which exposes the same observation and legal-decision contract used by Magicsim. Use a minimal local transport to communicate with Python.
D — In-process native heuristic execution: investigate whether moving selected lightweight strategic operations into Java would produce a worthwhile improvement. Do not immediately rewrite the entire Python agent framework in Java. Only consider migrating individual components if profiling establishes a significant benefit.
Requirements: the direct simulator must use the genuine XMage rules engine; run four independent Commander players; use the existing decklists; use the existing strategic agents; expose equivalent legal decisions; preserve hidden-information boundaries; support all relevant multiplayer mechanics; preserve commander and partner mechanics; support cEDH combinations and productive loops; preserve structured recording.
Create a proof of concept before committing to an extensive rewrite. Demonstrate one complete four-player Commander game, then compare it with the existing implementation. If direct integration proves impractical, document the specific technical blockers and continue optimising the existing architecture.

13. Phase P8 — Logging and recording performance
Detailed game logs are essential for debugging, strategic analysis and future machine learning. However, not every simulation requires full diagnostic recording. Implement configurable recording modes.
Full: record all observations; all available legal decisions; all specialist recommendations; all selected actions; complete game events; privileged audit data; complete timelines. Use for development, debugging and selected training-data generation.
Training: record player-visible observations; legal decisions; chosen actions; relevant strategic features; outcomes; essential metadata. Omit unnecessary diagnostic duplication.
Benchmark: record game result; winners; turns and rounds; runtime; decision counts; important strategic statistics; errors and unsupported decisions; agent version and configuration.
Minimal: record game identifier; deck and agent versions; seating; seed information; winner; game duration; termination reason. Use for large-scale evolutionary optimisation when full decision-level data is unnecessary.
Where appropriate, investigate: buffered writes; asynchronous recording; compression; compact binary formats; Parquet for analytical datasets; shared immutable catalogue references; sampling full diagnostic recordings.
Never lose required game outcomes or silently suppress errors. Benchmark every recording mode.

14. Phase P9 — Deterministic reproducibility
The current implementation does not fully control XMage's shuffle randomness. Investigate supporting a reproducible engine seed. The objective is to enable: identical starting deck orders; reproducible random game effects; matched-seed comparisons between agents; exact replay of relevant test scenarios; controlled comparisons between simulator implementations.
Keep independent random streams where appropriate. Do not expose random number generator state or future deck order to the agents. If exact reproducibility cannot be achieved, document the remaining sources of nondeterminism. For behavioural regression testing, use scripted engine scenarios and fixed decision traces where exact whole-game replay is not possible.

15. Phase P10 — Parallel simulation workers
Once the most efficient execution architecture has been established, optimise parallel throughput. Investigate: persistent JVM worker pools; persistent Python workers; multiple independent games per worker; work scheduling; memory-aware concurrency; CPU utilisation; garbage collection tuning; heap sizing; worker recycling; failed-game isolation; batch checkpointing; graceful interruption and resumption.
Benchmark concurrency levels of 1, 2, 4, 8, and higher levels where the hardware supports them. Identify the optimal concurrency level rather than assuming that more workers always improve throughput. Do not exhaust system memory or make the computer unusable. Provide sensible configurable limits.

16. Phase P11 — Regression and correctness testing
Every optimisation must preserve gameplay correctness. Run the existing test suite before and after significant changes.
Create comparative tests covering: mulligans; land plays; mana payment; spell casting; priority; stack interaction; triggered abilities; activated abilities; targeting; combat; commander damage; commander tax; partner commanders; replacement effects; state-based actions; multiplayer elimination; game completion; cEDH combination execution; productive mana loops; combination interruption.
Compare equivalent decisions between the original and optimised execution paths. Verify that strategic agents receive equivalent information. Use hidden-information audits. Investigate differences rather than assuming faster execution is correct.

17. Phase P12 — Controlled performance benchmark
Run the following configurations wherever implemented: B0 original implementation; B1 reduced polling and waiting; B2 persistent server; B3 persistent server and clients; B4 optimised communication; B5 direct headless integration; B6 direct integration with optimised logging; B7 best architecture with parallel workers.
Use identical benchmark decklists and agent versions. Run at least 10 completed games per viable configuration initially. For the best configurations, run at least 20 games and a sustained batch of 100 games, subject to reasonable hardware and runtime constraints. Where necessary, increase sample sizes to distinguish genuine performance improvements from differences in game length.
Include both Bracket 2 precons and cEDH decks, where their strategic agents are ready.
Measure: mean, median and 95th percentile game duration; mean and median active gameplay duration; startup time; player-turns per second; decisions per second; completed games per hour; CPU-seconds per game; memory per concurrent game; failure rate; timeout rate; engine errors; illegal decision attempts; hidden-information violations; disk usage per game; performance improvement relative to baseline.
Count failed games in throughput and reliability reporting. Do not hide failures by reporting completed games exclusively.

## 18. Phase P13 — Two permanent operating modes

The final architecture should expose two distinct operating modes.

### Interactive mode

For human gameplay:

- XMage graphical client.
- Existing card images.
- Local server.
- Human players.
- Heuristic opponents.
- Optional Claude opponents.
- Detailed game recordings.
- Normal game pacing.

### Simulation mode

For automated experimentation:

- Genuine XMage rules engine.
- No graphical clients.
- No card images.
- No LLM inference.
- Persistent workers.
- Minimal communication overhead.
- Configurable recording.
- Parallel execution.
- Maximum practical throughput.

Both modes must use the same strategic player implementations and compatible observation and decision contracts.

Provide straightforward commands for launching each mode.

## 19. Phase P14 — Capacity planning

Once performance measurements are available, calculate the expected time required to complete:

- 100 games.
- 1,000 games.
- 10,000 games.
- 100,000 games.
- 1,000,000 games.

Use actual measured throughput at the optimal concurrency level.

Do not extrapolate from single-game latency while assuming perfect parallel scaling.

Estimate storage requirements for each recording mode.

Recommend practical configurations for:

- Small diagnostic tests.
- Overnight experiments.
- Large evolutionary tournaments.
- Future neural network training datasets.

## 20. Development organisation

Use subagents where helpful, with clear ownership.

Suggested workstreams:

- Agent A: existing XMage graphical client and image-cache integration.
- Agent B: profiling and instrumentation.
- Agent C: server lifecycle and memory stability.
- Agent D: bridge clients and communication.
- Agent E: direct headless XMage integration.
- Agent F: logging and recording.
- Agent G: regression testing and benchmark analysis.

The lead agent must maintain architectural consistency and verify integration.

Do not allow multiple agents to make incompatible modifications to the same execution path.

Prioritise quick, measured improvements before attempting larger architectural changes.

Commit each meaningful optimisation separately so its impact can be identified and reverted if necessary.

## 21. Acceptance criteria

The optimisation programme should deliver:

- A verified performance baseline.
- Evidence identifying the largest bottlenecks.
- A working route to using my existing XMage card images.
- A persistent-server benchmark.
- A persistent-client benchmark where feasible.
- Reduced unnecessary polling and waiting.
- A direct headless XMage proof of concept, or documented technical blockers.
- Configurable recording modes.
- Measured parallel throughput.
- Preservation of all existing strategic agents.
- Preservation of gameplay correctness.
- No detected hidden-information violations.
- Zero LLM requests during automated benchmarks.
- Actual completed Commander games.
- Reproducible performance reports.

Do not claim an optimisation succeeded unless it was executed and measured.

## 22. Final deliverables

Commit and push the completed work to the `xmage-performance` branch.

Provide:

1. Final branch and commit hash.
2. Original architecture and optimised architecture.
3. Baseline performance report.
4. Profiling results and bottleneck breakdown.
5. Results for every optimisation attempted.
6. Memory stability results.
7. Regression test results.
8. Actual games-per-hour throughput.
9. Best concurrency configuration for my hardware.
10. Instructions for using my existing XMage client or card image cache.
11. Instructions for launching interactive gameplay.
12. Instructions for launching high-throughput simulations.
13. Recording-mode documentation.
14. Capacity estimates for future experiments.
15. Known limitations.
16. Recommended next development priorities.

Do not merge the branch into main automatically.

Do not stop at producing a design document. Implement, execute, measure, compare and push the results.

If the complete programme cannot be finished within the development cycle, prioritise the profiling, graphical integration, largest measured bottlenecks and direct-integration feasibility investigation.

The ultimate objective is to make Magicsim suitable for large-scale, entirely LLM-free Commander research, while retaining XMage's genuine rules implementation and the strategic intelligence we have already developed.
