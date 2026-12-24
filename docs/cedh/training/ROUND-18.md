# Round 18: the last round under the old method (seed 1735, all games on 363928f)

24 of 24 games finished on 24 Dec 2026: 12 goldfish and 12 interactive, 6 fresh and 6 seen deals of each, six decks, 8 seats a deck in each mode.
The seen deals are round 17's fresh deals with their own pods, so gf-seen-NN and ia-seen-NN compare with tr-r17-gf-fresh-NN and ia-fresh-NN (match by
`game_seed`). Round 19 is the first of the ten development rounds of `METHOD.md`.

Sources: `runs/tr-r18/{stats,audit,verdicts,incidents.md}` and `runs/tr-r18-*` (not in the repository). Turn by turn reports of four interactive games,
drawn before any result was read: `reports/r18-ia-seen-{01,04,05,06}.md`. Every mistake below is in the ledger (`FAILURES.md`).

## Figures

Winning round is the table round, median (mean). Small numbers: one game moves every figure of a deck.

| | goldfish r17 | goldfish r18 | interactive r17 | interactive r18 |
|---|---|---|---|---|
| all decks, winning round | 4 (3.42) | 4 (3.75) | 4 (4.67) | 4 (4.58) |
| Blue Farm, wins of 8 | 3 | 0 | 1 | 0 |
| Kinnan | 2 | 2 | 3 | 3 |
| RogThras | 2 | 2 | 0 | 0 |
| Sisay | 1 | 2 | 4 | 2 |
| RogSi | 3 | 3 | 0 | 2 |
| Hashaton | 1 | 3 | 4 | 5 |

On the twelve deals played in both rounds: goldfish one sooner (gf-seen-03) and five the same; interactive one sooner (ia-seen-06) and five the same;
none later. The mean rounds of the whole table differ because the other twelve deals differ.

**Blue Farm won none of its 16 games.** That is not a step back: replayed, its answers are the same as round 17's, and all four of round 17's wins came
on seen deals. On fresh deals it has won 0 of 16 over two rounds. It made no win attempt in either mode.

## Decision quality

From `scripts/quality.py`, counted for the first time. The scorecard was corrected after it had seen this round, so round 19 is its first fair test.
Proved items only; suspected ones are in `summary.md`.

| goldfish / interactive | Blue Farm | Hashaton | Kinnan | RogSi | RogThras | Sisay |
|---|---|---|---|---|---|---|
| seats that attempted a win, of 8 | 0 / 0 | 3 / 5 | 2 / 4 | 4 / 3 | 2 / 0 | 2 / 2 |
| attempts that won | 0 of 0 / 0 of 0 | 3 of 3 / 5 of 5 | 2 of 2 / 3 of 6 | 3 of 5 / 2 of 3 | 2 of 2 / 0 of 0 | 2 of 2 / 2 of 2 |
| earlier wins lost, by the reviewers | 1 / 1 | 3 / 1 | 0 / 1 | 7 / 2 | 2 / 1 | 1 / 0 |
| of these, seen by the audit | 1 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 0 | 0 / 0 |
| payments failed | 0 / 0 | 0 / 1 | 0 / 0 | 2 / 0 | 1 / 0 | 0 / 0 |
| wrong target or mode | 0 / 0 | 0 / 2 | 0 / 0 | 0 / 2 | 0 / 0 | 0 / 0 |
| wasted actions | 0 / 0 | 0 / 1 | 0 / 0 | 5 / 2 | 0 / 0 | 0 / 0 |

* **The audit is a floor.** It saw 2 of the 14 earlier goldfish wins the reviewers call certain and none of the 6 interactive ones. Some of the
  reviewers' cases are a slower play a turn or more before, which one turn's audit cannot see. Reviewers stay necessary.
* **Undone casts** fell from 29 to 1 in interactive games (fixed after round 17), and are 3 in goldfish.

## Interactive play

| | r17 | r18 |
|---|---|---|
| own attempts: finished / stopped / broken off | 18: 12 / 5 / 1 | 16: 12 / 4 / 0 |
| answers that would have stopped an attempt: used / missed | 6 / 1 | 5 / 0 |

* **Attempts were stopped four times**: Kinnan by Orim's Chant, Fierce Guardianship and Boseiju, RogSi by Mindbreak Trap. The attempting seat held no
  answer to the stop in any of the four. Of the 16 attempts, 3 were made behind a protection spell, 10 with none in hand, 3 with one that could not be
  paid.
* **An opponent's attempt met by a seat that did nothing: 41 cases, 33 of them won.** No answer in hand 18, one that does not fit 11, tapped out in its
  own turn 5, removal only (not judged) 5, payable 1, too few mana sources 1.
* No payable answer that would have stopped a win was passed over. What is missing is an answer in hand that fits, and the mana for it. Of the 24 seats
  without a fitting answer that the reviewers looked at, 14 had no search for one either (`INTERACTIVE-SKILLS.md`).

## What the reviews found

Every losing interactive seat and every goldfish seat has a verdict: 73 entries of the ledger were seen in this round, 20 of them new. By general capability;
"in" = in round 19's version (b0806b5).

| capability | what went wrong | ledger | state |
|---|---|---|---|
| Wins in hand not seen | RogSi: a win at instant speed in its own end step, milling itself, Tainted Pact stopping too soon or not counted as a tutor | F-140, F-145 to F-149 | round 20 |
| | Blue Farm: Lion's Eye Diamond cracked under its own tutor | F-031 | in for its own tutor, rest open |
| Mana counted wrongly | Oboro Breezecaller with Gaea's Cradle | F-025 | in |
| | Casts that nothing can pay | F-011 | mostly in |
| | A doubler cast after the permanents it doubles are tapped; haste not read as mana | F-127, F-037 | open |
| Ad Nauseam | Refused as "lost to cleanup"; its hope of winning set too high for Blue Farm | F-039 | in |
| Plan and steps | An answer in hand silences RogThras's whole plan | F-138 | in |
| | Our own play takes the mana of an answer held for a reason | F-074 | round 20 |
| | A plan names routes the deck does not play (Kinnan) | F-137 | round 20 |
| Protecting our own pieces | A piece of a near win pays for something smaller | F-052 | in |
| Answers | Target does not follow the reason; an only answer spent on the smaller threat | F-001, F-072 | in work |
| | An opponent's card engine is not counted as a threat | F-131 | round 20 |
| | The original of a storm spell is countered while its copies wait | F-135 | round 20 |
| | An instant bounce spent in our own turn on an engine that wins only on its own | F-142 | open |
| Timing | A tutor to the top cast in our main phase brings the card a round late | F-115, F-116 | written, to be proved in the engine |
| Cards given up | Chrome Mox, Mox Diamond, Gemstone Caverns; the discard at cleanup | F-103, F-130 | in part |
| Sharing | Scheming Symmetry and Wishclaw Talisman go to a dangerous opponent | F-086 | round 20 |

## For round 19's reviewers

1. What Blue Farm and RogSi do after Ad Nauseam has shown them their cards.
2. Whether RogThras still keeps an answer's mana when an opponent is about to win (F-138 let its plan speak again).
3. Blue Farm on fresh deals: where the first three turns go.
