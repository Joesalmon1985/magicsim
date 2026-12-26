# Round 22: development round 4 of 10 (seed 1739, all games on bdfd5d3)

48 games, 12 goldfish and 36 interactive, half fresh and half seen deals, played on 25 Dec 2026. All 48 finished. Every seat of every game is reviewed and every mistake is in
`FAILURES.md`. Sources: `runs/tr-r22/{stats,audit,verdicts,incidents.md}` (not in the repository). Reports of four interactive games, drawn before the start:
`reports/r22-ia-{fresh-10,fresh-16,fresh-18,seen-12}.md`.

## Figures

| wins | goldfish r21, of 8 | goldfish r22, of 8 | interactive r21, of 24 | interactive r22, of 24 |
|---|---|---|---|---|
| Blue Farm | 0 | 0 | 5 | 6 |
| Kinnan | 2 | 3 | 9 | 6 |
| RogThras | 0 | 0 | 4 | 2 |
| Sisay | 3 | 2 | 7 | 8 |
| RogSi | 1 | 3 | 3 | 5 |
| Hashaton | 6 | 4 | 7 | 9 |

Mean winning round: goldfish 3.67, interactive 4.89 (5.03 in round 21). With 24 seats a deck, a difference of three or four wins between rounds is no proof of anything.

**RogThras is the weakest deck of the round**: it tried to win in 3 of its 24 interactive seats, the others in 8 to 13.

## Own attempts and answers

70 attempts: 36 finished, 25 stopped, 9 broken off by themselves (16 in round 21); five of the nine are Blue Farm's, four RogSi's. An answer in hand that would have stopped an
opponent's attempt was used 29 times and missed twice (Kinnan, RogThras).

## Wins missed

The win audit names 49 certain wins, 41 of them taken; RogThras took 1 of 6. The audit's miss in gf-fresh-01 is wrong: Eternal Witness, Snap and Gaea's Cradle only broke even there.

| | seat | what happened |
|---|---|---|
| certain | Blue Farm, ia-seen-09 and ia-seen-16 | Rhystic Study's {1} was paid with the mana of the win under way (F-004) |
| certain | Sisay, ia-fresh-16 | endless mana one round before it was seen: the first mana had to come from Ioreth untapping a land (F-027); won a round later |
| certain | RogSi, ia-fresh-16 | the missing card lay in Blue Farm's graveyard, Mnemonic Betrayal was in hand (F-047) |
| certain | RogThras, ia-seen-13 | Chord of Calling for haste would have won a round sooner (F-274) |
| certain | RogThras, ia-fresh-08 | the last blue mana of a running loop paid for a counter it did not need (F-246) |
| certain | Blue Farm, ia-seen-03 | Tainted Pact was spent as a searcher with Demonic Tutor in hand: one counterspell ended it (F-252) |

## What the reviews found

35 new failures (F-242 to F-276) and 35 old ones seen again: 33 whose repair was in the build, 2 judged to be no mistake before. The repeats that weigh most:

* **A bounce spent in our own main phase** (F-142): seven places; in ia-fresh-14 waiting did harm, because the mana was spent meanwhile.
* **Mana of a held answer spent by our own play** (F-074): five places, down from twelve. A commander's tax was called free.
* **The colour a land or fetch has to bring** (F-111): five places.
* **A tax paid with the mana of a verified win** (F-004) and **the target that does not follow the reason** (F-001): four places each.

**Incidents without a finding.** The script `incidents.py` had listed 81 places that no reviewer had written up. Each was read afterwards: 46 are no mistake (among them all four
Pacts of Negation held back in a round the opponent won: none of the four players could have paid for it on the next turn), 32 are more places of failures already open, and three are
new and small: a removal spell turned elsewhere is not credited with what it then takes (F-278); which blue card pays for Force of Will (F-279); and RogSi kept Strike It Rich in
hand after two life for the mana, because its look at the next turn stopped just short of the winning line (F-277). Eight of the false alarms no longer come up: the script now knows
that Mindbreak Trap exiles its target, that a Pact nobody can pay for loses the game, and when a win went on after an answer.

Goldfish: two mistakes in 48 seats, both repaired: life paid for a land whose mana had no use (F-275), and Professional Face-Breaker's Treasure ability never used (F-276).
