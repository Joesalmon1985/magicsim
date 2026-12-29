# Slow deals: the new pilot against the old one, goldfish

Read: ten of the 24 deals of `day29a` (new, 464f7717) against `ob` (old), those that the new pilot won at least two turns later.
The new games were read whole, the old ones as far as they explain the difference. A mistake is named only where another play was better by what could be known then; it was
checked with the pilot's own search and checker. "Confirmed" means: with one small change made for the trial only, the pilot found the
better play. Every change is described by its cause; none of it is in the code.

19 cases: 13 open, 6 held back; 464f7717 fails 18 of them. tests/laws/vary.py makes their variations.
About a third of the cases is held back. Where part of a deal's loss lies in a held-back case, only the cause is told here.

## Mistakes, by cause, most turns lost first

### 1. The checker takes the wrong card for the price (model) - up to 6 turns, Kinnan 16
Turn 2, one land, Simic Signet, Kinnan; Lotus Petal and Reshape in hand. Petal makes two, land and Signet three: Reshape for 3 finds
Basalt Monolith, and mana is without end on turn 2 (Stonework Packbeast in hand gives it every colour). The pilot passed turns 2 to 7
and won on turn 8, when another land made the Petal needless.
The search finds the line each turn. `prove` refuses it as "the payment": `model/legal._taken` takes the first artifact among those given
up as the price of Reshape. That is the Petal, which was given up for its own mana; the Signet is then left over. The same must happen
wherever a Petal or Treasure helps to pay for a spell that asks for an artifact. Confirmed: with the last one taken, the engine is found
on turn 2 and on turn 3. The repair should set the mana sources' own sacrifices apart first, not lean on an order.
Cases: Kinnan 16 rows 25 and 46, and row 46 with a Treasure.

### 2. Mana that nothing now can use still counts as progress, and a card that searches or draws anew does not (value) - 2 to 6 turns in several deals
- RogSi 01, turn 1: Mox Diamond took the only land as its price, though no card in hand could use more than the one mana. A land first, the
  Diamond later with a land to spare. (Row 14.)
- RogSi 01, turns 6 to 10: six sources idle, no use for any card in hand, Timetwister in hand for three. It is worth -4.7 to the pilot, so it is
  not even on offer. Seven cards for a dead hand is what a turbo deck is after. (Row 89, medium.)
- RogSi 16, turn 5: Rite of Flame and Simian Spirit Guide were both spent on a 2/2, worth 1.15; Wishclaw Talisman, castable by permanents and
  able to search in the same turn, was worth 0.1 and came a turn later, its search two turns later. (Row 89.)
- The order of two sources of mana cost up to two turns in one deal: the larger one that does not untap was put before the smaller
  one that gives a colour each turn. What the next turn can cast is not asked; only a win next turn is. (Held back.)
- A card asked for outside any plan was given up although it is a piece of a recipe. (Held back.)
This is the group for fitted weights: pairs, not a rule for each card.

### 3. Underworld Breach is no part of the win with Thassa's Oracle (missing recipe) - 2 turns, RogSi 09
Turn 6, Breach, Dark Ritual and Mystical Tutor in hand, eight mana next turn. Tainted Pact makes a certain win on turn 7: Breach, Ritual,
Pact for the Oracle, the Oracle, Pact again from the graveyard. The old pilot won in just this way. The new one took Ad Nauseam and won on turn 9.
The recipe looks only at its pieces, at mana and at what finds a piece (`planner._helps`), so Breach is left out of the search; and
`planner._zones` opens the graveyard only if Breach is in play or a piece. Confirmed: with Breach let in at both places the search finds both
the win of turn 7 and wins with a card that lies in the graveyard, in 0.3 seconds. The choice made with Mystical Tutor changes only
if the look at next turn (`_prepare`) asks the same.
Cases: RogSi 09 row 100; made from row 178 (Demonic Consultation in the graveyard; it starts right today, so it is a guard). One more is held back.

### 4. Mystic Remora is paid for by habit (value, answer without a plan) - 1 to 2 turns each, Kinnan 13 and RogSi 10
The upkeep is answered with yes whenever the mana is there. Kinnan 13 paid 2, then 3 of four lands on turns 5 and 6, with Enduring Vitality
in hand: it came on turn 7 instead of 5. RogSi 10 paid 3 of four mana on turn 4 and held Borne Upon a Wind and Vexing Bauble, two sure cards.
In both games Remora had drawn nothing since it came down. In RogSi 09 it was paid three times too, but nothing else was castable: no loss.
The question should be weighed: what the mana would do this turn against what Remora has drawn so far.
Cases, medium: Kinnan 13 rows 84 and 105, RogSi 10 row 61.

