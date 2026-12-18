# Brief: continuous multi-agent training programme (v1, 18 Dec 2026)

From Joe, verbatim below. It supersedes the round format of `loss-driven-development-v1.md` and its addendum; their
rules on evidence, hindsight and regression still stand. Joe's answers to the design questions asked before the
start are in `docs/cedh/training/PROGRAMME.md`.

---

cEDH AI – Continuous multi-agent training programme

## 1. Primary objective
Continue developing the four cEDH pilots in the `cedh-agent-v1` branch of `magicsim`:

* Blue Farm
* Kinnan
* RogThras
* Sisay

The objective is to create four genuinely competent cEDH pilots capable of competing against human players, not merely AIs that perform well against one another.
All four decks must improve their ability to win quickly, develop resources efficiently, recognise threats, protect their winning attempts and disrupt opponents.
Do not assume that Blue Farm's existing goldfish performance is sufficient.

## 2. Agent organisation and token efficiency
Claude Fable should act as the overseer, lead researcher and architect throughout this training programme.
Fable should delegate routine work to appropriate, less expensive LLMs available in the environment.

### Fable overseer
Responsible for:

* Establishing the training strategy.
* Reviewing significant findings.
* Investigating complicated winning lines and strategic mistakes.
* Designing new specialist capabilities.
* Resolving conflicts between existing specialists.
* Approving architectural changes.
* Preventing regressions.
* Accepting or rejecting proposed improvements.
* Maintaining the overall direction of development.

Fable should not personally supervise routine simulation execution or read every complete game log.

### Simulation agents
Use a relatively inexpensive model, such as Haiku or an appropriate equivalent, for:

* Launching simulations.
* Monitoring simulation progress.
* Detecting stalled games and engine failures.
* Maintaining seed registers.
* Collecting results.
* Running established regression tests.
* Producing structured statistical summaries.

Automate these tasks using scripts wherever possible. Do not spend LLM tokens on tasks that deterministic code can perform reliably.

### Game review agents
Use an economical but sufficiently capable reasoning model, such as Sonnet, for the initial analysis of individual game losses.
These agents should:

* Review structured game digests.
* Identify potentially missed winning opportunities.
* Identify failed execution and development mistakes.
* Identify potential missed disruption.
* Propose alternative legal sequences.
* Group similar failures.
* Escalate complicated or uncertain findings to Fable.

### Implementation agents
Delegate well-defined fixes and regression test development to suitable coding agents.
Fable should provide clear specifications and review their work, rather than implementing every minor change personally.
Use isolated worktrees where appropriate to prevent conflicting edits.

### Token management

* Do not repeatedly load complete game logs into Fable's context.
* Generate compact structured summaries with references to the relevant game records.
* Retrieve full game states only when necessary to investigate a particular finding.
* Deduplicate recurring mistakes before escalating them.
* Maintain persistent documentation so new agents do not have to rediscover previous findings.
* Escalate uncertain or strategically complicated cases rather than accepting superficial analysis.

Use the least expensive model capable of completing each task reliably.
No LLM should participate in actual AI gameplay. LLMs are used only for research, development, analysis and training coordination.

## 3. Training round structure
Each round should consist of 48 four-player games.
Benchmark alternative batch sizes and concurrency settings if a smaller balanced round would provide faster useful development cycles. Do not increase concurrency at the expense of simulation reliability, memory availability or AI search quality.
Divide each round equally across three independent dimensions.

### Table composition

* 24 games containing one of each deck.
* 24 games containing duplicate decks.

Initially use the six possible pairings containing two copies each of two different decks:

* Blue Farm and Kinnan.
* Blue Farm and RogThras.
* Blue Farm and Sisay.
* Kinnan and RogThras.
* Kinnan and Sisay.
* RogThras and Sisay.

Each pairing should appear equally often.
Alternative 2-1-1 compositions may be introduced in future rounds while maintaining balanced representation.
Rotate seating positions fairly.

### Seeds

* 24 games using previously seen regression seeds.
* 24 games using fresh, previously unseen seeds.

Maintain a registry of training, regression, previously used and unseen seeds.
Register fresh seeds before playing them.
Use comparable seeds when evaluating improvements against earlier implementations.

