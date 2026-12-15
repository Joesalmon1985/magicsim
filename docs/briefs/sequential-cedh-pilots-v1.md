# Brief: Sequential cEDH Pilot Development (v1)

Joe's brief, received 15 December 2026, relayed verbatim by the Commander AI Laboratory session. It supersedes the
four-deck goldfish-gate order and the two-deck (Blue Farm + Sisay) plan.

-----

Magicsim — Sequential cEDH Pilot Development
Continue development of:
https://github.com/Joesalmon1985/magicsim
We are changing our development strategy.
Rather than simultaneously developing four incomplete competitive Commander pilots, we will develop one deck at a time until its strategic intelligence is sufficiently robust, before progressing to the next deck.
1. Development order
Develop the competitive pilots in the following order:

1. Blue Farm — Tymna and Kraum.
2. Kinnan, Bonder Prodigy.
3. Rograkh and Thrasios.
4. Sisay, Weatherlight Captain.

For this development sprint, focus exclusively on Blue Farm.
Suspend active strategic development of the other three competitive pilots. Preserve their existing implementations and results.
2. Shared intelligence
Every improvement should be classified as one of:

* Universal Magic intelligence.
* General competitive Commander intelligence.
* Card-specific intelligence.
* Deck-specific intelligence.

Implement improvements at the broadest appropriate level.
For example:

* Correct counterspell targeting is universal intelligence.
* Preserving protection for a winning attempt is competitive intelligence.
* Correctly using Necropotence is card-specific intelligence.
* Blue Farm's commander deployment strategy is deck-specific intelligence.

Future pilots must inherit all relevant shared improvements rather than independently relearning them.
Use the existing Staple Card Specialist and competitive agent architecture.
Do not create unnecessary new frameworks.
3. Establish Blue Farm's current baseline
Use the latest Blue Farm AI, enable the Staple Card Specialist and use the optimized XMage execution path where compatible.
Freeze the current pilot as a reference.
Run ten goldfish games against inert opponents.
Record:

* Opening hands and mulligans.
* Mana development.
* Commander deployment.
* Tutor decisions.
* Card advantage.
* Winning opportunities.
* Winning methods.
* Winning turns.
* Missed opportunities.
* Self-inflicted losses.

Identify the principal reasons the AI fails to win quickly.
4. Work backwards from victory
Identify Blue Farm's principal winning combinations using its actual decklist.
Prioritize:

* Thassa's Oracle and Demonic Consultation.
* Thassa's Oracle and Tainted Pact.
* Underworld Breach, Lion's Eye Diamond and Brain Freeze, where supported by the decklist.

For each combination, construct increasingly challenging scenarios.
Level 1: All pieces and resources are available.
Level 2: Exact mana sequencing is required.
Level 3: One combination piece is missing but can be tutored.
Level 4: Several prerequisites must be assembled.
Level 5: Temporary mana or card advantage is required.
Level 6: Opposing disruption threatens the combination.
Level 7: A combination attempt fails and the AI must recover.
The AI must demonstrate genuine execution of each supported winning combination through XMage.
Do not accept documentation or hypothetical combination recognition as evidence of successful execution.
5. Develop opening-hand intelligence
Teach Blue Farm to evaluate opening hands according to their potential to achieve victory.
Consider:

* Available mana.
* Fast mana.
* Colour requirements.
* Tutors.
* Card advantage engines.
* Commander deployment.
* Combination pieces.
* Interaction.
* Protection.
* Earliest plausible winning turn.

Create representative opening-hand scenarios and verify mulligan decisions.
The objective is not simply to keep playable hands, but to identify hands that support a credible competitive strategy.
6. Develop supporting intelligence
Improve the AI's ability to:

* Sequence fast mana.
* Use temporary mana productively.
* Select appropriate tutor targets.
* Preserve winning combination pieces.
* Use Necropotence and Ad Nauseam.
* Deploy Tymna and Kraum when strategically valuable.
* Reserve interaction.
* Recognise protected winning windows.
* Respond to opposing threats.
* Recover from failed winning attempts.

