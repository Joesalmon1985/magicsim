<!-- The owner's brief of 31 December 2026, word for word but for a folder name. It governs from now on. -->
MagicSim — Continuous pilot development programme
You have an initial 72-hour development window, potentially extending indefinitely until I instruct you to stop. Token availability is limited. Prioritise automated computation, testing, analysis and implementation over lengthy discussion.
Read the existing briefs, restart document and latest comparative results. Continue from the existing repository rather than restarting the architecture.
The primary objective is to develop genuinely competent, modular and reusable deck pilots capable of playing a diverse range of Commander decks.
1. Preserve existing pilots
Maintain immutable versions:

* A: Original old pilots.
* B: New pilots before the recent repairs.
* C: Latest repaired new pilots.
* D: Next-generation pilot developed during this programme.

Preserve the playable version. Do not merge experimental changes into main without permission.
All further behavioural improvements belong in D or subsequent versioned descendants.
2. Address immediate operational problems
Before launching large experiments, prioritise the demonstrated computational and execution faults:

* Decisions taking minutes rather than milliseconds or seconds.
* Unbounded nested searches.
* Repeated actions that achieve nothing.
* Unnecessary abandonment and recreation of plans.
* Optional infinite loops that force draws.
* Failure to make progress while executing a combination.

Establish a computational budget shared across nested searches and a safe fallback that retains the best validated action available when the budget expires.
Add positive and negative regression tests.
Timebox this initial work. Do not indefinitely delay introducing the expanded deck pool while attempting to eliminate every remaining fault in the existing six decks.
3. Introduce the expanded deck pool
Locate and introduce the additional decks already prepared for this project (the Battle Box folder).
Organise them by:

* Commander bracket.
* Colour identity.
* Archetype.
* Primary and secondary strategies.
* Resource requirements.
* Known victory conditions and combinations.

Audit which existing pilot versions can genuinely support each deck.
Do not silently rewrite frozen pilots or substitute undocumented fallback behaviour. If a version cannot support an unfamiliar deck, record that limitation explicitly and distinguish it from poor gameplay.
Provide shared, versioned deck metadata and card knowledge where compatible.
Expand structured card knowledge to encompass the cards present in the new decks, including their capabilities, costs, restrictions, interactions, synergies and combination requirements.
Prefer shared mechanical descriptions and declarative combination data over deck-specific tactical code.
Do not attempt to classify the entire Magic card pool before starting games.
4. Run large matched multiplayer experiments
Extend the successful tr-f01 methodology to the expanded deck pool.
For each matched set, change only the focal pilot whilst preserving:

* Deck lists.
* Opponent pilot versions.
* Seating.
* Initial library orders.
* Random seed configuration.
* Initial game conditions.

Allow legitimate gameplay divergence after different decisions are taken.
Compare A, B and C wherever supported. Where A cannot support the deck, compare B and C and explicitly record the limitation.
Use comparable-bracket opponents, balanced archetypes and representative table configurations.
Prioritise coverage of the entire expanded deck pool before increasing repetitions. Subsequently run more matched deals to obtain meaningful evidence across archetypes and brackets.
Establish development and held-out validation seeds in advance.
Apply consistent external runtime limits and record all timeouts, hangs, unsupported decks and incomplete games.
5. Systematically investigate losses
For every matched deal where a newer pilot loses and another version of the same deck wins, automatically extract the relevant decision divergences.
Identify:

* First decision divergence.
* First demonstrably inferior decision.
* Available alternative actions.
* Candidate plans and their evaluations.
* Subsequent consequences.
* Whether the winning alternative was discoverable and executable by the losing pilot.

Classify failures as:

* Strategic prioritisation.
* Tactical discovery.
* Tactical planning.
* Tactical evaluation.
* Execution.
* Interface.
* Computational limitations.
* Missing card or combination knowledge.
* Chance or reasonable decisions with unfavourable outcomes.

Do not assume the winning pilot made the correct decision merely because it won.
Use counterfactual replays where practical to demonstrate causation.
Automatically group failures by underlying cause and prioritise those affecting the greatest number of decks and games.
Include the existing tr-f01 losses in this analysis, particularly problems occurring during preparation and development rather than solely on winning turns.
6. Develop the fourth pilot generation
Develop D using the evidence obtained from comparative games.
Prioritise generalisable improvements to:

* Card understanding.
* Combination knowledge.
* Mana generation and payment.
* Legal action discovery.
* Resource and board evaluation.
* Tutor selection.
* Combat.
* Interaction and protection.
* Planning and sequencing.
* Plan execution and repair.

