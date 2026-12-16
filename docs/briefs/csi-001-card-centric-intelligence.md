Magicsim — Card-Centric Strategic Intelligence (CSI-001)
Do not graduate Blue Farm yet or accept the lowered performance targets.
Instead, freeze the current Blue Farm pilot as our reference implementation and develop a new card-centric strategic intelligence architecture.
Focus exclusively on Blue Farm until this approach has been implemented, tested and evaluated.
1. Objective
The existing AI predominantly scores immediately available actions using generalist, competitive and card-specific specialists.
We want to reverse this relationship.
The new AI should first evaluate the strategic potential of every relevant card in light of the current game state, then use the combined intelligence of those cards to decide what action to take.
Every card should effectively have its own lightweight strategic adviser.
These are deterministic Python heuristics, not LLM agents, threads or separate processes.
2. Preserve the reference pilot
Freeze the current implementation and configuration, including SCS-001, as BlueFarm-Reference-v1.
Record the exact commit, configuration, decklist, engine version and existing validation results.
The reference achieved:

* 78% goldfish wins within ten turns.
* Median winning turn of seven among successful games.
* 20% of games won within five turns.
* 97.5% conversion of recognized ready winning lines.
* Zero self-inflicted losses in its latest 50-game validation.

Develop CSI-001 behind a configuration switch or as a separate pilot configuration.
Retain the ability to run both pilots against each other.
3. Comprehensive card coverage
Construct a card-adviser registry covering the union of:

* Every card in the Blue Farm deck, including both commanders and every land.
* Every card currently covered by SCS-001.

Deduplicate this collection.
Reuse existing SCS intelligence wherever appropriate.
Cards with similar functions may inherit shared category intelligence, but every individual card must have an appropriate evaluation implementation.
Do not expand to additional decklists yet.
Produce a coverage matrix demonstrating which cards have bespoke intelligence, which inherit shared intelligence and which remain incomplete.
No Blue Farm card should remain strategically unclassified.
4. Evaluate every relevant card
At the beginning of each turn, generate a strategic evaluation for every card in the registry.
Each evaluation must account for the current game state and the card's location, including:

* Hand.
* Battlefield.
* Graveyard.
* Library.
* Command zone.
* Exile.
* Stack.
* Opposing public zones.
* Absent or unavailable.

For cards outside our deck that are not visible, do not pretend they are present or accessible. Their evaluation should identify their absence and any genuinely relevant hypothetical interactions.
The AI may infer which cards remain in its own library from its decklist and legally available information, but must not inspect the unknown library order.
Never access opponents' hidden information.
5. Standard card evaluation interface
Each adviser should return structured information covering:

* Card identity and known location.
* Current strategic value.
* Value if moved into another relevant zone.
* Immediate castability or activation eligibility.
* Theoretical accessibility through legal preparatory actions.
* Recommended uses.
* Timing considerations.
* Mana requirements.
* Mana production.
* Dependencies.
* Relevant combinations.
* Tutor desirability.
* Recursion desirability.
* Resource reservation requirements.
* Discard, sacrifice and exile suitability.
* Threat assessment.
* Potential contribution to victory.
* Potential contribution to survival.
* Confidence and uncertainty.
* Explanation.

Separate the value of possessing a card from the value of using it now.
A valuable card may need to be held rather than cast.
Do not reduce all intelligence to a single scalar score. Retain the structured reasons and dependencies behind the scores.
6. Example: Badlands
In hand:

* Evaluate whether playing Badlands improves the currently available mana colours.
* Consider whether another land better supports the intended combination.
* Consider future land drops and fetch targets.

On the battlefield:

* Determine whether red or black mana is more valuable.
* Reserve the appropriate colour for subsequent actions.
* Identify whether it can safely be sacrificed or returned.

In the library:

* Evaluate Badlands as a fetch or tutor target.
* Compare it against every other accessible land.
* Identify which strategic mana shortages it solves.

In the graveyard:

* Evaluate whether it is useful for recursion or expendable as escape fuel.

Its evaluation must depend on the actual game state rather than a static land ranking.
7. Example: Demonic Consultation
In hand:

* Determine whether it enables an Oracle victory.
* Compare its suitability with Tainted Pact.
* Identify the exact mana requirements.
* Determine whether protection is necessary.
* Avoid casting it prematurely.

In the graveyard:

* Determine whether Underworld Breach makes it accessible.
* Calculate the escape cost and required fuel.
* Protect it from exile if it remains strategically important.

In the library:

* Evaluate its desirability as a tutor target.
* Compare it with Tainted Pact, mana sources and alternative winning routes.

On the stack:

* Evaluate whether the intended winning sequence remains viable.

In exile:

* Determine whether the route is genuinely unavailable and whether another plan should replace it.

