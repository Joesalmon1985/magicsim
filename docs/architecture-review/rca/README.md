# Why the new pilots lose: root cause analysis

30 December 2026. What is **shown** is kept apart from what is only **likely**. Scripts are in `scripts/`, reviews in `reviews/`.

## In short
- The gap comes from play after the opening. New pilots that took over from turn 3 won 32 of 95 games; old pilots that took over won 63.
- Forgotten plans are **not** shown to be the cause. The new pilot mostly plays what its own valuation likes best.
- From 200 positions that are **the same card for card** at own turn 3, the old pilots went on to win 78 games, the new ones 36, casting as many spells (1.48 and 1.53 on that turn). It is what they do, not how much.
- **The judgement of engines was wrong, and engines are how Kinnan, Sisay and RogThras win** (causes 9 to 12). On 64 turns on which an old pilot of these decks won, the new planner chose a plan that it knew to have a chance to win once, after the repairs 32 times. Part of that is a truer label on the same play; the play itself changed on 8 Kinnan turns and about 5 of Sisay.
- Other causes are **tactical** too: the new planner cannot see plays that win. Some it believed illegal, some its win search was not allowed to use, some patterns were missing from the deck's list.
- Searching deeper did not help where we tried it. In two dissected Sisay turns the search ran out of plays within half a second, and eight times the limit changed nothing. The plays were missing.

## Evidence
| Question | Method | Result |
|---|---|---|
| Opening or later play? | 95 games with the pilot changed at own turn 3 | later play: 63 to 32 |
| Which turns? | 48 pairs alike up to turn 3 | wins on own turn 4: new 6 of 121 seats, old 17 of 126; later turns nearer to even |
| Which decisions? | 38 clean first differences, read by low-cost reviewers, 9 claims checked, 8 held | old turn better 19, new 13, equal 3, unclear 3. Of 38: tactical 19, strategic 6, interface 5, none 8 |
| Does its search miss turns that it would itself prefer? | whole turn searched, 39 positions | in 5 only |
| Would a look one turn ahead find more set-ups? | 36 positions | none that was not already on offer |
| Does it see a win that is there? | the other pilot's winning turns, both ways | old pilots see 35 of 43; the new planner 38 of 94 |
| Does it list the winning plays? | 1,900 plays that XMage accepted in 67 winning turns | 44 never listed, 38 of them for one reason |
| What does each make of the same turn 3? | 200 identical positions | won 78 (old), 36 (new). Sisay 23 to 8, Kinnan 15 to 8, RogSi 12 to 5, RogThras 11 to 7, Blue Farm 10 to 4, Hashaton 7 to 4 |
| Does it keep more in hand? | 89 pairs | 0.75 to 0.89 cards more at own turns 4 to 6, half of them instants |
| Does it defend less? | turns on which it lost with an answer at hand | no: used in 22 of 91, the old ones in 17 of 63 |
| Does it protect its own spells? | round A, our spell aimed at and an answer on offer | new 0 of 34, old 6 of 16 |
| What becomes of an engine it starts? | 66 turns | 16 won that turn; mostly an opponent acted; in about 14 nobody did, and it waited with all pieces in play |
| Would it aim the turn before at the win? | the eve of 116 old wins | in 66 it saw nothing coming, nearly all of them engine decks |
| Is the foreseen position the real one? | 13,000 plays | 464 differed, 209 of them with nobody acting (1.6%) |

**The sight test overstates.** Some of its misses are plain attacks, or turns that begin like a win without being called one: Kinnan in `ia-fresh-01-b` was a miss, and when the new pilot was given that very turn it won. What counts is the handover test below.