Where improvements concern staple cards, implement them through the shared Staple Card Specialist where appropriate.
7. Controlled disruption
Once Blue Farm reliably wins against inert opponents, introduce controlled resistance.
Test scenarios involving:

* Counterspells.
* Creature removal.
* Graveyard hate.
* Artifact removal.
* Stax effects.
* Opposition Agent.
* Drannith Magistrate.
* Opposing winning attempts.

Begin with a single predictable disruption.
Progressively introduce more difficult and varied scenarios.
The pilot must learn when to:

* Attempt victory.
* Delay victory.
* Find protection.
* Remove an obstacle.
* Change its intended winning combination.
* Conserve resources.
* Stop an opposing player from winning.

Do not expose opponents' hidden hands to the AI.
8. Rapid development loop
Use the following process:

1. Identify the most consequential weakness.
2. Reproduce it in a small scenario.
3. Improve the relevant heuristic.
4. Run targeted regression tests.
5. Test the improvement in actual XMage games.
6. Commit the improvement.
7. Repeat.

Prioritize improvements that are likely to benefit multiple decks.
Avoid lengthy documentation after minor changes.
Use short, evidence-based development notes.
9. Blue Farm graduation criteria
Before declaring Blue Farm sufficiently robust, aim to achieve:

* At least 90% goldfish win rate.
* Median goldfish winning turn of five or earlier.
* Reliable execution of its principal winning combinations.
* At least 90% recognition of verified executable winning opportunities.
* No self-inflicted losses.
* No uncontrolled loops.
* Appropriate protection of combination pieces.
* Successful recovery in representative disruption scenarios.
* Zero LLM requests during gameplay.

Validate against at least 50 previously unseen goldfish seeds and a separate suite of disruption scenarios.
Report results separately for each combination and scenario type.
These are development targets. Do not manipulate game outcomes or simplify the rules to achieve them.
If a target is unrealistic, provide evidence and recommend an alternative threshold.
10. Preserve the trained pilot
Once Blue Farm meets the graduation criteria:

* Freeze its configuration.
* Record its Git commit.
* Preserve its regression tests.
* Preserve its benchmark results.
* Record its known weaknesses.
* Create a reproducible reference configuration.

Name the resulting pilot:
`BlueFarm-Trained-v1`
Do not silently modify this reference version during future development.
11. Future development process
Once approved, repeat the same methodology for Kinnan.
Kinnan should inherit all relevant intelligence developed during Blue Farm's training.
Once Kinnan passes its independent competency tests, introduce competitive games against the trained Blue Farm pilot using balanced multiplayer configurations.
Then repeat the process for RogThras and finally Sisay.
Each newly trained deck should be tested against previously trained decks.
Previously trained pilots must remain available as frozen reference opponents.
Shared improvements should also be regression-tested against those pilots to ensure their behaviour has not deteriorated.
12. Scope of the current sprint
For now, work exclusively on Blue Farm.
Do not:

* Develop additional decks.
* Introduce new major architectural components.
* Begin evolutionary training.
* Begin neural network training.
* Launch large mixed-power tournaments.
* Simultaneously attempt to solve the strategic weaknesses of all four decks.

Parallel subagents may assist with individual Blue Farm winning combinations, shared staple-card improvements or testing, but all work must contribute directly to Blue Farm's competency.
13. Reporting
Provide a concise development report containing:

* Baseline performance.
* Current performance.
* Verified winning combinations.
* Goldfish winning-turn distribution.
* Disruption scenario results.
* Improvements to shared intelligence.
* Remaining strategic weaknesses.
* Regression test results.
* Graduation criteria achieved and outstanding.
* Final branch and commit hash.

Commit and push meaningful improvements regularly.
Do not progress to Kinnan automatically. Finish Blue Farm and present the evidence for review.
Our objective is no longer to produce four partially competent pilots simultaneously.
Our objective is to produce one excellent pilot, then use everything learned to develop the next one.
