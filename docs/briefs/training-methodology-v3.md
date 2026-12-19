# Revised cEDH AI training methodology

(Joe's brief, pasted 19 Dec 2026 during training round 7's development cycle, kept verbatim. It tightens
`docs/briefs/autonomous-training-v2.md`; both are in force.)

Complete the current training round before implementing these instructions.
I am concerned that our goldfish performance is improving too slowly, that some previously addressed problems are recurring, and that we are progressing to new training rounds without sufficiently demonstrating that our fixes work.
The objective remains to develop human-level heuristic pilots for all four cEDH decks, without using LLMs during gameplay.

## 1. Retain the existing training rounds

Continue running 48-game rounds, balanced across:

* 24 goldfish games and 24 interactive games.
* 24 one-of-each-deck pods and 24 duplicate-deck pods.
* 24 fresh seeds and 24 previously encountered seeds.

Continue developing both goldfish and interactive capabilities. Do not abandon multiplayer training.
However, completing a round is the beginning of an investigation, not the completion of a development milestone.

## 2. Investigate every goldfish loss

Review all three losing pilots in every goldfish game.
For each losing pilot, work backwards from the deck's available win conditions and determine the fastest credible alternative route to victory, starting from the opening hand.
Consider:

* Mulligan decisions.
* Land choices and mana colours.
* Mana generation and resource development.
* Card-draw engines.
* Tutor timing and targets.
* Every documented win condition.
* Alternative sequencing.
* Combo recognition and execution.
* Missed opportunities on opponents' turns.

Do not restrict the investigation to whether a winning combo was immediately available.
A deck that never assembled its combo may still have made significant mistakes while developing towards it.
For each game, establish:

1. When did the AI win, attempt to win, or lose?
2. What was the earliest credible alternative winning turn?
3. What exact sequence of actions would achieve that win?
4. Can that sequence be demonstrated in XMage?
5. What prevented the existing AI from choosing it?

If no faster route can be established, record that conclusion and why.

## 3. Replay the original seeds after every substantive fix

Before accepting a fix, reproduce the original failure.
After implementing the fix:

* Replay the original game using the same seed, seating, decklists and configuration.
* Where possible, hold the other pilots at their previous versions to isolate the effect of the change.
* Confirm that the original mistake no longer occurs.
* Measure whether the affected pilot wins or reaches a winning position sooner.
* Verify that the entire alternative line is executable, not merely recognised by the planner.

Where changes to gameplay cause subsequent draws or game states to diverge, additionally reproduce the original decision state using a targeted XMage scenario.
Do not consider a fix fully validated merely because a unit test passes or a specialist recommends a different action.

## 4. Build a permanent behavioural regression suite

Every confirmed substantive mistake should result in a permanent regression case.
Maintain a register containing:

* Original game and seed.
* Deck and affected cards.
* Root cause.
* Original incorrect behaviour.
* Expected corrected behaviour.
* Original winning turn or outcome.
* Improved winning turn or outcome, where demonstrated.
* Associated regression test.
* Build in which the fix was verified.

If a previously fixed problem recurs, prioritise investigating why the existing regression test failed to prevent it.
Extend tests to cover variations of the same underlying problem rather than only the original example.

## 5. Goldfish acceptance gate

Before progressing to the next full training round, replay the preceding round's goldfish seeds against the proposed new build.
Compare the old and new builds using identical starting conditions.
Measure:

* Winning turn distribution.
* Percentage of games won by each turn.
* Earliest identified executable win.
* Failed combo attempts.
* Self-eliminations.
* Missed development opportunities.
* Previously identified errors that recur.

Do not rely exclusively on the median winning turn of race winners. Losing pilots may also be improving or regressing, and their results must be investigated.
Where practical, use supplementary continuations or isolated scenarios to measure the losing pilots' potential winning turns.
An individual seed need not improve after every change. However, a goldfish fix must demonstrate its intended improvement without introducing a verified regression elsewhere.
Investigate apparent regressions before accepting or rejecting them, accounting for simulation variability.
Use reserved unseen seeds to confirm that improvements generalise.

## 6. Continue improving interactive play

Retain the existing three-question loss review for interactive games:

1. Could the losing pilot have attempted to win sooner?
2. Would that attempt have succeeded?
3. Could the winning player have been stopped?

Continue improving threat assessment, protection, interaction, resource conservation and strategic decision-making.
Apply the same principle of reproducible failure, targeted correction and verified improvement.
Maintain a clear distinction between:

* The fastest possible winning line.
* The strategically appropriate winning attempt.

An interactive pilot may choose to delay a win to obtain protection or hold interaction. The underlying goldfish engine must still be capable of identifying the fastest line.
Interactive improvements must not degrade that capability.

## 7. Prioritise root causes over individual symptoms

Where multiple games reveal similar problems, investigate the shared underlying cause.
Particular priorities are:

* Goal-directed development planning.
* Accurate mana accounting.
* Consistent tutor selection.
* Correct coordination between win planners and card specialists.
* Reliable execution of complete winning sequences.
* Preventing previously fixed problems from recurring.

Do not repeatedly adjust heuristic weights when the actual problem is incomplete knowledge, incorrect state modelling or failed execution.

## 8. Spend more development time between rounds

There is no requirement to complete a particular number of rounds per hour.
Prioritise the quality and permanence of improvements over simulation throughput.
Use inexpensive models for log triage, scripts for automated replay and comparison, Sonnet for detailed investigation and implementation, and Opus for oversight and complex reasoning.
Group related findings and test related changes efficiently, but retain the ability to identify which change caused each improvement or regression.
Maintain an outstanding issues register. If a problem cannot be corrected, record the blocker rather than silently dropping it.

## 9. Report verified progress

After each round and its associated development cycle, report:

* Number of games reviewed.
* Number of earlier winning lines identified.
* Number of earlier winning lines demonstrated in XMage.
* Number of confirmed root causes.
* Number of fixes implemented.
* Number of fixes validated against their original seeds.
* Before-and-after goldfish performance.
* Interactive improvements.
* Previously fixed issues that recurred.
* Outstanding unresolved problems.

Distinguish between proposed, implemented, tested and fully validated fixes.

## 10. Continue autonomously

Do not reduce the existing performance targets.
Do not move into another training round simply to generate more examples of problems we already know exist.
Complete the current round, then apply this stricter validation methodology before starting the next one.
Continue autonomously, preserving accepted changes in Git and maintaining sufficient documentation for another overseer to resume the work.
Our measure of success is demonstrably faster goldfish performance, increasingly competent interactive play, and the permanent elimination of recurring mistakes.