8. Shared strategic context
After evaluating the cards, combine their outputs into a shared strategic context.
This should include:

* Current resources.
* Missing resources.
* Available winning routes.
* Alternative winning routes.
* Potentially accessible cards.
* Valuable tutor targets.
* Valuable recursion targets.
* Relevant mana shortages.
* Required protections.
* Opposing threats.
* Strategic bottlenecks.
* Card dependencies.
* Opportunities requiring multiple actions.

Every specialist should have access to this context when evaluating actions.
Avoid duplicated or contradictory evaluations between specialists.
9. Multi-pass evaluation and dependencies
Individual cards should be able to express requirements that other card advisers can satisfy.
For example:
Thassa's Oracle identifies Demonic Consultation as a partner.
Demonic Consultation identifies missing black mana.
Badlands identifies itself as a source of black mana.
Polluted Delta identifies its ability to find Badlands.
Demonic Tutor compares this route with alternative ways to obtain the missing mana.
The strategic planner should recognize the complete dependency chain.
Use a bounded multi-pass evaluation process:

1. Establish the observable game state.
2. Collect intrinsic and contextual card evaluations.
3. Resolve dependencies between cards.
4. Identify and rank candidate strategic plans.
5. Reevaluate relevant cards in light of those plans.
6. Select an action.

Prevent circular dependencies and unbounded recursive evaluation.
10. Backward planning from victory
Evaluate the requirements of known winning routes and work backwards toward the current game state.
For Blue Farm, cover at minimum:

* Thassa's Oracle and Demonic Consultation.
* Thassa's Oracle and Tainted Pact.
* Underworld Breach, Lion's Eye Diamond and Brain Freeze.
* Other viable Breach combinations present in the actual deck.
* Recursion-assisted Oracle victories.
* Tutor-assisted combinations.
* Recovery after failed combination attempts.

Distinguish between:

* A complete winning line.
* A line requiring one preparatory action.
* A line requiring multiple preparatory actions.
* A line dependent on future draws.
* A line dependent on uncertain outcomes.
* A blocked or impossible line.

Where practical, use bounded forward search to verify promising sequences.
Do not assume that possessing the relevant cards guarantees successful execution.
11. Context-driven tutors
Tutor advisers should consume the evaluations of every eligible target.
They should not rely exclusively on static target lists or the nearest missing combination piece.
Consider:

* Which card removes the primary obstacle to victory?
* Which card is actually affordable?
* Which target produces the fastest credible winning route?
* Which target protects an existing route?
* Which target enables access to several other cards?
* Which target provides the best chance of finding otherwise missing pieces?

Differentiate direct tutors, top-of-library tutors, restricted tutors, random-discard tutors and opponent-selected piles.
Evaluate the possible outcomes of Intuition, Gifts Ungiven and Gamble rather than treating them as equivalent to Demonic Tutor.
12. Strategic resource management
Use shared card evaluations for every decision involving:

* Mana payments.
* Fetch lands.
* Mulligans.
* London mulligan bottoming.
* Discards.
* Sacrifices.
* Imprint.
* Alternative costs.
* Escape fuel.
* Optional draws.
* Card-name selection.
* Target selection.
* Priority passing.

A generic specialist must not accidentally destroy a viable winning plan.
Resource protection should be conditional and releasable when a superior plan becomes available.
13. Timing and reevaluation
Perform a comprehensive evaluation at the beginning of every player's turn and after mulligans.
Update affected card evaluations following significant changes, including:

* Drawing cards.
* Playing lands.
* Casting spells.
* Resolving abilities.
* Changes to the stack.
* Changes to available mana.
* Changes in card locations.
* Opposing interaction.
* Changes to the active strategic plan.

Before every decision, ensure the relevant evaluations remain current.
Cache evaluations where safe, using explicit dependencies and state fingerprints.
Measure the cost of full reevaluations versus incremental updates.
Do not sacrifice strategic correctness merely to preserve the existing low decision latency.
14. Decision-making
Once the shared strategic context exists, evaluate the actions actually available through XMage.
Every action should be assessed against its expected effect on the current strategic plans.
Use an explicit precedence hierarchy:

1. Mandatory rules and legality.
2. Immediate victory and prevention of defeat.
3. Execution of viable winning sequences.
4. Protection of strategic resources.
5. Progress towards victory.
6. General development and card advantage.

Use weighted heuristic scores within these levels.
Do not allow routine creature development or generic ramp scores to outweigh a verified winning action.
Keep the system explainable and deterministic.
15. Goldfish development
Initially test only Blue Farm against three inert seats.
Run a frozen reference benchmark using a defined set of seeds, and run CSI-001 on those same seeds.
Use a rapid improvement cycle:

1. Evaluate representative game states.
2. Identify incorrect card evaluations.
3. Fix underlying adviser or planner weaknesses.
4. Add regression tests.
5. Replay recorded decisions.
6. Run small goldfish batches.
7. Compare against the reference.

