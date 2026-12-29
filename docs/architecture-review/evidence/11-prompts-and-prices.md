# The changed answers of wip/v11-prompts, and prices paid on top

## 1. The 60 recorded decisions that f65cae34 answers otherwise than c10fef05

Round 24, 40464 decisions: no case newly wrong, no law newly broken, no win lost. Each of the 60 was read with what the pilot had decided just before.

| | Better | Equal | Worse |
|---|---|---|---|
| Colour of mana | 16 | 14 | |
| Alternative cost | 3 | 1 | 18 |
| Promise a Fish | 2 | | |
| A way of casting is named to the engine | 1 | 5 | |
| Together | 22 | 20 | 18 |

- **Better.** The colour now fits the source that asks and what the plan needs from it. Force of Will is pitched as planned; the old answer was {3}{U}{U}.
- **Equal.** The mana is generic, or the recorded game tapped a source that is not in our plan, or only one way is offered.
- **Worse, one cause.** Fierce Guardianship, Deadly Rollick or Deflecting Swat was cast in the recorded game, not by this pilot. With no way planned `reply._way` takes the printed cost
  and does not ask whether it can be paid; in 16 of the 18 it cannot. The old answer (free) came from the wording alone. In play the question follows our own cast, and there the
  answer is right: 9 of 9 in round 24. So it holds nothing up. With no way planned, the free one should be taken.
- **tests/test_sis_win_search.py.** The change is right. The decision counts its own spell and marks the context, and each decision has a context of its own; only the test uses one again.
  It has been red since 54ac745c.

## 2. Prices we may pay on top: bargain, gift, kicker

By the engine's texts four cards of the six decks have one. The table of cards describes all four rightly; no play with the price paid is ever made.

| Card | Decks | Price | Bought |
|---|---|---|---|
| Beseech the Mirror | Blue Farm, RogSi | an artifact, enchantment or token | the card found is cast free, up to mana value 4 |
| Into the Flood Maw | Blue Farm, Hashaton, Kinnan | a tapped Fish for an opponent | any nonland permanent instead of a creature |
| Orim's Chant | Hashaton | {W} | no creature attacks this turn |
| Sowing Mycospawn | RogThras | {1}{C} | a land is exiled |

Overload, bestow, evoke, dash, pitch and the free ways are `ways`, and are offered. Louisoix's Sacrifice and Redirect Lightning have one price out of two: offered as well.

- **Cause 1, for all four:** `model/rules.ways` gives the printed way and `card.ways`, never `card.optional`. For a trial `optional` was added there. Then every play with its price
  is made, paid and resolved rightly, and the question is answered yes. RogSi, r24 gf-fresh-18 row 71, sees its win of this turn: a bargained Beseech for Underworld Breach.
- **Cause 2, search:** a lock of an opponent that stops our win is not taken away first. With the gift Into the Flood Maw can return Grafdigger's Cage, and once it is gone the pilot
  sees the certain win; it does not look for that beforehand.
- **Cause 3, defence:** no attack is foreseen in an opponent's main phase, so a kicked Orim's Chant is worth nothing there. The engine does not ask us again before attackers are declared.

Eight cases, three of them held back; f65cae34 fails all eight, and with the trial change it passes five. What is left are causes 2 and 3.
