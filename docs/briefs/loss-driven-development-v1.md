# Brief: iterative loss-driven development of the four cEDH pilots (v1, 17 Dec 2026, about 22:20)

From Joe, verbatim below. It supersedes the pod-loop parts of `strategy-planner-pods-v1.md` (whose architecture,
executioners and rules still stand). No weight optimisation, random parameter search or speculative architecture
change in this phase; the selector changes only on a reproducible wrong-executioner example.

---

cEDH AI – Iterative loss-driven development
Continue developing the four existing cEDH AI pilots in the `cedh-agent-v1` branch of `magicsim`:

* Blue Farm
* Kinnan
* RogThras
* Sisay

We are establishing a repeatable, evidence-driven training process. The objective is to eliminate identifiable misplays before attempting to optimise broader strategic choices.

## 1. Run a round of multiplayer games
Each training round should consist of 48 four-player multiplayer games, using our existing decklists.

* Rotate seating positions equally.
* Register fresh seeds before running each round.
* Freeze the AI implementation and configuration for the duration of the round.
* Record complete game logs, decision rationales, game states and turn plans.
* Maintain the existing LLM-free approach to gameplay.
* Do not change decklists.

## 2. Investigate every losing player
A round of 48 games should normally produce 144 losing player performances.
Every losing performance must be investigated systematically, in the following order.

### Question A: Could this player have won sooner?
Work through the losing player's entire game, starting with their opening hand.
Determine the earliest opportunity at which they could realistically have won, considering:

* All recognised win conditions in their deck.
* Cards in hand, graveyard, exile, command zone and battlefield.
* Available mana, including alternative sequencing and mana generation.
* Tutors and alternative tutor targets.
* Card draw and resource generation.
* Alternative land choices and plays.
* Opportunities to win during opponents' turns.
* Opportunities to protect their own winning attempt.
* Whether previous development decisions prevented a faster win.

Work backwards from each known win condition to identify what was required to achieve it.
Compare the fastest realistically achievable winning line with what the AI actually did.
Classify any missed opportunities according to their underlying cause:

* Failed to identify a winning line.
* Failed to execute an identified winning line.
* Incorrect mana sequencing.
* Incorrect tutor target.
* Poor resource development.
* Incorrect timing.
* Failure to protect a winning attempt.
* Incorrect understanding of a card or game mechanic.
* Other identifiable misplay.

A hypothetical winning line that assumes opponents never interact must be distinguished from one that can realistically succeed against the opposition.

### Question B: Could this player have disrupted the winning player?
If the player could not realistically have won sooner, investigate whether they could have prevented or delayed the opponent's win.
Do not restrict this investigation to the moment the winning spell was cast.
Consider every earlier opportunity to:

* Counter a critical spell.
* Remove a combo piece.
* Remove a mana source or resource engine where strategically justified.
* Remove protection such as Grand Abolisher or Voice of Victory.
* Disrupt graveyard-based strategies.
* Prevent lethal combat damage.
* Preserve sufficient mana for interaction.
* Preserve a card required for interaction.
* Tutor for an appropriate answer.
* Coordinate existing interaction with other players' actions.

Distinguish between:

1. The AI had an answer but did not use it.
2. The AI previously spent resources that it should have reserved.
3. The AI could have obtained an answer.
4. The AI failed to recognise the threat.
5. No realistically available answer existed.

Stopping a win does not necessarily mean that our player would subsequently have won. Nevertheless, failing to prevent an identifiable and preventable loss is a mistake worth investigating.

## 3. Avoid hindsight bias
The reviewing process may have access to the entire game log, but the AI itself must only act upon information legitimately available to its seat.
Do not introduce rules that depend on knowledge of:

* Opponents' hidden hands.
* Unknown library order.
* Future draws.
* Future opponent decisions.
* The seed or identity of a particular test game.

Where an alternative action changes the game state, replay or simulate the resulting position rather than assuming that the remainder of the original game would unfold unchanged.
Distinguish between proven improvements, plausible improvements and speculative alternatives.
Only proven improvements, or plausible improvements subsequently verified through testing, should justify implementation changes.

