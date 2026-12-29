# Round A: why the new pilots lose (29 December 2026)

Findings only. Nothing was repaired. Code played: 7fce167a; round tr-r25, seed 1746, 96 games, all finished, none crashed.

## Result
| | new | old |
|---|---|---|
| Four-player games won (48) | **14** | **34** |
| Deals (24, each played both ways) on which it did better | 2 | 12 |
| Goldfish games won (24 each) | 22 | 24 |
| Goldfish speed, 22 deals won by both | about 1.3 turns slower | |

Two equal pilots would differ as much in about 1% of rounds. By the owner's rule (go on only if the new design is as good) the 162 decks are not started.

## Short answer
**The new pilots do not fail at winning; they get to a position they can win from about half as often. Why is not proven.**
Real faults were found, one of them bad. Together they touch about 15 of the 34 games the old pilots won. Touched does not mean lost by it: for none is it shown that the result would have changed.
If every one had turned, the gap would be gone, so the faults may be a good part of it; most of these seats had no win in reach, which speaks against that.

| | new | old |
|---|---|---|
| Seats that ever began a turn ready to win (of 96) | 22 | 41 |
| Attempts to win / won | 22 / 14 (64%) | 49 / 30 (61%) |
| Attempts from own turn 5 on | 6 | 25 |

"Ready" is measured with the new planner's own eyes and a threshold chosen for this study.

## What it is not (tested, and refuted or small)
| idea | what was found |
|---|---|
| It stops opponents' wins too seldom | No. Win pieces answered when an answer was castable: new 17 of 46, old 5 of 30 |
| Its wins fail more often | No, 64% against 61% succeed. The first count (8 of 43 against 2 of 23) left out part of the old pilots' attempts |
| It is short of mana, lands or engines | No. Level on equal deals; lands about 0.3 behind on turns 3 and 4, within chance |
| It sees fewer cards | Level to turn 4, winning turns left out. Behind later, on 14 pairs and fewer: too few to say |
| It leaves searches and draw spells unused | No, about as often as the old |
| It searches for the wrong card | Not within two turns: in 0 of 43 searches would another card have made it ready. For wins further off: not tested |
| Its win search is too small | Hardly: with ten times the limits about 1 of 38 seats that were never ready (RogSi, Blue Farm, Hashaton) became ready |
| Mulligans | At most about 3 of the 20 games. With equal mulligans it is still 12 against 29 |

## Faults that are shown
Games are those won by old pilots which the fault touches; that the result would have changed is not shown for any of them. They overlap. All together: ia-fresh-05-b, 06-a, 06-b, 07-a, 08-a, 10-a, 11-a, 11-b; ia-seen-01-a, 01-b, 05-a, 06-a, 06-b, 09-b, 10-b (15).
`a-defence.md` and `c-win-attempts.md` say that repairs could not close the gap; by plain counting that is too strong.

1. **It does not recognise objects on the stack. LINK.** The engine sends no id for them, `model/read.py` `_item` makes one up, and it never equals the id of a target.
   So it never protects its own spell (0 of 28 or 30 by two counts, the old 6 of 12 or 17), and 58 of 65 questions for a target on the stack were answered with the wrong object
   (56 of the 58 are one Spellskite loop in two games; in one of them Kinnan went from 30 life to dead).
   Mended alone it changes 4 of the 28 to 30 choices: the pilot must also know that the spell belongs to the win in progress (`tactics/facts.py:255`, `defence.py:130`).
2. **On an opponent's turn it can only answer the top of the stack. DESIGN.** Removal, bounce, graveyard hate and instant searches are not offered (`tactics/planner.py` `plans`). Used 3 of 69 times, the old 20 of 55. Up to 5 games.
3. **No measure of the distance to a win. DESIGN.** DESIGN.md asks for it; `tactics/features.py` has none, and wins are planned for this turn or the next only. This fits the main finding, but that it is the cause is a guess.
4. **Threats are judged by the card's name (`tactics/threat.py`). MODEL RULE.** Force of Will passed on a returning Underworld Breach and went to a Lotus Petal. 3 games.
5. **A dying pilot may throw everything away. MODEL RULE.** With a rescue already on the stack every card looks like a rescue; Blue Farm exiled its own library (`tactics/defence.py:387-405`). 1 game.
6. **Taxes are paid from the mana of the win (`execute/unplanned.py:171`). LINK.** 3 attempts in 2 games.
7. **The win search stops early (`tactics/search.py:208`). SEARCH.** 4 positions in 3 lost games.
8. **Smaller:** land not played on 9 turns (old 2); all 42 discards to hand size without a plan; both goldfish games not won stalled under Necropotence at the 10-life limit;
   one decision of 100 s (`model/pay.py:259`), 93 over 3 s (the old pilots: 340 in the four-player games alone).

## Did repaired mistakes come back?
**No broad return, but this is not proof of the new design's main promise.** Of 141 repaired findings the laws can judge 13: they flagged 2 for the new and 5 for the old,
and all three new flags proved false or harmless when read (the old flags were not read in the same way). Of the other 128 about 89 could not be checked by script at all.

## What was wrong with our own way of working
- The new pilots had not been played against the old ones at a full table before this round. They were judged by laws, by recorded decisions and by goldfish games, and all of those looked good
  while fault 1 was there on every opponent's spell. No test held a real engine prompt with a target on the stack.
- The goldfish comparison this afternoon (+0.14 turns) did not hold on these deals (+1.3). Two dozen deals are too few to call pilots level.
- "Certain" only means that every step works if nobody acts. It was read as more than that, by the pilot (`strategy/choose.py:27`) and in our reports.

## What remains open
Why new seats end up one piece, some cards or some mana short after turn 4, where the old ones win on. Of 38 lost seats of RogSi, Blue Farm and Hashaton never ready: one piece short 15, mana 8, cards 7, stopped 6, other 2 (partly a reader's judgement).
The test that would tell: play the same deals with one pilot for the first turns and the other afterwards. Better play early shows if the old start with the new finish wins; better play late if the reverse does.
It needs new games, so it was not begun.

## Files
`a-defence.md`, `b-development.md` (section 8: the test of searches), `c-win-attempts.md`, `d-returned-mistakes.md`, `figures.txt`; `games/`: four games turn by turn, drawn before the results were looked at.
The part reports were written side by side; where they differ, this page is the later word. Paths in them to a work folder are not in the repository.
`scripts/`: `measure.py`, `held.py`, `flow.py` (read the round's logs, which are not in the repository).
