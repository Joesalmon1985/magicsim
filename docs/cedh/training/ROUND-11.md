# Round 11 (tr-r11): goldfish, seed 1728, and the replays of rounds 10 and 11

**Round:** build `ab6b694`, 24 goldfish games, one of each deck, 12 seen deals and 12 unseen; every game had a winner.
Winning round = the table round the game ended in. All replays use the same deals and seats.

| Games | Build | Winning round, mean | Kinnan | BlueFarm | Sisay | RogThras |
|---|---|---|---|---|---|---|
| tr-r10 | `d6ce2f7a` | 4.62 | 9 | 7 | 7 | 1 |
| tr-r10b | `be1640e` | 4.29 | 9 | 5 | 6 | 4 |
| tr-r10c | `e4c3144` | 3.75 | 13 | 6 | 3 | 2 |
| tr-r10e | `f6a730f` | 3.42 | 14 | 5 | 2 | 3 |
| tr-r11 | `ab6b694` | 4.33 | 14 | 4 | 4 | 2 |
| tr-r11b | `3676a84` | 3.75 | 9 | 9 | 2 | 4 |
| tr-r11d | `3d7647a` | 3.79 | 14 | 5 | 2 | 3 |
| tr-r11e | `f6a730f` | 3.54 | 13 | 5 | 5 | 1 |

Last replays against the first play: round 10, 15 deals sooner, 9 the same, none later; round 11, 10 sooner, 13 the same, 1 later
(fresh-06, where throwing the hand back was right). Counted by `scripts/round_table.py`; tr-r10b and tr-r11b from the turn count.
(`tr-r11-*` also matches the 96 opening-hand trials `tr-r11-m0..m3`: count with `tr-r11-gf24-*`.)

## What was wrong

| Layer | Fault | Fixed in |
|---|---|---|
| Payment | a painful land's {C} taken by the engine, casts undone; ability-only mana for spells; colour-asking sources used on the generic part | `4852e50`, `e4c3144` |
| Search | Sisay had no plan beyond this turn on the exact board (tutors, mana creatures, Cradle, untaps, attack) | `a324ed8`, `0a1620e` |
| Search | Kinnan did not plan the turn before the win | `3dde24e`, `cea26f0` |
| Search | RogThras's set-up search lacked half the deck's moves | `dfd9f4e` |
| Planning | Blue Farm's piles, tutors, Final Fortune, Necropotence, Tymna's attackers | `990dfa9`..`3676a84` |
| Combat | a lethal attack dropped for a trigger; lifelink blockers not counted | `a66ac08`, `c9fd914` |
| Board reading | reminder-text haste, phased-out creatures, Cradle with no creatures | `c9fd914`, `37fde66` |
| Opening hand | the free seven judged on 20 shuffles: 11 of 192 hands decided by noise | `1d24a46`, `bdb79a1` |

## Opening hands

Every first keep reversed, 96 trials: 21 wins against 24 as played, so the rule stands. Four thrown-back hands would have won
sooner; at 200 shuffles one sits on the line and three are clearly worse than a new hand.

## Rig

* `scripts/undone_casts.py`: casts the engine undid. `scripts/kept_promises.py`: turns a win was promised and not delivered.
* The audit gave Chrome Mox any colour and counted phased-out creatures. It now leaves out damage kills while an opponent is behind The One Ring.
* Tests that assert a decision count decisions instead of seconds, so a busy machine cannot change them.
* A single deal: `train_round.py --replay-of tr-r11 --round <id> --only rp-gf24-fresh-02-g1 --max-games 1` from a detached checkout.

## Hand review of the 12 unseen deals (tr-r11e, six reviewers, every seat; verdicts in `runs/tr-r11e/verdicts/`)

All 48 promised wins of the two last replays were delivered and the audit's last open cases in round 11 were false alarms, yet the
reviewers found a play that could have won sooner in 10 of the 12 deals. Certain wins, to be verified by the deck's agent:

| Deal | Deck | Sooner by | Missing |
|---|---|---|---|
| fresh-01 | Kinnan | 2 rounds | a tutor that finds a tutor |
| fresh-01 | RogThras | 2 player turns | tutor chains over two turns |
| fresh-07 | Kinnan | 2 player turns | a payment that keeps a later cost |
| fresh-09 | RogThras | 3 player turns | a stolen creature; lines of 11 moves |
| fresh-12 | Sisay | 2 player turns | Shang-Chi as a mana source |
| fresh-12 | RogThras | 1 player turn | the army that attacks this turn |

By odds: copy cards never copied (Kinnan), Lotho's Treasures (Sisay), Badgermole Cub's place (RogThras), Necropotence ranked too low
and the seven cards kept at cleanup (Blue Farm). So the audit alone does not close a round: the unseen deals are reviewed by hand.

## Still open

* Wins started on paper that the engine did not deliver, and certain wins not recognised: audits in `runs/tr-r10c/audit`, `runs/tr-r11d/audit`.
* Convoke needs a bridge patch.
