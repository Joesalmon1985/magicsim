# 6. The prototype: what was built and what it showed

28 December 2026, branch `arch-review`, `commander_lab/pilot/`. **No game has been played in XMage yet.** What is proved is proved on recorded positions, at a small simulated desk (`tests/pilot/desk.py`) and on recorded prompts.

## The gate

| Asked | Result |
|---|---|
| Dark Ritual, Diabolic Intent, Ad Nauseam as one plan | yes: one planning, three exact payments (`p25:0`; `BLACK,p28`; `BLACK,BLACK,p29`), no unplanned prompt, no broken plan |
| Chord of Calling X=2 with convoke and the Signet | yes: the payment names what pays the Signet's {1} (`COLORLESS,COLORLESS,p21,COLORLESS,convoke:p6:G`) |
| A refused play is never sent twice | yes, by test, with and without receipts |
| The model equals the recorded next position, 99% | **RogSi 97.7%** (1,564 of 1,601; 64 seats), **not met**. Kinnan 99.6% (5,319 of 5,342; 30 seats) |

The desk takes payments apart independently of the pilot, but what a spell *does* it takes from the pilot's own model. So the desk proves payments and planning, not card effects. For those there is only the comparison with records.

Left out of the percentage: about 330 RogSi resolutions where the model stops on purpose (Necropotence's trigger 215, Orcish Bowmasters 47, draws 34), and 52 plays the model did not find.

**The variations**

| Variation | What happens |
|---|---|
| A source less | Ad Nauseam is never tried. Whether Intent is cast for next turn is left to the draw: the two choices lie within the band of taste |
| Rule of Law in play | at most one spell, the big plan is not begun |
| Ad Nauseam in hand | Ritual, Ad Nauseam; the commander is kept |
| Sacrifice missing | Rograkh first, then Intent, Ad Nauseam |
| Force of Will known in an opponent's hand | it does not go off |

A first version always cast Intent in the first variation. After the weights moved to one file it no longer did. I could have restored it by raising one weight; I changed the test instead, since this is judgement and not a law.

## Speed

Milliseconds per decision, offline over recorded prompts. The new pilot's times on the two slices are the best of three passes, the old pilot's come from one pass. Its five games were timed while other jobs ran, so those numbers are somewhat too high.

| | New: mean / median / p99 / max | Old: mean / median / p99 / max |
|---|---|---|
| RogSi, 5 games, 2,382 prompts | 1.6 / 0.9 / 14 / 148 | 529 / 31 / 15,782 / 52,235 |
| RogSi rows 48 to 53 | 20 / 0.8 / 113 / 113 | 3,276 / 4,009 / 10,450 / 10,450 |
| Kinnan rows 63 to 75 | 26 / 17 / 131 / 131 | 94 / 32 / 578 / 578 |

The old pilot also does work the new one does not do yet (blocking, instant-speed play in other turns), so not all of the difference is better design.

Weak spot: a recorded Kinnan game in which the old pilot draws its deck with Thrasios. With 40 cards in hand the new pilot needs about 200 ms per prompt, up to 560.

## Size

About 5,900 lines, of which 1,900 are cards and their vocabulary. Tests: about 1,050 lines, 727 tests, 9 seconds. `agents/csi` has 66,900 lines for six decks; the new pilot has recipes for two.

## A repaired error stays repaired (DESIGN 9a)

- The value of a position and the worth of a plan are plain weighted sums of named features. All their weights stand in `weights.toml`. **None is fitted; all are first guesses.**
- `tactics.plans(state, deck, refused)` is a pure call. Goldfish and full table differ only in the State.
- `tests/pilot/test_laws.py` asks laws on made positions. It found a real error at once: with the same cards listed in another order the pilot chose a worse way to the same draw. Things are now put in one fixed order before thinking.
- No held-back variations exist yet.

Numbers that are still outside the file: the guidance of the search (`planner._left`, order only), the choice of what to give up in `tactics/small.py`, and the band of taste in `choose.py`. The second is judgement and should move.

## Where the design was wrong or too narrow

- `wire/` cannot turn an Action into an answer if it imports nothing; `execute/send.py` does it.
- Letting something resolve must be a step of the plan. Storm and triggers are objects on the stack.
- `tactics/` must read `decks/`: recipes are its input. `learn/` is plain data written by `execute/`.
- A refused play is blocked for the turn, not only in the same position.
- A plan is not repaired; any difference leads to a new one.
- The engine may not offer what the model allows. Then another play is chosen; at first the pilot passed.

## What is weak

- Strict answers and receipts are tested only at the desk.
- Unplanned prompts are 3% on RogSi's records and more for decks without recipes (Sisay 28%). The gate of 1% can only be measured in own games.
- No blocking, simple attacks, answers only to spells and not to abilities.
- Endless mana has no use yet beyond a recipe's own piece: Kinnan's dig is missing.
- The chance that an opponent can answer (5% or 15% for each unknown card) and the chance to win for each card drawn (3.5%) are guesses.

## Next

1. Play the two slices and one goldfish game over the bridge; compare every step.
2. Triggers of Necropotence and Bowmasters, then the model check again: 99% before more decks.
3. Kinnan's dig, recipes of the other four decks.
4. First recorded pairs, and a fit of the weights, before mixed tables.

# 28 December, evening: in the real engine

19 goldfish games over the bridge at 4226b68f (runs `pg-nk-*`): RogSi on twelve deals of round 24, Kinnan on seven, three passive opponents. The old pilots' games are on the same deals (`pg-ob-*`), with their own opening hands.

## The gate again

| Gate | Asked | Found | Met |
|---|---|---|---|
| Model, own games | 99% of steps as foreseen | 99.6% of 4,673; 18 differ; besides 46 steps (1.0%) end where the model stops | yes |
| Model, recorded games of round 24 | 99% | Kinnan 99.2% of 8,434; RogSi **98.4%** of 2,169 | **RogSi no** |
| Prompts | under 1% unplanned | 0.33% of 7,821, besides 189 times "one more card?" | yes |
| Speed, all prompts of a game | median < 10 ms, 99% < 0.5 s, none > 3 s | median 1.7 ms, 99% **725 ms**, max **6.2 s** (3 prompts above 3 s) | **no** |
| Speed, own plans in a main phase alone | (not in the gate) | median 2.6 ms, 90% 528 ms, 99% 1.8 s, max 6.2 s, of 1,233 | - |
| Pilot's time per game | a tenth of the old | 10.2 s against 79.0 s: an eighth | **not quite** |
| Wins called certain | all won | 16 of 16 | yes |

Left out of the recorded check: Kinnan 157 times cards from the top of the library, 93 plays the check could not find again, a few others; RogSi 38 plays not found, 32 stops (random discards 8, big draws 6, new hands 6, top cards 3, others 9), 6 others.
Of RogSi's 34 differences most look like a free choice of the record that the check does not hand to the model: which source with a price paid, the name for a Consultation or a Pact, a commander left in the graveyard, flashback read as escape. That is a reading of the list, not something tested.
For some hours the check showed 90.8% and 94.4%: the script counted drawn cards twice (87944154).

What stays unplanned: a card to choose (11), whom to aim at (8), "you may" (6), paying to enter (1).

The slowest ten: hands of 8 to 41 cards on boards of 4 to 44 permanents, always at a decision for "a good turn" or for waiting.

## Strength

A gate of known errors says nothing about strength, so this stands beside it. Nineteen deals show only big changes.

| | Won, new | Won, old pilots |
|---|---|---|
| RogSi, 12 deals | 9 | 12 |
| Kinnan, 7 deals | 7 | 7 |

Turns, new minus old, over the 16 deals won by both: +0.88 (standard error 1.02). Against the new pilot of 16c9b009, 14 deals won by both: -0.21 (standard error 0.26).

Turn of the win, new / old: RogSi 01 none/7, 02 5/2, 03 11/10, 04 7/7, 05 5/3, 06 4/3, 08 12/5, 09 none/6, 10 none/6, 12 2/14, 13 10/4, 16 10/8. Kinnan 01 3/3, 02 5/4, 06 3/5, 07 8/7, 09 4/3, 14 4/3, 17 6/4.
**RogSi loses three deals the old one won**, and the mean leaves those three out; one deal (12, twelve turns faster) carries much of it.

## Causes, by place

- Search: a piece that wins counted as done when it lay in the graveyard beside an empty library. RogSi 01 had a certain win for two turns and waited. Repaired, not landed when this was written.
- Search: mana of a land that is about to be sacrificed was never used. Same state.
- Search, open: with ten times the positions it sees a certain win one turn earlier on three more deals (06, 08, 16).
- Link: a price asked while something resolves was paid with what the bridge chose, 2 life from an Ancient Tomb three times in RogSi 09. Same state as the first.
- Card description, open: the engine writes "Lim-Dul's Vault", the table "Lim-Dûl's Vault". In play the card was unknown and its description never applied. The tests used the table's spelling and so could not show it.
- Value: only floating mana counted for cards still to come, so a source tapped for nothing looked like a gain. Repaired in 4226b68f.
- Opening hands: hands without a source of colour are kept or sent back as before (RogSi 08). That rule is the owner's to change.
- RogSi 09 and 10: no certain win was found in either, not with ten times the positions. In 09 a win hung on a discard at random (in `wishes.md`).

## Corrections to commit messages

- 44bd5034 says three tests failed at 295eb2bf. They did not.
- a1ba11eb was committed with a failing test; c7fc7a1a repaired it.
- cfa6dbe4 names Stonework Packbeast, but another commit had repaired that before; this one adds sources that tap another permanent.
