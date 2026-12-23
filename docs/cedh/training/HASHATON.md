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
| Hand size at cleanup | none | our end step | Eight cards or more; the trigger still asks {2}{U}. Played when it comes up; not planned ahead. |
| Entomb | {B} | instant | From the library. Not a discard: needs Reanimate or Shallow Grave. |
| Reanimate | {B}, 6 life | sorcery | No Hashaton. |
| Shallow Grave | {1}{B} | instant | Top creature card of our graveyard. The Diamond can put Dack there while it waits on the stack. |
| Cast Dack | {4}{W}{W} | main phase, or flash | Borne Upon a Wind gives flash. |
| Chrome Mox, Mox Diamond, Otawara, Tolaria West | | | No outlets: they exile, take lands only, or discard themselves. |

Finding the missing piece: Demonic Tutor, Grim Tutor (3 life), Wishclaw Talisman (gives itself away), Vampiric Tutor, Imperial Seal,
Mystical and Enlightened Tutor (top of the library: a draw is needed), Tolaria West ({1}{U}{U}: Diamond, Pact, moxen), Urza's Saga and
Tezzeret (artifact of mana value 1 or less: Diamond, Cookbook), Intuition, Lim-Dûl's Vault, Scheming Symmetry, Praetor's Grasp.

## Lines, and what the pilot does today

"Real win": the pilot won the game with it in XMage from the bench position. "Search": the search finds it, unit tests only.

| Line | Mana besides the pieces | Speed | State |
|---|---|---|---|
| Diamond, Dack | 0 | instant | real win, also on another player's turn |
| Diamond and Hashaton from hand | {W}{B} | main | real win |
| Cookbook, Dack | {2}{U} | instant | real win, also on another player's turn |
| Careful Study, Dack | {U} + {2}{U} | main | real win |
| Entomb + Reanimate | {B}{B} | main | real win |
| Entomb + Shallow Grave | {B} + {1}{B} | instant | real win on our turn |
| Shallow Grave, then Diamond | {1}{B} | instant | real win |
| Cast Dack | {4}{W}{W} | main | real win |
| Oracle + Demonic Consultation | {U}{U} + {B} | main | real win |
| Oracle + Tainted Pact | {U}{U} + {1}{B} | main | real win |
| Oracle token + Consultation over its trigger | {2}{U} + {B} | instant | real win on our turn |
| Leveler token, then cast Oracle | {2}{U} + {U}{U} | main | real win |
| Dack with Oracle in hand | {2}{U} + {U}{U} | main | real win |
| Demonic Tutor for the Diamond | {1}{B} | main | real win |
| Borne Upon a Wind, then a sorcery-speed line | +{1}{U} | instant | search, no test |
| Wishclaw, Tolaria West, Tezzeret, top tutor with a draw | varies | main | search, no test |
| Split second (Angel's Grace, Extirpate, Trickbind), Diamond in response | {W}, {B}, {1}{U} | instant | **not planned** |
| Intuition, Urza's Saga, Lim-Dûl's Vault, Praetor's Grasp, Twincast | | | **not planned** |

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

Grand Abolisher given to the player whose turn it is stops the other two for the rest of that turn (the pilot does this). Silence and
Orim's Chant before the win, Angel's Grace, Trickbind and the free counters are the interaction part's; the win does not wait for them yet.

## Development

`hashaton_dev` asks the win search about our next turn: how much mana does the cheapest line still lack? A tutor is cast, and takes
the card, that makes this smallest. Hashaton comes down first. Leveler, Oracle, Dack, Consultation, Pact, Reanimate, Shallow Grave and
the Diamond's ability are not spent outside a line.
