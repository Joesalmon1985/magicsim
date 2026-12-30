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
| 3 | Tactical (knowledge) | Kinnan knew one of the six winning patterns of the old pilot | Nyxbloom Ancient with Grim Monolith, seen as "a good turn" with 29 mana floating | two patterns with Nyxbloom added; Hullbreaker Horror with two artifacts added since |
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

So part of the gap is that the new pilots do not finish. The rest lies in the turns before.

## The same turns with the repaired pilot (gate G2: passed)
The same games again (`tr-s06`), the other new pilots at the table frozen as they were, so that each game is the same up to the handover. In one game seven earlier decisions differed; it was won both times. The mark of 27 was set before a game was played.

| 50 turns | wins that turn | wins within a round |
|---|---|---|
| before the repairs | 22 (44%) | 31 (62%) |
| after | **29 (58%)** | **40 (80%)** |

Seven turns became wins, none was lost. What was played, from the game records:

| Turn | Before | After |
|---|---|---|
| Sisay, `r25-ia-seen-01-a`, turn 5 | fetched one piece, a good turn, attacked; RogSi won | Emiel and Derevi for endless mana, Mount Doom kills the table |
| Sisay, `s03-ia-fresh-22-b`, turn 5 | Teferi, bounced a creature, attacked; nobody won | Derevi loop with Gaea's Cradle, Mount Doom |
| Sisay, `s03-ia-fresh-12-b`, turn 5 | the loop's pieces found, no finish; attacked; Kinnan won | same start, answers Chain of Vapor, goes on to Mount Doom |
| Sisay, `s03-ia-fresh-20-b`, turn 8 | 169 plays of the loop, no colour left for the finish; won two turns of the table later | Mount Doom that turn |
| Kinnan, `s03-ia-fresh-19-a`, turn 7 | Kinnan was countered by Pyroblast; Blue Farm won | Swan Song on the Pyroblast, endless mana, Finale of Devastation for 27 |
| RogSi, `s03-ia-fresh-10-b`, turn 5 | Breach cast, then drew with The One Ring; Kinnan won | Breach line through Fierce Guardianship, Thassa's Oracle |
| Blue Farm, `s03-ia-fresh-11-a`, turn 4 | Tymna and a land; nobody won | Breach out of the graveyard, 19 plays, Thassa's Oracle |

This says that the pilot finishes better from positions that another pilot built. **It does not yet say that it wins more games.** That is gate G3.

The 51st game (`s03-ia-fresh-08-a`) never ended and is not in the figures; see "A plan that began again for ever".

## Discovery (gate G1: not met as written)
On the 27 positions kept closed, wins and engines found rose from 11 to 14, not by the half that was asked; proven wins stayed at 10. Some of these positions had been seen before in another analysis, so the half was not wholly closed. Gaps by name: Hullbreaker Horror with two artifacts (now known), Final Fortune's extra turn, Sisay's loops through Selvala with Ioreth or Loki's Scepter, two RogThras boards. The rule says stop and look at the model of plays, not at depth: no depth was added.

## A plan that began again for ever
In `s03-ia-fresh-08-a` a RogThras seat (frozen build) began the same plan of 145 steps about 190 times in one turn. It meant to tap a Squirrel for white and keep the rest; the engine is told the source, not the colour, and took green. More mana was left than foreseen, so the plan was given up and made anew, with the same first step. The repaired pilot did the same when asked. Interface fault, not one of planning.

Mana that came out otherwise than foreseen broke 133 of 301 plans in `tr-s06`, but 115 of them lie in a single game that was won, where Deadpool had an opponent's Kinnan text. Payments themselves are carried out as asked: 9,678 of 9,838 out of the pool.

## What a difference means for a plan
A position that is not as foreseen no longer ends a plan by itself. The rest of the plan is played in the model from the real position (`execute/mend.py`): it **ends** the plan, is **repaired** and the valid rest kept, is **better** and thought over again, or is **the same**. The comparison itself is not switched off. The same plan is never begun twice from one position in a turn, and a plan that broke three times in a turn is given up.

## The projection, measured against the server's own log
An empty stack was taken for proof that no opponent had acted. It is none: in 20 of 164 such cases one had. Read from the server's log instead (`scripts/projection.py`), `tr-s06`, new seats: 7,821 plays, 544 not as foreseen, 451 of them with nobody else acting. 309 of those are the two loops described above; about 142 (2% of plays) are faults of the model or the link. Two are repaired:
- mana from an ability that another permanent lends was asked for in words that fitted the creature's own ability too, and the engine took that (white instead of blue);
- the Food that was to be eaten was tapped for The Cabbage Merchant.

