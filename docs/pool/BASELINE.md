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

## Result of A, B and C on the 159 development deals (31 December)

`python scripts/wide_report.py tr-w01 tr-w01r`: the 21 deals spoiled by faults of the opponents' pilot (LOSSES.md) are counted as played again,
by all three alike. One seat in four wins a quarter of the games if all four play alike.

| bracket of the focal deck | deals | A wins | B wins | C wins |
| --- | --- | --- | --- | --- |
| B2 | 31 | 3 of 31 (10 %), likely 3 to 25 % | 2 of 31 (6 %), likely 2 to 21 % | 2 of 31 (6 %), likely 2 to 21 % |
| B3 | 35 | 6 of 35 (17 %), likely 8 to 33 % | 3 of 35 (9 %), likely 3 to 22 % | 5 of 35 (14 %), likely 6 to 29 % |
| B4 | 34 | 7 of 34 (21 %), likely 10 to 37 % | 3 of 34 (9 %), likely 3 to 23 % | 5 of 34 (15 %), likely 6 to 30 % |
| B5 | 27 | 5 of 27 (19 %), likely 8 to 37 % | 7 of 27 (26 %), likely 13 to 45 % | 5 of 27 (19 %), likely 8 to 37 % |
| cEDH | 32 | 7 of 32 (22 %), likely 11 to 39 % | 5 of 32 (16 %), likely 7 to 32 % | 8 of 32 (25 %), likely 13 to 42 % |
| all | 159 | 28 of 159 (18 %), likely 12 to 24 % | 20 of 159 (13 %), likely 8 to 19 % | 25 of 159 (16 %), likely 11 to 22 % |

| pair | only the first won | only the second won | chance of so much between equals |
| --- | --- | --- | --- |
| A and B | 21 | 13 | 0.23 |
| A and C | 17 | 14 | 0.72 |
| B and C | 8 | 13 | 0.38 |

**No version is shown to be better.** The pairs that only one of the two won are too few and too evenly spread. The new pilots have no recipes for
153 of these decks, and B and C hold the opponent-identity fault described in LOSSES.md, so this says what the frozen programs do and not what
the design can do. D (`d-3`) plays the same deals next; what counts is its result on the held-out deals of seed 1767.
