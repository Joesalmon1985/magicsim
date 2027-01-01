# Why the newer pilots lost matched deals

From tr-f01 (development deals, seed 1765): 14 deals that A or B won and C did not. Drawn out by `scripts/loss_points.py`
(first other decision, development by turn, short texts), read once by two reviewers, and every cause below checked against the
records. A lost game is not taken as proof of an error, nor the winner's play as right.

| cause | class | deals | checked | in D |
|---|---|---|---|---|
| Every spell was feared for as if it would probably be countered: 66 to 96 % was assumed, "could somebody have an answer". Measured on 7,072 spells (`scripts/countered.py`): creatures 1.1 %, mana makers 2.1 %, searches 6.4 %, what nearly ends the game 26 %. Free creatures, commanders and signets were held back. | Tactical evaluation | b4-60, and nearly every game's early turns | yes: the plan with the spell was found and rated below "a land" | rates measured, `[rates] used_on_*` |
| "Select a card" with our own hand listed was answered as a search: Gemstone Caverns exiled the best card (Thassa's Oracle; the only tutor). | Interface | b1-17, b3-52 | yes | `execute/unplanned.py: _gives_up` |
| What a combo ends with was worth nothing in hand: Mount Doom discarded, endless mana with no use one turn later. | Missing combination knowledge | b2-27 | yes | `Deck.weight_of`, `small._need` |
| {2} for Smothering Tithe in each of our draw steps, eight turns long, with an uncast Wheel of Fortune in hand. | Tactical evaluation | b3-44 | yes | `small.pays`: idle mana only |
| Cheap mana counted for nothing among cards to give up. | Tactical evaluation | found while testing b1-17 | yes | `small._need` |
| Endless mana, but digging began after combat: 22 creatures and Finale of Devastation in hand, turn over. Gilded Drake had taken Tymna when Thrasios (an outlet for the mana) stood beside it. | Tactical planning | b4-57 | yes | open |
| Tutor for a card whose colours are not there next turn (Necropotence); fetched land without black. | Tactical planning | b2-36, b2-26 | plans seen | open |
| Random discard (Gamble) before the piece that makes the discard harmless. | Tactical planning | b1-04 | order seen | open |
| Instant tutors in our own main phase. | Tactical planning | b4-61, b2-36 | seen; its cost is not shown | open |
| An opponent answered (Silence on Breach) or won first. | Chance | b2-23, b3-51 | yes | - |

A fault of the opponents' pilot and not of ours: a "choose one or more" was cancelled 6,000 times a turn (Black Market Connections), so
three trial games ran out of time; the seat's loop guard now ends it (`tests/test_seat.py`).
The same guard did not end a second loop: attackers were named, the tax to attack ({2}) was refused, and the engine asked for attackers again,
1,416 times in B4 Tuvasa's game with A, which was lost by it as an error. After eight times the attack now goes on without them. Games of tr-w01
with this fault are played again when the comparison is through, all versions of the deal alike.
Two more of the kind were found in tr-w01 and end by the same guard: "Pay n times Multikicker?" beyond all mana (16 games, 7 deals), and "Select
blockers" when Nacatl War-Pride has to be blocked (both games of B3 Animar that ran on; with two such attackers a third, mended later). The 21 spoiled deals are played again as **tr-w01r**,
by A, B and C alike; `scripts/wide_report.py tr-w01 tr-w01r` puts them in the place of the first ones.

## Found by playing the combinations in XMage (31 December)

| cause | class | in B and C | in D |
|---|---|---|---|
| The engine's board shows no player ids, so all players were read with the same empty id. In the model what was aimed at one opponent could land on another, and an attack or a drain was reckoned for the wrong one. | Interface | yes, and it stays: they are frozen | `model/read.py`: by name; `tests/pilot/test_players.py` |
| An endless loop was given up when an opponent died late in a long turn: the new plan had the least thinking allowance. | Tactical planning | - (no such loops) | `budget.least` |
| The same when the opponent who is hit first has so little life that the trial turns of the loop kill them: the loop passed for none. | Tactical planning | - | `tactics/endless.py`, `Wishes.foes` |
| No milling loop went on after it had emptied the first library: a plan counted as a win only if every opponent had cards when it began; and a small last library ended the trial turns too soon. | Tactical planning | - | `proof.emptied`, `endless.goes_on` |
| Mishra's and Urza's Bauble were used some 65 times for their own ability in a milling loop: each owes us a card at the next upkeep, more than our library held, and we lost first (5 games of B5 Teshar). | Tactical planning | - | `State.promised` counts what we still owe ourselves; `proof.emptied` and `endless.py` keep the library for it |
| A token had another name on the board ("Eldrazi Spawn Token") than in the plan ("Eldrazi Spawn"). The plan broke, and its next play was barred for the turn as one that had gone wrong (B3 Ultron). 66 of the 79 kinds of token that cards of the pool make were named so. | Interface | yes, and it stays | `cards/generic.py` |
| Mana from what is given up for it (Lotus Petal) left the card on the battlefield in the trial turns, so what such a card starts was not found. | Rules knowledge | - | `endless.plays`; the choices it sets off are those of any other play |
| Hexproof, shroud, ward and protection were not reckoned with when a target was chosen: plays were aimed at what cannot be aimed at. | Rules knowledge | yes, and it stays | `model/guard.py`, `Thing.shield`; `tests/pilot/test_guarded.py` |
| The engine separates the lines of a card's text in its own way, and the reader took them for one line: additional costs and modes of cards read from their text were never seen in games. | Interface | yes, and it stays | `generic._plain`; `tests/pilot/test_read_patterns.py` |
| A question nobody had planned was answered "no" while a play was being announced, which takes the play back; it was then barred for the turn. | Interface | not measured | `Pilot._cancels`; `tests/pilot/test_modes_in_part.py` |
| Mana that may be spent on some things only (Delighted Halfling, Mishra's Workshop) was taken for free mana, so a play was announced that could not be paid and was taken back. | Rules knowledge | not measured | `cards/manatext.py`, `State.bound`; `tests/pilot/test_mana_text.py` |
| Fellwar Stone and Exotic Orchard were thought to make every colour if an opponent had Command Tower. | Rules knowledge | not measured | `model/mana.py` |
| Spells that are lands on their other side could not be played as lands: 38 cards, 82 decks. | Rules knowledge | not measured | `data/catalogue/other-sides.json`, `scripts/make_other_sides.py`; `tests/pilot/test_other_sides.py` |
| Lands that ask for life or else come tapped were read as always tapped. | Rules knowledge | not measured | `generic._line` |
| An Aura that asks for its target as it is cast got no answer from the plan (Animate Dead). | Interface | not measured | `execute/reply.py`, `_own` |
| What an Aura or Equipment is attached to is not on the engine's board. | Interface | not measured | `Memory._worn`, `Knowledge.hosts` |
| A card with several modes was unreadable as a whole if one mode was not read, and of "choose two" only one was chosen. | Rules knowledge | not measured | `legal.mode_sets`, `phrases._modes`; `tests/pilot/test_modes_in_part.py` |

`scripts/combo_forward.py` finds such faults in minutes: it plays each combination to its end against opponents with little left, and looks at the
board as new after every play. 60 of the 69 positions win; the others have nothing on the board that starts the loop.

What A against C shows is therefore C with that first fault in it.

## Turns on which D waited with something useful to do (tr-w01d)

Found by listing what D could have played when it passed in its own main phase, over all 159 games, and by asking the model what each play was worth.

| What | Why it waited | Now |
|---|---|---|
| Rampant Growth, Cultivate, Nature's Lore left in hand | any card that searches was worth 0.8 more in hand, so a land from the library looked like a loss | a search for basic lands only is worth its land; copies of a basic are counted (`State.more`) |
| Equipment beside creatures: usable in 29 games, worn in 3 apart from Paradise Mantle | being worn had no worth | `board_worn`, `board_worn_power`, `board_worn_triggers`, `board_bearer` |
| A commander returned to hand and not cast | it counted as a card in hand but not in play | it counts in neither |
| Artifacts used for mana under Karn; Linvala, Clarion Conqueror unread | the sentence was read for one wording only | read for any kinds of permanent, for either side |
| Walking Ballista cast for X = 0; Lake of the Dead without a Swamp | the model did not see them die | pushed before (74c81fcb) |

Eleven of these turns were answered again with the new code: ten play something now, one (Blue Farm) waits, rightly. That is not yet a game won.

## The same for d-4 (tr-w01d4), 53 games answered again with the code after it

50 of 78 late waiting turns still wait, 28 play something now. Looked at one by one, most of the waits are right: no mana, a tax, a target that cannot be hurt, or a
card that would make us draw our whole library. What was wrong:

| What | Why it waited | Now |
|---|---|---|
| A tutor held with twelve lands in play | a search in hand is kept for the turn that can also cast what it finds; that turn had long come | it is held back less from 5 sources on, not at all from 10 (`mana_to_spare`, a first guess) |
| Sowing Mycospawn and others that search when they are cast | with nothing on the wish list the model had no card to find and stopped there | it takes the best there is |
| Syphon Mind, Plaguecrafter: each other player discards or sacrifices | what opponents lose was not in the model | they lose it, and what they miss least; a card in their hand has a small worth (`their_hand`, a first guess) |
| Treasures, a commander for them, Genesis Wave | the mana was weighed as if it were there to be kept | pushed before (86a985e8) |
| Fogs, and one attack with all that have grown | neither was known to the model | pushed before (9c075d80) |

These are positions, not games won. Whether they win games is judged by the next frozen generation on the same deals, and then on held-out deals.

## Questions of the engine that no plan had foreseen (tr-w01d4, 159 games)

All of them listed by wording and answer: 469 kinds. Most answers are right (a tax that cannot be paid, a scry). Wrong were:

| Question | Answered | Now |
|---|---|---|
| "Sacrifice two untapped lands? (otherwise Scorched Ruins is put into graveyard)", the same for Lake of the Dead | no, and the land just played was lost, though the plan held the lands to give up: the wording was not known (2 games) | known as the price of entering (`wire/prompts.py`) |
| Sylvan Library: "you may draw two additional cards" | always no (18 times in 4 games) | yes; a card is kept for four life while 10 are left and the position is better for it |
| "Discard a card and draw two cards / search your library for ... ?" | no, as anything with a price nobody had weighed | yes with a second card in hand |
| "Draw, then discard?" | no: the word discard passed for a price | yes |

How much D attacks was looked at too: from the third to the ninth own turn it takes as much life for the power it has as the other seats do. The attack is not where
these games are lost.

Nor are they lost by sitting on answers: in 10 of the 107 games that d-4 did not win did it hold a counterspell or the like in the last turn while an opponent's spell or
ability lay on the stack, and in most of those the last thing on the stack was no win. What is left is what a deck gets done by the sixth turn.

## Why D dies with full hands (1 January, tr-w01d4: 159 games, 107 lost)

D builds more than the other seats (round 8: power 17 against 10, mana 9.5 against 7.3, cards 4.2 against 3.4) and wins 35 % of the games that
get that far. 37 of the 107 lost games ended with removal in its hand, 22 of them with the mana for it.

| | removal of one permanent cast | sweepers cast |
|---|---|---|
| D (d-4) | 52 of 130 (40 %) | 6 of 12 |
| the other seats (old pilots) | 242 of 303 (80 %) | 30 of 47 |

Two causes, both general:

1. **Nothing in the judgement of a position said that we are being killed.** Life counted only what our own permanents take; a point of power of
   an opponent counted 0.02 cards. Weighed on 14,419 positions of 630 development games (`scripts/position_rows.py`, `scripts/position_fit.py`), it goes
   with losing as 0.6 to 1 card does, and their power as a part of our life as 11 to 25 cards, with the same sign in B2-B3, B4 and B5-cEDH. With it the
   fit of the deals kept back is better (rounds 6 to 10: -0.439 against -0.477). Now a feature of its own, `their_clock`, weight -6: the low end and below, since who
   is ahead has the power. Our own power and bodies go up too (0.15 to 0.3, 0.2 to 0.35; measured 1.1 to 1.7 and 1 to 2.8).
2. **The first target listed stood for all.** Two positions that differ only in which of an opponent's permanents is gone had the same key, so the search
   dropped every target but the first: removal hit Llanowar Elves and left the 6/6. In every build since v11-a. `Side.stands`; `tests/pilot/test_danger.py`,
   `test_loop_on_a_real_board.py`.

Attacks are not a cause: D sends 84 to 91 % of its power, takes more life with it than the others and loses 0.01 to 0.1 creatures each time.
The second is repaired in build d-7. The first is a build of its own (d-7w), so that matched games can say what it does.

## Three things the pilot did not know (1 January, from the lost games of d-4, d-7 and d-7w)

1. **Commander damage.** 21 combat damage from one commander kills, whatever life is left. The pilot did not count it anywhere, though the engine writes it on the card and the
   old pilots read it. 18 of 269 lost games ended so, one of them at 42 life to our own stolen commander. It is now part of every fight: blocks, attacks that leave us open, our own
   kills, and the danger judgement (`tests/pilot/test_commander_damage.py`). In that game at 42 life the pilot would still attack: the last blows were doubled by two effects that it
   does not foresee.
2. **What everybody draws helps nobody.** A card of an opponent counted 0.15 of ours, a first guess, and none at all above seven. Measured on 14,419 positions it is 0.30 to 0.42, in both halves of
   the deals, early and late; the same third holds roughly for life, power and permanents. In one game the pilot paid its mana for "each player draws X" turn after turn until an
   opponent had 267 power. Now 0.33, for hands and boards.
3. **Cards in hand against power in play.** In the same fit one point of power is worth more than one card in hand; the pilot says 0.3. That goes with winning and need not cause
   it (who wins has power), so it is tried by itself: build d-8x takes about half the way (power 0.6, a body 0.7, danger -9).

What the change broke at first, both kept as tests: Murder went on a Llanowar Elves (a removal spell in hand is now worth more than any card), and with a higher price of life the pilot
no longer paid 4 of 40 life for a card (the price of life is left as it was).

## Plays that went otherwise than the model foresaw (1 January, tr-w01d7: 318 games)

`scripts/model_faults.py` compares what the model expected of each play with what the engine then showed. 1,720 plays differed through the model and
not through an opponent. What was found in them and repaired for the next build:

| fault | what it did | test |
|---|---|---|
| two abilities with the same mana cost were told apart by the cost alone | the wrong ability was paid for: Staff of Compleation destroyed our own permanents | `test_the_ability_meant.py` |
| a permanent was not among the choices of its own trigger | a bounce land on an empty board was not seen to return itself | `test_it_is_there_when_asked.py` |
| "exile until this leaves the battlefield" was not read | the exiled card was taken to be gone for good, or the trigger to do nothing | `test_read_more.py` |
| a copied spell that itself makes copies kept its old target | Dualcaster Mage with Twinflame and its like were no combination to us | `test_a_copy_that_copies.py` |
| cards without a mana cost (Living End, Ancestral Vision) were taken to cost nothing | plans with a free spell that the engine never offers | `test_two_halves.py` |
| the cost "{5}{*}{2}" of a card with two halves could not be read | the pilot stopped with an error and lost that game (Tatyova, once) | `test_two_halves.py` |
| a card with two halves that may be cast together was cast as both | Wear // Tear was taken back for want of {W}, 8 times | `test_two_halves.py` |
| Equipment moved in a plan left its mana ability with the old bearer | Paradise Mantle "paid" twice; the next spell was taken back | `test_worn.py` |
| the bridge's count of a land's abilities was not ours when one of them would make nothing, and a creature type named for a land did not reach what its mana counts | Three Tree City was tapped for {C} where {G} was owed | `test_read_model.py` |
| a permanent that had lost its abilities was still thought to have them | a Sol Ring turned into a creature "paid" for a spell | `test_read_model.py` |
| a lent ability's words also begin one that the creature has itself | Delighted Halfling with Enduring Vitality made mana for legendary spells only, and Kinnan's digging stopped | `test_floated.py` |
| lands that are tapped to pay for X were not offered as targets of the same ability | Candelabra of Tawnos was given up after the second target, 9 times | `test_played.py` |
| +1/+1 and -1/-1 counters did not take each other away; riot was answered with a counter where the model had counted on haste; a face-down card that may be cast had no cost | one or two plays taken back each | `test_read_model.py` |
| "Choose a card type" was answered with the first | Cloud Key named artifacts whatever the deck | `test_combination_words.py` |
| 261 cards of the pool had lines that were not read, or read wrongly | plays undervalued or not seen | `test_read_more.py` |

Still open: Victimize, life gained from "life lost this way" (Gray Merchant), the life War Room costs, lands that sacrifice themselves for mana, the colour
Nissa's extra mana has, Extort (mostly refused, without a plan).

**Cards on top of the library.** With Oracle of Mul Daya, Mystic Forge, Bolas's Citadel and the like the engine offers the top card when it may be played,
but our bridge gives it no name ("Unknown (...)"), so the pilot never takes it: 45 such cards in 159 games of d-7. The player is allowed to see that card. It
needs a change in the bridge (`BridgeViewLocator.findCardViewById` does not look among the cards shown to the player), which waits for the next planned
engine update. Most of the other unnamed choices look like the second entry of a two-faced card that is offered by name as well.

## Whom we attack (d-9, 1 January)

`scripts/attack_targets.py tr-w01d9:L` reads from the records whom each seat attacked while three opponents were alive.

- In rounds 6 to 8 we sent 41 % of our attackers at the opponent with the least power and 23 % at the one with the most; 69 % went at whoever had the fewest untapped creatures.
- In games we lost, the later winner received 18 to 23 % of our attackers in every stretch of the game; one of three by chance would be 33 %.
- At turn 7 of a lost game the later winner has more than twice our power (19.7 against 9.0), at the same mana.
- Why: the value of a position counted each point of life of every opponent alike, so that only the blockers told one from the other.
- What the records say (25,668 positions of 1,107 development games, `position_rows.py`): from round 6 on, a point of life of the strongest goes with about twice as much as one of the
  second and five times as much as one of the weakest (-0.040, -0.020, -0.007). In rounds 3 to 5 there is no such difference. This tells what goes with winning, not what causes it.
- Tried next: `their_hold`, life times what that opponent has in play and in hand. On a quarter of the recorded attacks of d-9 the strongest then receives 40 % in rounds 6 to 10 instead of
  19 %, the later winner 30 % instead of 13 %, with as many attackers sent. Whether it wins games, matched deals must show.
