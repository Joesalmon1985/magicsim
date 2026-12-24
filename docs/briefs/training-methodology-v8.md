# Improve the cEDH AI training methodology

The owner's brief of 24 Dec 2026 (14:05), word for word; only the headings are marked up. Order given with it: "Do the below using multiple sub agents working on the same branch". How it is carried out: `docs/cedh/training/METHOD.md`.

Continue developing the heuristic, LLM-free cEDH pilots in the MagicSim repository. Review the existing training architecture, methodology, Round 16 reports, scorecard and subsequent fixes before making changes.
Retain the six existing decks:

* Blue Farm
* Kinnan
* RogThras
* Sisay
* RogSi
* Hashaton

Do not introduce new decks or change existing decklists at this stage.
Our objective is to develop genuinely competent cEDH pilots capable of winning quickly, protecting their own wins, disrupting opponents, recovering from interaction and making strategically intelligent multiplayer decisions.

## 1. Restructure training rounds

Introduce three distinct types of testing.
Development rounds
Each development round should contain 24 games:

* 6 goldfish games.
* 18 fully interactive games.
* Half previously seen deals and half fresh deals within each mode.
* Balance deck appearances and seating positions as closely as possible.

The purpose of development rounds is to discover weaknesses, implement improvements and verify that those improvements generalise.
Evaluation rounds
After every five development rounds, run a balanced 60-game interactive tournament.
There are 15 possible combinations of four different decks from our six-deck pool. Play each combination four times, rotating seating positions so that each deck occupies each position once within that combination.
Compare results against frozen previous builds using equivalent deals where practical.
Maintain a separate set of unseen evaluation seeds that are not used for development or tuning. Rotate these held-out seeds after evaluation to avoid repeatedly adapting to the same benchmark.
Regression scenarios
Create a permanent, expanding library of targeted gameplay scenarios derived from mistakes encountered during training.
These should run independently of full training rounds and allow us to quickly verify that specific capabilities work reliably.

## 2. Prioritise decision quality over win rate

Overall win rate is useful but insufficient. A pilot winning because its opponents made mistakes does not demonstrate that it played well.
Extend the scorecard to measure, for each deck:

* Earliest available winning opportunity.
* Earliest recognised winning opportunity.
* Earliest attempted win.
* Successfully executed wins.
* Wins disrupted by opponents.
* Wins abandoned through our own mistakes.
* Missed winning opportunities.
* Incorrectly verified winning lines.
* Win attempts with appropriate protection.
* Successful and missed protection opportunities.
* Successful and missed disruption opportunities.
* Recovery following disrupted win attempts.
* Unforced losses.
* Failed mana payments.
* Incorrect target and mode selections.
* Unnecessary or repeated actions.
* Resource efficiency.
* Appropriate use of alternative win conditions.

Report denominators alongside percentages. Distinguish confirmed findings from suspected findings and acknowledge limitations in the automated audits.
Do not regard a loss as a failure of the pilot if its decisions were reasonable given the information available and its opponents simply played better.

## 3. Introduce counterfactual gameplay testing

For every significant mistake, reconstruct the position immediately before the mistake and investigate alternative decisions.
Where practical, replay the position in the actual XMage rules engine rather than relying solely on an approximate planner model. If direct game-state restoration is unavailable, use deterministic replay of the recorded game prefix.
For example:

* Sisay failing to recognise its completed Selvala, Emiel and Tyvar loop.
* Kinnan failing to exploit infinite colourless mana with its commander available.
* Blue Farm shuffling away a card placed on top of its library by Vampiric Tutor.
* RogSi countering its own spells during a combo turn.
* Hashaton failing to use Orim's Chant to prevent lethal combat damage.
* Pilots incorrectly selecting the target or mode of an otherwise correctly identified answer.

For each scenario:

1. Establish what the pilot could reasonably know.
2. Identify the intended correct action or sequence.
3. Implement a generalisable improvement.
4. Replay the scenario through the engine.
5. Verify the result, not merely the declared intention.
6. Test variations involving different resources, opposing interaction, missing combo pieces and alternate legal targets.
7. Add the scenario to the permanent regression suite when feasible.

Never hard-code solutions to specific seeds, game turns or recorded board states.

## 4. Improve architectural reliability

Prioritise general capabilities shared across decks wherever appropriate.
Strategic decisions must bind execution
When a pilot chooses a spell or ability for a particular strategic purpose, preserve its intended mode, target, payment and sequencing through subsequent engine prompts.
Do not allow unrelated advisers to silently override important steps in a verified winning line.
Continuously recognise completed combinations
Every pilot should reliably recognise combinations that are already available in its current game state.
The development planner must not continue searching for missing pieces when a complete combination already exists.
Distinguish unlimited mana, usable coloured mana, available outlets and actual winning sequences.
Preserve dependencies between actions
Maintain awareness of resources required by later steps in a plan:

* Mana and mana colours.
* Untapped permanents.
* Cards on top of the library.
* Sacrifice requirements.
* Tutor targets.
* Cards required for alternative casting costs.
* Protection spells.
* Graveyard resources.
* Casting restrictions and taxes.

Avoid actions that invalidate subsequent steps unless a clearly superior replacement plan has been identified.
Validate proposed actions
Develop shared safeguards against:

* Countering our own spells without a deliberate strategic reason.
* Equipping equipment to an already-equipped creature unnecessarily.
* Repeatedly attempting unaffordable actions.
* Selecting incorrect spell modes.
* Selecting targets inconsistent with the intended action.
* Casting spells that cannot achieve their intended purpose.
* Spending mana reserved for mandatory payments or verified winning sequences.

These safeguards must allow legitimate exceptions.

## 5. Improve interactive play

Develop the pilots' ability to:

* Identify opponents' primary and secondary winning lines.
* Recognise the most important point at which to intervene.
* Distinguish setup spells from imminent wins.
* Preserve interaction for more significant threats.
* Recognise when another player is better positioned to intervene, without assuming they necessarily will.
* Tutor for interaction when required.
* Protect their own winning turns.
* Sequence protection before committing to vulnerable lines.
* Evaluate when an unprotected attempt is nevertheless worthwhile.
* Rebuild after disruption.
* Adapt to stax pieces and casting restrictions.
* Recognise lethal combat and other non-combo threats.

Improve multiplayer threat assessment, including evaluating whether eliminating an opponent would inadvertently release a stax lock or otherwise allow another opponent to win.
Do not sacrifice goldfish performance unnecessarily when introducing interactive behaviour.

## 6. Improve game analysis

Continue producing four detailed turn-by-turn interactive game reports per development round.
Select these games randomly before reading any results and retain the existing detailed format.
In addition, automatically identify interesting incidents from all interactive games, including:

* Missed wins.
* Self-inflicted losses.
* Abandoned verified wins.
* Counter wars.
* Missed protection.
* Missed disruption.
* Incorrect targeting.
* Failed payments.
* Unexpected changes in strategic plans.
* Repeated or wasteful actions.

Investigate every significant distinct underlying failure, rather than repeatedly writing lengthy reports about the same known problem.
For every losing seat, continue asking:

1. Could it have won sooner?
2. Would that attempt have succeeded against the available interaction?
3. Could it have prevented the winner's victory?
4. Could it have better protected its own attempt?
5. Could it have recovered or developed more efficiently?

Assess decisions using information available to the pilot at the time. Hidden opponent information may be used for retrospective counterfactual analysis, but must not be used to unfairly judge the pilot or inform its actual decisions.
For each failure, classify the underlying issue as:

* Engine or bridge problem.
* Game-state representation problem.
* Individual card specialist problem.
* Deck-specific planner problem.
* Shared strategic planner problem.
* Execution problem.
* Threat assessment problem.
* Resource management problem.

Prefer fixing root causes over adding isolated exceptions.

## 7. Continue measuring goldfish performance

Retain goldfish performance as a regression requirement.
In addition to multiplayer goldfish races, consider introducing independent per-deck goldfish benchmarks where appropriate, so that a deck's ability to complete its own win can be measured without another deck ending the game first.
Track:

* Median winning turn.
* Mean winning turn.
* Earliest and latest wins.
* Failure to win within the turn limit.
* Distribution of win conditions.
* Missed available wins.
* Execution reliability.

If an interactive improvement changes goldfish behaviour, investigate whether the change represents a genuine improvement or an unintended regression.

## 8. Maintain independent benchmarks

Preserve frozen versions of previous pilots.
Periodically test improved pilots against previous generations as well as current pilots. This should help determine whether they are genuinely improving rather than merely adapting to the weaknesses of their current opponents.
Continue supporting human-versus-AI benchmarking.
Do not train against reserved human benchmark games or expose their hidden information.

## 9. Development workflow

Update the training programme documentation and implement the required changes to the training harness, reporting, scenario testing and evaluation infrastructure.
Preserve the existing architecture of individual deck pilots drawing upon shared strategic capabilities and card specialists.
Before accepting improvements:

* Run relevant targeted regression scenarios.
* Check goldfish regressions.
* Run the existing automated test suite.
* Verify important changes in the actual XMage engine where possible.
* Commit improvements individually with clear explanations.
* Document remaining weaknesses honestly.

Maintain existing performance and machine-resource constraints, particularly when a human game is running.
Continue committing and pushing the reports, statistics, findings and validated code improvements to GitHub.

## 10. Begin the next training phase

Once the revised methodology is implemented, conduct ten development rounds, with balanced evaluation tournaments after rounds five and ten.
Continuously incorporate findings into subsequent development rounds.
Do not introduce additional decks during this phase.
The priority is now to eliminate unforced errors, reliably convert recognised wins, improve interactive judgement and establish a robust regression framework.
The aim is not simply to win more simulated games. The aim is to become demonstrably better at playing Magic.
