# Round 10 (tr-r10): goldfish, seed 1727, and its replay (tr-r10b)

**Round:** build `d6ce2f7a`, 24 goldfish games, one of each deck, 12 seen deals and 12 unseen; every game had a winner.
**Replay:** the same 24 deals on `be1640e`. Winning round = the table round the game ended in.

| Deck | Wins, round 10 | Winning round, mean | Wins, replay | Winning round, mean |
|---|---|---|---|---|
| Kinnan | 9 | 4.11 | 9 | 3.56 |
| Sisay | 7 | 6.00 | 6 | 5.67 |
| BlueFarm | 7 | 4.14 | 5 | 3.80 |
| RogThras | 1 | 4.00 | 4 | 4.50 |

Ten games ended sooner, thirteen on the same turn, one a turn later (seen-02, turn 30 against 29).

**Independent audit (certain wins available, taken):** round 10: 35, 22 (63%); replay: 26, 22 (85%).

## What was wrong, by layer (reviews in `runs/tr-r10/verdicts/`)

| Layer | Fault | Fixed in |
|---|---|---|
| Search | one payment per cast, so rocks Kinnan would double were spent; Sol Ring and Mana Vault were no loop artifacts for Station; Selvala's mana was no payment | `d6ce2f7`..`85b93f1` |
| Planning | RogThras tutored a missing piece without asking whether the engine would then run; it plans the whole set-up turn now (`rog_setup.py`) | `d6a4414` |
| Execution | wins under way ended: symmetric draws, bounce prompts, Chrome Mox exiling the win condition, stuck mana, casts during a lethal attack | `6d2e4ca` |
| Planning | Squirrel Girl's engine dug for cards with Samut and her red mana in hand | `be1640e` |
| Execution | Kinnan's extra mana is unseen by the engine, so a transmute was not on offer and the card was cast | `ab6b694` |
| Arbitration | an opponent's trigger over our loop let the general advisers spend the win | `ab6b694` |

Each has its recorded decision in `tests/test_running_loops.py` or a unit test beside its module.

## Rig faults found on the way

* Four board runs whose port bases shared their last three digits shared bridge ports: six boards were never played, and two of
  them were scored "did not lose". Ports are now claimed across processes, and an unplayed board is an ERROR.
* Scripts looked for game folders named `2026*`.
