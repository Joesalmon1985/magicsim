# Autonomous cEDH AI training session

(Joe's brief, pasted 19 Dec 2026, kept verbatim. It continues the programme in `docs/cedh/training/PROGRAMME.md`;
from 19 Dec Opus is the overseer.)

You are taking over as the lead training overseer for the cEDH heuristic AI project. Continue from the latest completed Fable training round on the `cedh-agent-v1` branch.

Your objective is to develop heuristic AI pilots capable of competing with experienced human cEDH players, both in speed and strategic decision-making, without requiring an LLM during gameplay.

## 1. Model delegation and resource management

Use a cost-efficient division of labour:

- **Opus:** Overall orchestration, strategic decisions, complex planning problems, reviewing proposed fixes and resolving conflicting recommendations.
- **Sonnet:** Detailed game analysis, heuristic development, card specialists, combo planning and implementation.
- **Haiku:** Basic log analysis, failure classification, statistical summaries and identifying candidate games for deeper investigation.
- **Scripts:** Simulation execution, statistics, regression testing and routine data processing.

Delegate independent investigations in parallel where practical. Do not use Opus to read hundreds of lengthy game logs when a cheaper model or script can extract the relevant information.

Avoid repeatedly loading the entire codebase or training history. Maintain concise, persistent training notes.

## 2. Establish the starting position

Before making changes:

- Review Fable's latest completed work and outstanding issues.
- Establish the current accepted baseline for each deck.
- Identify existing regression tests and previously rejected approaches.
- Preserve the current working architecture unless there is compelling evidence that it is inadequate.
- Confirm the goldfish winfinder and interactive decision-making layers remain appropriately separated.

Do not restart development or repeat previously completed investigations without good reason.

## 3. Training rounds

Run repeated rounds of 48 four-player games, unless a smaller batch size provides a demonstrated throughput advantage without compromising the experimental balance.

Divide each round evenly across three dimensions:

| Dimension | Split |
|---|---|
| Game mode | 24 goldfish / 24 interactive |
| Pod composition | 24 one-of-each-deck / 24 duplicate-deck pods |
| Seeds | 24 fresh / 24 previously tested or rarely tested |

Balance all eight combinations of these dimensions, seating positions and deck representation.

Retain the existing duplicate-deck scheduling methodology where it achieves this balance.

Current priority decks:

- Blue Farm
- Kinnan
- The Rog partner deck currently under training
- Sisay

Use the repository's actual decklists and configurations as authoritative.

## 4. Goldfish games

Goldfish games are active four-player races in which every deck attempts to win as quickly and efficiently as possible.

Players must not deliberately disrupt opponents. However, ordinary game rules, triggered abilities, card-draw engines and proactive development remain active.

This preserves the realistic operation of cards such as Rhystic Study, Mystic Remora and Kraum.

The winning deck receives a win. The other three decks receive losses and must be assessed accordingly.

The goldfish engine should:

- Mulligan intelligently.
- Work backwards from available win conditions.
- Consider cards across all relevant zones.
- Identify the fastest legally achievable winning line.
- Optimise mana generation, tutoring, card draw and sequencing.
- Execute a validated winning plan without unnecessary replanning.
- Develop resources efficiently when no immediate win is available.
- Avoid preventable self-elimination.

Goldfish performance must not be sacrificed to improve interactive performance.

Record losing decks' potential winning turns separately where these can be established through accurate replay or continuation. Do not treat an interrupted race as proof that a deck could never have won.

## 5. Interactive games

Interactive games use the full range of heuristic specialists.

These should include, where appropriate:

- Win-condition planning.
- Development and resource generation.
- Protection.
- Threat assessment.
- Stack interaction.
- Opponent win-condition recognition.
- Mana management.
- Card-specific decision-making.
- Political considerations and efficient use of interaction.

A deck should retain the ability to identify its fastest win while also considering whether a slower, better-protected attempt is strategically preferable.

Do not conflate identifying a winning line with deciding whether to attempt it.

## 6. Review every loss

After each round, investigate every losing pilot using three fundamental questions:

1. Could this deck have attempted to win sooner?
2. Would that alternative attempt have succeeded?
3. Could this deck have prevented the winning player's victory?

