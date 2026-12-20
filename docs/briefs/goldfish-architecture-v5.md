# Brief v5: architecture audit and goldfish-only training (owner, 20 Dec 2026, saved verbatim)

Complete the outstanding training work, then temporarily suspend interactive training.
Our objective is to build four genuinely competent heuristic cEDH pilots: Blue Farm, Kinnan, Sisay and RogThras.
I am concerned that we are repeatedly patching individual behaviours and adjusting competing heuristics without sufficiently improving the underlying architecture. We must continuously evaluate whether the AI's structure is fit for purpose, rather than merely whether it passes a particular scenario.
1. Audit the existing AI architecture
Examine the implementation of all four decks, including existing card specialists, resource accounting, combo models, development planners, turn planners, executors and decision arbitration.
Identify:

* Duplicated functionality.
* Conflicting advisers.
* Missing card capabilities.
* Unnecessarily specialised combo executors.
* Excessive replanning.
* Unreliable execution of known winning lines.
* Architectural constraints that repeatedly cause new defects.

Retain existing working components wherever possible. Refactor incrementally when evidence demonstrates a structural weakness.
Do not introduce an entirely new architecture merely to solve an individual failing game.
2. Establish a layered decision-making architecture
The AI should have clearly separated responsibilities.
Card specialists
Understand the capabilities of individual cards, or groups of cards with equivalent functionality, including:

* Mana production.
* Mana filtering.
* Untapping.
* Flickering.
* Tutoring.
* Recursion.
* Card draw.
* Cost reduction.
* Copying abilities.
* Commander-specific effects.
* Damage and other win-condition effects.

Where appropriate, use shared implementations for similar cards, with card-specific extensions for unusual behaviour.
These specialists should expose capabilities and constraints to higher-level planners rather than independently competing to control every action.
Resource modules
Combine card capabilities into reusable operations.
Examples include:

* Generate a specified quantity of mana of a specified colour.
* Generate flexible coloured mana.
* Repeatedly untap a permanent.
* Repeatedly untap legendary creatures.
* Draw a specified number of cards.
* Draw the entire library safely.
* Generate a specified number of tokens.
* Increase storm count.
* Repeatedly cast or recur a spell.
* Tutor for a specified card.

A resource module should have explicit prerequisites, costs, outputs and limitations.
Combo planners
Combine resource modules and card capabilities into complete winning sequences.
Turn planners
Determine the strategic objective for the current turn and establish a sequence of actions to achieve it.
Executors
Execute committed plans reliably through the game engine.
Stack coordinator
Manage the individual game-engine prompts, stack interactions, trigger ordering, targets, mana payments and priority decisions required by committed plans.
3. Make resource engines modular and interchangeable
Do not implement a separate complete winning system for every possible combination of cards.
For example, Sisay has several ways to produce resources:

* Derevi, Emiel and Gaea's Cradle.
* Derevi, Emiel and Bloom Tender.
* Selvala combined with appropriate blink or untap engines.
* Marvin and Ioreth combined with suitable mana-producing creatures.
* Other interactions available in the exact decklist.

These engines should expose their capabilities through a consistent contract.
A Mount Doom winning plan should be able to request:

* The required amount of generic, black and red mana.
* The required number of Mount Doom untaps.
* Any necessary Sisay searches.
* Any missing engine components.

The planner should combine compatible resource modules to satisfy these requirements.
Calculate quantities from opponent life totals, actual mana costs, available resources and the requirements of the complete sequence. Do not generate arbitrary quantities simply because an infinite engine exists.
Distinguish unbounded green mana, unbounded colourless mana and unbounded flexible coloured mana. Do not treat them as interchangeable.
Apply the same modular approach to Kinnan, RogThras and Blue Farm.
An infinite mana engine is not itself a demonstrated win. The AI must establish a legal route from those resources to a game-ending outcome.
4. Use committed plans rather than continuous strategic reassessment
Move away from repeatedly asking what the best individual action is.
Instead:

1. Establish the current strategic objective.
2. Identify the resources required.
3. Identify the modules capable of producing those resources.
4. Construct a legal sequence.
5. Commit to the plan.
6. Execute it.
7. Verify that it achieved its objective.

At the start of each turn and other meaningful planning points, determine whether a winning sequence is currently available.
If so, commit to the fastest reliable winning line.
If not, construct a development plan working backwards from the available win conditions.
The executor should perform inexpensive checks that the expected state and remaining prerequisites still hold. This is not an invitation to rerun the entire strategic planner after every decision.
Replan only when:

* A required action fails.
* An opponent materially disrupts the plan.
* A necessary resource becomes unavailable.
* New information invalidates the plan.
* A meaningful new opportunity makes another line materially better.
* A planned intermediate objective is reached.

Ordinary stack resolution, expected mana changes, routine triggers and successful execution of individual steps should not cause strategic replanning.
Unknown card draws may require a deliberate planning checkpoint. Do not pretend that an uncertain draw sequence is a guaranteed win.
5. Implement a reliable stack coordinator
The stack coordinator should understand which objective and execution step it is serving.
For example, when executing a Derevi and Emiel loop:

* Pay for Emiel's activation.
* Select Derevi.
* Pass priority where appropriate.
* Resolve the blink.
* Resolve Derevi's trigger.
* Select the intended untap target.
* Continue the resource-generation operation.

