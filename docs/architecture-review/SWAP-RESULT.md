# Swap test: result (29 December 2026)

Run tr-s01, seed 1748, code 7043281e, no crash. Rule fixed beforehand in `SWAP.md` (`wip/v11-swap`): 60 or more of 96 for "new then old" means that what comes after the opening decides.

| 95 of 96 games | wins |
|---|---|
| new pilot opens, old plays from own turn 3 | **63** |
| old pilot opens, new plays from own turn 3 | **32** |

**The later play of the new pilots is the weak part.** The game without a result (ia-fresh-19-b) cannot change that: 63 is past the mark already. About 68 was expected if the whole gap of round A lay there, so most of it does.
This says where, not why. The opening of the new pilots is not shown to be good, only that it is not where the games are lost.

- Without the 4 games in which nobody reached a third turn: 62 against 29.
- Known deals 27 against 21, unseen deals 36 against 11. The unseen ones carry most of the difference; why is not looked into.
- By deck, new-then-old against old-then-new: Sisay 16 to 6, Kinnan 13 to 6, RogThras 10 to 2, Hashaton 8 to 4, RogSi 9 to 6, Blue Farm 7 to 8. Too few for a verdict on one deck.
- Deals won both times by the same kind: 20 against 5; split 22; the rest lack a game.
- Not yet done: readiness, attempts to win. Count again with `v12/scripts/swap_result.py <runs folder>`.

For the V12 roadmap this keeps the order as written (section 6, "What the swap test changes"): faults, then distance, then the sequence of plays by turn. It fits the idea that later turns are not planned; it does not prove it.

30 December: ia-fresh-11-a finished (an old-then-new seat won). ia-fresh-19-b ran into the limit of 30 minutes: an old pilot on its own turn 7 repeated a loop of returning permanents that led nowhere. It counts for nobody.
