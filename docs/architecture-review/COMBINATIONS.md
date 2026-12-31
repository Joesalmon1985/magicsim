# How combinations get into the pilot

Four stages, kept apart on purpose. Being on one says nothing about the next.

| Stage | Where | What it means |
|---|---|---|
| Described | `data/combos/base.json` (from Commander Spellbook and our own lists), `present.json` per deck | Somebody says these cards combine. The pilot does not play by it. |
| Proven in the model | `data/combos/verified.json`, `scripts/combo_proof.py` | `tactics/endless.py` found a turn of the loop in our own rules model which can be repeated, gives the same each time and leaves nothing worse. The same search with a card missing must not find it. |
| Known to the planner | `data/combos/recipes.json` | Either a machine-made recipe (`decks/made.py`), which tutors, protection and `riches` use like a hand-written one, and every proven loop, which `tactics/unwritten.py` looks for on the board as it is when its cards are at hand. |
| Played to its end in the model | `scripts/combo_forward.py` | The planner itself wins with it, made anew after every play, as one opponent after the other dies. |
| Confirmed by XMage | `"engine"` in `verified.json`, `scripts/combo_engine.py` | It was played in the real engine and the pilot won. |

## From an engine to a win

`decks/outlets.py` tells by what a card does whether it can end a game with a loop: something a loop does again and again (a creature dies or
enters, something is sacrificed, a spell is cast) hurts an opponent, or the card hurts for a price a loop pays. When a loop is found that ends
nothing by itself, `tactics/unwritten.py` pays for such a card with the loop's mana, looks for the loop again with the card on the board, and
plays it until the last opponent is dead; when the one it aims at dies, it looks again for the next. Loop and outlet together are valued like a
combination that ends the game, so tutors and keeping hands work towards both. The older `riches.py` still does this for the finishes that the
six decks name themselves.

`unread` in `verified.json` means that a card of it is not fully read by our card reader, so nothing was claimed. `no` means that all cards are
read and no loop was found: either the model lacks something (known: new targets for copied spells, and choices of a trigger that a token
copy sets off when it enters), or the description needs a board we did not lay out.

What is not done: a loop that only gives tokens, cards or casts is played for tokens but has no plan for the next turn yet; the lists are never
changed; combinations above a deck's bracket are flagged in `docs/pool/COMBOS.md` only.

After a change of the card reader or the model: `scripts/combo_proof.py --jobs 4`, then `scripts/combo_competence.py --md`. The proof names
what was proven before and is no longer.
