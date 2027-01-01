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

## As of 1 January, 15:00 (cards read for build d-12)

Of 1,837 combinations described for 203 decks the model proves 228 that loop, 28 that run through and 5 that win; 409 do not close in it, 515 have a card that is not read in full. By
deck and combination: 549 recognised, 166 executed in the model, 116 also fetched, 74 turned into a win; 53 decks carry out at least one. Nothing proven before was lost. The newly proven ones have
not been played in XMage yet.

## What XMage confirmed (run e9, 31 December, pilot 6c7c64a0)

69 proven combinations were played by the pilot in the real engine: **54 won**, 7 were turned at least eight times without a win, 8 did neither.
What is known of the 15:

- Kinnan with Basalt Monolith and Gravecrawler with Phyrexian Altar were set up wrongly (a card named "the pieces" in hand; no other Zombie in play). Mended in the script.
- Underworld Breach with Burning Inquiry takes three cards of our own library for three of theirs: it goes round but wins nothing by itself. Such a loop no longer
  counts as one that ends the game (`scripts/combo_proof.py`).
- The others (Altar of Dementia and Grinding Station with Teshar, Ultron's with Glaring Fleshraker, Mirran Spy with Emry) are played again with the present pilot: `scripts/combo_engine.py --label e10 --again`.

### After the repairs (1 January)

Run e10 added 20 wins: of the 94 different combinations tried so far **74 won** in XMage, 5 turned without a win and 15 did neither. Looking at why the rest failed showed four
general faults of the pilot, all repaired in 2cfe8d2d (build d-6):

1. a plan was dropped whenever a trigger of our own came up that it had not foreseen (151 of 228 broken plans in 236 recorded seats of tr-w01d4);
2. a permanent was to pay for its own ability (Basalt Monolith's untap), which the engine does not allow: it tapped lands instead;
3. a creature that was given up and cast again counted as worse than before, so that a loop was not seen to close; and tokens that are alike hid the card to give up;
4. the card that ends the game with the loop could be given up to the loop.

Three more were faults of the test set-up: no other creature on the board where the proof had one, a card in play that the proof casts, a card the deck does not hold.

**1 January, runs e11 and e12 (build d-7):** of the 102 different combinations tried so far **87 won** in XMage, 4 turned without a win and 11 did neither. Ten are new
since build d-6, among them both of Ultron's and Breya's, whose last card was in hand. Two faults that the rest showed are repaired after d-7: leave that an *ability* gives
(Emry, Ranger-Captain of Eos, Time Sieve, Teferi) was forgotten as soon as it resolved, and a loop was known to a deck only with the first card named for each place (Blood Artist, not Syr Konrad).
Several of those that did not win give mana or tokens without an end of their own: there a win is not to be expected.

**1 January, run e13 (after those repairs, and two more: a spare creature begins a loop, many lands no longer hide one):** of 127 combinations tried **97 won** in XMage, 4 turned and 26 did
neither. Of those that end a game by themselves one is left (Teshar + Lion's Eye Diamond, whose outlet needs something to give up). The others give mana, cards or creatures in decks where
nothing at hand ends the game with them, or need a fuller board than the test lays out (Sanctum Weaver, Circle of Dreams Druid); an Aura used to be laid out with nothing to enchant.
