# Rounds of new against old (the owner's word, 28 December 2026)

At least two rounds of 96 games, split between the new and the old pilots, each playing the same seen and unseen deals. If they show that the new design can be improved for good, work goes on with the new pilots alone, until tactical and execution mistakes are gone.

## A round

48 deals, half on seen seeds and half on new ones; every deal is played twice, so 96 games.

| Part | Deals | Games | Tables |
|---|---|---|---|
| Goldfish | 24 (12 seen, 12 new), four per deck | 48 | one pilot against passive opponents: once new, once old |
| Interactive | 24 (12 seen, 12 new) | 48 | two new and two old pilots; the second game has the same deal with new and old exchanged |

So each pilot plays every seat, hand and library that the other plays, and at every table the two kinds meet. Four new against four old would not say who is better. Old pilots: tag `v11-round24-stop`, frozen: the old approach at its best, with the repairs of round 24 (not `v11-reference`, the version in main without them). So both kinds of pilot enter the rounds freshly repaired, and the same laws show whose repairs hold. Both on the same engine classes (eng26). Seeds 1761 to 1764 stay unused.

## What decides

1. **Do errors return?** Families broken in round A, repaired, and broken again in round B, for the new pilot; old pilot: 45 of 156 in round 24. Read by the laws on every decision, and by reviewers who know the families but not which are repaired.
2. Did repairs between the rounds break anything (gate `tests/laws/gate.py`; laws, pairs, changed decisions)?
3. Goldfish: winning turn on equal deals, per deck.
4. Interactive: wins of new and old seats on exchanged deals, with the noise beside them. 24 pairs of deals show only large differences.
5. Tactical and execution mistakes per game, both kinds of pilot, by the same reviewers.

Between the rounds repairs follow DESIGN 9a. A new pilot that still wins less but whose errors stay repaired counts as a yes to the question asked; one that wins more while errors return does not.