### 5. A known card on top of the library is not in reach (search) - 1 turn, RogSi 16
Turn 9: Imperial Seal put Breach on top; Lion's Eye Diamond, Brain Freeze, and Borne Upon a Wind were there with two mana.
Drawing it wins this turn, for certain. The pilot cast Defense Grid with that mana and won on turn 10.
`planner._reachable` asks for the piece in hand or among the unseen cards; a card known to lie on top is neither. Confirmed.
Cases: RogSi 16 row 225. One more is held back.

### 6. The rest of an old plan is played though an engine now stands (carrying out) - 1 turn, Kinnan 17
Turn 5, row 117: Basalt Monolith and Stonework Packbeast had just come down, untapped: mana of any colour without end. The last step of
"a good turn" was still Rhystic Study, and it was paid with the Monolith. Won on turn 6. Asked afresh at row 117 the pilot starts the engine
at once. So a plan that is not a win should be weighed anew when a recipe has become complete.
No case: the laws ask afresh at each priority and pass here. It needs a test that carries a plan from row 94 to row 117.

### 7. An endless colourless engine digs before it gets its colours (value) - 1 turn in one deal
A card in hand could have made the mana of any colour; the pilot dug with the few coloured sources first and stopped half way.
The complete engine is worth 6 to it, the dig 93. (Held back.)

### 8. A card in exile that may be played this turn is not seen (model) - 1 draw, RogSi 09
Turn 2, after Jeska's Will: Gitaxian Probe was offered for 2 of 38 life. The pilot passed; it does not know cards in exile. The old one drew, and
had each later card a turn sooner. Case: RogSi 09 row 31.

### 9. A search took a card that its own limit forbids to use (search) - no turn lost for certain
The life limit was not asked when the card was chosen. (Held back.)

## Chance and mulligans: no repair asked for

- RogSi 08 (11 against 5): all of it. The seven kept had no coloured source, and none came until turn 10. The old pilot kept six, with two lands and a search.
- RogSi 02 (5 against 2): the new pilot kept, the old one took a new seven that held the win of turn 2. Later draws were chance; no win was
  missed on turns 1 to 4.
- RogSi 16: the new pilot kept five cards, the old one six. RogSi 01: the draws after the first fetch differ.
- Kinnan 17 (6 against 4): the old pilot took a new hand, the new one kept one land. Kinnan 13: both kept five cards of the same seven: the old
  pilot with Arcane Signet and Rhystic Study, the new one with a second land and Dispel for them.
- Kinnan 16: the new pilot kept the better hand; cause 1 wasted it.

## The deals

| Deal | New / old | Hand kept (new) | Where they part | Lost by mistakes |
|---|---|---|---|---|
| RogSi 01 | 13 / 7 | six: Offer, Arid Mesa, Brain Freeze, Flusterstorm, Petal, Mox Diamond | turn 1, Diamond or land | cause 2, turns 6 to 10; the rest chance |
| RogSi 08 | 11 / 5 | seven: Ancient Tomb, Squelcher, Mana Vault, Mystical Tutor, Necropotence, Pyroblast, Sol Ring | mulligan | none |
| Kinnan 13 | 9 / 5 | five: Breeding Pool, Dispel, Misty Rainforest, Transmute Artifact, Waterlogged Grove | what goes to the bottom | up to 3: cause 4 and one held back |
| RogSi 09 | 9 / 6 | seven: Ancient Tomb, Badlands, Jeska's Will, Mindbreak Trap, Remora, Otawara, Sol Ring | turn 1, which land (no loss); then turn 2, Probe | 2: causes 3 and 8 |
| Kinnan 16 | 8 / 5 | seven: Command Tower, Force of Negation, Mana Vault, Mirrormade, Pact of Negation, Simic Signet, Packbeast | mulligan | 5 to 6: cause 1 |
| RogSi 02 | 5 / 2 | seven: Reversal, Flare, Gemstone Caverns, Plunge, Diamond, Necropotence, Wishclaw | mulligan | none for certain |
| RogSi 10 | 8 / 6 | seven: Ancient Tomb, Signet, Borne, Remora, Pyroblast, Spirit Guide, Underground Sea | turn 1, Bauble cast or not; turn 2, Borne | 1 to 2: cause 4 |
| RogSi 16 | 10 / 8 | five: Mana Vault, Misty Rainforest, Pyroblast, Red Elemental Blast, Wishclaw | mulligan | 2: causes 2 and 5 |
| Kinnan 17 | 6 / 4 | seven: Sphinx, Copy Enchantment, Endurance, Hullbreaker, Mox Amber, Drum, Verdant Catacombs | mulligan | 1: cause 6 |
| Kinnan 18 | 5 / 3 | seven: Badgermole Cub, Zenith, Llanowar Elves, Mana Vault, Mox Amber, Rejuvenating Springs, Floodcaller | told in a held-back case | up to 2 |

RogSi acted on turns 1 to 3 in deals 02, 09 and 10 only with cards that do not win: its first big draw came on turn 4 at the earliest
(02), then 6, 7, 9 and 11. Causes 2, 3 and 4 are what held it up; in 08 it was the colours.
