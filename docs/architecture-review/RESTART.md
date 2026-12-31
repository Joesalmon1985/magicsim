# Restart here (31 December 2026)

**In force:** `docs/briefs/continuous-programme-31dec.md`: cycles until the owner says stop. One branch, `arch-review`, checkout `CommanderAILab-v11`; games are
played from `CommanderAILab-rounds`, moved forward to `arch-review` by fast-forward only and never while games run. No merge into `main` without the owner's
permission, no training of networks, no decks beyond the 288 of the two Battle Box folders. At 97 % of the weekly limit work slows down; it never stops by itself. Nobody runs `scripts/setup.ps1`.

| Version | What | Build |
|---|---|---|
| A | the old pilots; for the 156 other decks the general pilot GCA-001 | this work tree, never changed |
| B | new pilots before the repairs | `v11-a` |
| C | with the repairs of 30 December | `v11-c` |
| D | in development here; second generation frozen 31 December | `d-2` (807b45f9); `d-1` (14d85449) played nothing |

## Where we are
- **The 162 decks**: `docs/pool/DECKS.md`; three cannot be played by the lab's engine. Metadata `data/pool/decks.json`, combinations `data/pool/combos.toml`.
- **Generic decks**: 126 more lists (`docs/pool/GENERIC.md`, `--pool all`), 93 of them playable; one file (Whtz, 254 cards) is left out. Seeds 1768 and 1769.
- **Combinations**: one base, `data/combos/base.json` and `present.json`, made by `scripts/combo_base.py` (`--check` after any change of a list); brief `docs/briefs/combination-knowledge-31dec.md`. The four stages, and what is claimed at each: `docs/architecture-review/COMBINATIONS.md`; matrix `docs/pool/COMPETENCE.md`.
- **tr-w01** (seed 1766, `--layout wide`): 159 deals, each with A, B and C, started 31 December 09:43, about 85 games an hour. It is resumed by the same command.
  The six cells p1-003-B5Tatyova and p1-005-cEDHRogsi failed in the trial and must be played with `--force --only` at the end.
- **D so far**: many more cards read, recipes and combinations for decks nobody described, measured counterspell rates, cards to give up, optional taxes.
  Causes of the losses: `docs/pool/LOSSES.md`.

## Next
1. (done) `d-1` is frozen: all 5,631 pilot tests passed.
2. After tr-w01: its report, then D on the same deals of tr-w01 and tr-f01 (`--versions D`; the layouts know `d-1`).
3. Group the matched losses by cause (`scripts/loss_points.py`), repair, freeze `d-2`.
4. Judge on held-out deals: seed 1767, tr-w02. Not to be looked at before.
5. Planning over several turns behind a switch of its own, compared under equal time.

## How
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8
../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-w01 --seed 1766 --number 1 --layout wide --max-games 4
```
Pilot tests: one pytest process per file of `tests/pilot` and `tests/laws`, best in a copy of the tree so that work can go on.
Raw logs that stay: tr-r21 to tr-r25, tr-v9, tr-s01 to tr-s12, tr-f01, ev-1, and all games of the owner. Clean-up: `docs/pool/CLEANUP.md`.