### Game mode

* 24 active goldfish games.
* 24 fully interactive games.

Cross all three dimensions evenly, producing eight groups of six games.
Each deck should have 48 pilot appearances across the complete round.
Freeze the AI implementation and configuration for the duration of the round.

## 4. Active goldfish mode
Goldfish games are competitive four-player races.
Every pilot attempts to win as quickly and efficiently as possible.
Unlike passive goldfish testing, the other three decks actively develop resources and attempt to win themselves.
This allows cards such as Rhystic Study, Mystic Remora, Tymna and Kraum to function under more realistic conditions.
All normal game rules and mandatory effects must remain functional.
However, disable strategic actions intended to:

* Counter opponents' spells.
* Disrupt opponents' development.
* Remove opposing combo pieces.
* Preserve resources for future interaction.
* Delay a winning attempt to obtain protection.

Do not prohibit legal winning actions merely because they affect opponents.
The objective is to find and execute the fastest realistic winning line.

### Goldfish results
Every goldfish game that produces a winner has one winner and three losing pilots.
All three losing performances must be recorded as losses and investigated.
Do not treat them merely as incomplete standalone goldfish attempts.
Determine whether each losing player could have won before the actual winner through better decisions.
Goldfish games are an active training mechanism for speed, development and winning-line competence, not simply a regression test.

## 5. Interactive game mode
Interactive games enable the complete range of AI capabilities:

* Mulligan selection.
* Win finding.
* Win execution.
* Development planning.
* Mana management.
* Tutor selection.
* Card advantage.
* Threat assessment.
* Disruption.
* Protection.
* Resource conservation.
* Combat.
* Strategic selection.

An interactive pilot may choose to delay a win, pursue a protected winning line or conserve resources.
However, it must retain the underlying ability to find and execute the fastest winning line.
Both game modes must use the same underlying card models, development logic and combo engines.
Do not maintain separate implementations of winning combinations.

## 6. Post-round investigation
A completed 48-game round should normally produce 144 losing performances:

* 72 goldfish losses.
* 72 interactive losses.

Investigate every losing pilot.
Draws, engine failures and simulation stalls must be reported separately.
Review agents should conduct the initial investigations using structured game records, with Fable overseeing their findings.
For every losing player answer the following three questions.

### Question 1: Could the player have attempted a win sooner?
Review the game from the opening hand onwards.
Investigate:

* Mulligan decisions.
* Alternative land choices.
* Mana generation and sequencing.
* Resource development.
* Tutor targets.
* Card draw.
* Available win conditions.
* Alternative combo routes.
* Opportunities to win during opponents' turns.

Work backwards from the deck's win conditions.
Identify the earliest realistically achievable winning attempt.
Determine whether the pilot missed an immediately available win or failed to develop efficiently towards a future win.

### Question 2: Would that winning attempt have succeeded?
Investigate:

* Whether the proposed sequence was legal.
* Whether sufficient mana and resources were available.
* Whether the engine could execute the sequence.
* Whether the correct cards would have been available.
* Whether opponents could disrupt the attempt in interactive mode.
* Whether protection was available.
* Whether a better timing window existed.

Distinguish between a demonstrated successful winning line, a plausible alternative and an unsupported hypothetical.
Where necessary, replay the game or relevant position using the alternative sequence.
Do not assume that opponents will make identical decisions after the game state changes.
In goldfish mode, assess whether the alternative line would have beaten the actual winner without deliberate opposing interaction.

### Question 3: Could the winning player have been stopped?
For interactive games, investigate every realistic opportunity throughout the game to prevent or delay the eventual winner.
Consider:

* Counterspells.
* Removal.
* Combo disruption.
* Graveyard disruption.
* Removal of protection.
* Combat.
* Alternative tutor targets.
* Earlier resource conservation.
* Opportunities to disrupt engines before they become threatening.
* Opportunities to cooperate strategically with other players.

Determine whether the pilot failed to recognise the threat, failed to identify an answer, failed to execute an answer or previously spent resources it should have preserved.
For goldfish games, this question is not applicable because disruption is intentionally disabled.

