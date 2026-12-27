<!-- The owner's brief of 27 December 2026, about 23:00, word for word. It pauses rounds, single repairs and incremental changes. -->

MagicSim — fundamental architecture review and greenfield redesign assessment
Pause the current cycle of gameplay testing, individual misplay repairs and incremental architectural changes.
We have made considerable progress, but I am concerned that the recurrence of previously fixed bugs, the growing complexity of the pilots and the number of overlapping components suggest we may be approaching the limits of the current architecture.
I want you to undertake a fundamental, critical review of the software, including seriously considering whether a fresh implementation would be preferable to continuing to refactor the existing one.
1. Preserve everything we have achieved
Before undertaking this work:

* Preserve the existing six deck pilots, historical builds, deck lists, card knowledge, training reports and regression tests.
* Commit and checkpoint all existing work, clearly identifying any unfinished changes.
* Establish the current implementation as a reference against which alternative implementations can be measured.
* Do not delete or replace the existing working pilots.
* Do not introduce any new decks.
* Undertake any experimental redesign on a separate branch.

The objective is to retain everything we have learned about Magic whilst reconsidering how that knowledge is represented and used.
2. Reconsider our classification of failures
We previously distinguished between two types of failure. I now believe there are three.
Type 1 — Tactical: The pilot fails to identify or correctly execute a tactic, despite having accurate information about the game state.
Examples include incorrect tutor targets, inefficient mana allocation, incorrect sequencing, failure to complete a combo, failure to recover a combo piece and failure to identify an available way to remove a stax piece.
Type 2 — Strategic: The pilot selects an inferior objective or makes a questionable choice between otherwise mechanically valid alternatives.
Examples include whether to attempt an unprotected win, develop the board, hold up interaction, expend a counterspell or wait for a better opportunity.
These decisions should ultimately be determined through evolutionary training and neural networks, not permanently hardcoded strategic preferences.
Type 3 — Interface: The software fails to correctly understand or interact with XMage.
Examples include:

* Incorrect interpretation of the game state.
* Incorrect mapping between game objects and their identifiers.
* Correct decisions being translated into incorrect commands.
* Incorrect handling of payment, targeting or mode-selection prompts.
* Failure to recognise that an action was rejected.
* Incorrect tracking of stack objects and resolution.
* Failure to recognise game-state changes.
* Differences between replayed positions and live games.

Revisit the historical failure register using this classification. Identify root causes and secondary contributing factors. Do not automatically assume a failed tactic indicates defective tactical intelligence.
Quantify how many failures and recurring failures belong to each category. Explicitly mark uncertain classifications rather than guessing.
3. Find all implicit state machines
Find and document every implicit state machine in the application, including those represented through flags, shared mutable state, cached values, textual intentions, conditional chains and combinations of independent components.
Pay particular attention to:

* Turn planning.
* Mulligans.
* Combo execution.
* Infinite and finite loops.
* Mana generation and payment.
* Tutoring.
* Spell casting.
* Mode selection.
* Target selection.
* Trigger handling.
* Stack management.
* Counter wars.
* Resource reservation.
* Interrupted plans.
* Plan recovery and abandonment.
* Strategic commitments.
* Communication with XMage.

Identify state transitions, ownership, invariants, invalid states, duplicated state and potentially contradictory transitions.
Consider whether explicit, typed state machines or other simpler abstractions would substantially improve reliability.
Do not introduce state machines unnecessarily where ordinary pure functions or straightforward data transformations would be sufficient.
4. Design the elegant greenfield solution
Knowing everything you know now about the project, the six decks, XMage and the historical failures, ask yourself:
If we were starting this project from scratch today, what would the simplest, most reliable, maintainable and performant architecture look like?
Do not allow the existing architecture to constrain this thought experiment.
Investigate a design with clearly separated responsibilities for:

1. XMage communication and protocol handling.
2. Game-state normalisation and analysis.
3. Reusable card capabilities and mechanical rules.
4. Generation of feasible tactical plans.
5. Strategic selection between tactical plans.
6. Deterministic execution of selected plans.
7. Verification, interruption handling and replanning.
8. Learning, evaluation and training.

