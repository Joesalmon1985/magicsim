# Brief v12: persistent plans over several turns (the owner's words, 29 Dec 2026)

Applies after the swap test, the all-new and all-old replays and the root cause analysis, as far as the evidence supports it. Word for word:

Please continue the swap experiment, the all-old versus all-new comparative games, and the proposed root cause analysis as currently planned. Do not interrupt or contaminate those experiments by modifying pilot behaviour before they are complete.
However, I would like to introduce an architectural direction for the subsequent improvement work.
1. Persistent multi-turn planning
I believe an important missing capability in the new pilots may be a persistent, modular, algorithmically generated multi-turn game plan.
Rather than focusing exclusively on the next action, the current turn, or an immediately available winning sequence, I want each pilot to maintain a continually updated understanding of how it intends to progress towards winning over multiple turns, alongside how it intends to manage its opponents.
Investigate this hypothesis using the swap results, paired game reports, recorded decisions and root cause analysis. Do not assume it is correct without evidence.
Where appropriate, develop solutions to the identified problems through the introduction or improvement of this planning architecture, rather than adding isolated patches, special cases and vetoes that recreate the technical debt of the old pilots.
2. Universal algorithms rather than deck-specific planners
The planning architecture must be generic, modular and algorithmic.
I do not want separate development, interaction or tactical planning algorithms for every deck.
Instead, the same underlying planning algorithms should operate using:

* The current observable game state.
* The deck's available cards and their structured capabilities.
* Known combinations and interactions.
* Resource availability and dependencies.
* Opponent assessments.
* Configurable strategic attributes.

Deck-specific knowledge should primarily exist as data and configuration, not duplicated decision-making logic.
Ultimately, we want to support the entire Magic card pool and a large variety of decks through shared capabilities, card descriptions, combination definitions and reusable tactical algorithms.
Do not attempt to populate the entire card pool during this task. Establish the right architecture using the existing six decks, while ensuring that the design can scale.
3. Three levels of planning
Investigate a hierarchy consisting of:
Multi-turn game plan
A persistent, conditional plan that describes:

* Primary and alternative winning routes.
* Estimated distance from completing each route.
* Missing cards, resources and capabilities.
* Intermediate developmental objectives.
* Expected milestones over the next several turns.
* Opposing threats.
* Planned interaction and protection.
* Resource commitments.
* Conditions that would invalidate or alter the plan.

Turn plan
A concrete sequence of objectives and actions for the current turn, derived from the multi-turn game plan and updated when relevant circumstances change.
Action plan
A complete, executable description of an individual action, including targets, timing, modes, tutor selections, exact mana payments and additional costs.
Reuse and extend existing action and turn-planning infrastructure wherever appropriate.
Do not create redundant planning systems with competing responsibilities.
4. Structured game plans
Plans must be stored as typed, executable, machine-readable structures rather than natural-language instructions.
Their human-readable descriptions should be generated from these structures for reporting purposes.
Each plan should specify its objectives, dependencies, resource requirements, estimated outcomes, assumptions, risks, alternatives and invalidation conditions.
Avoid rigid scripts that assume opponents will pass or that unknown cards will be drawn.
Distinguish between:

* Mechanically verified sequences.
* Conditional sequences.
* Probability-based estimates.
* Uncertain future possibilities.
* Search results that remain incomplete.

Ensure the architecture never confuses the absence of a discovered plan with proof that no feasible plan exists.
5. Explicit resource accounting
Introduce or strengthen a single authoritative resource and commitment ledger.
This should distinguish:

* Actual available mana.
* Floating mana.
* Potential mana generation.
* Restricted mana.
* Specific available mana sources and colours.
* Mana committed to future actions.
* Mana reserved for protection or interaction.
* Discretionary resources.

Apply equivalent principles to cards in hand, life, land drops, activated abilities, graveyard fuel, tutors, recursion and other relevant resources.
Cards should be associated with their contextual capabilities and the plans that depend on them.
Resource reservations must be conditional and revisable. An emergency defensive action may justify breaking a reservation, but the pilot should understand the consequences of doing so.
Use this architecture to address problems such as paying optional taxes with mana required to complete a win, sacrificing important stax pieces, discarding essential combo components and spending protection before it is needed.
6. Persistent opponent assessment
Every pilot should maintain an explicit assessment of each opponent using observable information only.
This should include:

* Public battlefield, graveyard and command-zone information.
* Cards observed in hand and total hand size.
* Available and potentially available mana.
* Known and inferred winning routes.
* Estimated readiness to win.
* Relevant engines and restrictions.
* Vulnerability to available interaction.
* Potential consequences of allowing their position to develop.

Distinguish known facts from uncertain inferences. Never use hidden information unavailable to a human player.
Threat evaluation should be contextual and outcome-based rather than merely assigning static threat scores to particular card names.
The pilot's multi-turn plan should account for whether opponents may win before its own projected victory, and identify feasible ways of interacting with them.
7. Efficient incremental planning
The game plan must be persistent and cheap to maintain.
Do not perform a complete multi-turn search at every priority prompt.
Investigate:

* Incremental state updates.
* Cached card and combination facts.
* Dependency-based invalidation.
* Reuse of existing plans.
* Bounded tactical searches.
* Replanning when relevant assumptions change.
* Different levels of analysis for routine and significant decisions.

An ordinary priority pass should require minimal computation. A major change to the battlefield, an opponent approaching victory or the loss of a critical combo piece may justify more substantial replanning.
Measure the computational consequences of the new planning architecture.
8. Generalised card and combination knowledge
Develop the architecture towards a shared vocabulary for card capabilities, costs, conditions, effects and interactions.
Combinations should describe required capabilities, components, resource inputs, outputs, repeatable sequences, restrictions, vulnerabilities and ways to convert their outputs into victory.
Where practical, the planner should identify interchangeable components and discover valid interactions through generalised algorithms.
For unusual cards requiring custom implementation, place that logic at the card or reusable capability level, rather than introducing deck-specific tactical algorithms.
The ultimate goal is that adding a new deck primarily involves providing its deck list, filling gaps in card and combination knowledge, and configuring or learning its strategic preferences.
9. Use the investigation findings to guide implementation
After completing the current comparative experiments, revisit each root cause through this proposed architecture.
For example:

* Poor development may be addressed through explicit multi-turn objectives and distance-to-win evaluation.
* Poor tutor choices may be addressed through dependency-aware planning.
* Wasted mana may be addressed through resource commitments.
* Sacrificing important stax pieces may be addressed through contextual opponent assessment.
* Missing interaction may be addressed through defensive planning and a complete set of tactical alternatives.
* Poor recovery may be addressed through plan invalidation and alternative routes.

However, do not force every problem into the multi-turn planner. A broken XMage interface should be repaired at the interface. An incorrect card effect should be repaired in the card model. Incorrect execution should be repaired in the execution layer.
Maintain clear architectural ownership.
10. Preserve the distinction between tactics and strategy
The tactical system must identify and correctly evaluate feasible options.
The strategic system should select between those options using configurable attributes, ultimately subject to evolutionary and neural network training.
For example, correctly calculating the cost and consequences of attempting an unprotected win is tactical intelligence. Deciding whether to accept that risk is strategic judgement.
Ensure aggressive, defensive, patient, daring and cautious strategies can all be enacted using the same underlying tactical framework.
Do not permanently encode the old pilots' strategic preferences simply because they currently win more often.
11. Implementation and validation
Once the current experiments and root cause analysis are complete:

1. Assess this architectural proposal against the actual findings.
2. Identify which existing components can be reused or extended.
3. Establish architectural contracts and measurable acceptance criteria.
4. Prototype the planning architecture against representative historical failures.
5. Implement it incrementally where the evidence supports doing so.
6. Transfer useful tactical and analytical intelligence from the old pilots.
7. Validate improvements using differential testing against the frozen old and new benchmarks.
8. Create generalised property tests and held-out scenario variations.
9. Replay the Round A decisions.
10. Rerun the complete Round A games.
11. Validate on unseen game seeds.
12. Commit and push the architecture, implementation, tests and evidence.

Use subagents for focused investigations, independent validation and isolated implementation work, while maintaining single ownership of overlapping architectural components and avoiding unnecessarily complex merges.
Preserve the old pilots, the current new pilots and the experimental baselines.
Do not introduce new decks or commence evolutionary training yet. Do not replace the playable pilots without my explicit approval.
The success criterion is not merely that the new pilots win more games. It is that they acquire a general-purpose understanding of how to develop and execute coherent game plans, manage opponents, preserve resources, recover from disruption and progress towards victory, without requiring separate tactical algorithms for every deck.
I would like this to be the foundation for improving the new pilots following our current investigation, provided the evidence supports it.
