# MagicSim — Pilot Architecture Review, Consolidation and Neural Network Readiness

Pause the current development and training work at a safe checkpoint. I want to review the underlying architecture of the cEDH pilots before continuing to introduce fixes for individual misplays.

Our long-term objective is to develop highly competent, deck-specific AI pilots whose strategic behaviour can eventually be optimised through evolutionary and neural network training.

## 1. Preserve the existing pilots

Before making changes:

- Preserve all existing work, including uncommitted changes.
- Create a versioned, reproducible baseline of the current pilots.
- Preserve their configurations, strategic weights, training reports, deck lists and regression tests.
- Develop architectural improvements on a separate branch or behind configuration flags.
- Ensure that the existing pilots remain available for direct comparison and head-to-head testing.

Do not introduce any new decks or change the existing deck lists during this programme.

Do not undertake a wholesale rewrite where existing functionality can be retained or improved incrementally.

## 2. Review the existing architecture

Conduct a detailed architectural review of all six existing pilots:

- Blue Farm
- Kinnan
- Sisay
- RogSi
- RogThrasios
- Hashaton

Consider whether a more granular, modular and composable approach to card evaluation, resource management, planning and decision-making would improve their performance, reliability, maintainability and trainability.

Pay particular attention to:

- Card advisers and the knowledge registry.
- Card evaluation models.
- Resource and mana models.
- Development and win planners.
- Deck-specific executors.
- Interaction and threat assessment.
- Strategic weights.
- The master controller and arbiter.
- The stack coordinator and turn plans.
- Intent tracking, validation and execution.
- Existing architectural documentation, including the resource module catalogue.

Identify:

- Duplicated logic.
- Conflicting decision-making responsibilities.
- Inconsistent card valuations.
- Different interpretations of the same game state.
- Discrepancies between resource planning and actual payment.
- Situations where an action's execution differs from its original purpose.
- Deck-specific logic that could become reusable functionality.
- Architectural causes of recurring misplays.
- Unnecessary computational overhead.

Evaluate the proposed architecture critically. Do not assume that greater modularity is automatically beneficial. Retain existing approaches where they demonstrably work better.

Produce a written architectural assessment and implementation roadmap before undertaking substantial restructuring.

## 3. Develop a more granular card capability model

Where beneficial, move towards representing each card as a collection of individual capabilities rather than primarily as a member of a single card category.

Capabilities might include:

- Mana generation.
- Mana acceleration.
- Mana filtering.
- Card advantage.
- Tutoring.
- Recursion.
- Sacrifice resources.
- Discard resources.
- Graveyard fuel.
- Artifact and creature count.
- Storm generation.
- Untapping.
- Copying.
- Protection.
- Disruption.
- Threat generation.
- Combo participation.
- Win conditions.

Each capability should have explicit, machine-readable:

- Prerequisites.
- Costs.
- Outputs.
- Timing restrictions.
- Zone restrictions.
- Legal targets.
- Dependencies.
- Limitations.

For example, Lotus Petal should be understood as more than temporary mana, and Rograkh should be understood as more than a zero-mana creature.

Card value should emerge dynamically from what the card enables in the current game state, rather than primarily from static card rankings.

Distinguish between:

- The value of possessing a card.
- The value of using it immediately.
- The value of reserving it.
- Its value within a particular sequence.
- The opportunity cost of consuming it.
- Its potential future value.

## 4. Consolidate shared functional modules

Develop or consolidate reusable modules where justified, including:

- Mana generation and payment.
- Mana and resource reservation.
- Card draw and access.
- Tutor selection.
- Recursion.
- Sacrifice, discard and exile selection.
- Untapping.
- Copying.
- Resource conversion.
- Interaction.
- Protection.
- Threat assessment.
- Combat.
- Combo discovery.
- Loop validation and execution.

Different decks should be able to use the same underlying modules while retaining their own strategic identities, combinations, objectives and preferences.

Avoid introducing numerous independent agents that compete for control of the same action.

Modules should primarily provide capabilities, evaluations, constraints and candidate actions. The planning and decision-making systems should coordinate these into coherent sequences.

## 5. Improve planning and execution

Retain and improve the existing distinction between:

1. Winning.
2. Developing towards a win.
3. Interacting with opponents.
4. Protecting our own position.

Where appropriate, planners should work backwards from objectives, identify the resources and conditions required, and then determine how the available cards can fulfil those requirements.

Verify proposed sequences forwards before committing to them.

Every proposed action should, where applicable, specify:

- Its strategic purpose.
- The card or ability being used.
- Casting mode.
- Target.
- Mana payment.
- Alternative and additional costs.
- Required resources.
- Expected outcome.
- Subsequent actions.
- Conditions under which the plan should be abandoned or revised.

Ensure that subsequent XMage prompts respect the original decision and its intended purpose.

Do not allow separate advisers to reinterpret a committed action without a legitimate reason to replan.

## 6. Prepare for strategic neural network training

The eventual objective is for each deck to have its own trainable strategic policy.

