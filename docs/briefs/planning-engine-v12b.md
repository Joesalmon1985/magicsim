# Brief of 30 December 2026: V12 revised, a shared, persistent, branching multi-turn planning system

The owner's words, saved unchanged. It follows and refines `planning-architecture-v12.md`. Added with it: use only lower-model subagents, keep all work on one branch, avoid complex merges.

Following the completion of the current swap tests, paired replays and root cause analysis, I want you to review and revise the V12 architecture around a shared, modular, persistent, branching multi-turn planning system.
Preserve the old pilots, the existing new pilots and their performance baselines. Develop this architecture incrementally behind feature flags, without introducing additional decks yet.

## Core architecture
Clearly separate the following responsibilities:

1. Game state analysis.
2. Card knowledge, capabilities and combination recognition.
3. Legal action generation.
4. Branching multi-turn action search.
5. Multidimensional state and path evaluation.
6. Strategic path selection.
7. Persistent active planning.
8. Tactical execution through XMage.
9. Outcome validation and replanning.

The tactical system should discover what is possible. The strategic system should choose what is desirable. The execution system should reliably implement the selected actions.

## Branching planning
Develop a shared planning engine that explores individual actions and their resulting game states, initially from the current turn (TN) through TN+2.
Branches should be based on specific actions: playing lands, casting spells, activating abilities, choosing targets, tutoring, selecting modes, attacking, blocking, interacting, protecting and passing priority.
Combine forward action search with backward planning from winning combinations and other desirable outcomes. Include defensive planning based on the other players' projected capabilities and threats.
Investigate the actual branching width, action depth, number of distinct states and computational cost using representative opening hands and recorded game states across all existing decks.
Make the following independently configurable:

* Turn horizon.
* Action depth.
* Branching width.
* Beam width.
* Computational budget.

Use adaptive search, safe state equivalence, caching and pruning to control computational complexity. Preserve strategically diverse alternatives. Do not prune away viable defensive, proactive, aggressive, cautious or resource-development paths simply because the current heuristic prefers another approach.

## Path evaluation
Evaluate projected game states at each turn and retain separate features for:

* Estimated win probability and distance to win.
* Mana generation, colours, restrictions and open mana.
* Cards drawn, cards seen and accessible resources.
* Board development.
* Damage and combat potential.
* Interaction opportunities.
* Protection opportunities.
* Individual opponent threat assessments.
* Risk, resilience and recovery potential.

Distinguish verified outcomes from probabilistic estimates. Never use hidden opponent information or the actual future library order.
These evaluation features must ultimately be suitable as inputs for evolutionary training and neural networks. Do not permanently embed strategic preferences within the tactical planner.

## Persistent plans
Maintain one authoritative active plan per pilot, stored as a typed data structure and exported in a human-readable format to game reports.
The plan should specify concrete actions by turn, conditional future actions, prerequisites, resource commitments, anticipated outcomes and replanning triggers.
Perform full planning at appropriate intervals, local replanning after material changes, and cheap validation at every decision. Do not unnecessarily repeat the entire search or introduce excessive file I/O.
Record every material decision to change or abandon a plan, including the evidence supporting that decision.

## Shared card knowledge
The architecture must be reusable across multiple deck pilots without duplicating tactical algorithms.
Use the complete deck list, structured card classifications, mechanical capabilities, combination requirements and verified combination recipes.
Investigate how known combinations can be represented declaratively and how additional combinations can be discovered from compatible capabilities and verified mechanically.
Card tags must not substitute for accurate descriptions of costs, effects, timing, restrictions and dependencies.

## Existing failures
Use the completed root cause analysis to introduce regression tests and guide implementation.
Classify existing failures as:

* Interface failures: incorrect observations, illegal requests or state desynchronisation.
* Tactical failures: failing to discover or execute an achievable action or sequence.
* Strategic failures: selecting one valid strategic path over another.

Fix interface failures in the interface and state representation.
Fix tactical failures in shared analysis, action generation, planning or execution components wherever possible, rather than introducing deck-specific patches.
For strategic decisions, ensure the viable alternatives can both be discovered and executed. Leave their relative desirability configurable for future training.
Do not force planning-based solutions onto failures whose root causes lie elsewhere.

## Implementation and testing
Implement this incrementally:

1. Audit state representation and action generation.
2. Measure real search complexity.
3. Establish accurate single-turn branching search.
4. Demonstrate tactical improvements on recorded failures.
5. Extend to two- and three-turn planning.
6. Introduce persistent plans and targeted replanning.
7. Integrate opponent threat, interaction and protection analysis.
8. Compare against the current old and new pilots.

At each milestone, use regression tests, exact-state decision comparisons, matched game deals and unseen test games.
Compare different planning horizons, action depths and search widths under equivalent computational budgets. Include ablation tests to establish whether persistence, forward search, backward planning and defensive planning independently improve performance.
Do not use game win rates alone. Measure tactical accuracy, win readiness, plan feasibility, missed opportunities, resource wastage, interaction effectiveness and decision latency.
Before implementation, produce an architectural assessment identifying reusable components, missing capabilities, implementation risks, proposed interfaces, milestones and measurable acceptance criteria.
The eventual goal is a shared tactical planning engine capable of reliably discovering and executing viable plans across different decks, with a separately trainable strategic decision-making system.

## Added the same day (30 December), the owner's words in short
Before proceeding a pre-mortem: 24 hours on, much code, pilots still weaker; name the likely reasons and change the approach. No large overhaul without better play on the way. Infrastructure, documents and passing tests are not progress.
A small working slice first: plays, search, valuation, choice, execution. Check that important legal plays are found before searching deeper. Check projected positions against XMage. Keep the tactical knowledge of the old pilots.
No classification of the card pool and no general combo discovery before value is shown with present cards. Recorded positions and short replays for the work, multiplayer rounds only at milestones. Independent checks for discovery, projection, valuation, execution and cost.
Explicit stopping points. Historical failures with counterexamples and unseen positions. At each milestone named decisions that are now better, with evidence from play. If planning does not address the main causes, stop and reconsider. "The primary deliverable is improved pilot competence, not completion of the proposed architecture."
