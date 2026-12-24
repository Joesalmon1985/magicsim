# Round 17: mixed round (seed 1734, all games on f0cea1b)

24 of 24 games finished on 24 Dec 2026: 12 goldfish and 12 interactive, 6 fresh and 6 seen deals of each, six decks, 8 seats a deck in each mode.
The seen deals are round 16's fresh deals with their own pods, so tr-r17-gf-seen-NN and ia-seen-NN compare with tr-r16-gf-fresh-NN and
ia-fresh-NN (match by `game_seed`). First round after engine patch 0022 on every game.

Sources: `runs/tr-r17/{stats,audit,verdicts}` and `runs/tr-r17-*` (not in the repository). Turn by turn reports of four interactive games, drawn
before the round was started: `reports/`.

## Figures

Winning round is the table round, median (mean). Small numbers: one game moves every figure of a deck.

| | goldfish r16 | goldfish r17 | interactive r16 | interactive r17 |
|---|---|---|---|---|
| all decks, winning round | 4 (3.75) | 4 (3.42) | 7 (7.08) | 4 (4.67) |
| Blue Farm, wins of 8 | 4 | 3 | 2 | 1 |
| Kinnan | 1 | 2 | 4 | 3 |
| RogThras | 1 | 2 | 2 | 0 |
| Sisay | 2 | 1 | 0 | 4 |
| RogSi | 3 | 3 | 2 | 0 |
| Hashaton | 1 | 1 | 2 | 4 |

No replayed goldfish deal was won in a later round than in round 16. Winner changed in two of six (gf-seen-01, gf-seen-06), each a game turn sooner.

## Scorecard, interactive games

| | r16 | r17 |
|---|---|---|
| own win attempts: finished / stopped / broken off | 29: 12 / 11 / 6 | 18: 12 / 5 / 1 |
| answers that would have stopped an attempt: used / missed | 13 / 5 | 6 / 1 |
| undone casts | 24 | 29 (RogSi 27, Hashaton 2) |
| missed wins, certain (audit, a lower bound) | 9 | 1 |

By deck: `runs/tr-r17/stats/summary.md`. The audit lists two missed wins in the round; one of them (RogSi, ia-seen-06) was an attempt stopped by
Orim's Chant. It did not see RogThras's endless engine in ia-seen-01, nor Hashaton's win on odds in gf-seen-02.

An opponent won while the seat did nothing in 30 cases: no answer in hand 15, one that does not fit 11, removal only 3, cannot tell 1. Mana was
the reason in none. Finding an answer matters more than holding mana back.

## What the reviews found

Every losing seat of the 12 interactive games and every goldfish seat has a verdict. Findings by general capability; "in" = commit on this branch.

| finding | seats | state |
|---|---|---|
| RogSi and Hashaton protect none of their own win pieces: `st.statuses` comes from the frozen lines.toml, which lacks both decks (Force of Will exiled Thassa's Oracle a turn before a payable win) | RogSi 3, Hashaton open | in work, round 18 |
| Casts the engine offers but which cannot be paid (Lion's Eye Diamond counted for the hand) | RogSi 27 casts, Hashaton 2 | in, 2c23372 (25 of 29) |
| A spell cast for free by another spell was not counted (storm, spell limits) | RogSi 1 | in, 179f799 |
| Ad Nauseam payable and refused as "lost to cleanup"; or cast before an attack that kills | Blue Farm 1, RogSi 2 | in work |
| A win committed by the win search never asks for the shield in hand first | Sisay 2, all decks concerned | in work |
| Louisoix's Sacrifice priced {U}{2}: offered 102 times, never cast; decided ia-seen-06 | RogThras 2 | in work |
| Tutors not used to look for an answer while an opponent wins | Hashaton 1 | in work |
| Target does not follow the reason; removal at the engine instead of the attacker that kills | RogSi 2, Blue Farm 1, RogThras 1, Hashaton 1 | in work |
| Answers spent early on a smaller threat; the last pieces of a near win priced too low | 3; 2 | in work, together |
| Endless engine stopped because the finisher was in the graveyard | RogThras 1 | in work |
| Tainted Pact or Consultation spent as a search with the win in hand, or not planned with the kill that follows | Hashaton 2 | in work |
| "Discard your hand, draw five" declined by a generic rule (asked 4 times in five rounds, all in one game) | RogThras 1, Kinnan 1 | in work |
| Extra land mana (Wild Growth) not counted | RogThras 3 | in work |
| Vampiric Tutor's card shuffled away by Diabolic Intent | Blue Farm 1 (also r16) | open |
| Culling the Weak into Necropotence not planned as one play | RogSi 1 | in work |
| Lion's Eye Diamond cracked in response to a tutor: a turn 2 win nobody saw (gf-fresh-06) | Blue Farm 1 | round 19 |
| Which card is given up (Chrome Mox, Mox Diamond, Gemstone Caverns), order of payment over the whole turn | 6 | round 19 |
| Recipient of Scheming Symmetry and Wishclaw Talisman | 3 | round 19 |
| Mnemonic Betrayal without a plan or mana | RogSi 1, Blue Farm 1 | round 19 |

RogThras made no win attempt that the scorecard counts: opponents were faster in four seats, its one big tutor was countered in three, Gamble discarded the
piece it had found in two, and one win went unseen. Up to round 2 it is as far as in goldfish play.
