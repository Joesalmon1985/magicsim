# Round 20: development round 2 of 10 (seed 1737, all games on 75e7a77)

24 of 24 games finished on 25 Dec 2026: 6 goldfish and 18 interactive, half fresh and half seen deals. All are reviewed; every mistake is in
`FAILURES.md`. Sources: `runs/tr-r20/{stats,audit,verdicts,incidents.md}` (not in the repository). Reports of four interactive games, drawn before the
start: `reports/r20-ia-{fresh-04,fresh-06,fresh-07,seen-07}.md`.

## Figures

Small numbers: one game moves every figure of a deck.

| wins | goldfish r19, of 4 | goldfish r20, of 4 | interactive r19, of 12 | interactive r20, of 12 |
|---|---|---|---|---|
| Blue Farm | 0 | 0 | 2 | 3 |
| Kinnan | 2 | 1 | 5 | 2 |
| RogThras | 0 | 0 | 1 | 3 |
| Sisay | 0 | 2 | 4 | 4 |
| RogSi | 1 | 0 | 3 | 3 |
| Hashaton | 3 | 3 | 3 | 3 |

Mean winning round, interactive: 4.78 (4.61 in round 19). On the repeated deals: 2 sooner, 6 the same, 1 later.
Blue Farm has no goldfish win in three rounds. By its reviewer three of the four seats lost to their hand or to speed, one (gf-fresh-03) to its own play.

## Own attempts and answers

28 attempts: 18 finished, 7 stopped, 3 broken off by themselves. 16 of the 28 were made with no protection in
hand, 5 with an answer that could not be paid for. Four of Sisay's 9 were stopped. The statistics name no payable answer that was missed at the winning spell. The reviewers do: see below.

## Earlier wins missed

| | seat | won or ended on | could have won on |
|---|---|---|---|
| certain | Sisay, gf-fresh-01 | 13 | 9 |
| certain | Hashaton, gf-seen-01 | 14 | 10 (as in round 19) |
| certain | Hashaton, ia-fresh-03 | 17, lost | 11 |
| certain | Sisay, ia-fresh-04 | 23, lost | 14 |
| certain, if nobody answers | RogSi, ia-fresh-06 | 17 | 9 (Mindbreak Trap was there, unseen) |
| likely | Sisay, ia-fresh-05 and ia-fresh-09; Blue Farm, ia-seen-07 | lost | 15, 25; 19 |

The win audit named two certain misses in interactive games (RogThras ia-fresh-01, Kinnan ia-seen-02). Both are wrong: Cursed Totem forbade the one, and
Deadpool held the text of the other. Permanents that forbid or exchange abilities are not read by the audit nor by the planner (F-178, F-180).

## What the reviews found

28 new failures, F-172 to F-199. The ones that cost most:

* **The reserve for a held answer stops the whole own turn** (F-175; the repair of F-074 went too far): Kinnan at 2 life passed with The One Ring and eight
  mana, RogThras passed with six lands. In other seats the reserve was not kept at all (ia-seen-09).
* **Mana that is not there**: Birgi read as a tap source; one graveyard land counted twice.
* **A fetch land held for a card already drawn**: both Hashaton misses.
* **A step of the own plan vetoed as interaction** in goldfish (Lavinia).
* **Cards given up without looking at their worth as answers**: Mindbreak Trap exiled, Force of Will put back, free counterspells discarded.

## Seen to work

F-016, F-034, F-099 (in part), F-115, F-152, F-155 (Kinnan), F-160 (once; missed once), F-161 (in part), F-162, F-169.

## Next

`ROUND-21-QUEUE.md`. From here one or two agents work at a time, and two reviewers a round.
