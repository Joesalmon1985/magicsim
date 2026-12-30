# Old pilot, new pilot, repaired pilot: the matched comparison of 30 December 2026

**Result: the repairs of 30 December have not been shown to win more games.** The compared seat won 16 of 61 games as the old pilot, 17 as the new pilot before the repairs and 15 as the repaired pilot. All three are what one of four equal pilots would win. A large gain from the repairs (more than about 6 points) is unlikely on these deals; a small gain or loss cannot be told from chance.

The rules were written down before the first game: [`../THREE-WAY.md`](../THREE-WAY.md). All figures: [`FIGURES.md`](FIGURES.md); as data, with every game: `figures.json`.

## What was played
- 61 whole sets of three games, 183 games: the 54 planned (three balanced blocks) and 7 more. No set was begun and left out; no game crashed. New games stopped at 22:50, the time fixed beforehand.
- In a set only one seat changes. A is the old pilot (`v11-round24-stop`), B the new pilot before the repairs (`v11-a`, e671f284), C the repaired one (`v11-c`, 1ee65f58). Deck lists, seats, libraries, seeds and the other three pilots are the same. "New" opponents are always B.
- Deals: seed 1765, not used before. The games were played from commit e95f7000, whose pilot code is that of C.
- Checked with `scripts/focal_check.py`: every seat ran the build it was meant to, and in all 61 sets the first difference between A and B is made by the compared seat. Between B and C it is so in 44 sets; in the other **17 sets B and C played the very same game**.

## Wins
| From, to | Gained | Lost | Change in points | 95 % range |
|---|---|---|---|---|
| B to C, the repairs | 3 | 5 | -3 | -12 to +6 |
| A to C, old to repaired | 8 | 9 | -2 | -15 to +12 |
| A to B | 10 | 9 | +2 | -12 to +16 |

The balanced 54 sets alone say the same: A 14, B 15, C 14.

### The gap to the old pilot
On these deals there is none to be seen, but the range still allows 15 points either way. Two things speak against calling the pilots equal:
- **At mixed tables** the compared seat won 9 of 21 as A, 6 as B and 4 as C. The three seats that never changed point the same way: old pilots there won 25 of 93, new ones 16 of 96. This count is of the same few deals three times over, so it is a hint and no proof.
- **At tables of new pilots** it is the other way round: A 5 of 19, B and C 9 each. At tables of old pilots each version won only 2 of 21.
The kinds of table were not expected to differ so, and each has only about 20 deals. Round A (14 of 48 for the new pilots, by another design) is not overturned by this.

### By deck
| Deck | Sets | A | B | C | Reading |
|---|---|---|---|---|---|
| Sisay | 10 | 5 | 3 | 2 | furthest behind; one loss is a time-out caused by the repairs |
| Blue Farm | 9 | 1 | 1 | 0 | weak in every version |
| Hashaton | 12 | 2 | 2 | 2 | weak in every version |
| Kinnan | 11 | 3 | 4 | 4 | level; two gained and two lost by the repairs |
| RogSi | 9 | 2 | 3 | 3 | level or a little better |
| RogThras | 10 | 3 | 4 | 4 | level or a little better |

About ten deals a deck decide nothing by themselves. They say where to look first: Sisay, then Blue Farm and Hashaton.

## Why the repairs changed so little
1. **They work on a moment that seldom comes.** One planner, asked at the start of each turn, found a certain win in 7 of 61 games for A, 11 of 60 for B and 9 of 60 for C. The repairs of today are nearly all about finding, protecting and finishing such a win. In 33 of 61 deals no version won. **The games are lost while getting there**, by preparing too slowly or not stopping others; that is what tr-s10 also hinted at.
2. **B and C often play alike**: in 17 of 61 sets there is no difference at all.
3. Where they acted, the repairs did what they should: in `b1-11-Kinnan-new` C protected Basalt Monolith with Fierce Guardianship and won; in `b2-33-Kinnan-new` C fetched Grim Monolith instead of a Stonework Packbeast and won. In both, B lost.

This is the warning of the brief come true: better recognition of wins, and handovers won, were not better play.