## Coverage: what the old pilots know and the new ones do not
Two matrices, made with positions built for the purpose: [Kinnan, Sisay, RogThras](coverage/matrix_a.md) and [Blue Farm, RogSi, Hashaton](coverage/matrix_b.md). They say what the planner finds, not how often it matters, so each gap was held against recorded games before anything was done about it.

| Gap | In games | State |
|---|---|---|
| Endless mana and an ability that draws was no win | one of the 64 recorded winning turns (RogThras) | **repaired** (`tactics/riches.py`) |
| The spell that wins was spent as a tutor | seen on made positions | **repaired**, only if every other way has been tried |
| A lock of an opponent was not removed before a win | seen on made positions | **repaired** |
| A certain win was claimed under Lavinia: X was left out of the mana value | false win | **repaired** in the rules and in the proof |
| Nothing was done in the turns of others with an empty stack, above all at the end of the turn before ours | old pilots 0.2 to 0.9 plays a game (Sisay more, in single games), new ones next to none: at that end step they were not even asked | **repaired**, see below |
| A whole turn was thrown away for one step its own proof refused | 1 of 131 turns | **repaired** |
| Six cards at a risk or nothing, so the pilot waited | 1 of 113 turns | **repaired**: the first play is offered by itself |
| A shield before our own win | new pilots already use shields as often as the old | not a main cause |
| Witness, Woodland, Chatterstorm and Magus routes of RogThras; engines without a recipe | not counted yet | open |

**Expected and not found:** that useful cards stay in hand. Over 113 recorded turns a card that would have left us better off stayed in hand twice. A first count said far more; it was wrong, since it valued spells that were still on the stack.

