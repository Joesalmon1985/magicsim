# tr-f01: figures

Made by `scripts/focal_report.py tr-f01` from the records of the games. Commit that played: `e95f7000422a0138fa4571b47a6e780cf336da4d`.

- Sets planned: 108. Whole sets: **61** (183 games). Begun but not whole: 0. Never begun: 47.
- Games among them without a winner (they count as not won): 6.
  - b1-03-Hashaton-new-C: played, draw_or_unknown
  - b1-03-Hashaton-new-B: played, draw_or_unknown
  - b1-15-RogThras-mix-C: played, max_runtime
  - b1-15-RogThras-mix-B: played, max_runtime
  - b1-17-RogSi-mix-C: played, draw_or_unknown
  - b2-27-Sisay-new-C: played, max_runtime

## Wins of the compared seat

Four equal pilots would win 25 % each.

| Version | Won | 95 % range |
| --- | --- | --- |
| A: old pilot | 16 of 61 (26 %) | 17 to 38 % |
| B: new, before the repairs | 17 of 61 (28 %) | 18 to 40 % |
| C: new, repaired | 15 of 61 (25 %) | 16 to 37 % |

## Matched: the same deal, one version against another

Range: the change of the win rate, 95 %. Chance: how often two equal pilots would differ at least so much.

| From, to | Wins gained | Wins lost | Change in points | Range | Chance |
| --- | --- | --- | --- | --- | --- |
| A to B | 10 | 9 | +2 | -12 to +16 | 1.00 |
| B to C | 3 | 5 | -3 | -12 to +6 | 0.73 |
| A to C | 8 | 9 | -2 | -15 to +12 | 1.00 |

## By deck

| Deck | Sets | A | B | C | B to C: gained, lost | A to C: gained, lost |
| --- | --- | --- | --- | --- | --- | --- |
| BlueFarm | 9 | 1 | 1 | 0 | 0, 1 | 0, 1 |
| Hashaton | 12 | 2 | 2 | 2 | 0, 0 | 2, 2 |
| Kinnan | 11 | 3 | 4 | 4 | 2, 2 | 1, 0 |
| RogSi | 9 | 2 | 3 | 3 | 1, 1 | 3, 2 |
| RogThras | 10 | 3 | 4 | 4 | 0, 0 | 2, 1 |
| Sisay | 10 | 5 | 3 | 2 | 0, 1 | 0, 3 |

## By table of the other three

| Table | Sets | A | B | C | B to C: gained, lost | A to C: gained, lost |
| --- | --- | --- | --- | --- | --- | --- |
| old | 21 | 2 | 2 | 2 | 1, 1 | 1, 1 |
| mix | 21 | 9 | 6 | 4 | 0, 2 | 1, 6 |
| new | 19 | 5 | 9 | 9 | 2, 2 | 6, 2 |

## Turn of victory

Own turns of the seat, in the games it won.

| Version | Wins | Median | Earliest | Latest | Mean |
| --- | --- | --- | --- | --- | --- |
| A | 16 | 5.0 | 2 | 10 | 5.1 |
| B | 17 | 5 | 2 | 12 | 5.6 |
| C | 15 | 5 | 2 | 11 | 5.3 |

In the 7 deals that A and C both won, C won -0.4 own turns later (minus: earlier).

## Readiness and conversion