Maintain the distinction between tactical feasibility and strategic desirability.
Fix mechanical and tactical failures algorithmically. Ensure strategic alternatives remain available and configurable for eventual evolutionary and neural network training.
Avoid hardcoding solutions to individual lost games.
Turn demonstrated errors into executable regression tests, including counterexamples and unseen variations.
7. Progress the multi-turn planning architecture
The persistent multi-turn planning architecture previously discussed remains incomplete.
Following the initial operational repairs, investigate and prototype it as a separate, feature-flagged improvement to D.
Reuse existing state, action generation, projection, search, evaluation and execution components.
The intended system should:

* Explore branching paths of individual cards played and abilities activated.
* Initially evaluate the current turn, TN+1 and TN+2.
* Independently configure action depth, branching width, beam width and computational budget.
* Evaluate win potential, mana, cards, damage, board development, interaction, protection and opponent threats.
* Maintain a concrete, readable sequence of actions organised by turn.
* Represent unknown draws and opponent actions as uncertainty rather than known facts.
* Preserve resources required by later steps.
* Validate and repair the active plan throughout the game.
* Replan when circumstances materially change.

Combine forward action search with backward analysis of victory conditions.
Compare planning horizons and persistence against the existing planner under equivalent computational budgets.
Do not undertake another wholesale architectural rewrite. Establish individual working improvements and demonstrate their benefits.
8. Retest the improvements
Freeze each meaningful generation of D and replay the relevant matched development deals.
Subsequently compare against A, B and C on fresh, held-out deals wherever those versions are supported.
Measure:

* Matched wins gained and lost.
* Performance by deck, archetype and bracket.
* Win readiness and conversion.
* Development efficiency.
* Card and mana utilisation.
* Combat effectiveness.
* Interaction and protection.
* Mechanical, tactical and interface errors.
* Decision latency and computational cost.
* Hangs, timeouts and draws caused by pilot failures.

Distinguish improvements in internal evaluations from genuine improvements in gameplay.
Report uncertainty honestly. Do not draw strong conclusions about individual decks from very small samples.
9. Minimise token consumption
Operate primarily through executable scripts, tests and structured data.

* Automate routine game comparisons and failure extraction.
* Do not repeatedly read entire game logs.
* Use low-cost subagents for specific, bounded investigations.
* Independently verify important subagent findings.
* Assign disjoint files or investigations to subagents to avoid complex merges.
* Group recurring failures rather than investigating every occurrence independently.
* Avoid lengthy progress commentary.
* Prefer concise, periodic reports containing results, blockers and next actions.
* Record findings in tests and structured definitions instead of expanding documentation unnecessarily.

Maintain a concise restart file containing current versions, unfinished work, experimental configurations, outstanding failures and immediate next steps.
Ensure subsequent sessions can resume without requiring the entire conversation history.
10. Manage disk space autonomously
You have permission to delete redundant raw game logs, old scratch directories, temporary analyses, caches and superseded experimental outputs once they are no longer required.
Before deleting game logs, preserve:

* Experimental configurations and seeds.
* Exact pilot versions.
* Results and summary statistics.
* Relevant decision states.
* Evidence supporting identified failures.
* Necessary regression fixtures and reproducibility information.

Compress or retain important recordings where required.
Do not delete my personal games, deck collections, uncommitted work, frozen pilots, active runs, required engine files or evidence needed for outstanding investigations.
Maintain a lightweight cleanup register.
Routine safe cleanup does not require further approval.
Monitor disk, memory, CPU utilisation and game throughput. Avoid running expensive analysis alongside games if doing so materially harms performance.
11. Continuous operation
Use the first 72 hours approximately as follows:

* Hours 0–6: Operational repairs, deck integration and preflight.
* Hours 6–30: Large baseline comparison across the expanded deck pool.
* Hours 30–50: Root cause analysis and development of D.
* Hours 50–70: Targeted replays and independent comparative testing.
* Hours 70–72: Consolidated results and preparation of the next cycle.

Adapt these timings based on measured throughput. Protect sufficient time for independent testing.
The 72 hours are an initial planning horizon, not a stopping point.
After the initial programme, continue through successive cycles of comparative testing, root cause analysis, implementation and retesting until I explicitly instruct you to stop.
Commit and push verified improvements regularly.
If session limits interrupt work, leave a clean and immediately resumable checkpoint.
Do not begin evolutionary or neural network training yet. Do not introduce decks beyond the agreed expanded pool or replace the existing playable pilots without permission.
The primary objective is improved playing competence and generalisation, not architectural completeness, increased code volume or additional passing tests alone.
Start now.
