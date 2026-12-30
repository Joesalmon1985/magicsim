# One seat, three versions (tr-f01)

Written before the first game, 30 December 2026. Question: have the repairs of this day made the new pilots better at a table of four, how far are they still behind the old ones, and with which decks?

## Versions
| | Pilot | Pinned to |
|---|---|---|
| A | old pilot | tag `v11-round24-stop`; the round refuses to start if a file of the old pilots differs from it |
| B | new pilot before the repairs of 30 December | frozen build `v11-a`, commit e671f284 (the pilot that lost round A) |
| C | new pilot with all repairs of 30 December | frozen build `v11-c` in `data/training/frozen-builds.json` |

No pilot is changed while the games run. The commit that plays is in the manifest (`played_by`), with each seat's pilot, build, deck, place and the game seed.

## Design
- A set is one unseen deal played three times. Only the pilot of one seat, the focal one, differs. Decks, seats, first libraries, game seed and the other three pilots with their versions are the same. After the first different choice the games go their own way; nothing is forced.
- The other three: all old; all new; or mixed (one or two old, in turn). New ones at the table are always B, so that the table does not depend on what is being tested.
- A block is 18 sets: each of the six decks once at each kind of table. Three blocks are 54 sets, 162 games. Over these every deck is focal nine times, two or three times in each seat, and meets each other deck five or six times. Three more blocks are ready and are played as far as there is time today: the round stops at a time of day, never because of what it shows.
- Seed 1765 (`docs/cedh/seeds.md`): deals 0 to 107, none played before. No earlier result is reused: no earlier round has all three versions at the same table.
- The order is fixed beforehand, block by block, the three games of a set one after the other with A, B and C first in turn.

## How it is read
- Counted are whole sets. A game that crashed, hung or reached the turn limit is a game its seat did not win; it is named. Sets that were not finished are named and left out, whatever their first games showed.
- First figure: wins gained and lost from B to C. Then A to C, the gap that remains. Then decks and tables: nine sets a deck is a hint, not proof.
- What 54 sets can show: a change of about 18 points or more stands out from chance; one of 10 points does not. With 108 sets it is about 12 points. A small change will be reported as not shown, not as progress.
- Readiness is judged by one planner for all three versions, on what the seat could see. It is C's planner, which may miss wins that A knows.
- Scripts only: `scripts/focal_report.py`. A few games are named for reading afterwards: won, lost and unchanged ones, the first of each kind in the order of play.

## Again
```
python scripts/train_round.py --round tr-f01 --seed 1765 --number 121 --layout focal --max-games 4      # from CommanderAILab-rounds; goes on where it stopped
python scripts/focal_report.py tr-f01 --judge 3
```
A file `stop` in `runs/tr-f01/` lets the running games end and starts no more.