These are execution steps within a single strategic decision, not separate opportunities to pursue unrelated strategies.
Support all required prompts, including mana colour selection, targets, triggered abilities, replacement effects, X values, optional costs and priority.
Log unexpected prompts and failed steps explicitly. Never silently abandon a winning sequence.
Calculate bounded repetitions for loops and account for the game engine's interaction budget.
6. Audit and test every principal winning route
Examine each deck's exact decklist, primer and combo catalogue.
Create an inventory of:

* Individual card capabilities.
* Resource modules.
* Winning routes.
* Existing implementation coverage.
* Missing implementation coverage.
* Unit tests.
* Real XMage execution scenarios.

Do not mark a combo implemented merely because the AI recognises its component cards.
Test at several levels.
Card tests: Verify individual card behaviour and resource accounting.
Module tests: Verify that combinations of cards produce their promised resources.
Composition tests: Verify that different resource modules can satisfy the same higher-level objective.
Combo tests: Verify that complete winning sequences are recognised and executed.
Stack execution tests: Verify that all prompts and intermediate steps are handled correctly.
Negative tests: Verify that superficially similar but non-winning positions are correctly rejected.
Full-game regression tests: Verify that improvements translate into reliable gameplay from ordinary opening hands.
Vary mana availability, card zones, tapped states, summoning sickness, costs, life totals and alternative available engines.
Avoid exclusively testing the exact narrow board positions supplied by the owner.
7. Isolate goldfish behaviour
Use only the development, resource management, win-finding and combo-execution components.
Disable protection, disruption and defensive resource reservation.
Do not deliberately delay a winning attempt to obtain protection.
Retain proactive multiplayer goldfish races so that cards such as Rhystic Study function against active opponents.
Verify through actual gameplay that interactive advisers do not override goldfish winning and development plans.
8. Run 24-game goldfish training rounds
Every game must contain one of each of the four decks, with balanced starting positions.
Use:

* 12 previously seen seeds.
* 12 genuinely unseen seeds.
* 24 goldfish games.
* No interactive games.

Use validated deterministic replay and independent seeded random streams.
9. Investigate every losing seat
Determine whether the deck could have won sooner using only information available to that seat at the relevant decision point.
Review mulligans, mana sequencing, card development, tutoring, commander usage, resource engines, combo selection and execution.
Classify each failure according to the responsible architectural layer.
Where several failures have the same root cause, fix the shared underlying component rather than each individual symptom.
Prioritise failures to convert an available winning position before further tuning development heuristics.
10. Continuously improve the architecture
After each round, the overseer must explicitly assess whether the identified mistakes indicate:

* Missing card knowledge.
* Missing reusable functionality.
* Incorrect resource accounting.
* Missing combination knowledge.
* Poor planning.
* Inappropriate strategic arbitration.
* Unreliable execution.
* Excessive replanning.
* An underlying architectural problem.

If repeated failures suggest an architectural weakness, address that weakness rather than layering increasingly complicated exceptions over it.
Measure planning calls, abandoned plans, unexpected prompts, successful module execution and winning-position conversion.
Do not optimise for passing narrow scenarios at the expense of generality.
Require architectural changes to preserve existing capabilities and demonstrate clear benefits.
11. Prevent regressions and flip-flopping
For each improvement:

* Identify the root cause.
* Implement a generalisable correction.
* Add permanent regression coverage.
* Replay the affected seed.
* Demonstrate the corrected behaviour.
* Verify all affected existing card, module and combo tests.

Do not change global heuristic weights to compensate for missing card knowledge or broken execution.
Do not remove working winning lines simply because another line performs better in a small sample.
Compare changed policies against the last accepted baseline.
A previously solved position must remain solvable, although a demonstrably faster legal line may replace the original solution.
12. Repeat the training rounds
Replay the same 24 games after improvements.
Review the losing seats again and repeat until no credible actionable improvements remain.
Then introduce another 24-game round with 12 seen and 12 genuinely unseen seeds.
Continue until the improvements generalise to unseen games.
13. Measure absolute competency
Track separately:

* Winning-position recognition rate.
* Winning-position conversion rate.
* Individual combo success rates.
* Resource module failures.
* Plan abandonment rates.
* Unnecessary replanning.
* Earliest and median winning turns.
* Win-turn distribution.
* Missed winning opportunities.
* Self-inflicted losses.
* Performance on matched and unseen seeds.

Where technically feasible, independently establish when losing seats could eventually have won.
Do not assume that winning against other imperfect deck pilots demonstrates human-level performance.
14. Maintain a human benchmark bank
Maintain at least ten difficult or slow goldfish seeds for each deck where an investigation has not established a faster winning line.
Preserve the exact engine version, AI build, seat assignment, seed and configuration.
Make these playable through the existing EXE launcher.
Do not reveal spoilers before I play.
Use my demonstrated improvements to identify missing card capabilities, resource modules and planning functionality. Do not simply reproduce my particular sequence as a seed-specific script.
My participation must not block training.
15. Exit criteria
Resume interactive training only when all four decks demonstrate:

* Comprehensive practical combo coverage.
* Reliable execution from verified winning positions.
* Robust reusable resource modules.
* Consistent and efficient development.
* Reasonable planning commitment.
* No unresolved demonstrated goldfish improvements or material regressions.
* Strong performance on genuinely unseen seeds.

If a deck remains slow despite clean reviews, investigate the completeness of the architecture and review methodology.
Preserve the accepted goldfish implementations as a fixed reference before resuming interactive development.
Use appropriate lower-cost LLM agents for routine game execution and analysis. Opus should oversee architectural decisions, difficult investigations and acceptance.
Commit and push regularly. Maintain an architecture document, card capability inventory, module catalogue, combo catalogue, regression register and scoreboard.
