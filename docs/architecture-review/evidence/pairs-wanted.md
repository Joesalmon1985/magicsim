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