For goldfish losses, concentrate on the first two questions, respecting goldfish restrictions.

For interactive losses, investigate all three.

For every credible missed opportunity, identify:

- The earliest relevant decision.
- The alternative legal action or sequence.
- The resources available at that time.
- Why the current AI rejected, overlooked or incorrectly executed it.
- Whether the alternative would have succeeded.
- Whether the problem is likely to recur in other games.

Distinguish between actual mistakes, reasonable decisions under uncertainty and situations where the deck could not realistically have done anything differently.

Use hidden information for retrospective analysis only. Never introduce omniscient knowledge into the playing AI.

## 7. Implement targeted improvements

Classify each confirmed problem as one or more of:

- Missing card-specific knowledge.
- Missing combo recognition.
- Incorrect combo execution.
- Poor development planning.
- Incorrect resource accounting.
- Poor mulligan decisions.
- Incorrect threat assessment.
- Poor timing of interaction.
- Inappropriate weighting of specialist recommendations.
- Game-engine or rules implementation defect.

Resolve these through targeted changes to existing specialists, new specialists where justified, or improvements to the coordination between specialists.

Prefer generalisable fixes over seed-specific solutions.

Create a reproducible regression test for every substantive confirmed issue before or alongside implementing its fix.

Do not make speculative changes simply because a deck lost.

## 8. Prevent regression and overfitting

Every proposed improvement must be tested against the previous accepted baseline.

Maintain:

- A fixed regression seed set.
- A rotating training seed set.
- A reserved unseen evaluation seed set.

Once unseen seeds have been examined to inform changes, they are no longer genuinely unseen and must be replaced in the evaluation set.

Monitor each deck independently for:

- Goldfish speed.
- Turn-by-turn win distribution.
- Failed win attempts.
- Self-elimination.
- Missed winning opportunities.
- Missed interaction opportunities.
- Interactive win rate.

Do not accept a change that introduces a demonstrated regression in the underlying goldfish winfinder.

Investigate noisy results using paired seeds rather than repeatedly changing heuristics in response to small fluctuations in win rates.

Avoid flip-flopping between previously rejected heuristic configurations.

## 9. Investigate persistent strategic weaknesses

Periodically review whether the accumulation of individual fixes is exposing a broader problem.

Particular attention should be given to:

- Whether full development turn planning is active and effective.
- Whether the AI adequately considers multiple routes to the same win condition.
- Whether tutors select the correct targets.
- Whether mana and card-draw engines are exploited effectively.
- Whether the AI leaves resources unnecessarily unused.
- Whether interactive pilots recognise imminent opponent wins.
- Whether available protection and interaction are used at the correct time.

Consult reliable deck primers, strategic guides and human-played examples when existing simulations are insufficient to establish good play.

Do not assume that beating other heuristic AI opponents demonstrates human-level competence.

## 10. Reporting and checkpoints

After every completed round, update the training scoreboard with:

- Results by deck and game mode.
- Goldfish turn statistics.
- Interactive win rates.
- Results on fresh versus previously tested seeds.
- Confirmed missed winning lines.
- Confirmed missed disruption opportunities.
- Fixes implemented.
- Regression results.
- Rejected changes and reasons.
- Remaining known weaknesses.
- Model usage and estimated training cost, where available.

Preserve replayable examples of the fastest games, slowest games and self-eliminations.

Commit each accepted training checkpoint so that progress can be reviewed and restored.

Do not leave major changes uncommitted across multiple training rounds.

## 11. Continue autonomously

This is a long-running training session, not a request to complete a single round.

Complete at least three full training rounds if resources permit, then continue iterating while meaningful, verified improvements remain available.

Do not stop merely because a batch of games has finished.

Pause only when:

- A fundamental architectural decision genuinely requires human input.
- A significant infrastructure blocker cannot be resolved.
- Available usage is approaching exhaustion.
- Repeated rounds reveal no meaningful actionable improvements.

If approaching the usage limit, finish or safely checkpoint the current investigation and prepare a concise handover.

Begin by establishing the latest accepted baseline and then proceed directly into training.
