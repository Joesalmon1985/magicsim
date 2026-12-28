# Pairs wanted for the fit of the weights

"This plan is better than that one, here." No rule comes of these; they are examples for judgement. Each names a recorded decision, the
better plan, the worse one that was played, and why.

## The Finale spent as a small search (28 December, Kinnan over the bridge, goldfish)

`Finale of Devastation` ends the game once mana is endless (X of ten or more). Spent early for a creature worth two mana it lies in the
graveyard later, when nothing else in the deck wins at once. Both games were lost with endless mana and the whole library in hand.

| Decision | Position | Better | Worse, as played |
|---|---|---|---|
| `runs/pg-ng-Kinnan-gf-fresh-19`, `20261228-134532-g01-46d3:s2:00064`, turn 4, main phase | Kinnan, Birds, three lands; hand: Chord of Calling, Crop Rotation, Finale, Mindbreak Trap, Misdirection, Pongify, Yavimaya Coast | land Yavimaya Coast, Crop Rotation for a land that makes more; Finale and Chord kept | cast Finale X=2 (Stonework Packbeast), then the land |
| `runs/pg-ng-Kinnan-gf-fresh-13`, `20261228-133602-g01-3272:s1:00096`, turn 5, after combat | Kinnan tapped, five lands; hand: Dispel, Finale, Mental Misstep | pass with the mana for Dispel; Finale kept | cast Finale X=2 (Wan Shi Tong, Librarian) |

What the two have in common: a card that finishes a recipe is given for something worth far less than the win it would be. If that same
search completes an engine at once, it may well be right: a pair for that side is still wanted, so that the fit does not learn never to
spend the piece.

## Necropotence now, or a search for Ad Nauseam next turn (28 December, RogSi)

| Decision | Position | Better | Worse |
|---|---|---|---|
| witness `tests-fixtures-r21-planning-json-culling` | Rograkh, one Underground Sea; hand: Arcane Signet, Cabal Ritual, Culling the Weak, Necropotence, The One Ring, Vampiric Tutor; 37 life | Culling the Weak for {B}{B}{B}, Necropotence now (worth 2.23) | Vampiric Tutor for Ad Nauseam, cast next turn (worth 2.32) |

The two lie 0.1 apart since the chance to win next turn has a weight (`wins_next`, a first guess). A big draw that is in play now also
finds next turn's win: the fit should see such pairs from both sides.

## Seven cards we know, or seven new ones, after a big draw (28 December, RogSi)

| Decision | Position | Better | Worse |
|---|---|---|---|
| `pg-nio-RogSi-gf-fresh-06`, row 66 | after Ad Nauseam: 7 life, 25 cards in hand and no win among them, {B} floating | Mana Vault, Mox Opal, a land, Defense Grid, then Wheel of Fortune for seven new cards (worth 4.6); the old pilot won in this turn by a line of this kind | the same permanents, Mystic Remora, and seven of the known cards kept (worth 11.9). Mana Vault then took the life, and the game was not won |

The search looks at both. The value holds a known card to be worth as much as a new one, though all known ones together do not win.

## Mystic Remora in our first turn, or waiting (28 December)

| Decision | Position | Better | Worse |
|---|---|---|---|
| r24:gf-fresh-09:3:7 | first turn, Misty Rainforest in play; hand: Badgermole Cub, Deserted Temple, Dryad Arbor, Gaea's Cradle, Mystic Remora, Talon Gates of Madara | fetch, Rograkh, Mystic Remora (worth -0.27) | wait (worth 0) |
| r24:ia-fresh-03:3:41 | three lands, 40 life; hand has Birds of Paradise and nothing dearer to do | Birds of Paradise (0.297) | wait (0.3) |

The gain is seen (1.0 and 0.7); `risk_spent` takes 0.33 for every card spent, however cheap, as if an answer to one of them undid the others.

## The only land given to Mox Diamond (28 December)

| Decision | Position | Better | Worse |
|---|---|---|---|
| `pg-nj-RogSi-gf-fresh-01`, row 13 | first turn, nothing in play; hand: An Offer You Can't Refuse, Arid Mesa, Brain Freeze, Flusterstorm, Lotus Petal, Mox Diamond, Tainted Pact | Arid Mesa as the land, Rograkh, Lotus Petal; Mox Diamond waits for a second land (so the old pilot, which won on turn 7) | Mox Diamond for Arid Mesa, Lotus Petal, Rograkh: no land in play and none in hand (won on turn 10) |
