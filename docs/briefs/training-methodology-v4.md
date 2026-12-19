# Training methodology v4 (owner brief, 19 Dec 2026, verbatim)

Continue the existing cEDH heuristic AI training programme, but make the following changes to our methodology after completing the current round of work.

## 1. Reduce training rounds to 24 games

Use the following distribution:

| Mode | Previously seen seeds | Unseen seeds |
|---|---:|---:|
| Goldfish, four different decks | 3 | 3 |
| Goldfish, duplicate-deck pods | 3 | 3 |
| Interactive, four different decks | 3 | 3 |
| Interactive, duplicate-deck pods | 3 | 3 |

Ensure duplicate-deck representation is balanced across successive rounds. Retain our existing principles for goldfish and interactive play.

Every fifth round, conduct a larger evaluation of 48 games using unseen seeds.

## 2. Spend more time fixing problems between rounds

The objective is to maximise permanently resolved defects per hour, rather than games played per hour.

Continue reviewing every losing seat against our three established questions:

- Could it have attempted a win sooner?
- Would that win attempt have succeeded?
- Could it have stopped the winning deck?

Group findings by underlying cause. Do not implement narrow, seed-specific patches when a generalisable improvement would solve the underlying problem.

Prioritise improvements to the goldfish win finder, particularly missed combos, poor development, inefficient mana sequencing and incorrect tutor and mulligan decisions.

Continue improving interactive play in parallel, but do not allow interactive strategy changes to compromise the fastest-win engine.

## 3. Strengthen regression testing

Complete the deterministic replay work before relying on comparisons between builds.

After implementing each fix:

- Replay the affected seeds.
- Demonstrate that the original mistake no longer occurs.
- Check whether the deck actually wins sooner.
- Add permanent regression coverage.
- Check equivalent situations across the other decks where applicable.

Compare the previous accepted build and candidate build on the same 12 goldfish games before accepting the candidate.

Do not advance to the next round simply because unit tests pass. Confirm behavioural improvements through actual game execution.

## 4. Prepare another human Sisay goldfish benchmark

Once the latest improvements have passed their acceptance tests, prepare ten games for me to pilot Sisay personally using the newest accepted AI build.

Select games in which:

- Sisay lost a goldfish race or won particularly slowly.
- The overseer has already reviewed Sisay's decisions.
- No demonstrably faster winning line could be identified by the reviewer, despite reasonable investigation.

Prefer games spanning different opening hands, development paths and possible combo engines. Do not simply select ten almost identical situations.

Use the existing human goldfish launcher, with the other three seats piloted by the newest accepted AI build.

First establish an AI-only baseline using that exact build and those exact seeds. This ensures my performance is compared against the improved Sisay AI, not an obsolete version.

Do not reveal opening hands, library orders, winning opponents, winning turns, suspected mistakes or potential combo lines before I play.

After each game, record and compare:

- Mulligan decisions.
- Land and mana development.
- Tutor targets.
- Combo selection.
- Mana efficiency.
- Earliest achievable winning turn.
- Actual winning turn or reason for losing.
- Decisions where my play differs materially from the AI.

Where I demonstrate a better line, identify the underlying deficiency in the AI and create a generalisable fix with permanent regression coverage.

## 5. Continue normal training independently

My human benchmark must not block the automated training programme. Use separate worktrees and isolated game sessions where practical.

Keep the human benchmark build pinned so that subsequent automated training does not change my opponents midway through the benchmark.

Use appropriate lower-cost LLM agents for running games, extracting logs and routine reviews. Reserve Opus for oversight, complex analysis, architectural decisions and verification of proposed fixes.

Update the training methodology, scoreboard, regression register and resume documentation accordingly.

Continue working autonomously, making regular commits and pushes so progress can be independently reviewed.