At the first main phase of each own turn the same planner (this tree's) was asked whether a certain win is there. It knows only what the seat could see. It is the planner of version C, so it may overlook wins that A plays; turns that only become winning later in the turn are not in it.

| Version | Games ever ready | First ready turn, median | Turns ready | Of these won in that turn | Ready games won in the end | Won without ever being ready | Not judged |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 7 of 61 (11 %) | 3 | 7 | 4 of 7 (57 %) | 4 of 7 (57 %) | 12 | 0 |
| B | 11 of 60 (18 %) | 5 | 14 | 5 of 14 (36 %) | 6 of 11 (55 %) | 10 | 1 |
| C | 9 of 60 (15 %) | 4 | 9 | 5 of 9 (56 %) | 5 of 9 (56 %) | 10 | 1 |

## Failures

Interface: what the engine refused, invalid answers, fallback answers. Tactical: turns in which the pilot itself had begun a win it held for certain, and did not win. Each pilot is measured by its own claim there: the old one claims less.

| Version | Questions | Refused | Invalid | Fallback | Questions without a plan | Own win begun, turns | Of these not won |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 30021 | 0 | 0 | 0 | not recorded | 11 | 4 |
| B | 25236 | 0 | 0 | 0 | 132 | 27 | 12 |
| C | 25686 | 0 | 0 | 0 | 152 | 20 | 6 |

## Interaction and protection

From the engine's log, a game.

| Version | Spells cast | Of these in turns of others | Spells of others in our turns | Own spells countered | Of these in our turn | Spells of others we countered |
| --- | --- | --- | --- | --- | --- | --- |
| A | 11.97 | 2.57 | 5.10 | 0.33 | 0.28 | 0.26 |
| B | 8.77 | 2.10 | 5.21 | 0.39 | 0.38 | 0.23 |
| C | 9.41 | 1.75 | 5.90 | 0.31 | 0.26 | 0.26 |

## Time for a decision

Of the pilot itself, questions it was asked. B and C answer from a process of their own, which adds a little to each.

| Version | Median ms | 95 % ms | 99 % ms | Longest s | Above 10 s | Seconds a game, median |
| --- | --- | --- | --- | --- | --- | --- |
| A | 9 | 274 | 1790 | 35.7 | 27 | 11 |
| B | 2 | 10 | 267 | 20.0 | 2 | 3 |
| C | 2 | 21 | 2153 | 1207.1 | 125 | 5 |

## Games to look at

The first of each kind in the order of play, not picked by hand.

| Kind | How many | First | A | B | C |
| --- | --- | --- | --- | --- | --- |
| improved: C won, A and B did not | 2 | b2-33-Kinnan-new | Sisay | Sisay | won, turn 5 |
| improved by the repairs: C won, B did not | 3 | b1-11-Kinnan-new | won, turn 4 | Sisay | won, turn 4 |
| unchanged: all three won | 6 | b1-09-RogThras-old | won, turn 3 | won, turn 3 | won, turn 3 |
| unchanged: none won | 33 | b1-01-Sisay-old | RogSi | RogSi | RogSi |
| made worse by the repairs: B won, C did not | 5 | b1-04-RogSi-new | Hashaton | won, turn 4 | Hashaton |
| still behind: A won, B and C did not | 8 | b1-17-RogSi-mix | won, turn 2 | Hashaton | draw_or_unknown |

## Every set

| Set | Table | Seat | A | B | C |
| --- | --- | --- | --- | --- | --- |
| b1-01-Sisay-old | old | 4 | RogSi | RogSi | RogSi |
| b1-02-Hashaton-mix | mix | 4 | BlueFarm | RogThras | RogThras |
| b1-03-Hashaton-new | new | 3 | RogThras | draw_or_unknown | draw_or_unknown |
| b1-04-RogSi-new | new | 2 | Hashaton | won, turn 4 | Hashaton |
| b1-05-BlueFarm-mix | mix | 3 | Sisay | Hashaton | Hashaton |
| b1-06-BlueFarm-new | new | 2 | RogThras | Kinnan | RogSi |
| b1-07-BlueFarm-old | old | 1 | RogSi | Sisay | Sisay |
| b1-08-Kinnan-mix | mix | 4 | Hashaton | Hashaton | RogSi |
| b1-09-RogThras-old | old | 3 | won, turn 3 | won, turn 3 | won, turn 3 |
| b1-10-RogSi-old | old | 1 | BlueFarm | RogThras | RogThras |
| b1-11-Kinnan-new | new | 3 | won, turn 4 | Sisay | won, turn 4 |
| b1-12-Sisay-mix | mix | 2 | won, turn 2 | won, turn 4 | won, turn 3 |
| b1-13-Kinnan-old | old | 2 | Sisay | Sisay | BlueFarm |
| b1-14-Sisay-new | new | 1 | RogThras | RogThras | RogThras |
| b1-15-RogThras-mix | mix | 1 | Sisay | max_runtime | max_runtime |
| b1-16-Hashaton-old | old | 2 | Kinnan | RogSi | Kinnan |
| b1-17-RogSi-mix | mix | 3 | won, turn 2 | Hashaton | draw_or_unknown |
| b1-18-RogThras-new | new | 4 | RogSi | won, turn 12 | won, turn 11 |
| b2-19-Kinnan-mix | mix | 3 | won, turn 8 | won, turn 6 | won, turn 6 |
| b2-20-RogSi-old | old | 4 | Sisay | Hashaton | Hashaton |
| b2-21-RogThras-mix | mix | 4 | Hashaton | Hashaton | Hashaton |
| b2-22-Hashaton-old | old | 1 | RogThras | RogThras | RogThras |
| b2-23-RogSi-mix | mix | 2 | won, turn 4 | Sisay | Sisay |
| b2-24-Sisay-mix | mix | 1 | won, turn 10 | won, turn 11 | won, turn 9 |
| b2-25-BlueFarm-mix | mix | 2 | Hashaton | Hashaton | Hashaton |
| b2-26-Hashaton-mix | mix | 3 | won, turn 6 | Kinnan | Sisay |
| b2-27-Sisay-new | new | 4 | won, turn 5 | won, turn 6 | max_runtime |
| b2-28-RogThras-new | new | 3 | Kinnan | won, turn 4 | won, turn 4 |
| b2-29-RogThras-old | old | 2 | RogSi | Kinnan | Kinnan |
| b2-30-Kinnan-old | old | 1 | RogThras | Hashaton | RogThras |
| b2-31-RogSi-new | new | 1 | RogThras | BlueFarm | BlueFarm |
| b2-32-Sisay-old | old | 3 | RogThras | Hashaton | Hashaton |
| b2-33-Kinnan-new | new | 2 | Sisay | Sisay | won, turn 5 |
| b2-34-BlueFarm-new | new | 1 | RogThras | Kinnan | Kinnan |
| b2-35-Hashaton-new | new | 2 | BlueFarm | won, turn 2 | won, turn 2 |
| b2-36-BlueFarm-old | old | 4 | Sisay | won, turn 5 | Sisay |
| b3-37-Hashaton-new | new | 1 | RogThras | RogThras | RogSi |
| b3-38-RogThras-new | new | 2 | won, turn 6 | won, turn 5 | won, turn 5 |
| b3-39-Hashaton-mix | mix | 2 | Sisay | Sisay | RogSi |
| b3-40-Hashaton-old | old | 4 | BlueFarm | BlueFarm | BlueFarm |
| b3-41-Sisay-new | new | 3 | won, turn 5 | Hashaton | Hashaton |
| b3-42-Sisay-old | old | 2 | BlueFarm | BlueFarm | BlueFarm |
| b3-43-RogThras-old | old | 1 | RogSi | BlueFarm | BlueFarm |
| b3-44-BlueFarm-old | old | 3 | won, turn 6 | RogThras | RogThras |
| b3-45-RogThras-mix | mix | 3 | Kinnan | Kinnan | Kinnan |
| b3-46-BlueFarm-mix | mix | 1 | Sisay | RogSi | RogSi |
| b3-47-Kinnan-old | old | 4 | BlueFarm | BlueFarm | BlueFarm |
| b3-48-RogSi-mix | mix | 1 | Sisay | won, turn 4 | won, turn 4 |
| b3-49-BlueFarm-new | new | 4 | Kinnan | Kinnan | Kinnan |
| b3-50-RogSi-old | old | 3 | Sisay | Hashaton | won, turn 4 |
| b3-51-Kinnan-mix | mix | 2 | BlueFarm | won, turn 3 | BlueFarm |
| b3-52-Sisay-mix | mix | 4 | won, turn 8 | Kinnan | Kinnan |
| b3-53-RogSi-new | new | 4 | Hashaton | won, turn 12 | won, turn 9 |
| b3-54-Kinnan-new | new | 1 | won, turn 5 | won, turn 4 | won, turn 5 |
| b4-55-Hashaton-new | new | 4 | Sisay | won, turn 5 | won, turn 6 |
| b4-56-Sisay-old | old | 1 | BlueFarm | RogThras | RogThras |
| b4-57-Kinnan-mix | mix | 1 | RogThras | won, turn 5 | BlueFarm |
| b4-58-Kinnan-old | old | 3 | Sisay | BlueFarm | BlueFarm |
| b4-59-Hashaton-old | old | 3 | Sisay | Sisay | Sisay |
| b4-60-RogThras-mix | mix | 2 | won, turn 4 | BlueFarm | BlueFarm |
| b4-61-Hashaton-mix | mix | 1 | won, turn 3 | Kinnan | RogSi |