## 7. Specialist development
Every confirmed mistake should lead to one of the following three types of improvement.

### A. Create a new specialist
Where an important decision-making capability is missing, establish a new independently testable heuristic or search-based specialist.
Potential specialists include:

* Mulligans.
* Win finding.
* Win execution.
* Development planning.
* Mana management.
* Tutor selection.
* Card advantage.
* Threat assessment.
* Disruption.
* Protection.
* Combat.
* Resource conservation.
* Individual card mechanics.

Create specialists because demonstrated problems justify them, not simply to expand the architecture.

### B. Improve an existing specialist
Where a specialist identifies the correct objective but makes poor decisions, improve its underlying competence.
Examples include incorrect mana sequencing, poor tutor selection, missing winning combinations or ineffective removal targeting.

### C. Improve strategic selection
Where the specialists produce competent recommendations but the pilot chooses the wrong recommendation, improve the decision-making logic that selects between them.
This may involve adjusting weights, introducing contextual conditions or improving how competing plans are compared.
Do not repeatedly reverse global weights based on the most recent batch's win rates.
Determine why different decisions are appropriate in different game states.

## 8. Particular priority: winning speed and development
Give special attention to all four decks' goldfish winning speed.
Investigate why full development turn planning has previously been disabled and whether a better goal-oriented approach is required.
At the beginning of each meaningful phase, the AI should be capable of identifying:

1. Its available win conditions.
2. Whether an immediate win exists.
3. What resources are missing.
4. Which development plans obtain those resources most efficiently.
5. Which plan is most likely to produce the earliest win.

When no immediate win exists, work backwards from possible winning conditions to establish a development objective.
Do not rely solely on isolated card valuations.
Distinguish mana development, card advantage and tutor strategies by how efficiently they move the deck towards winning.
Validate proposed development improvements against existing implementations rather than simply enabling unproven planning functionality.

## 9. Prevent regression and overfitting
Every confirmed mistake should result in a permanent regression test or reproducible scenario.
Before accepting a change:

* Demonstrate the original failure.
* Demonstrate the improved behaviour.
* Run the relevant existing regression tests.
* Verify the affected winning lines.
* Compare performance against previous accepted builds.
* Check that existing capabilities have not deteriorated.

Never accept a genuine deterioration in underlying winning competence merely because multiplayer win rates improve.
Investigate conflicts between old and new improvements rather than repeatedly reversing changes.
The AI must only use information available to its own seat during gameplay.
Review agents may inspect complete game records, but they must not introduce gameplay logic that depends on hidden cards, unknown library order, future draws or knowledge of particular seeds.
Continue using human games as an independent source of strategic and competence evidence.

## 10. Reporting
Maintain cumulative scoreboards by:

* Deck.
* Game mode.
* Table composition.
* Seen and unseen seeds.
* Specialist.
* Training round.
* AI implementation version.

Report:

* Games played.
* Wins and losses.
* Winning-turn distributions.
* Wins by turns one through ten.
* Missed faster wins.
* Failed winning attempts.
* Failed winning-line execution.
* Development mistakes.
* Missed disruption.
* Protection failures.
* Incorrect specialist selection.
* Self-inflicted losses.
* Losses with no identifiable improvement.
* Unresolved cases.
* Regression test results.
* Simulation throughput.
* LLM usage where measurable.

Maintain separate goldfish and interactive performance measures.
Do not hide weaknesses in one mode behind improvements in the other.

## 11. Continuous training cycle
Repeat the following process throughout the available training period:

1. Freeze the current validated implementation.
2. Run the balanced 48-game batch.
3. Generate structured game summaries.
4. Delegate initial loss reviews.
5. Have Fable evaluate significant findings.
6. Consolidate recurring problems.
7. Design and implement specialist improvements.
8. Validate every change.
9. Commit and document accepted improvements.
10. Begin the next round.

Do not stop merely because progress plateaus.
Investigate whether the limitation lies in the card model, game-state representation, search algorithm, development planning, execution layer, strategic selector or simulation engine.
Do not lower existing targets without explaining why and obtaining approval.
The end goal is four fast, competent and strategically intelligent cEDH pilots whose skills generalise beyond our existing self-play environment.
