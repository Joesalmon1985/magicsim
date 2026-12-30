# Restart here (30 December 2026, night)

**In force:** the briefs `docs/briefs/planning-engine-v12b.md` and `docs/briefs/planning-refinements-30dec.md`; the gates in `v12/PREMORTEM.md`. One branch only: `arch-review`, checkout `CommanderAILab-v11`. Only lower-model subagents. No new decks, no training, no change to the playable copy or to main without the owner's word. Free disk space is watched and redundant files go as the work goes on.

## Where we are
| Step | State |
|---|---|
| Round A, swap test | done: new pilots 14 of 48; they lose after the opening (`SWAP-RESULT.md`) |
| Root cause analysis | running, one failure at a time: `rca/README.md` (latest sections last) |
| Handovers of old positions to new pilots | winning turn itself: gate G2 passed. One turn before: tr-s10, 27 of 60 against 25, within chance. Two turns before: not played again yet |
| Repairs since tr-s10 | opponents' bans, creatures that came back as enchantments, claimed wins proven, taxes, full hands, the seven cards to keep, Silas Renn |
| tr-s11, tr-s12 | played: 17 of 26 against 15; 3 of 4 lost positions now won (`rca/README.md`) |
| **Matched comparison tr-f01** | **played, 61 sets, 183 games: old 16, new before the repairs 17, repaired 15. No improvement shown** (`three-way/README.md`) |
| Gate G3 | not played. After tr-f01 it makes no sense before the pilots develop better |

The pilots were frozen for tr-f01 as `v11-c` (1ee65f58). That is over: they may be changed again.

## Next, in this order
1. **Thinking time**: decisions of C of up to 1207 seconds, and one game lost by it. Measure the questions of `b2-27-Sisay-new-C`, `b1-08-Kinnan-mix-C` and `b3-54-Kinnan-new-C` first; then a limit that holds in every search, and a test with such a position.
2. **Endless loops**: Spellskite activated without effect, two Consecrated Sphinxes, agreeing to a draw (`b1-17-RogSi-mix-C`, `b1-03-Hashaton-new-B` and `-C`). Shared code, positive and negative tests.
3. **Development, not the winning turn**: turns 1 to 4 of the 8 deals A won and C did not, then the 5 that B won and C did not. Sisay first, then Blue Farm and Hashaton.
4. Handovers two turns before the win: does the pilot prepare, and value preparation?
5. The same comparison on new deals (a new seed, registered in `docs/cedh/seeds.md`), then `REVIEW.md` with the recommendation: keep the old pilots, go on with the new ones, or neither.

## How
Games are played from `CommanderAILab-rounds` (branch `wip/v11-swap`, moved forward to `arch-review` by fast-forward only, clean while games run). Nobody runs `scripts/setup.ps1`.
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 COMMANDER_LAB_DETERMINISTIC=1
../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-sNN --seed 1748 --number 1NN --layout late --seen-from tr-r25,tr-s03 --rest v11-a --only <cells> --max-games 4
```
Console output goes to `../CommanderAILab-v11/runs/<run>-console.txt`. Handovers deal nothing new and share seed 1748. Pilot tests: one pytest process per file of `tests/pilot` and `tests/laws`, and `tests/test_reference_freeze.py`; `scripts/run_tests.py` always runs everything.
Raw logs that must stay: tr-r21 to tr-r25, tr-v9, tr-s01 to tr-s12, tr-f01, ev-1, and all games of the owner.
