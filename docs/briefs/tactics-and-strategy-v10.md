# MagicSim — Tactical Competence and Strategic Training Separation

## 1. Primary objective

Change the development and training methodology for all six existing cEDH pilots.

We need to establish a clear separation between tactical competence and strategic judgement.

Our immediate objective is to eliminate tactical failures and ensure that every pilot can correctly identify, plan and execute its available tactics.

We are not currently trying to establish the optimal strategic behaviour for each deck. That will be determined through evolutionary training and, subsequently, neural network training.

The guiding principle is:

**Hardcode competence, not strategy.**

Preserve the existing pilots, architecture, configurations, training records and baseline versions. Build incrementally on the work already completed.

Do not introduce new decks or change deck lists.

## 2. Introduce two fundamental failure categories

### Type 1 — Tactical competence failures

These occur when the pilot fails to identify, optimise or correctly execute a tactic.

Examples include:

- Tutoring for a slower, more expensive winning combination when a faster, equally reliable combination is available.
- Failing to recognise an available winning sequence.
- Selecting an incorrect target or casting mode.
- Paying for a spell inefficiently when another payment preserves more useful resources at no additional cost.
- Casting a ritual without a meaningful follow-up.
- Failing to complete an infinite loop.
- Failing to recognise an alternative route when an existing combination is disrupted.
- Overlooking an available recursion effect.
- Failing to identify an available way of removing a stax piece that prevents an intended tactic.
- Failing to optimise sacrifice, discard, exile or imprint choices.
- Miscalculating mana production, costs or commander tax.
- Accidentally consuming necessary combo resources.
- Missing an available way to protect a committed winning sequence.
- Attempting actions that are impossible, unpayable or incapable of achieving their stated objective.
- Failing to identify a useful tactic because the planning algorithm does not understand a relevant card interaction.

These are algorithmic failures.

Resolve them through improvements to deterministic knowledge, card evaluation, resource management, planning, searching, execution and validation.

### Type 2 — Strategic judgement failures

These occur when the pilot can identify and execute multiple viable tactics, but must decide which to prioritise.

Examples include:

- Developing our own board versus retaining mana for interaction.
- Attempting an unprotected win versus waiting for protection.
- Countering an opponent's tutor versus preserving the counterspell for our own winning attempt.
- Accelerating towards a win versus establishing a sustainable resource engine.
- Spending life for additional cards versus conserving life.
- Using removal proactively versus waiting for a more important threat.
- Committing resources to one combination versus retaining strategic flexibility.
- Attempting a risky win versus developing towards a more reliable future win.

These should not generally be resolved by introducing more hardcoded strategic preferences.

Instead, ensure that the pilot can identify and correctly execute the available alternatives and that its strategic attributes can influence the choice between them.

Do not classify a strategically reasonable decision as a tactical failure simply because hindsight reveals another choice would have won.

## 3. Review and reclassify the existing failure register

Review all existing open, fixed and recurring failure categories.

For each failure, establish:

- Whether it is Type 1, Type 2 or a mixture of both.
- Whether the required tactic was identified.
- Whether it was executable.
- Whether it was executed correctly.
- Whether a competing tactic was available.
- Whether one option was objectively inferior or whether a genuine strategic trade-off existed.
- Which strategic attributes should influence the decision.
- Whether the existing hardcoded behaviour prevents those attributes from influencing it.

Where a failure contains both types, split it into separate entries.

Maintain the detailed failure register, historical sightings, associated commits and regression tests.

Our immediate priority is resolving Type 1 failures. Type 2 observations should be recorded for subsequent strategic training, rather than repeatedly patched with subjective rules.

## 4. Standardise tactical proposals

Every meaningful tactic should produce a structured proposal describing:

- Its objective.
- Required cards and resources.
- Applicable prerequisites.
- Necessary preparatory actions.
- Complete executable action sequence.
- Mana and other resource costs.
- Expected outcome.
- Estimated probability of success.
- Opportunity costs.
- Resources consumed and retained.
- Time required to achieve the objective.
- Exposure to opposing interaction.
- Conditions requiring replanning.

For uncertain outcomes, distinguish what is known from what is estimated.

Do not give the pilot access to hidden opponent information or unknown library contents.

