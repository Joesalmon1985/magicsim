# The deck pool and its baseline comparison

162 decks: 31 B2, 36 B3, 36 B4, 27 B5, 32 cEDH. The lists are the owner's files, copied without a change by `scripts/battle_box_import.py`;
the six cEDH decks of the training rounds keep the lab's own files, which hold the same cards. `data/pool/decks.json` describes them
([DECKS.md](DECKS.md)), `data/pool/combos.toml` the known combinations, `data/pool/notes.toml` what the owner said a deck should do.

Three decks are not played, since the lab's engine refuses a card: B4 Yarok and B4 Maelstrom Wanderer (Sylvan Primordial), B3 Y'shtola
(Decorum Dissertation). That leaves 159.

## Who can play what

| Version | The six decks | The other 153 |
|---|---|---|
| A, the original pilots | a pilot for each deck | **no deck pilot.** The lab's general pilot GCA-001 stands in, with the pool's card catalogue; it is another program and is named as such |
| B, new pilots before the repairs (`v11-a`) | recipes for each | **no recipes.** The general part of the pilot plays from the cards; most cards of these decks are not described to it |
| C, new pilots after the repairs (`v11-c`) | as B | as B |
| D, in development | as C | being built: a wider card reader and plans made from the list |

A lost game of B or C with one of the 153 decks is therefore first of all missing support, and is counted apart from the six.

## The comparison

Layout `wide` of `scripts/train_round.py` (`scripts/wide_layout.py`). One deal for each playable deck in each pass. A deal, that is cards, seats, the other
three decks and their pilots, is played once by each version, and only the focal pilot differs. Opponents are of the same bracket; at every third table two of
them are of the next one. cEDH never meets B4. Limits are the same for all: 60 minutes a game, 20 without a new turn, and 120 turns of all
players together in B2 and B3, 100 in B4, 60 above. Seed 1766 is for development; seed 1767 is held out for judging later versions.