## Faults
| | A | B | C |
|---|---|---|---|
| Refused, invalid or fallback answers | 0 | 0 | 0 |
| Own win begun, turns; of these not won | 11; 4 | 27; 12 | 20; 6 |
| Decisions above 10 seconds | 27 | 2 | **125** |
| Longest decision, seconds | 36 | 20 | **1207** |
| Games without a winner | 0 | 2 | 4 |

- **The repairs made the pilot far slower at its worst.** Three games hold most of it: `b2-27-Sisay-new` (56 minutes of thought), `b1-08-Kinnan-mix` and `b3-54-Kinnan-new`. In `b2-27` C ran into the hour's limit where B won in turn 6. This is a regression, it was not found by the tests, and it comes first tomorrow. Probable place, not yet proven: the wider search for lines (`tactics/onward.py`, the search after a shield).
- **Wins begun and not finished** fell from 12 of 27 to 6 of 20. The right direction, and too few to be sure.
- **Three games ended as draws by an endless loop**, with new pilots only. `b1-17-RogSi-mix-C`: a new Kinnan (version B) aimed Spellskite 57 times at Chrome Mox, which it cannot do, later at its own ability, and agreed to a draw. `b1-03-Hashaton-new` B and C: two Consecrated Sphinxes drew from each other and new pilots agreed to a draw. Both rules belong in the shared code: do not activate where nothing changes, stop an optional loop that does not help, never agree to a draw while there is anything else.
- `b1-15-RogThras-mix` B and C reached the hour because the **old** Sisay at that table thought for 41 minutes.

## Interaction and protection
Per game, from the engine's log: spells of others countered A 0.26, B 0.23, C 0.26; own spells countered A 0.33, B 0.39, C 0.31, of these in our own turn 0.28, 0.38, 0.26. The new pilots cast fewer spells in all (A 12.0, B 8.8, C 9.4) and fewer in the turns of others (2.6, 2.1, 1.8). Fewer spells fits the picture of a slower development; it does not prove it.

Turn of victory: median 5 for all three. In the 7 deals that both A and C won, C won 0.4 turns earlier.

## Games to look at next
| Kind | Deals | First |
|---|---|---|
| Improved: C won, A and B did not | 2 | `b2-33-Kinnan-new` |
| Improved by the repairs: C won, B did not | 3 | `b1-11-Kinnan-new` |
| Unchanged, all won | 6 | `b1-09-RogThras-old` |
| Unchanged, none won | 33 | `b1-01-Sisay-old` |
| Worse by the repairs: B won, C did not | 5 | `b1-04-RogSi-new` (parts at a discard: C keeps other seven cards) |
| Still behind: A won, B and C did not | 8 | `b1-17-RogSi-mix` |

The other four that B won and C did not: `b2-27-Sisay-new` (time-out), `b2-36-BlueFarm-old`, `b3-51-Kinnan-mix` (Tropical Island and an elf where B sacrificed Lotus Petal for Kinnan in turn 1), `b4-57-Kinnan-mix` (another creature taken with Kinnan's ability). None has been examined beyond the place where the games part.

## What the figures cannot say
- 61 sets show changes of about 15 points between A and C and about 10 between B and C. Smaller ones need several hundred sets.
- Readiness is judged by C's planner. It overlooks wins: A won 12 games in which it never saw one coming at the start of a turn, B and C 10 each. One game each of B and C could not be judged in time.
- These deals are development data from now on.

## Recommendation
1. Repair the thinking time and the three loops first; they are certain faults.
2. Then stop repairing the winning turn. Compare what A and C do in turns 1 to 4 of the 8 deals A won and C did not: development, tutors, answers held.
3. Do not replace the old pilots. Repeat this comparison on new deals before anybody claims an improvement.

## Again
From a clean checkout of e95f7000, with the engine as it was:
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 COMMANDER_LAB_DETERMINISTIC=1
python scripts/train_round.py --round tr-f01 --seed 1765 --number 121 --layout focal --max-games 4
python scripts/focal_report.py tr-f01 --judge 9 --processes 3 --out figures.json
python scripts/focal_check.py tr-f01
```
The logs are kept in `CommanderAILab-rounds/runs/tr-f01*`; the list of games with seeds, seats and versions is in `figures.json`.
