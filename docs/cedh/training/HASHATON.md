# Hashaton: cards, lines and what the pilot does with them

Deck: `decks/benchmark/cedh-six-v1/hashaton.txt` (Hashaton, Scarab's Fist; secret commander Dack Fayden, Helping Hand). Code:
`csi/win_enters.py` (search), `csi/enters_exec.py` (play and prompts), `csi/trigger_order.py` (our own triggers' order, every deck),
`csi/hashaton_dev.py` (development). Bench positions: `scenarios/hashaton/`.

## The principal win

1. Hashaton is in play. Dack is discarded. Hashaton's trigger asks for {2}{U}.
2. The token copy of Dack enters. He reveals cards until he has as many creatures as we have opponents, and puts them into play
   under **our** control: with three opponents that is Grand Abolisher, Leveler and Thassa's Oracle, the deck's other three creatures.
3. Leveler's and Oracle's triggers are both ours. Oracle's goes on the stack first, so Leveler's resolves first and exiles our library.
4. Oracle's trigger wins with an empty library. Dack hands the creatures to different opponents; that does not touch the triggers.

Everything but the outlet's own timing is at instant speed.

| Needs | Detail |
|---|---|
| Zones | Leveler and Oracle in the library. Dack in hand (discard) or graveyard (reanimation). |
| Opponents | As many as creatures left in the library, or more. With two opponents and all three creatures in the library he finds Leveler and Oracle in one case of three, so the pilot does not claim it. |
| Mana | {2}{U} for the token, after the discard. Lion's Eye Diamond pays all of it. |
| Order | Oracle's trigger under Leveler's. The other way round we draw from an empty library. |

If a piece is elsewhere: Oracle in hand, Dack finds Leveler and Oracle is cast after ({U}{U} more, main phase or flash). Leveler in hand,
it is discarded for its own token, then Oracle is cast. Leveler **and** Oracle gone from hand and library: only Oracle with Consultation or
Pact is left, if Oracle can be raised.

XMage: an opponent who has left still counts for Dack until our next turn begins. Hashaton asks for {2}{U} even when it cannot be paid.

## Getting Dack into the graveyard, or into play

| Way | Cost | Speed | Notes |
|---|---|---|---|
| Lion's Eye Diamond | {0} | mana ability | Discards the whole hand; three mana of one colour pay the trigger. Works under split second. |
| The Underworld Cookbook | {1}, then tap | instant | Discards one card. {4}: a creature card back to hand. |
| Careful Study | {U} | sorcery | Draws two first: about 4% that a drawn card is Leveler or Oracle. |
| Hand size at cleanup | none | our cleanup step | Eight cards or more; the trigger still asks {2}{U}, paid in that step: a trigger there gives every player priority, and another cleanup follows (rule 514.3a; XMage's EndPhase does the same). Missed in round 16 (gf-seen-02, turn 5). Dack is now the discard when the search wins from there. Won with in the engine on 23 December 2026 with both pilots (`hand-size-dack`). Holding seven cards for the next turn's draw is unit-tested only. |
| Entomb | {B} | instant | From the library. Not a discard: needs Reanimate or Shallow Grave. |
| Reanimate | {B}, 6 life | sorcery | No Hashaton. |
| Shallow Grave | {1}{B} | instant | Top creature card of our graveyard. The Diamond can put Dack there while it waits on the stack. |
| Cast Dack | {4}{W}{W} | main phase, or flash | Borne Upon a Wind gives flash. |
| Chrome Mox, Mox Diamond, Otawara, Tolaria West | | | No outlets: they exile, take lands only, or discard themselves. |

Finding the missing piece: Demonic Tutor, Grim Tutor (3 life), Wishclaw Talisman (gives itself away), Vampiric Tutor, Imperial Seal,
Mystical and Enlightened Tutor (top of the library: a draw is needed), Tolaria West ({1}{U}{U}: Diamond, Pact, moxen), Urza's Saga and
Tezzeret (artifact of mana value 1 or less: Diamond, Cookbook), Intuition, Lim-Dûl's Vault, Scheming Symmetry, Praetor's Grasp.

## Lines, and what the pilot does today

"Real win": the pilot won the game with it in XMage from the bench position (scenarios/hashaton, live engine, 23 December 2026: labels
hashlive1 to 3, no opponent answers). "Search": the search finds it, unit tests only.

| Line | Mana besides the pieces | Speed | State |
|---|---|---|---|
| Diamond, Dack | 0 | instant | real win, also on another player's turn |
| Diamond and Hashaton from hand | {W}{B} | main | real win |
| Cookbook, Dack | {2}{U} | instant | real win, also on another player's turn |
| Careful Study, Dack | {U} + {2}{U} | main | real win |
| Entomb + Reanimate | {B}{B} | main | real win |
| Entomb + Shallow Grave | {B} + {1}{B} | instant | real win on another player's turn |
| Shallow Grave, then Diamond | {1}{B} | instant | real win |
| Cast Dack | {4}{W}{W} | main | real win |
| Oracle + Demonic Consultation | {U}{U} + {B} | main | real win |
| Oracle + Tainted Pact | {U}{U} + {1}{B} | main | real win |
| Oracle token + Consultation over its trigger | {2}{U} + {B} | instant | real win on another player's turn |
| Leveler token, then cast Oracle | {2}{U} + {U}{U} | main | real win |
| Dack with Oracle in hand | {2}{U} + {U}{U} | main | real win |
| Demonic Tutor for the Diamond | {1}{B} | main | real win |
| Borne Upon a Wind, then a sorcery-speed line | +{1}{U} | instant | search, no test |
| Wishclaw Talisman for the missing piece | {1} | main | won with in whole goldfish games, no bench position |
| Tolaria West, Tezzeret, top tutor with a draw | varies | main | search, no test |
| Silence first, then the Cookbook | {W} + {2}{U} | main | real win (interactive pilot; nobody answered) |
| Angel's Grace on the stack, Diamond under its split second | {W} | instant | real win (interactive pilot; nobody answered) |
| Extirpate as the split second, at a nonbasic card in a graveyard | {B} | instant | real win (interactive pilot; nobody answered) |
| Trickbind as the split second, at our own fetch land's ability | {1}{U} | instant | real win (interactive pilot; nobody answered) |
| Intuition for three cards of which any one completes the win | {2}{U} | instant | real win on the same turn, with Dack missing and with the outlet missing; the opponent gave Careful Study or Consultation, and Grim Tutor. Given Dack himself he is cast next turn: search only |
| Tainted Pact as a tutor | {1}{B} | instant | real win: it goes on until it sees the outlet (same turn), or with two pieces missing the first of them (next turn). Cast on our own turn when a card we look for comes before Leveler, Oracle or Dack with at least 70% |
| Twincast over our own tutor | +{U}{U} | instant | real win: both pieces found |
| Praetor's Grasp for an outlet of an opponent's | {1}{B}{B} | main | real win: Lion's Eye Diamond from Blue Farm, played from exile |
| Scheming Symmetry for the outlet | {B} | main | real win on the next turn; at a table that answers, only for a win next turn |
| Necropotence for the missing piece | {B}{B}{B}, life down to 10 at most | our end step | real win on the next turn, 19 cards for 19 life |
| Urza's Saga, third chapter | a land | two turns later | real win on the third turn |
| Lim-Dûl's Vault | {U}{B}, life | instant | rule written; waits for engine patch 0022 |

## What stops it

| Stop | Effect | Pilot |
|---|---|---|
| Trickbind, Stifle on Hashaton's, Dack's or Oracle's trigger | ends the line; Dack stays in the graveyard for Reanimate | plans again from what is left |
| Counterspells | none on the principal line after the Diamond: only abilities | |
| Torpor Orb, Hushbringer | no enter triggers | line closed |
| Grafdigger's Cage, Containment Priest | no creatures from library or graveyard | reveal and reanimation closed |
| Rest in Peace, Leyline of the Void | no graveyard | reanimation closed; the token line is still offered, not tested in the engine |
| Null Rod, Collector Ouphe | no Diamond, Cookbook, moxen | those steps closed |
| Rule of Law and kin | one spell a turn | counted |
| Our Cursed Totem | nothing here | |
| Our Damping Sphere | lands of two or more mana make {C}; each spell costs {1} more for each one before it | counted |

## Protection

Grand Abolisher given to the player whose turn it is stops the other two for the rest of that turn (the pilot does this). Where
the mana reaches, the interactive pilot casts Silence and lets it resolve, or cracks the Diamond under Angel's Grace. Orim's Chant,
the free counters are the interaction part's; the win does not wait for them. A split second spell needs something to aim at: Extirpate a
nonbasic card in any graveyard, Trickbind an ability on the stack, for which our own fetch land is cracked first. Until there is a win
to cover, these cards stay in hand, unless an opponent's spell calls for them.

## Development

`hashaton_dev` asks the win search about our next turn: how much mana does the cheapest line still lack? A tutor is cast, and takes
the card, that makes this smallest. Hashaton comes down first. Leveler, Oracle, Dack, Consultation, Pact, Reanimate, Shallow Grave and
the Diamond's ability are not spent outside a line. A draw engine is missed more than a counterspell. A discard, or a card given up as a cost (Gemstone Caverns, Chrome Mox), takes what
the line misses least; lands count as needed up to four. Black Market Connections gives a card and a Treasure while life allows.
Two pieces missing: no single card completes a line, so a tutor takes the one after which the most cards of the library would, and it is
cast now rather than held. Intuition is cast when even the worst of the three cards brings the win nearer. Praetor's Grasp asks the
opponent who shares the most colours with us. Urza's Saga is the first land while no outlet is held.

Lim-Dûl's Vault (`csi/vault.py`, shared with RogSi): the pile with the missing piece stays; another costs 1 life, down to 10 life, and
only if the life left finds a piece with at least 50%. The engine names the five cards from patch 0022 on; without the names nothing is paid.

Opening hands: one that wins on its first turn stays; then the shared keep rule; then one within four mana of the win stays; a free
seven with no part of a line, no tutor and no draw engine goes back. On random sevens about two in three go back.

The discard to hand size is planned ahead when it is the quickest way: with Hashaton in play, Dack in hand and no line that wins
earlier. If eight cards and {2}{U} are there tonight, nothing is cast and no mana is spent. If seven cards are held, the next draw is the
eighth: until then only cards go that leave seven, or that make next turn's main phase win. A tutor may take Dack for it.

At the goldfish table a tax on a card for an opponent (Esper Sentinel, Rhystic Study) is paid only from mana that our own castable cards leave.

Measured on 23 December 2026 (935253c, goldfish, 46 random sevens each played as dealt, no win in ten turns counted as turn 11):

| Hands | Won | Mean turn |
|---|---|---|
| kept | 13 of 15 | 6.1 |
| sent back while it is free | 19 of 31 | 8.1 |
| any seven: what a free redraw gives | 32 of 46 | 7.4 |

So the rule stays. The 14 hands it would keep if a mulligan cost a card are close (7.8). What a six-card hand is worth is not measured.