## Causes
| # | Class | Cause | Shown by | State |
|---|---|---|---|---|
| 1 | Tactical (rules) | A mana ability that does not tap was used only once in a payment. With 100 colourless mana and Stonework Packbeast, Kinnan "could not" pay green and blue | 38 of the 44 plays never listed | repaired; now 7 of 1,855 |
| 2 | Tactical (search) | The win search ignored everything that untaps a mana source (Teferi, Tyvar, Ioreth) | two Sisay wins with no line at all | repaired; both now have a line, none lost |
| 3 | Tactical (knowledge) | Kinnan knew one of the six winning patterns of the old pilot | Nyxbloom Ancient with Grim Monolith, seen as "a good turn" with 29 mana floating | two patterns with Nyxbloom added; Hullbreaker Horror open |
| 4 | Tactical (model) | An aura was worth the same on any land: Wild Growth went on an opponent's Gaea's Cradle | game record | repaired: what we attach goes on ours |
| 5 | Interface | Spells and copies on the stack matched wrongly: Commandeer and Deflecting Swat took the wrong spell; Misdirection named the old target again | round A and the reviews | repaired: matched by name and height |
| 6 | Interface | Targets and modes nobody planned: 393 such answers in 126 of 480 seats; Scheming Symmetry never named its own seat | decision records | our own seat first: repaired; others open |
| 9 | Tactical (valuation) | An engine that turns was never counted as a chance to win. Kinnan turned down endless mana with its own dig ready, for "a good turn" | 8 of 22 winning Kinnan turns | repaired: 1 with a finish, 0.6 with a dig (measured: 11 of 18 games), 0 if it does not turn |
| 10 | Tactical (search) | An engine counted as done when its pieces stood, though no mana was left to turn it; three half-same engines counted three times | Sisay, `ia-seen-01-a` | repaired: ends that turn come first, and are looked for |
| 11 | Tactical (finish) | Coloured mana gathered for the finish was spent on the loop itself, so the finish "did not exist" and the pilot waited | Sisay with Derevi and Emiel: one red mana for Mount Doom | repaired |
| 12 | Planning | Next turn's engine was not foreseen if more than one piece had to be fetched, or after any draw | 14 of 25 Sisay eves | repaired, **but the plays hardly changed**: 1 of 12. To foresee is not yet to play better |
| 13 | Interface | A counterspell on our own spell was never recognised as aimed at us: the engine names the spell by another id. So nothing was ever protected | 0 of 34 | repaired; with what the spell was cast for: 8 of 34, 6 of 9 wins or big draws |
| 7 | Tactical | Land discarded with the land drop unused; engines left in hand with mana open | reviews, checked | open |
| 8 | Strategic | Order of set-up turns, when to hold | 6 of 38 | not touched: for training |

**Likely, not shown:** that 1 to 3 explain most of the 63 to 32. The handover test decides it.

## Handover test (gate G0)
The seat that won is given to the other pilot as its winning turn begins; the game is otherwise the same up to there. Pilots as they were before the repairs.

| | games | wins that turn | wins within a round |
|---|---|---|---|
| new pilot given an old pilot's winning turn | 50 | 22 (44%) | 31 (62%) |
| old pilot given a new pilot's winning turn | 26 | 18 (69%) | 20 (77%) |

So part of the gap is that the new pilots do not finish. The rest lies in the turns before. The same 50 turns are played again with the repaired pilots: gate G2.

## Not repaired, and known
- RogThras: 8 of 17 winning turns with no engine plan at all. Sisay 6, Kinnan 5.
- Wins by chance are turned down for "a good turn" in 22 of 80 turns, above all by Blue Farm (0.8 and more). This is a weight, and weights wait for training.
- The planner takes twice as long as before (median 2.6 s, longest 15 s on a full machine, on these long turns). The aim is 10 s.

## A fault of the analysis
Eight games of the twins failed on 30 December because an analysis took the memory of the machine. They are played again and are not in the figures.

## What follows for V12
Judge what the plans bring before planning further. Look-ahead over turns came out as **no gain in plays by itself** (cause 12), so it is not extended until the turn itself is finished properly. See [the pre-mortem](../v12/PREMORTEM.md) for the gates.
