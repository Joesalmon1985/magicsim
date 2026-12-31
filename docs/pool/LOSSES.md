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
