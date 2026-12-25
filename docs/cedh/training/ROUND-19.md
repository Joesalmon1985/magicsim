# Round 19: development round 1 of 10 (seed 1736, all games on b0806b5)

24 of 24 games finished on 24 Dec 2026, the first round in the new shape of `METHOD.md`: 6 goldfish and 18 interactive, half fresh and half seen deals,
4 goldfish and 12 interactive seats a deck. The seen deals are round 18's fresh deals with their own pods.

Sources: `runs/tr-r19/{stats,audit,verdicts,incidents.md}` and `runs/tr-r19-*` (not in the repository). Turn by turn reports of four interactive games,
drawn before the start: `reports/r19-ia-{fresh-01,fresh-07,fresh-09,seen-08}.md`. All 24 games are reviewed; every mistake is in `FAILURES.md`.

## Figures

Winning round is the table round, mean. Small numbers: one game moves every figure of a deck. Round 18 had 8 seats a deck in each mode.

| | goldfish r18, of 8 | goldfish r19, of 4 | interactive r18, of 8 | interactive r19, of 12 |
|---|---|---|---|---|
| all decks, winning round | 3.75 | 3.83 | 4.58 | 4.61 |
| Blue Farm, wins | 0 | 0 | 0 | 2 |
| Kinnan | 2 | 2 | 3 | 5 |
| RogThras | 2 | 0 | 0 | 1 |
| Sisay | 2 | 0 | 2 | 4 |
| RogSi | 3 | 1 | 2 | 3 |
| Hashaton | 3 | 3 | 5 | 3 |

On the twelve deals played in both rounds: goldfish three the same, decision for decision; interactive two sooner (ia-seen-04, ia-seen-05), six the same,
one later (ia-seen-03).

Of 24 own attempts 18 finished, 5 were stopped, 1 was broken off.

**Blue Farm's interactive wins are its first since round 17, and ia-fresh-02 its first on a fresh deal since round 16.** In goldfish it still has none in two rounds.

## The audit was wrong twice

It named two certain missed wins. Kinnan's (ia-fresh-01, row 100) is none: Treasure Vault had to be tapped for Basalt Monolith (corrected in 07b78c6).
Two "answers held" of Sisay in ia-fresh-02 are none either: Force of Will had no blue card to exile. One of Hashaton in ia-fresh-04 would have been
countered by Vexing Bauble. The reviewers' certain missed wins are the measure: Hashaton turn 3 (gf-fresh-01), Sisay turn 3 (gf-fresh-02), RogSi's own end
step (gf-seen-01), RogThras's Finale of Devastation (ia-seen-03).

## What the reviews found

The findings touch 70 entries of the ledger: 21 failures are new (F-150 to F-170), four fixes did not hold and are open again (F-055, F-065, F-070,
F-125), eight were seen to work (F-009, F-034, F-039, F-052, F-063, F-067, F-108, F-138).

| capability | what went wrong | ledger |
|---|---|---|
| Answers | A redirect is never weighed against an opponent's winning ability | F-160 |
| | Pieces shown in public still count as missing; a win from the discard to hand size is not on the clock | F-154, F-170 |
| | A free counterspell without a card to pay for it counts as the answer in hand | F-153 |
| | Our own permanent that stops an opponent is given up as the least valuable | F-158 |
| | Mana of an answer spent in our own turn | F-074, six times; its fix is in round 20 |
| Wins in hand not seen | Finale of Devastation on a wide board without an engine | F-157 |
| | A line found at the search's bound is not looked at again | F-169 |
| Mana | A last life paid for mana; the wrong sources pay; an upkeep payment for nothing | F-168, F-152, F-155 |
| Cards given up | A colourless card under Chrome Mox; answers discarded at cleanup | F-162, F-130 |
| Order | Tutors to the top cast in our main phase | F-115, five times; the upkeep question is on in round 20 |

## For round 20's reviewers

1. Tutors in the upkeep and draws in the end step: does the turn gain by them?
2. Do pilots now keep the mana of an answer in their own turn, and is anything lost by it?
3. Blue Farm: which tutor targets its first three turns choose (F-122).