At the beginning of each meaningful strategic decision point, a neural network should eventually be able to evaluate the observable game state and determine the appropriate strategic posture.

Consider continuous strategic dimensions including:

- Aggressive ↔ Defensive
- Passive ↔ Proactive
- Daring ↔ Cautious
- Immediate victory ↔ Long-term development
- Resource expenditure ↔ Resource conservation
- Interaction ↔ Self-development
- Combo commitment ↔ Strategic flexibility
- Disruption of opponents ↔ Protection of our own position
- Rapid acceleration ↔ Sustainable resource generation

These dimensions should be independently adjustable rather than requiring the pilot to adopt a single predefined strategy.

For example, a pilot might simultaneously be proactive, cautious, aggressive and highly protective of its combo pieces.

Design a clean interface through which a future neural network could output these strategic preferences, influencing:

- Action valuations.
- Strategic priorities.
- Development planning.
- Interaction thresholds.
- Risk tolerance.
- Resource reservation.
- Selection between viable plans.

Initially implement this interface using deterministic heuristics and configurable weights.

Do not begin neural network training yet.

The neural network must not be responsible for understanding card rules, determining legality, calculating mana payments or correctly executing established combinations. These should remain reliable deterministic capabilities.

Avoid unnecessarily reevaluating strategic posture during individual execution prompts belonging to a committed action. Reconsider strategy when there is a meaningful new decision or material change in game state.

Record the observable game state, available strategic alternatives, chosen strategic posture, decision, expected outcome and eventual outcome in a structured format suitable for future training.

Never include hidden opponent information or unknown library contents in the training inputs.

## 7. Address outstanding misplays

Once the architectural review is complete, return to the outstanding issues in the failure register.

Prioritise straightforward, objectively identifiable misplays, including:

- Missing available wins.
- Incorrectly executing winning combinations.
- Unnecessary self-defeats.
- Incorrect targeting.
- Incorrect modes.
- Unnecessary mana expenditure.
- Wasting rituals.
- Failing to preserve combo pieces.
- Sacrificing or exiling necessary resources.
- Incorrect mana payments.
- Unproductive activations.
- Casting spells without a meaningful purpose.
- Missing opportunities to stop an opponent's win.
- Failing to protect an available win.
- Abandoning executable plans unnecessarily.

For each failure, determine whether it represents:

1. Missing card knowledge.
2. Incorrect game-state representation.
3. Incorrect resource accounting.
4. Incorrect evaluation.
5. Incorrect strategy.
6. Incorrect planning.
7. Incorrect execution.
8. An architectural conflict between modules.

Where possible, address the underlying failure category rather than introducing an isolated exception for a particular card or historical game.

Convert historical misplays into deterministic regression scenarios that can be tested independently of full games.

Previously fixed failures that recur must receive particular attention.

Distinguish objectively incorrect plays from reasonable strategic decisions made under uncertainty.

## 8. Expand the training and testing programme

Increase the normal training round from 48 to 96 games:

| Game category | Games |
|---|---:|
| Previously seen goldfish | 24 |
| Unseen goldfish | 24 |
| Previously seen interactive | 24 |
| Unseen interactive | 24 |
| Total | 96 |

Maintain balanced deck representation, seating positions and pod compositions.

Once architectural changes have stabilised, conduct larger 192-game validation rounds using the same proportions.

Maintain a separate held-out validation seed pool that is not repeatedly used for development.

Continue comparing the new pilots against the preserved baseline pilots.

Use deterministic decision tests alongside full-game simulations so that straightforward failures can be identified and corrected without unnecessarily replaying entire games.

## 9. Measure progress

Expand the reporting to include, per deck:

- Interactive win rate.
- Goldfish winning turn distribution.
- Verified win discovery rate.
- Win conversion rate.
- Missed winning opportunities.
- Unnecessary self-defeats.
- Objectively identifiable misplays per game and per 100 relevant decisions.
- Targeting accuracy.
- Payment accuracy.
- Resource preservation.
- Successful disruption of opposing wins.
- Successful protection of our own wins.
- Plan abandonment rates.
- Execution fidelity.
- Decision latency.
- Computational cost.
- Previously resolved failures that recur.

Keep strategic judgement errors separate from deterministic execution errors.

Ensure that improvements to RogSi, Blue Farm and RogThrasios do not come at the expense of the existing strengths of Kinnan, Hashaton or Sisay.

Require evidence that architectural changes improve reliability, generalisation, maintainability or performance before replacing existing functionality.

## 10. Continue autonomously

After producing the architectural review, proceed with justified incremental improvements, regression testing, outstanding failure resolution and larger training rounds.

Do not merely produce recommendations. Implement and test the improvements.

Continue until we have substantially reduced straightforward misplays, addressed recurring architectural failures and established a measurable, stable foundation for subsequent evolutionary and neural network training.

The ultimate objective is not to create an increasingly large collection of hardcoded exceptions. It is to create pilots that understand their cards, understand their available resources, formulate coherent plans, execute those plans reliably and can eventually learn when to adopt different strategic approaches.