Consider whether each of these responsibilities has sufficiently clear inputs, outputs and ownership.
In particular, consider an architecture where tactical planning generates complete plans containing:

* Objectives.
* Preconditions.
* Exact actions.
* Card and permanent identities.
* Mana and alternative payment requirements.
* Targets and modes.
* Expected state changes.
* Resources consumed and preserved.
* Known uncertainties.
* Failure conditions.
* Recovery options.

The strategic layer should select between valid plans, not independently decide how individual cards are paid for, targeted or resolved.
The execution layer should follow the selected plan and should not independently introduce strategic preferences or contradictory recommendations.
When circumstances change, it should report the discrepancy and request replanning rather than silently abandon or override the intended tactic.
Consider whether the current adviser-and-arbitration architecture is inherently prone to conflicting responsibilities, and whether alternatives would be materially better.
Challenge my proposed architecture too. Do not adopt it blindly if you identify a simpler or more effective solution.
5. Separate deck knowledge from execution machinery
Each deck should retain its own pilot and deck-specific tactical knowledge.
However, shared capabilities should be implemented once wherever sensible.
For example:

* Mana allocation and payments.
* Tutor execution.
* Counterspell selection and targeting.
* Graveyard recovery.
* Alternative costs.
* Stax recognition and removal.
* Combo-loop execution.
* Combat.
* Resource reservation.
* Plan interruption and recovery.

Investigate whether card-specific knowledge can be represented declaratively through composable capabilities, effect descriptions, prerequisites and tactical recipes rather than scattered card-specific exceptions.
Avoid unnecessarily duplicating XMage's rules engine.
XMage remains authoritative for actual rules execution. The pilot needs an accurate planning representation, with explicit uncertainty wherever its representation is incomplete.
6. Investigate radical simplification
Challenge yourself to determine how much of the existing codebase could be eliminated without losing functionality.
Identify:

* Duplicate calculations.
* Competing sources of truth.
* Overlapping planners.
* Contradictory advisers.
* Repeated card-specific exceptions.
* Rules compensating for earlier rules.
* Unnecessary fallback behaviour.
* Excessive coupling.
* Mutable state without clear ownership.
* Logic that operates on textual explanations rather than structured data.
* Legacy abstractions that no longer earn their complexity.

Consider what would be required to remove half the pilot codebase while retaining its capabilities.
This is a challenge to unnecessary complexity, not an arbitrary deletion target. Do not remove useful functionality simply to reduce line count.
7. Investigate orders-of-magnitude performance improvements
Profile the application and establish where time is actually spent, separately measuring:

* XMage.
* Communication overhead.
* Game-state construction.
* Tactical analysis.
* Search algorithms.
* Card evaluation.
* Strategic selection.
* Execution.
* Logging and reporting.
* Repeated calculations.
* Simulation orchestration.

Consider what would be required to make the pilots 10x and eventually 100x faster.
Investigate opportunities for incremental state updates, caching, memoisation, bounded search, parallel simulation and elimination of unnecessary analysis during committed execution.
Do not sacrifice tactical competence for speed.
Distinguish achievable improvements in pilot performance from limitations imposed by XMage itself. Measure improvements empirically against equivalent workloads.
8. Convert historical bugs into executable specifications
Review every historical failure and its existing tests.
Where appropriate, convert individual bug fixes into general properties, invariants, parameterised tests and regression scenarios.
Examples of properties include:

* A payment cannot use the same resource twice.
* A planned action cannot consume a resource required by a later step unless the plan accounts for its replacement.
* A tutor must select an eligible card that fulfils its selected objective.
* A declared combo cannot rely on an ability prohibited by a permanent in play.
* An executor cannot change targets without a valid reason.
* An action rejected by XMage cannot be recorded as successful.
* A completed plan must satisfy its declared objective.
* An interrupted plan must either recover, replan or terminate with an explicit reason.
* The pilot must never access unavailable hidden information.
* Strategic attributes must not alter mechanical legality or corrupt execution.