## 4. Fix the underlying problems
Each confirmed missed opportunity should produce:

* A description of the original game state.
* The AI's actual decision.
* The superior legal decision or sequence.
* The underlying reason for the mistake.
* The specialist or executioner responsible.
* A reproducible regression test.
* A proposed generalisable fix.

Group mistakes with common underlying causes so that we fix the underlying capability rather than individual game instances.
For example, do not create a special rule for one particular Blue Farm game if the underlying problem is that the AI does not understand how to sequence a mana-positive ritual.
Implement improvements at the most appropriate level:

* General Magic rules and mechanics.
* Individual card specialists.
* Deck-specific win-condition planners.
* Win executioners.
* Disruption executioners.
* Protection executioners.
* Development executioners.
* Resource conservation.

Where a fix benefits multiple decks, apply it at the shared level.

## 5. Prevent regression and flip-flopping
Every confirmed misplay should become a permanent regression scenario.
Before accepting any change:

1. Demonstrate that the previous implementation fails the scenario.
2. Demonstrate that the new implementation corrects it.
3. Run all existing relevant regression tests.
4. Replay the affected game or position using the improved AI.
5. Check that previously successful winning lines remain functional.
6. Check the relevant deck's goldfish competence.
7. Commit the verified change.

If a new improvement breaks an earlier improvement, investigate why the two behaviours conflict.
Do not repeatedly reverse heuristics based on whichever deck performed poorly in the most recent batch.
The AI must learn to distinguish the circumstances in which different decisions are appropriate.
Do not remove or weaken existing regression tests simply to make a new implementation pass.

## 6. Maintain our existing architecture
Continue developing the separate executioners:

* Win.
* Protect.
* Disrupt.
* Conserve resources.
* Develop mana.
* Develop cards.

At this stage, prioritise making each executioner competent at its intended job.
Only change the strategic selector where there is a reproducible example demonstrating that it selected the wrong executioner.
Do not undertake broad weight optimisation, random parameter searches or speculative architectural changes during this phase.
The goal is not yet to discover the mathematically optimal balance between aggression, protection, development and interaction. The goal is to ensure that the AI can competently recognise and execute those strategies.

## 7. Produce a report after each round
Report the following for each deck:

* Games played and won.
* Win rate.
* Median winning turn.
* Earliest and latest winning turns.
* Number of missed faster wins.
* Number of failed winning-line executions.
* Number of missed disruption opportunities.
* Number of protection failures.
* Number of resource development mistakes.
* Number of self-inflicted losses.
* Number of losses with no identifiable improvement.
* Number of unresolved or uncertain cases.
* New regression tests created.
* Regression test pass rates.

Maintain a cumulative history across rounds.
Keep goldfish competence and multiplayer performance separate.
The primary measure of progress during this phase should be the reduction in identifiable, avoidable mistakes, rather than simply the win rate.

## 8. Repeat
Once the fixes have been implemented and validated:

* Freeze the new implementation.
* Register 48 fresh game seeds.
* Run another multiplayer round.
* Review every losing performance again.
* Identify new underlying problems.
* Fix and regression-test them.

Continue this process for all four decks.

## 9. When to move to the next phase
Do not consider this phase complete merely because one deck achieves a high win rate or because a single batch contains few obvious mistakes.
Continue until multiple consecutive fresh batches show that:

* The AI consistently identifies realistically available winning lines.
* Identified winning lines are executed correctly.
* Available disruption is recognised and used appropriately.
* Self-inflicted losses are exceptional.
* Earlier improvements remain intact.
* Few remaining losses have demonstrably superior alternative actions.

Once these conditions are met, report the evidence and propose the next phase: training the strategic selector and optimising deck-specific weights.
Do not begin that next phase without reviewing our progress.
For now, exhaust the two fundamental questions:
Could I have won sooner?
Could I have prevented my opponent from winning?
Every confirmed yes represents an opportunity to improve the AI.
