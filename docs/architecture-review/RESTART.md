# Restart here (29 December 2026, 23:30)

**Rule in force: no change to any pilot until the replays and the root cause analysis are done.** No new decks, no training, no change to the playable copy or to main without the owner's word. **The replays were held back on the owner's word: ask or wait for "carry on" before starting them.**

## Where we are
| Step | State |
|---|---|
| Round A, new against old | done: new 14, old 34 of 48 (`round-a/README.md`) |
| Swap test tr-s01 | answered: new-then-old 63, old-then-new 31 of 94; two games stopped unfinished (ia-fresh-11-a, ia-fresh-19-b). **The new pilots lose after the opening** (`SWAP-RESULT.md`) |
| Reviews of 24 round A seats by low-cost agents | done, leads only: both claims of a missed win that were checked did not hold. Not in the repository |
| V12 roadmap | draft pushed: `v12/ROADMAP.md`; the plan is one sequence of plays by turn (section 5.2) |
| Replays tr-s02 | **not started** |
| Root cause analysis | not started; its open questions are in section 9 of the roadmap |

## Next, in this order
1. Finish tr-s01 if games are missing (same command, it goes on where it stopped), then `v12/scripts/swap_result.py`; put the final count into `SWAP-RESULT.md`; add readiness and attempts.
2. Play tr-s02: the same 48 deals, all seats new, then all old. About an hour and a half.
   **Alternative put to the owner, better and cheaper:** 48 swap games have a twin in round A: same deal, seats and opening pilots, only there every pilot plays on.
   Checked (`v12/scripts/same_start.py`): in all 48 pairs no pilot answers a like position otherwise before the handover, and in 38 seats the first difference is a new and an old pilot in exactly the same position on own turn 3 or later (19 from each opening).
   So these can be read at once, without new games. The 24 unseen deals have no twin yet: 48 games of plain new against old on them would give it, about 50 minutes.
   Limit: at the handover all four seats change, so a changed winner is not the work of that one choice; to show that, change one seat only.
3. Shadow comparison (roadmap, section 3): both kinds answer the same recorded prompts, above all own turns 3 to 5. `scripts/pair_digest.py` finds differences on turn 1 only, do not rely on it.
4. Low-cost reviewers explain the differing choices; check a sample before counting anything.
5. Root cause analysis, committed and pushed; then revise the roadmap. Then the owner decides about building.

## How
Games are played from the checkout `CommanderAILab-rounds`, branch `wip/v11-swap`, which must stay clean and unchanged until both runs are done.
```
cd CommanderAILab-rounds
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 COMMANDER_LAB_DETERMINISTIC=1
P=../CommanderAILab-mig/.venv/Scripts/python
$P scripts/train_round.py --round tr-s01 --seed 1748 --number 101 --layout swap96 --max-games 4
$P scripts/train_round.py --round tr-s02 --seed 1748 --number 102 --layout mono96 --max-games 4      # only after tr-s01
```
Send the output to `../CommanderAILab-v11/runs/<run>-console.txt` with `>>`; finished games are its " END " lines. Four games at once is the limit.
Documents and analysis go to `CommanderAILab-v11` (branch `arch-review`).

Still open from before: the list of old files to clean up (sizes first, nothing deleted without it), `REVIEW.md` with its recommendation.