On the 64 recorded winning turns the pilot now picks a play with a real chance to win in 35 (32 before this week's last repairs, 34 before these); none was lost. Thinking takes 8% longer.

These positions have now been used to find and repair faults. **They are development data.** So is the half of the missed wins that was kept closed for G1. The final evaluation needs deals nobody has looked at; that is G3.

## One turn before the win: feared for nothing
The first handovers one turn before a recorded win (`tr-s08`) show whole turns in which RogSi plays a land and passes with its best play in hand. Two causes, read from the plans it had (`scripts/ask.py`):
- **Repaired.** A card that gives a spell new targets (Deflecting Swat) was taken for a counterspell against spells that have no target. Once one had been seen, RogSi kept Necropotence and Mystical Tutor in hand turn after turn. The same turns today: Mox Diamond, Necropotence and the draws (`fresh-07-b`, turn 4); Ancient Tomb and Mystical Tutor for Ad Nauseam (`fresh-04-b`, turn 4). Spells that only copy, and what counters abilities only, are no answers any more either. A counterspell we have seen is still respected.
- **Repaired.** One counterspell that we knew of was counted against the whole turn and not against one spell. In `seen-08-a` Sisay held eight cards and ten mana for two turns and played only lands: Hashaton was known to hold Pact of Negation. Now the turn is played on with the spell stopped where it hurts most, and only that difference is lost; and the same turn without the spells it can stop is offered too. The same two turns today: Sisay's ability finds Magda, which no counterspell touches (4.8 against 1.6 for the land alone), and the next turn uses it again and casts The Cabbage Merchant. A win that one answer stops is feared as before.

## Intuition and Gifts Ungiven: a pile an opponent splits
Blue Farm holds one of the two in about a third of its games. In the games counted, the old pilots cast one in 7 of 32 and won 5 of those 7; the new ones cast one in 1 of 32. The planner stopped at "an opponent chooses". Now (`tactics/pile.py`) it builds the best pile for each win recipe, plays on from **every** split, and counts the worst. Such a plan is never called certain.

| Recorded moment | Before | Now |
|---|---|---|
| `s03-fresh-13-a`, turn 8 | no win seen | a win this turn from every split, 0.76 with the risk of an answer (Breach, Diamond, Freeze) |
| `s03-fresh-05-a`, turn 5 | no win seen | a win next turn from every split, 0.58 |

On 16 other Blue Farm moments it chooses a pile three times and plays as before in the rest. On the 64 recorded winning turns still 35 picks with a chance to win. **Not shown yet:** a pile carried out in a real game. The slowest of these decisions takes 8 s. Two rows of the matrix stay open: the pile for a discard outlet with Reanimate, and Intuition for three outlets.

## Permanents nobody saw a reason to play
A permanent that does nothing by itself counted the same in hand as in play. Over 960 seats of `tr-r25`, `tr-s01` and `tr-s03`, cast in games where it could be cast in our own main phase:

| Card | Old pilots | New pilots |
|---|---|---|
| The Underworld Cookbook | 13 of 13 | 7 of 17 |
| Grinding Station | 11 of 16 | 2 of 7 |
| Mirrormade | 15 of 25 | 8 of 24 |
| Smothering Tithe | 3 of 20 | 3 of 23 |
| Black Market Connections | 2 of 6 | 1 of 8 |

Now two things count, read from the words of a card and not from its name: the Treasures it goes on to bring, and a little for mana that is already paid. Both weights are first guesses. On 68 recorded turns four choices change: the Cookbook, Smothering Tithe and Birgi are played where nothing but a land was, and one is the same in another order of worth. Whether it wins more is not shown.

## A game with the whole library in hand that was not won
`s03-ia-fresh-14-a-w1`, Kinnan, turn 7: endless mana, 59 cards in hand, Finale of Devastation for 16 announced, and then a pass. Two faults in the interface, both in shared code:
- **A copy was read as the card it copies.** Imposter Mech copied Simian Spirit Guide; as a Vehicle that is no creature it could not be tapped for mana as the plan wanted, and the engine refused. Now what a copy's own card says of it holds (`model/read.py`). The same moment today pays with Stonework Packbeast.
- **After a refusal the lab passed for us**, which ends the phase. Now the pilot thinks once more without that play. A guard against going in circles would also have dropped the next plan of the same name; it starts afresh after a refusal. Such refusals are rare: 4 in the games of `tr-s06` and `tr-s08`.

**Spellskite did nothing, again and again.** In 6 of 173 games it was used up to 43 times in one turn on something it cannot change, in one of them from 31 life to 1. The engine lists the player a trigger speaks of as its target: of 456 listed targets of abilities, 306 belonged to abilities that name none. Now an ability whose words name no target has none, a permanent can only draw to itself what was aimed at a permanent, and what has been used against an object that is still there is not used against it again. The first three uses in five of those turns, asked again: 15 before, 1 now.

## What we draw next, judged by the win it brings
`s03-fresh-14-b`, RogSi: Lim-Dûl's Vault was cast to find the other half of a win for next turn, and then stopped at Lion's Eye Diamond. "Look again?" judged each card by its ordinary value only. It now counts next turn's win as well, as the choice of a tutor already did; so does the order of cards put on top. On nine recorded questions of the Vault it now goes on past the Diamond, and stops at Ad Nauseam and at Tainted Pact, the card the old pilot won with. Seen on recorded questions only, not yet in a game. Tests: `tests/pilot/test_dig_for_the_win.py`.

## Wins of this turn that the search never came to
On 29 recorded turns in which the old Sisay pilot won, the new one saw a win in 16. The old pilot's own plays, driven through the model one by one, showed where the rest was lost. Four causes, all in shared code:
- **No mana before an untap.** Birds of Paradise, tapped for mana, are untapped by Tyvar and make mana again. The pilot never tapped a source first. It does so now for whatever untaps (`tactics/floated.py`).
- **No loan of our own creature.** Loki's Scepter untaps its target; the model let it take opponents' creatures only. A tapped source of our own is now a target too.
- **A loop could begin only with its first play.** Ioreth and Marvin untap Selvala, but if she was tapped already the engine counted as standing still. It may now begin with what untaps her.
- **The order of the search.** It looked at the same position in every order of tapping. A second search now goes play by play, follows what the stack does by itself, and keeps the twelve best positions, at most two of each board. It looks only for engines that win this turn, only if the first search saw no win, and it has a limit. For such a win, haste counts as a piece wherever a creature must tap.

Now a win is claimed in 23 of the 29. **A claim is not a win**, so each was played out in the model, every step checked as legal, to a won game: that succeeded in 15 of 29, against 8 before, and in **18 of 29** after the repair below. Of the six other claims five end without a finish and one breaks at an illegal step. Two more turns of Kinnan are found as endless mana. On a machine full of other work some decisions took longer than the limit of 10 s (longest 27.7 s); this has to be measured again on a quiet one. **These 29 turns were used to find the causes and are development data; the figure says nothing about new positions, nor about games.** A play in XMage is still to be shown. Two trials were taken back because they brought nothing: a wider search, and mana spared for the next search. Tests, each with its counterexample: `tests/pilot/test_wins_this_turn.py`.

## One turn before the win, once more (tr-s10)
The 61 handovers of old positions to new pilots, one own turn before the win, were played again with the repairs up to `ad9220ce`. The new pilots win 27 of the 60 cells that both rounds finished, against 25 before; 18 in that very turn, as before. Six cells are better and four worse: **this is within chance and shows no progress.** Sisay goes from 6 to 10 of 15, Kinnan from 7 to 5 of 10. All of it is development data.

The three cells that Kinnan lost were read play by play. Two of them are faults that no win or loss count would have shown: with endless mana, Finale of Devastation in hand and a certain win planned, it ended its turn.
- **An opponent's ban was forgotten** (`r25-ia-fresh-06-b-w1`). Blue Farm gave up Ranger-Captain of Eos: no noncreature spells this turn. The pilot remembered only what *we* had cast. It went on planning with Finale, drew its whole library to get there and passed. In 7 of the 61 games such a ban met some player in that player's own turn. Now it is remembered until the turn ends, unless the engine offers us what it would forbid. On the recorded position the pilot now digs with Kinnan, whose creatures need no spell and who leaves the library as large.
- **An enchantment was taken for a creature** (`s03-ia-fresh-22-a-w1`). Enduring Vitality had died and come back without its creature type; the pilot tapped it to pay for Finale, the engine took the spell back, and the pilot did not try again. In 41,000 readings a creature always came with its power; what is shown without is none. On the recorded position the pilot now untaps Basalt Monolith for that mana.

Hashaton lost a win in the same way, through a small question (`r25-ia-fresh-10-a-w1`): Demonic Tutor for the last piece, the mana for the rest counted out, and a Rhystic Study asked for {1}. It paid, Fellwar Stone was tapped, the plan ended and so did the turn. Now an opponent's tax is not paid with mana that the rest of a winning plan needs; on the recorded question the answer is no. (`tests/pilot/test_tax.py`)

Two suspicions proved wrong. `s03-ia-fresh-17-a-w1` held no win in turn 4: Deafening Silence allows one spell. And the end of the turn before ours is not passed over: with something to play the pilot was asked there in 17 of 18 turns.

Two more repairs come from playing out the claimed wins:
- **A loop forgot the mana that its own source asks for.** With Cryptolith Rite in play Selvala has a free ability besides the one for {G}; the loop kept nothing for her, and three white mana left over could not start her again.
- **A win counts as certain only if its finish can be played out.** Endless green is no win if the finish wants five colours; it counts as endless mana does.

Tests: `tests/pilot/test_bans.py`, `tests/pilot/test_claims.py`.

## Full hands: RogSi after a big draw
RogSi won 2 of 11 handovers one turn before the old pilot's win. In four of the nine lost ones it had drawn a full hand and then did little with it. Read play by play:
- **The search was cut short, and said so, and nothing came of that** (`r25-ia-seen-07-a-w1`). After Ad Nauseam: 24 cards, among them Demonic Tutor, Dark Ritual and Brain Freeze, with Lion's Eye Diamond in the graveyard. The search for the Breach win used up its limit on the orders of Moxen and tutors. The pilot built up mana, passed and threw eleven cards away. One free Mox later the same search finds the win in 0.7 s. Now, when a search for a win was cut, it is made again from the positions the good turn passes through while it only gains mana (`tactics/onward.py`): the win is seen at the first decision, a line of about fifty plays. **How often this helps is not shown:** in 35 other recorded turns with a cut search it changed nothing.
- **The seven cards to keep were chosen one by one** (`r25-ia-fresh-07-b-w1`, `s03-ia-fresh-08-a-w1`). After Necropotence the pilot kept tutors and answers and threw away Sol Ring, Ancient Tomb, Dark Ritual, Arcane Signet and every land. Now our next turn is played with the whole hand, what its best line uses is kept, and a win is checked again with seven cards (`tactics/hands.py`). Over the eleven recorded turns the chance of a win next turn, as the planner sees it, rises in four (to 1.0, 0.93, 0.22 and 0.16), stays in six, and falls in one from 0.25 to 0, where the new hand is worth as much for other reasons. This is the planner's own estimate, not yet won games.
- **Silas Renn was cast** (same game, turn 5) for the one mana he brings by switching on Mox Opal. The deck never wants that. "Not wanted" only made his body worthless; `never_cast` now keeps him out of every search.

No fault was found in `r25-ia-seen-04-a-w1` (Blue Farm): Demonic Consultation for Underworld Breach fails if it is one of the top six cards, 7 in 100, and it was; nor in RogSi's last turn of `r25-ia-fresh-07-b-w1`, where a Collector Ouphe had switched off the Moxen.

Tests: `tests/pilot/test_onward.py`, `tests/pilot/test_hands.py`.

## A shield before our own win
Blue Farm won 3 of 11 handovers one turn before the old pilot's win. In `s03-ia-fresh-16-b-w1` it held Underworld Breach, Beseech the Mirror, Rain of Filth and Grand Abolisher. The planner saw a certain win and put the chance that somebody stops it at 0.57; it cast the Breach bare, and that was countered. The old pilot had played the Abolisher first and won.

The cause is in the reckoning of risk, for all decks: it counted the cards in every opponent's hand and never asked whether they may be cast. With Silence resolved or the Abolisher in play the risk stayed the same, so a shield was worth nothing. Now
- bans on casting, taxes beyond their open mana and promises that our spells cannot be countered are taken into account from the play on that brings them, for unknown cards and for those we know of (`tactics/shield.py`, `tactics/risk.py`);
- a certain win that can be stopped is also offered with the shield we hold played first, from hand or given up from play. It costs nothing where no such card is there, and nobody shields against empty hands.

At the recorded decision the pilot now plays Abolisher first: a certain win at risk 0. The mana for both comes from Rain of Filth, which was in hand. Played again in XMage (tr-s12) it won in that turn. Where the mana does not suffice for both, the choice between the bare win now and the shielded one next turn stays with strategy. Spells that only bring mana, and the shield itself, no longer count as what an opponent would stop.

Tests: `tests/pilot/test_shield.py`.

## Played again: tr-s11 and tr-s12
- **tr-s11**, 26 handovers of tr-s10 (Sisay, Kinnan, one Hashaton) with the repairs up to the tax rule: 17 wins against 15, three gained and one lost; 11 against 7 in the very turn in which the old pilot won. Within chance.
- **tr-s12**, four handovers lost in tr-s10, with all repairs of 30 December: RogSi `r25-ia-seen-07-a-w1` and `r25-ia-fresh-07-b-w1` and Blue Farm `s03-ia-fresh-16-b-w1` now win in the turn in which the old pilot won. Hashaton `r25-ia-fresh-10-a-w1` pays no tax any more and goes on with its win, but still loses. These are the positions in which the faults were found, so they show that the repairs work in the engine, not that the pilots win more. That is asked of unseen deals in `../THREE-WAY.md`.
- Left open: Kinnan `r25-ia-fresh-06-b-w1` had endless colourless mana in turn 5 and spent its coloured mana on permanents instead of digging on. A question of value, not of rules.

## Time
Three of the longest decisions of `tr-s06`, played again on the same machine: 203 s to 22 s, 44 s to under 0.1 s, 37 s to 8 s. On the 64 recorded winning turns: median 1.4 s, longest 7.7 s. A few decisions still take 11 to 22 s; the limit is 10 s.

## Not repaired, and known
- RogThras: 8 of 17 winning turns with no engine plan at all. Sisay 6, Kinnan 5.
- Wins by chance are turned down for "a good turn" in 22 of 80 turns, above all by Blue Farm (0.8 and more). This is a weight, and weights wait for training.
- The planner takes twice as long as before (median 2.6 s, longest 15 s on a full machine, on these long turns). The aim is 10 s.

## A fault of the analysis
Eight games of the twins failed on 30 December because an analysis took the memory of the machine. They are played again and are not in the figures.

## What follows for V12
Judge what the plans bring before planning further. Look-ahead over turns came out as **no gain in plays by itself** (cause 12), so it is not extended until the turn itself is finished properly. See [the pre-mortem](../v12/PREMORTEM.md) for the gates.
