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

## D on the same deals (d-3, 31 December)

`python scripts/wide_report.py tr-w01 tr-w01r tr-w01d --versions ABCD`

**D wins 48 of 159, A 28, B 20, C 25.** Where only one of A and D won, D did 34 times and A 14 times. The gain is in B2, B3 and cEDH; in B4 and B5
nothing is shown. **This is no proof yet:** these are development deals, and D was repaired by what was found in games of these deals. Whether it holds is
for the held-out deals (seed 1767) to say. Two of D's games ended by a crash of its own, repaired since (867ea68f); both count as lost.

159 of 159 deals finished by all of A, B, C, D. One seat in four wins a quarter of the games if all play alike.

| bracket of the focal deck | deals | A wins | B wins | C wins | D wins |
| --- | --- | --- | --- | --- | --- |
| B2 | 31 | 3 of 31 (10 %), likely 3 to 25 % | 2 of 31 (6 %), likely 2 to 21 % | 2 of 31 (6 %), likely 2 to 21 % | 8 of 31 (26 %), likely 14 to 43 % |
| B3 | 35 | 6 of 35 (17 %), likely 8 to 33 % | 3 of 35 (9 %), likely 3 to 22 % | 5 of 35 (14 %), likely 6 to 29 % | 11 of 35 (31 %), likely 19 to 48 % |
| B4 | 34 | 7 of 34 (21 %), likely 10 to 37 % | 3 of 34 (9 %), likely 3 to 23 % | 5 of 34 (15 %), likely 6 to 30 % | 7 of 34 (21 %), likely 10 to 37 % |
| B5 | 27 | 5 of 27 (19 %), likely 8 to 37 % | 7 of 27 (26 %), likely 13 to 45 % | 5 of 27 (19 %), likely 8 to 37 % | 6 of 27 (22 %), likely 11 to 41 % |
| cEDH | 32 | 7 of 32 (22 %), likely 11 to 39 % | 5 of 32 (16 %), likely 7 to 32 % | 8 of 32 (25 %), likely 13 to 42 % | 16 of 32 (50 %), likely 34 to 66 % |
| all | 159 | 28 of 159 (18 %), likely 12 to 24 % | 20 of 159 (13 %), likely 8 to 19 % | 25 of 159 (16 %), likely 11 to 22 % | 48 of 159 (30 %), likely 24 to 38 % |

| pair | only the first won | only the second won | chance of so much between equals |
| --- | --- | --- | --- |
| A and B | 21 | 13 | 0.23 |
| A and C | 17 | 14 | 0.72 |
| A and D | 14 | 34 | 0.01 |
| B and C | 8 | 13 | 0.38 |
| B and D | 8 | 36 | 0.00 |
| C and D | 9 | 32 | 0.00 |

| how the games ended | A | B | C | D |
| --- | --- | --- | --- | --- |
| draw_or_unknown | 3 | 3 | 3 | 1 |
| game_over | 150 | 153 | 149 | 155 |
| max_runtime | 1 | 0 | 4 | 0 |
| max_turns | 5 | 2 | 3 | 1 |
| seat_error | 0 | 1 | 0 | 2 |

| winner's seat, counted from the focal one | A | B | C | D |
| --- | --- | --- | --- | --- |
| the focal seat | 28 | 20 | 25 | 48 |
| next to play | 47 | 49 | 44 | 39 |
| opposite | 30 | 42 | 46 | 35 |
| played before it | 45 | 42 | 34 | 33 |
| no winner | 9 | 6 | 10 | 4 |

## The same deals once more with D as of build d-4 (tr-w01d4, 31 December, evening)

d-4 (92731b71) wins **52 of 159**; d-3 won 48. It won 11 deals that d-3 lost and lost 7 that d-3 won: no difference is shown between the two. Against the older
versions it stays far ahead (only D won 38, only A won 14). No game ended by a crash of its own.

| bracket | deals | A | B | C | D (d-4) | D (d-3) |
| --- | --- | --- | --- | --- | --- | --- |
| B2 | 31 | 3 | 2 | 2 | 9 | 8 |
| B3 | 35 | 6 | 3 | 5 | 8 | 11 |
| B4 | 34 | 7 | 3 | 5 | 8 | 7 |
| B5 | 27 | 5 | 7 | 5 | 11 | 6 |
| cEDH | 32 | 7 | 5 | 8 | 16 | 16 |
| all | 159 | 28 | 20 | 25 | 52 | 48 |

These are still development deals. The held-out deals (tr-w02, seed 1767, first pass of 159) are played since 21:28 by A, C and D = d-4, chosen before the first of
them was played. B is left out to save time. The second pass stays unplayed, for a later build.

## Held-out deals: A, C and D = d-4 (tr-w02, seed 1767, first pass, 31 December to 1 January)