The tactical planning system should identify as many relevant, feasible alternatives as possible within reasonable computational budgets.

Avoid collapsing every proposal into a single hardcoded strategic score before the strategic policy has access to it.

## 5. Optimise within tactics, not between strategic objectives

For a given tactic, the algorithm should optimise its execution.

For example, once the objective is to execute an Underworld Breach win, the pilot should identify:

- The most efficient route to the necessary cards.
- The required mana.
- The correct casting order.
- The necessary graveyard fuel.
- Appropriate protection.
- How the loop should be executed.
- Alternative routes if the original sequence is disrupted.

However, whether to attempt that win now, wait a turn, develop the board or retain mana for interaction may constitute a strategic decision.

Distinguish objectively dominated actions from genuine strategic alternatives.

An action that achieves the same objective with no additional risk, cost or disadvantage, while preserving more resources, should normally be preferred deterministically.

Where meaningful trade-offs exist, preserve the alternatives for strategic selection.

## 6. Introduce exploratory strategic decision-making

During this phase, introduce an optional tactical exploration training mode.

For genuine binary strategic decisions, initially use a seeded 50/50 selection between viable alternatives.

Examples:

- Attempt a viable win now / wait for protection.
- Develop / retain interaction.
- Spend resources / conserve resources.
- Disrupt an opponent proactively / retain the answer.
- Pursue an aggressive route / pursue a more cautious route.

The purpose is not to maximise the pilot's win rate at this stage. It is to exercise both strategic paths and establish that the underlying tactics can be executed reliably.

For decisions with more than two meaningful alternatives, use balanced or stratified exploration of those alternatives.

Important constraints:

- Never randomise card rules, legality, payment calculations, target selection within a committed tactic or deterministic execution.
- Do not treat objectively dominated, impossible or pointless actions as strategic alternatives.
- Do not introduce arbitrary self-destructive actions merely to achieve a 50/50 distribution.
- Make random selections reproducible through controlled seeds.
- Choose strategic intent at meaningful planning points, not at every individual XMage prompt.
- Do not repeatedly reroll the same strategic decision until the pilot happens to choose a different answer.
- Maintain the selected intent throughout the resulting tactic unless a material change in game state requires replanning.
- Preserve the current deterministic strategic policy as a separately selectable baseline.

Record which alternatives were offered, which were chosen and which were subsequently executed.

Measure exploration coverage to establish that both sides of important strategic choices are actually being tested.

## 7. Introduce forced-tactic testing

Develop a testing mode that allows a pilot to be given a particular tactical objective independently of its normal strategic preferences.

For example:

- Execute the fastest available Oracle combination.
- Execute an available Underworld Breach combination.
- Generate a specified quantity of coloured or colourless mana.
- Complete an infinite mana loop.
- Recover a required card from the graveyard.
- Remove a specific permanent preventing a winning combination.
- Protect an available winning sequence.
- Develop while preserving a particular counterspell.
- Find the resources needed for an available tutor route.
- Recover after an interrupted winning attempt.

For every deck, establish a catalogue of supported tactics and their required capabilities.

Test each tactic across varied game states, resource constraints, card combinations, stax effects and opposing interaction.

Include scenarios in which the requested tactic is impossible. The pilot must recognise and report that it cannot execute the tactic rather than attempting invalid actions.

A tactic is not considered reliable merely because it succeeded once from a favourable starting position.

## 8. Maintain trainable strategic attributes

Continue developing the existing strategic posture architecture.

Ensure that meaningful strategic decisions can be influenced by independently tuneable attributes, including:

- Aggression versus defence.
- Proactivity versus passivity.
- Daring versus caution.
- Immediate victory versus long-term development.
- Resource expenditure versus conservation.
- Interaction versus self-development.
- Commitment versus flexibility.
- Disruption versus protection.
- Acceleration versus sustainable development.
- Life expenditure versus preservation.
- Willingness to pay or ignore optional taxes.

Review the existing strategic attributes and identify decisions that bypass them or remain predetermined by hardcoded heuristics.

Add or refine attributes where genuinely distinct strategic trade-offs require them.

Do not optimise the values of these attributes yet.

Test that changing an attribute can produce a meaningful change in tactical selection without degrading the correctness of tactical execution.

