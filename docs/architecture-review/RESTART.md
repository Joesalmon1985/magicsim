# Restart here (30 December 2026, evening)

**In force:** the briefs `docs/briefs/planning-engine-v12b.md` and `docs/briefs/planning-refinements-30dec.md`; the gates in `v12/PREMORTEM.md`. One branch only: `arch-review`, checkout `CommanderAILab-v11`. Only lower-model subagents. No new decks, no training, no change to the playable copy or to main without the owner's word. Free disk space is watched and redundant files go as the work goes on.

## Where we are
| Step | State |
|---|---|
| Round A, swap test | done: new pilots 14 of 48; they lose after the opening (`SWAP-RESULT.md`) |
| Root cause analysis | running, one failure at a time: `rca/README.md` (latest sections last) |
| Handovers of old positions to new pilots | winning turn itself: gate G2 passed. One turn before: tr-s10, 27 of 60 against 25, within chance. Two turns before: not played again yet |
| Repairs since tr-s10 | opponents' bans, creatures that came back as enchantments, claimed wins proven, taxes, full hands, the seven cards to keep, Silas Renn |
| tr-s11 | 26 of the tr-s10 cells (Sisay, Kinnan, one Hashaton) with the repairs up to the tax rule, to prove them in XMage |
| Gate G3 | **not played**: 96 games on 48 unseen deals, new against old, at least 40 of 100 wins or stop and ask the owner |

## Next, in this order
1. Read tr-s11 against tr-s10 cell by cell; play the RogSi, Hashaton, Blue Farm and RogThras cells with the repairs for full hands.
2. Handovers two turns before the win: does the pilot prepare, and value preparation?
3. The largest gaps of the coverage matrix, by how often they cost games.
4. Fresh handover positions, not read by anybody before: all of tr-s01, tr-s03 and tr-r25 are development data now.
5. The whole suite (`scripts/run_tests.py -n 6`), then G3: `scripts/train_round.py --round tr-s07 --seed 1749 --number 107 --layout table96 --max-games 4`.
6. `REVIEW.md` with the recommendation: keep the old pilots, go on with the new ones, or neither.

## How
Games are played from `CommanderAILab-rounds` (branch `wip/v11-swap`, moved forward to `arch-review` by fast-forward only, clean while games run). Nobody runs `scripts/setup.ps1`.
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 COMMANDER_LAB_DETERMINISTIC=1
../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-sNN --seed 1748 --number 1NN --layout late --seen-from tr-r25,tr-s03 --rest v11-a --only <cells> --max-games 4
```
Console output goes to `../CommanderAILab-v11/runs/<run>-console.txt`. Handovers deal nothing new and share seed 1748. Pilot tests: one pytest process per file of `tests/pilot` and `tests/laws`, and `tests/test_reference_freeze.py`; `scripts/run_tests.py` always runs everything.
Raw logs that must stay: tr-r21 to tr-r25, tr-v9, tr-s01 to tr-s11, and all games of the owner.
