# Native pilot E: results

What has been **built** and what has been **shown to help** are kept apart here. A win is a game that XMage itself ended; a win the pilot only
announced does not count. Games that ran out of time are counted as not won and are listed.

## The versions

See `FROZEN.md`. E-1 is the first frozen version, E-2 has the repairs after round 1, E-3 those after the unfinished Kinnan games.

## Against XMage's own AI at its highest setting (`mad:10`)

One E against three. Six cEDH decks, four games with each, every seat. E thinks a counted number of moves (`pilot.rate=25`, skill 8); in round 1 its
games used 1 to 4 minutes of thinking in all, XMage's AI 20 to 40 minutes a player. An equal share would be 25 %.

| Version | Deals | Won | Of these unfinished | Own turn of the win | By deck |
| --- | --- | --- | --- | --- | --- |
| E-1 | 1778 (development) | 12 of 24 (50 %) | 4 | 4, 4, 7, 7, 7, 7, 8, 8, 9, 9, 10, 11 | Rograkh/Thrasios 4/4, Blue Farm 3/4, Sisay 3/4, Hashaton 2/4, Kinnan 0/4, RogSi 0/4 |

All four unfinished games reached the limit of 75 minutes, nearly all of it used by XMage's AI. In two of them E had just made endless mana as Kinnan.

## Against the specialists (real server, the same deals for each)

One seat is played by the deck's specialist (s), by E (e) or by pilot D (d); the other three are always specialists.

| Version | Deals | Matched tables | s | e | d |
| --- | --- | --- | --- | --- | --- |
| E-1 | 1780 (development) | 22 | 4 | 3 | 3 |
| E-2 | 1780 (the same) | 22 | 4 | 4 | 3 |

Level with both. This is **not** evidence that E is better than a specialist or than D. E tends to win later.

## Is what it says true?

Checked with `calibrate.py`: the chance to win the race that E states at the start of each of its turns, against the outcome.

| Said | Against XMage's AI (E-1) | Against specialists (E-1, E-2) |
| --- | --- | --- |
| 75-90 % | 64 % | 28 % |
| 90-100 % | 83 % | 17 % |

E took good opponents to be half as fast as they are. Since E-3 it assumes that an opponent wins twice as fast as its table shows, and
is less sure of the race. Fitted on the development deals only; the log loss against specialists falls from 1.25 to 0.73, in games against itself from 0.76 to 0.58.
Against XMage's AI, which is slow, the same change fits slightly worse (0.80 to 0.84).

## What the games showed

| Cause | Kind | Where seen | Now |
| --- | --- | --- | --- |
| A certain win announced while answering, and everything paid for it | search | 1778-003 | repaired, position `answered-consult` |
| Its own winning spell countered after an opponent's answer | search | 1778-009 | repaired, position `answered-consult` |
| Shortened card effects, because the engine treats computer players differently | rules simulation | Ad Nauseam, Lim-Dul's Vault | repaired |
| Endless mana kept and not spent: any purchase lost the bonus for having plenty | search | 1778-013, 1778-015 | repaired: the same turn now ends with the library on the table, though not yet in a win |
| Thinking rationed in the middle of a winning turn | computational limit | lab table 09 | repaired, position `kinnan-finale` |
| A card that pays for itself cast after a look at unknown cards, and then no longer payable | execution | lab table 09 | repaired, position `kinnan-finale` |
| Unseen cards counted as nothing towards the plan, so large draws were undervalued | evaluation | 1778-005 | changed, effect on games not measured yet |
| Opponents thought slower than they are | opponent model | all lab losses | changed, effect on games not measured yet |