Ensure that a future neural network can output strategic preferences dynamically from the observable game state.

The architecture must support both:

- Fixed, deck-specific attributes that can be optimised through evolutionary training.
- Dynamic, game-state-dependent strategic posture that can eventually be determined by a neural network.

## 9. Adopt a revised training methodology

Continue using the six existing cEDH decks.

Use three complementary forms of testing.

### Deterministic regression testing

Reproduce historical tactical failures and verify their resolution.

Test individual card capabilities, resource calculations, tactical proposals, complete sequences and execution.

Previously fixed Type 1 failures must not recur.

### Tactical exploration games

Run 96-game development rounds using balanced strategic exploration.

| Category | Games |
|---|---:|
| Seen goldfish | 24 |
| Unseen goldfish | 24 |
| Seen interactive | 24 |
| Unseen interactive | 24 |
| Total | 96 |

Maintain fair deck and seat representation.

In goldfish games, explore development, acceleration, risk and alternative winning routes without introducing irrelevant interaction decisions.

In interactive games, also explore the strategic trade-offs associated with opposing threats, protection, disruption and resource reservation.

### Validation games

Once tactical competence stabilises, run 192-game validation rounds with held-out deals and balanced deck representation.

Include comparisons against the preserved baseline using matched seeds and comparable pods.

Keep baseline, exploration and validation results separate.

Do not interpret a reduction in win rate during exploratory play as an automatic tactical regression. A deliberately exploratory policy may choose less effective strategies while still correctly executing them.

## 10. Expand the reporting

Report the following separately for each pilot.

### Tactical competence

- Type 1 failures per game and per 100 relevant decisions.
- Available tactics successfully identified.
- Tactics correctly executed when selected.
- Forced-tactic test success rate.
- Missed winning opportunities.
- Win conversion after a tactic has been committed to.
- Unnecessary self-defeats.
- Payment and targeting accuracy.
- Resource preservation.
- Loop execution reliability.
- Recovery from disrupted combinations.
- Previously resolved tactical failures that recur.

### Strategic exploration

- Type 2 decisions encountered.
- Available alternatives.
- Frequency with which each alternative was selected.
- Strategic attributes associated with each decision.
- Successful tactical execution under each strategic choice.
- Outcomes of the different strategic choices.
- Strategic decisions with no connection to tuneable attributes.
- Strategic dimensions that never meaningfully affect behaviour.

### General performance

- Win rates.
- Winning turn distributions.
- Goldfish performance.
- Decision latency.
- Computational cost.

Win rate is a secondary metric during this phase. Tactical competence and coverage are the primary metrics.

## 11. Prepare the strategic training dataset

For every meaningful strategic decision, record:

- Observable game state.
- Available tactical proposals.
- Estimated costs, benefits and risks.
- Strategic attribute values.
- Selected alternative.
- Selection probability under the exploration policy.
- Whether the tactic was successfully executed.
- Whether the objective was achieved.
- Subsequent game outcomes.
- Any relevant tactical failures.

Maintain separation between training inputs and retrospective outcome labels.

Prevent information leakage from hidden cards, future observations, game seeds, replay identities or duplicated deals across training and validation datasets.

Do not begin evolutionary or neural network training yet.

## 12. Completion criteria

Continue developing, testing and correcting the pilots until:

- All known reproducible Type 1 failures have been addressed.
- All catalogued supported tactics pass appropriate regression and forced-tactic tests.
- The pilots reliably identify available tactics.
- Known winning combinations are executed consistently.
- Previously fixed tactical failures do not systematically recur.
- Fresh games demonstrate a consistently low rate of objective tactical misplays.
- Meaningful Type 2 decisions are exposed to the strategic policy.
- Both sides of important strategic decisions have sufficient testing coverage.
- Strategic attributes demonstrably influence decisions without breaking tactical competence.
- The infrastructure is ready for evolutionary and neural network training.

Do not claim absolute completeness across every possible Magic game state. Report unmodelled capabilities and remaining limitations explicitly.

Start with an architectural assessment of the changes needed to support this approach, then implement them and continue the training programme autonomously.

Our eventual objective is to have six mechanically and tactically competent pilots whose differences in strategic behaviour are determined by trainable attributes, rather than an ever-expanding collection of hardcoded strategic opinions.
