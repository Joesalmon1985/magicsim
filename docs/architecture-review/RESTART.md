# Restart here (29 December 2026, 22:55; safety copy, written while the swap test is still being played)

**Rule in force: no change to any pilot until the experiments and the root cause analysis are done.** No new decks, no training, no change to the playable copy without the owner's word.

| Step | State |
|---|---|
| Round A: new against old | done: new 14, old 34 of 48 (`round-a/README.md`) |
| Swap test tr-s01 (one pilot opens, the other plays from own turn 3) | being played, 72 or so of 96. Plan and reading rule: `SWAP.md` on `wip/v11-swap`; games that end early: `SWAP-NOTES.md` |
| Replays tr-s02 (the same 48 deals, all seats new, then all old) | to start when the swap test ends |
| Low-cost reviews, root cause analysis | after the replays |
| V12 roadmap | draft pushed: `v12/ROADMAP.md`; revise after the root cause analysis |

Games are played from the checkout `CommanderAILab-rounds`, branch `wip/v11-swap`, which must stay clean and unchanged until both runs are done. The same command goes on where it stopped:

```
cd CommanderAILab-rounds
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 COMMANDER_LAB_DETERMINISTIC=1
P=../CommanderAILab-mig/.venv/Scripts/python
$P scripts/train_round.py --round tr-s01 --seed 1748 --number 101 --layout swap96 --max-games 4      # swap test
$P scripts/train_round.py --round tr-s02 --seed 1748 --number 102 --layout mono96 --max-games 4      # replays, only after it
```
Finished games: count " END " in `CommanderAILab-v11/runs/tr-s01-console.txt` (and `tr-s02-console.txt`).