For historical bugs that cannot meaningfully be generalised into properties, retain specific regression tests.
Test positive and negative positions, variations of known failures, and sequences of actions rather than isolated decisions alone.
A bug is not demonstrated to be fixed merely because the previous incorrect action is no longer selected. Demonstrate that the intended correct outcome can now be achieved.
Establish independent tests of the XMage interface using predefined correct instructions, so we can distinguish mechanical pilot errors from interface errors.
9. Audit all agent-facing instructions and documentation
Audit all unstructured agent-facing text in the repository, including AGENTS.md, skills, Cursor rules, training instructions, architecture documents and specifications.
Identify:

* Contradictory instructions.
* Outdated instructions.
* Repeated instructions.
* Ambiguous requirements.
* Requirements that could instead be enforced automatically.
* Instructions that depend upon Claude remembering them across sessions.

Replace as much normative guidance as practical with executable code, types, schemas, lints, architectural dependency checks, invariants and tests.
For example, if only one module should own payment decisions, enforce that boundary where practical rather than merely documenting it.
Retain documentation that explains architectural rationale, project objectives, Magic-specific knowledge and important trade-offs that cannot be adequately represented in code.
Empirically investigate which instructions actually earn their place in the context window. Compare controlled documentation variants on representative tasks and assess correctness, regressions, context consumption and completion time.
Do not remove valuable documentation merely because it cannot be replaced with executable code.
10. Compare three approaches objectively
Produce three credible candidate approaches:
A. Incremental improvement: Retain the current architecture and improve its boundaries, interfaces and regression testing.
B. Substantial refactoring: Preserve existing tactical knowledge and algorithms but replace the orchestration, state management and execution architecture.
C. Greenfield implementation: Build a fundamentally simpler new pilot architecture, initially alongside the existing system, migrating proven tactical capabilities into it.
For each approach, evaluate:

* Expected tactical reliability.
* Interface reliability.
* Regression risk.
* Code complexity.
* Maintainability.
* Performance.
* Migration cost.
* Testability.
* Extensibility to hundreds of future deck lists.
* Suitability for evolutionary and neural network training.
* Ability to preserve current pilot capabilities.
* Likelihood of eliminating the underlying causes of recurring failures.

Do not assume that preserving the existing architecture is inherently safer, or that a rewrite is inherently better.
Where feasible, develop a small alternative architectural prototype on a separate branch, rather than relying entirely on theoretical arguments.
Use a representative vertical slice involving mana allocation, tutoring, combo execution, protection and interruption handling. Include at least one historically difficult tactical failure and one interface failure.
Compare the prototype with the existing implementation using identical scenarios and seeds, recording correctness, execution speed, complexity and regression behaviour.
11. Preserve our ultimate training objective
The long-term aim is that every deck pilot is mechanically competent and can reliably execute all of its viable tactics.
The future evolutionary algorithm and neural network should primarily determine strategic behaviour, including:

* Aggression versus defensiveness.
* Daring versus caution.
* Proactivity versus passivity.
* Immediate development versus resource preservation.
* Commitment versus flexibility.
* Attempting a win now versus waiting for protection.
* Interaction priority.

Strategic choices should eventually be determined dynamically from the game state and the pilot's trained attributes.
In the meantime, we can use reproducible randomised strategic choices and forced objectives to test whether the pilots are capable of executing all available strategic paths.
Ensure the proposed architecture supports this cleanly, without requiring the neural network to compensate for defective tactics or unreliable interface behaviour.
12. Deliverables and next steps
Produce a detailed but evidence-based architectural review containing:

1. The revised failure classification and root-cause analysis.
2. A map of the current architecture and its implicit state machines.
3. Identification of the main causes of recurring failures.
4. Performance profiling results.
5. A proposed greenfield architecture.
6. A comparison of the three architectural approaches.
7. Prototype and benchmark results where feasible.
8. A proposed testing and migration strategy.
9. A clear recommendation on whether to retain, substantially refactor or replace the current pilot architecture.
10. Measurable acceptance criteria for the recommended approach.

Be candid about the weaknesses of your own previous work.
Prioritise elegance, correctness, explicit ownership, testability and performance over preserving architectural decisions merely because considerable effort has already gone into them.
Do not proceed with an irreversible rewrite or replace the current pilots without my approval of the recommendation.
I would rather spend time establishing a fundamentally sound architecture now than continue indefinitely correcting recurring misplays in an architecture that makes them difficult to eliminate.
