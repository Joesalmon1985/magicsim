# 9. The laws as a measure: do errors return?

28 December 2026. Tools and cases: tests/laws (see its README). Records: all own decisions of rounds 23 and 24, 245,010 rows.
The new pilot is the tree of midday, work in progress; it was asked the first 40 decisions of each turn (116,318), since a few
endless turns hold two thirds of all rows.

## Do repaired errors return?

A repaired failure "returns" if the law that states it is broken anywhere in round 24, by the old pilot as it played.
Of 342 repaired tactical and interface failures, 32 are stated by a law that can be checked on any decision.
**For 10 of these 32 the law was broken again**: F-001, F-015, F-016, F-092, F-093, F-132, F-152, F-159, F-225, F-273. F-042 and
F-055 were never put to the test. The other 310 are not measured.

| Family | Stated | Again | Family | Stated | Again |
|---|---|---|---|---|---|
| payment-without-waste | 1 | 1 | a-play-does-something | 4 | 0 |
| lasting-before-one-shot | 2 | 2 | life-and-library-are-counted | 4 | 0 |
| payment-leaves-later-steps | 1 | 1 | payment-possible | 3 | 0 |
| payment-leaves-the-answer | 2 | 2 | board-as-it-is | 2 | 0 |
| not-into-what-punishes | 3 | 3 | an-answer-can-do-it, stack-is-read-whole | 3 | 0 |
| one-object-by-id | 1 | 1 | endless-engine-is-used | 2 | 0 |
| locks, top-card | 2 | not tested | a-burst-has-a-use, undone-is-not-repeated | 2 | 0 |

Payments and plays into a punishing permanent returned; what one guard can forbid stayed repaired.

## Laws broken, per 10,000 decisions they speak to

| Family | Old: applies | broken | rate | New: applies | broken | rate |
|---|---|---|---|---|---|---|
| payment-possible | 22,779 | 0 | 0 | 3,391 | 0 | 0 |
| payment-without-waste | 2,482 | 24 | 97 | 620 | 0 | 0 |
| lasting-before-one-shot | 2,482 | 16 | 64 | 1,436 | 0 | 0 |
| payment-leaves-later-steps | 1,351 | 12 | 89 | 172 | 0 | 0 |
| payment-leaves-the-answer | 551 | 5 | 91 | 302 | 1 | 33 |
| life-and-library-are-counted | 1,206 | 0 | 0 | 815 | 2 | 25 |
| board-as-it-is | 4,200 | 0 | 0 | 2,800 | 0 | 0 |
| a-play-does-something | 989 | 0 | 0 | 289 | 2 | 69 |
| not-into-what-punishes | 605 | 5 | 83 | 402 | 2 | 50 |
| an-answer-can-do-it | 772 | 0 | 0 | 656 | 0 | 0 |
| one-object-by-id | 224 | 1 | 45 | 138 | 41 | 2,971 |
| card-is-known (free draw refused) | 494 | 156 | 3,158 | 326 | 0 | 0 |
| endless-engine-is-used | 6,805 | 0 | 0 | 317 | 51 | 1,609 |
| attack-for-a-gain | 470 | 6 | 128 | 456 | 0 | 0 |
| plan-keeps-its-turn (burst dropped) | 103 | 1 | 97 | 52 | 6 | 1,154 |
| order-loses-nothing (land unplayed) | 14 | 2 | 1,429 | 12 | 0 | 0 |

Read by hand: about ten places a family, all where fewer exist. A last reading removed five false alarms of the endless law: the
turn went on to a deadly attack. Count games, not rows: 130 of the 156 refused draws are one game. The new pilot was asked
in the middle of lines it did not begin, so its high rates are errors on these positions, not a rate in its own games.
It was also asked without what the seat had seen earlier in the game. That changes nothing in substance: asked again with it, commit
6101239e answers 73 of 79,912 decisions otherwise (12 a turn), breaks the same laws, and holds seven more certain wins and none fewer.

## Cases (pass of asked, before two cases were withdrawn)

| | Witnesses | Pairs | Neutral | Telling |
|---|---|---|---|---|
| Old, open | 206 of 223 | 63 of 66 | 424 of 451 | 107 of 107 |
| New, open | 156 of 206 | 50 of 66 | 324 of 426 | 92 of 105 |
| Old, held back | 76 of 85 | 18 of 20 | 308 of 352 | 81 of 81 |
| New, held back | 52 of 74 | 15 of 19 | 255 of 329 | 71 of 79 |

Made variations stay a weak test even when deeper: a right answer turned wrong 6 times for the old pilot and 2 for the new one.
The recorded positions are the better test, and the gate uses them.

## Not testable offline

`engine-tells-all`, `model-of-a-step` and `one-rule-everywhere` are not about one decision. `public-knowledge-is-kept`,
`holds-are-priced`, `threat-is-read` and `gifts-are-priced` have no recorded position with one sound answer.
