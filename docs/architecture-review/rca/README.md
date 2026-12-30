# Why the new pilots lose: root cause analysis

30 December 2026. What is **shown** is kept apart from what is only **likely**. Scripts are in `scripts/`, reviews in `reviews/`.

## In short
- The gap comes from play after the opening. New pilots that took over from turn 3 won 32 of 95 games; old pilots that took over won 63.
- Forgotten plans are **not** shown to be the cause. The new pilot mostly plays what its own valuation likes best.
- The best supported cause is **tactical**: the new planner cannot see plays that win. Some it believed illegal, some its win search was not allowed to use, some patterns were missing from the deck's list.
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
| 6 | Interface | Targets and modes nobody planned: 393 such answers in 126 of 480 seats; Scheming Symmetry never named its own seat | decision records | open |
| 7 | Tactical | Own win not protected with Pact of Negation in hand; land discarded with the land drop unused; engines left in hand with mana open | reviews, checked | open |
| 8 | Strategic | Order of set-up turns, when to hold | 6 of 38 | not touched: for training |

**Likely, not shown:** that 1 to 3 explain most of the 63 to 32. The handover test decides it.

## Handover test (gate G0)
The seat that won is given to the other pilot as its winning turn begins; the game is otherwise the same up to there. 47 games of round A. In play now, with the pilots as they were before the repairs, so that the same games can be played again with them.

## What follows for V12
Discovery first. No deeper search and no planning over turns until the plays of a turn are complete. See [the pre-mortem](../v12/PREMORTEM.md) for the gates.
