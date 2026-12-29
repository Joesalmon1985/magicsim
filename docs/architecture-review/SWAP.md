# The swap test: where in a game do the new pilots fall behind?

Written on 29 December 2026 before any game of it. No pilot is changed.

**Question.** In round A the new pilots won 14 four-player games and the old ones 34, and began a turn ready to win half as often. Is that decided by the opening or by what comes after?

**The test.** Two pilots share a seat (`commander_lab/players/relay.py`). One plays the mulligan and everything up to the end of the turn before the seat's own turn 3; the other plays from there.
At each table two seats are **old then new** and two **new then old**; each deal is played again with the pairs exchanged. Turn 3 is where the old pilots first pulled ahead in round A (ready to win 13 against 4).
The pilot to come watches every prompt from the start and is not asked, so it knows the table and holds no plan the game did not follow. Both kinds are treated alike.
What the handover itself costs is measured beforehand on recorded games: a pilot takes over from its own kind, and its answers are held against those of the one that played on.

**Games.** 96, four at once: the 24 interactive deals of round A and 24 unseen ones on the same pods (seed 1748, run tr-s01). All are played and all are counted; the number is not changed after a look at results.

**How it will be read.** Main figure: wins of "old then new" against "new then old".

| "new then old" wins | reading |
|---|---|
| 60 or more of 96 | what comes after the opening decides: the later play of the new pilots is the weak part |
| 36 or fewer | the opening decides: mulligans and the first two turns of the new pilots are the weak part |
| 37 to 59 | no clear answer from wins: both, or neither alone |

By chance alone, two equal kinds fall outside 37 to 59 in about 2 rounds of 100 (standard error 4.9 wins). If the whole gap of round A lay on one side, about 68 (or 28) would be expected.
Second figures, which decide nothing by themselves: seats that ever began a turn ready to win (the measure of round A), attempts to win, wins per deck, the known and the unseen deals apart.

# Second part: the same deals with one kind of pilot at the whole table

Asked for by the owner before the swap test was played. The 48 deals of the swap test, each once with four new pilots and once with four old ones: 96 games (run tr-s02, layout mono96, the same seed).
A game with all seats of one kind has no pairs to exchange, and games are reproducible, so a second copy would be the same game. Goldfish deals are not repeated: round A has each with both kinds.

It shows how each kind plays when left to itself, not which is stronger: every game has one winner whoever sits there. To compare: the turn the game is won, how, attempts and answers,
how soon each seat is ready to win, and above all **the first decision in the same position that the two kinds take differently**, seat by seat, with the reasons both gave.
Low-cost reviewers read these pairs of games by a fixed form; what they say is checked by sample before it is counted. Then the causes, with what is shown and what is guessed kept apart. No repair before the owner's decision.
