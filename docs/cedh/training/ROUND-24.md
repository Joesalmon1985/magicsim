# Round 24 (27 December 2026)

State at 22:55: played and reviewed; repairs on `wip/arch-mig` still under way, **not in main**.

- 96 games, 95 finished. Interactive games: mean winning round 5.02 (round 23: 4.83); certain wins missed 8 (6); broken promises 11 (9).
- Review: 156 tactical findings (round 23: 191). 45 have the same cause as an entry closed before, 59 are its kin, 13 were open, 38 are new, 1 is unsure. Distinct returning entries: 78 (53).
- 55 closures of round 23 were checked again: 36 hold, 14 were too narrow, 5 repaired nothing. 19 entries are open again.
- Repairs: the lines of every repair agent are in `round-24/R24-DONE-*.jsonl`. A verdict "repaired" there is the repairer's word, not yet the register's: an entry closes only with a test that fails without the repair.
- A replay of the round at c1beaa06 changed 938 of 129,130 answers. Four findings called repaired still get the recorded answer (9, 31, 52, 114) and are being worked on again.
- Full suite at c0051023: 7596 passed, 8 failed, 5 errors. All of them come from this round's repairs and are being repaired.
- Tournament 1 (`round-24/TOURNAMENT-1.md`, main dbbcc737 against v9-base): 21 wins against 19 in 60 pairs, not decided.

Before round 25: these tests green, the replay again on the final commit, the forced tactics, and speed against main.