159 deals that no version had been developed on, chosen and registered before the first game. All 477 games were played to some end; 15 of them had no winner: a limit, a draw
or a fault of the engine or bridge (A 3, C 8, D 4; two of C's were such faults), and count as not won.

| bracket | deals | A | C | D (d-4) |
| --- | --- | --- | --- | --- |
| B2 | 31 | 14 | 8 | 10 |
| B3 | 35 | 7 | 5 | 14 |
| B4 | 34 | 11 | 8 | 13 |
| B5 | 27 | 8 | 2 | 7 |
| cEDH | 32 | 4 | 7 | 9 |
| all | 159 | 44 (28 %, likely 21 to 35) | 30 (19 %, likely 14 to 26) | **53 (33 %, likely 26 to 41)** |

- **D is better than C**: only D won 34, only C won 11; chance between equals below 0.01.
- **D against A is not proven**: only D won 32, only A won 23; so much happens by chance about one time in four between equals. On the development deals the gap looked
  far larger (52 to 28), as it must: D was developed on them, and A won more on the new deals (44) than on the old (28). The held-out figure is the one to believe.
- C against A: 17 to 31 for A, chance 0.06.
- No bracket by itself has enough deals for a statement; A's lead in B2 (14 to 10) is not one either.

The second pass (159 deals) stays unplayed and is kept for a later generation. These games are not read for development.

## d-5 and d-5h on the development deals (tr-w01d5, 1 January; stopped after 161 of 318 games)

Stopped on purpose: a fault in every build so far (only the first listed target of a spell was weighed, `LOSSES.md`) makes the newer builds the ones to
play. The 81 deals that both played, which are the first 81 begun and no choice of ours:

| | wins | no winner |
|---|---|---|
| A (old pilots) | 9 of 79 | 12 |
| B (v11-a) | 7 of 79 | 9 |
| C (v11-c) | 8 of 79 | 13 |
| D (d-4) | 26 of 81 | 2 |
| E (d-5: more cards read) | 23 of 81 | 5 |
| H (d-5h: d-5 that looks two turns ahead) | 17 of 81 | 5 |

- Reading more cards did not win more games: only E 7, only d-4 10.
- Looking two turns ahead with the same thinking allowance wins no more games here either: only H 4, only E 10 (sign test about 0.18), and against d-4 8 to 17 (about 0.11). It is
  judged by the same valuation of positions, which did not know that we are being killed; it will be tried again with the new one (d-7w).
- E against A 17 to 4, against C 15 to 1.

## d-7 and d-7w on the development deals (tr-w01d7, 1 January)

| | wins | no winner |
|---|---|---|
| A (old pilots) | 25 of 157 | 20 |
| B (v11-a) | 18 of 157 | 17 |
| C (v11-c) | 23 of 157 | 20 |
| D (d-4) | 52 of 159 | 2 |
| **G (d-7: the repairs)** | **59 of 159** | 5 |
| W (d-7w: the repairs and the danger judgement) | 52 of 159 | 6 |

Matched deals, won by the one only and by the other only: G and A 39 to 7, G and C 38 to 4, G and d-4 22 to 15 (not proven, sign test 0.3), W and d-4 19 to 19, G and W 17 to 10 (not proven, 0.25).
A, B and C have no record for two of the deals. Eleven games had no winner: six reached the limit of 60 turns, two were draws, one the limit of an hour, and both games
of one deal ended in an engine error.

- The danger judgement does what it was made for: 81 of 128 removal spells cast against 57 of 127, 12 of 16 sweepers against 3 of 11 (the other players: 79 % and 65 %). It does not win
  more games. So unused removal went with losing and was not what lost the games.
- These are development deals: d-7 was repaired with the help of their lost games. Only held-out deals can tell how good it is.

## d-8 and d-8x on the development deals (tr-w01d8, 1 January; stopped after 162 of 318 games)

Stopped half way, after looking at the counts, because neither version gained anything and the next one was ready: read the numbers as "no gain seen", not as a finished comparison.

| first 81 deals | wins | no winner |
|---|---|---|
| A (old pilots) | 9 of 79 | 12 |
| B (v11-a) | 7 of 79 | 9 |
| C (v11-c) | 8 of 79 | 13 |
| D (d-4) | 26 of 81 | 2 |
| G (d-7) | 26 of 81 | 3 |
| W (d-7w) | 22 of 81 | 5 |
| J (d-8: commander damage, more loops, an opponent's things count a third) | 24 of 81 | 7 |
| K (d-8x: d-8 with power, bodies and danger weighing more) | 27 of 81 | 6 |

Matched deals, won by the one only and by the other only: J and G 9 to 11, K and d-4 12 to 11, K and W 12 to 7, K and J 9 to 6, J and A 19 to 6, K and A 22 to 5.

- Three sets of weights in a row (W, J, K) have not moved the number of wins. Turning the weights by hand is no longer where the wins are.
- What the plays themselves showed: about one play in some dozens goes otherwise than the model foresaw, because of unread card text or an answer given to the wrong question
  (`scripts/model_faults.py`, `docs/pool/LOSSES.md`). The next generation repairs those and reads 86 more commanders in full.

## d-9 on the development deals (tr-w01d9, 1 January)

All 159 deals were played; three games came to no regular end.

| 159 deals | wins | no winner |
|---|---|---|
| A (old pilots) | 25 of 157 | 20 |
| B (v11-a) | 18 of 157 | 17 |
| C (v11-c) | 23 of 157 | 20 |
| D (d-4) | 52 of 159 | 2 |
| W (d-7w) | 52 of 159 | 6 |
| G (d-7) | 59 of 159 | 5 |
| **L (d-9: repairs, 86 commanders read in full)** | **58 of 159** | 5 |

Matched deals, won by the one only and by the other only: L and A 43 to 11, L and B 43 to 4, L and C 39 to 5 (all p < 0.001); L and d-4 25 to 19 (not proven, 0.45),
L and G 14 to 15, L and W 12 to 6 (not proven, 0.24).

- Since d-4 the number of wins has stayed between a third and 37 %. Reading more cards and repairing single plays made the play more correct, but no gain in wins can be shown for it.
- With about 30 deals decided differently between two versions, a round of 159 shows only a difference of some 12 deals or more. Smaller gains need more deals or several versions together.
- How the 101 others ended: 78 with life at 0, 7 with an empty library, 5 by commander damage, 2 by poison, 9 otherwise or without a winner.
- The empty library is new: 7 of 159 against 3 (d-7) and 4 (d-4). In all but about one of them our own plays emptied it: "you may draw" was never declined, a hand that is far too full counted
  as worth more cards, and the danger was seen only in the last four turns. The next version repairs this.
- At turn 9 d-9 has more mana and power than its opponents (mana 10.0 to 5.4, power 21.7 to 7.5; first 91 deals). Lost games are behind already at turn 5 (5.5 mana and 6.0 cards in hand against
  7.1 and 4.4 in games won).

## d-11 and d-11h on the development deals (tr-w01d11, 1 January)

| 159 deals | wins | no winner |
|---|---|---|
| A (old pilots) | 25 of 157 | 20 |
| G (d-7) | 59 of 159 | 5 |
| L (d-9) | 58 of 159 | 5 |
| **N (d-11: the repairs from d-9's games, 80 more cards read)** | **67 of 159** | 5 |
| P (d-11h: the same, and the life of a strong opponent counts for more) | 62 of 159 | 4 |

Matched deals, won by the one only and by the other only: N and A 50 to 9, N and C 47 to 4 (both p < 0.001); N and d-4 31 to 16 (0.04), N and W 21 to 6 (0.006), N and L 14 to 5 (0.06),
N and G 21 to 13 (0.23); P and N 10 to 15 (0.42).

- N has the highest number so far. It was repaired with the help of these deals, and it is one of several versions compared, so the single p-values say less than they seem to: held-out deals decide.
- To attack the strongest opponent more often does not help as it was done here, though the records go with it. P stays out; the weights are set back (`their_hold = 0`), the feature stays.
- Five games of N still end with an empty library (L 7).

**Next, decided before it is played:** the held-out deals of seed 1767, N on all 318 and A on the 159 of the second pass (run tr-w02n).

## Held-out deals: d-11 against the old pilots (tr-w02 and tr-w02n, seed 1767, all 318 deals, 1 January)

| focal deck | deals | A (old pilots) | N (d-11) |
|---|---|---|---|
| B2 | 62 | 21 (34 %) | 22 (35 %) |
| B3 | 70 | 16 (23 %) | 29 (41 %) |
| B4 | 68 | 27 (40 %) | 27 (40 %) |
| B5 | 54 | 14 (26 %) | 18 (33 %) |
| cEDH | 64 | 15 (23 %) | 25 (39 %) |
| **all** | **318** | **93 (29 %, likely 25 to 34)** | **121 (38 %, likely 33 to 43)** |

Matched deals: 67 won by d-11 only, 39 by A only (p = 0.01). Against d-4, on the 159 deals of the first pass: 58 to 53, 20 and 15 alone (0.50): no gain shown since d-4.

- **d-11 is better than the old pilots on deals nobody has tuned on.** The gain is in B3 and cEDH; in B2 and B4 there is none.
- d-11 ended 11 games without a result: 5 at the turn limit, 3 at the time limit, 3 by a crash (Burnt Offering: the mana of what was sacrificed; repaired after d-12, with a test). A: 4 at the turn limit.
- 34 games first never began: a worker had used up its 500 seat ports after 125 engine starts (repaired, with a test). They were played afterwards with the same code.
- These deals are spent for judging later versions that learn from them; nothing has been tuned on them.