Prioritize early combination assembly and execution rather than merely increasing the number of eventual victories.
Do not optimize exclusively against a handful of fixed seeds.
Recognize that inert opponents artificially weaken cards such as Rhystic Study, Mystic Remora, Kraum, Exotic Orchard and Fellwar Stone.
Do not change their rules to compensate.
16. Goldfish progression targets
Retain our original aspirational targets:

* At least 90% wins within ten turns.
* Median winning turn of five or better.
* Reliable execution of all principal combinations.
* Zero avoidable self-inflicted losses.
* No uncontrolled loops.
* Zero LLM requests.

Before moving to mirror matches, aim for at least:

* 85% wins within ten turns.
* Median winning turn of six or better among wins.
* At least 40% of all attempted games won within five turns.
* Successful end-to-end Breach combination wins in real XMage games.
* No avoidable self-inflicted losses across the final validation batch.

These are progression targets rather than permission to misrepresent results.
If they prove unrealistic, demonstrate why using evidence from the actual deck and all its viable winning routes.
Do not use the existing simplified Oracle-only bound as proof of the entire deck's performance ceiling.
17. Held-out validation
Once development stabilizes, conduct a minimum 100-game held-out goldfish validation.
Compare CSI-001 and the frozen reference on equivalent seed sets.
Report:

* Cumulative win rates by turn.
* Median winning turn.
* Winning combinations.
* First recognized winning opportunity.
* Conversion of recognized opportunities.
* Missed opportunities.
* Self-inflicted losses.
* Mulligan distributions.
* Tutor choices.
* Card advantage.
* Decision latency.
* Games per hour.

Report uncertainty and distinguish known executable wins from hypothetical alternatives.
Keep the held-out seeds separate from development seeds.
18. Blue Farm mirror matches
Once goldfish performance is reasonably fast and reliable, move to four-player cEDH mirror matches.
All four players must use the identical Blue Farm decklist.
Begin with:

* Four CSI-001 pilots.
* Four frozen reference pilots.
* One CSI-001 against three references.
* Two CSI-001 against two references.
* Three CSI-001 against one reference.

Rotate seating and starting-player positions.
Use identical decklists, consistent seed scheduling and comparable engine configurations.
Begin with a small diagnostic round to identify strategic failures, followed by larger balanced batches.
Measure:

* Win rate per agent version and seat.
* Winning-turn distributions.
* Interaction success.
* Threat assessment.
* Counterspell allocation.
* Protection of winning attempts.
* Recovery after disruption.
* Card advantage.
* Missed winning opportunities.
* Failed winning attempts.
* Self-inflicted losses.
* Draws and technical failures separately.

Do not interpret a few mirror games as statistically meaningful evidence.
19. Learn from mirror matches
Use mirror matches to identify weaknesses that goldfishing cannot expose.
In particular:

* When should the AI attempt to win?
* When should it hold interaction?
* Which opposing spells genuinely threaten victory?
* When should it protect an opponent's disruptive spell?
* When should it preserve resources and allow opponents to interact?
* When should it develop card advantage rather than force a combination?
* How should it recover after counterspells or graveyard disruption?

Introduce controlled disruption scenarios where necessary to isolate failures.
Keep improving the shared card intelligence rather than hardcoding opponent-specific answers.
20. Explainability and game reports
For every significant decision, record:

* Active strategic plan.
* Main obstacle to victory.
* Relevant card evaluations.
* Dependencies considered.
* Highest-ranked candidate actions.
* Chosen action.
* Reasons for rejecting alternatives.
* Expected strategic benefit.
* Actual outcome.

Store comprehensive evaluation snapshots efficiently, avoiding unnecessary duplication.
Produce readable Markdown timelines for representative wins and losses.
Commit these reports to GitHub so they can be independently reviewed without access to the local runs directory.
21. Future compatibility
Design card advisers to be reusable across future decks.
Separate:

* Universal Magic intelligence.
* Competitive Commander intelligence.
* Individual card intelligence.
* Deck-specific combination knowledge.
* Strategic planning.
* Tactical execution.

Expose meaningful heuristic weights and thresholds for future evolutionary optimization.
Do not introduce neural networks, additional decks, diplomacy or evolutionary training during this phase.
22. Completion and reporting
Commit and push progress regularly.
Document the architecture, card coverage, performance costs, test results, goldfish benchmarks and mirror-match findings.
Prioritize completing one working card-centric pilot over expanding the system's scope.
Do not advance to Kinnan, Sisay or RogThras without explicit approval.
The objective is to develop a reusable AI that understands the strategic potential of every card and coordinates those cards into coherent plans, rather than simply choosing whichever currently available action receives the highest heuristic score.
