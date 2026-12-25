# Round 21: development round 3 of 10 (seed 1738, all games on 1166795)

The first round of 48 games: 12 goldfish and 36 interactive, half fresh and half seen deals, played on 25 Dec 2026. 47 finished; ia-fresh-04 stopped on an error in our own
code (F-239, repaired). Every seat of every game is reviewed and every mistake is in `FAILURES.md`. Sources: `runs/tr-r21/{stats,audit,verdicts,incidents.md}` (not in the
repository). Reports of four interactive games, drawn before the start: `reports/r21-ia-{fresh-08,fresh-15,seen-09,seen-16}.md`.

## Figures

| wins | goldfish r20, of 4 | goldfish r21, of 8 | interactive r20, of 12 | interactive r21, of 24 |
|---|---|---|---|---|
| Blue Farm | 0 | 0 | 3 | 5 |
| Kinnan | 1 | 2 | 2 | 9 |
| RogThras | 0 | 0 | 3 | 4 |
| Sisay | 2 | 3 | 4 | 7 |
| RogSi | 0 | 1 | 3 | 3 |
| Hashaton | 3 | 6 | 3 | 7 |

The game that stopped counts as played for its four decks. Mean winning round, interactive: 5.03 (4.78 in round 20). On the repeated
deals: 7 sooner, 6 the same, 5 later. Blue Farm and RogThras have no goldfish win in this round.

## Own attempts and answers

72 attempts: 35 finished, 21 stopped, 16 broken off by themselves. Blue Farm is the worst of them: 20 attempts, 5 finished, 8 stopped and 7 broken off.
Of the 21 stops, 11 met a seat with no answer in hand, 7 one whose answer could not be paid for, 1 a payable answer left unused. Two payable answers that would have stopped the winner were missed (Hashaton, ia-seen-09 and ia-seen-17). In 20 more
cases the answer was in hand and the mana was gone.

## Wins missed

| | seat | what happened |
|---|---|---|
| certain | Kinnan, gf-fresh-02 | drew out its own library in the winning turn (F-237) |
| certain | RogSi, ia-fresh-16 | counted mana that enters tapped (F-229); with the repair it wins that turn in the engine |
| certain | Blue Farm, ia-seen-07 | the win was on the stack; it cast Mental Misstep, and its own Kraum drew from the empty library (F-220) |
| certain | Blue Farm, ia-fresh-10 | twice: the copy of a spell took the finisher out of the graveyard (F-212), and the finisher in play was not returned to hand (F-211) |
| certain | RogThras, ia-seen-16 | an endless army dropped halfway (F-233) |
| certain | Blue Farm, ia-seen-16; RogSi, ia-seen-13 | Tainted Pact stopped with five cards left, the finisher among them (F-147) |
| on odds | Hashaton, ia-fresh-02; Blue Farm, ia-fresh-04; Kinnan, ia-fresh-03 | see F-203, F-111, F-205 |

The win audit names 48 certain wins, 39 of them taken. One of its misses is wrong (Grim Tutor at 3 life), and it does not see the misses that lie in the play of a line.

## What the reviews found

40 new failures (F-200 to F-239) and 28 old ones seen again although their repair was in the build. The repeats weigh most:

* **Mana of a held answer spent by our own play** (F-074): 12 places. The repair of round 20 closed one way of doing it, not the others.
* **The colour a land or fetch has to bring** (F-111), **the target that does not follow the reason** (F-001), **an answer that cannot do what its reason says** (F-068), **a land that is an answer
  played as a land** (F-080): three places each.

So a repair is now tested on all recorded places of its failure, not on the one it was found in (`FIX-GUIDE.md`).
