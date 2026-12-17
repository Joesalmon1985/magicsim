# Addendum to loss-driven-development-v1: goldfish competence and multiplayer generalisation (17 Dec 2026, about 22:50)

From Joe, verbatim below. Read together with `loss-driven-development-v1.md`.

---

Training brief addendum: Goldfish competence and multiplayer generalisation
Continue following `docs/briefs/loss-driven-development-v1.md`, with the following additional requirements.

## 1. Separate winning competence from multiplayer strategy
Each deck must have a dedicated win-finding and execution capability whose objective is to achieve the earliest reliably achievable legal win with the most efficient use of resources.
The multiplayer strategic selector may decide to delay that win, pursue a protected alternative, conserve resources or disrupt opponents.
However, multiplayer training must never degrade the underlying ability to win quickly.
Pure goldfish mode must bypass strategic decisions to wait for protection, preserve interaction or disrupt opponents. Both modes must use the same underlying card specialists, win-finding logic and execution capability.
Do not create two independently maintained implementations of the AI's winning lines.

## 2. Vary multiplayer table compositions
Each round should contain 48 multiplayer games. Stop exclusively testing tables with one copy of every deck.
Use the following initial distribution:

* 16 games with one of each deck.
* 8 games with two Blue Farm and two Kinnan pilots.
* 8 games with two RogThras and two Sisay pilots.
* 16 games across four different compositions containing one duplicated deck and two other decks.

Choose the final four compositions so that each deck appears equally often across the entire batch.
Rotate seats fairly. Record results by table composition as well as by deck.
Vary compositions between subsequent rounds while retaining sufficient comparable results.

## 3. Retain the loss-driven review process
Investigate every losing pilot:

* Could it have won sooner?
* Could it have disrupted the opponent's win?

Fix demonstrable underlying mistakes and create permanent regression tests.
Do not introduce speculative behavioural changes or begin broad strategic weight optimisation yet.

## 4. Mandatory goldfish testing after each round
After implementing fixes, run 48 independent goldfish attempts per deck:

* 24 fixed regression seeds, reused every round.
* 24 previously unseen seeds, registered before use.

This produces 192 individual goldfish performances per training round across the four decks.
Compare the new implementation against the previous accepted implementation on identical seeds, including the fresh batch.
Treat these games as races between the four decks for reporting purposes, but allow every pilot to finish independently so that slower performances are not hidden by the fastest player's victory.
There must be no opposing interaction or artificial requirement to establish protection.
Use consistent Commander rules and opponent behaviour across all goldfish comparisons.

## 5. Goldfish non-regression requirement
Nothing should intentionally slow down the pure win-finding and execution capability.
Report:

* Win percentage by turns 1 through 10.
* Median and mean winning turn.
* Games without a win.
* Self-inflicted losses.
* Missed winning opportunities.
* Failed winning-line execution.
* Mana efficiency.
* Seed-by-seed improvements and regressions.

Investigate every regression. A change that introduces a genuine deterioration in winning competence must not be accepted merely because it improves multiplayer results.
Distinguish real regressions from stochastic differences and simulation issues. Preserve previously discovered legal winning lines.

## 6. Human benchmarks
Continue incorporating Joe's human games as an independent source of evidence.
Encourage human testing of the weakest pilots, particularly Sisay and Kinnan, using identical decklists.
Compare human and AI performances in equivalent starting positions wherever possible.
Keep an independent human benchmark that is not used to tune the AI.

## 7. Commence training
Implement the necessary testing infrastructure and begin the repeated multiplayer-review-fix-goldfish cycle.
Continue improving all four decks until identifiable missed wins and missed disruption opportunities become exceptional.
Maintain cumulative reports and commit verified improvements to the existing development branch.
Do not move on to broad strategic optimisation until each deck has demonstrated strong standalone winning competence.
