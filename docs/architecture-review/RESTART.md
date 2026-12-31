# Restart here (31 December 2026)

**In force:** `docs/briefs/continuous-programme-31dec.md`: cycles until the owner says stop. One branch, `arch-review`, checkout `CommanderAILab-v11`; games are
played from `CommanderAILab-rounds`, moved forward to `arch-review` by fast-forward only and never while games run. No merge into `main` without the owner's
permission, no training of networks, no decks beyond the 288 of the two Battle Box folders. At 97 % of the weekly limit work slows down; it never stops by itself. Nobody runs `scripts/setup.ps1`.

| Version | What | Build |
|---|---|---|
| A | the old pilots; for the 156 other decks the general pilot GCA-001 | this work tree, never changed |
| B | new pilots before the repairs | `v11-a` |
| C | with the repairs of 30 December | `v11-c` |
| D | in development here; fifth generation frozen 31 December, version letter E; H is the same looking two turns ahead | `d-5` (3584ff45), `d-5h` (a1c38f17); `d-4` (92731b71) played tr-w01d4 and plays tr-w02; `d-3` (3090f99e) played tr-w01d; `d-1` and `d-2` played nothing |

## Where we are
- **The 162 decks**: `docs/pool/DECKS.md`; three cannot be played by the lab's engine. Metadata `data/pool/decks.json`, combinations `data/pool/combos.toml`.
- **Generic decks**: 126 more lists (`docs/pool/GENERIC.md`, `--pool all`), 93 of them playable; one file (Whtz, 254 cards) is left out. Seeds 1768 and 1769.
- **Combinations**: one base, `data/combos/base.json` and `present.json`, made by `scripts/combo_base.py` (`--check` after any change of a list); brief `docs/briefs/combination-knowledge-31dec.md`. The four stages, and what is claimed at each: `docs/architecture-review/COMBINATIONS.md`; matrix `docs/pool/COMPETENCE.md`.
- **tr-w01** (seed 1766, `--layout wide`): 159 deals, each with A, B and C, done 31 December. 21 deals that the harness spoiled are played again as **tr-w01r**
  (`--seen-from tr-w01 --only ...`, list in `runs/tr-w01/replayed-1.txt`). Report: `scripts/wide_report.py tr-w01 tr-w01r`. D plays the same deals as **tr-w01d**.
- **B and C cannot tell the players apart** (`docs/pool/LOSSES.md`); they stay as they are.
- **D so far**: many more cards read, recipes and combinations for decks nobody described, measured counterspell rates, cards to give up, optional taxes.
  Causes of the losses: `docs/pool/LOSSES.md`.

## Next
1. d-4 played the development deals (tr-w01d4): 52 wins of 159; d-3 48, A 28, B 20, C 25. **tr-w02**, held-out deals with A, C and D (d-4), runs from
   `CommanderAILab-rounds` since 31 December 21:28: `--round tr-w02 --seed 1767 --versions ACD`. The same command goes on where it stopped. Judge by it, never tune.
   After it **tr-w01d5**: `--round tr-w01d5 --seed 1766 --layout wide --seen-from tr-w01 --versions EH` (first `git merge --ff-only origin/arch-review` there).
2. XMage run of the combinations: `scripts/combo_engine.py --label e9 --most 69`, when no round plays; its results go into `data/combos/verified.json` ("engine").
3. The generic decks: tr-w03 (`--pool all --seed 1768`, versions A, C, D).
   **Turns ahead** (`tactics/horizon.py`, `horizon.toml`) is in the code and switched off (`turns = 0`). `scripts/horizon_compare.py` shows what it would
   change in recorded games: on 18 of them 0 to 13 answers a game for 2 to 9 times the work, some better (order of lands), some doubtful. To be judged
   only by matched games with the same amount of thinking for both.
4. Group the matched losses of d-5 by cause (`scripts/loss_points.py`), repair, freeze `d-6`.
5. Judge on held-out deals: seeds 1767 (tr-w02) and 1769 (tr-w04). Not to be looked at before.
6. Planning over several turns behind a switch of its own, compared under equal time. Then rounds of play and repair until the owner says stop.

## How
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8
../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-w01d --seed 1766 --number 1 --layout wide --seen-from tr-w01 --versions D --max-games 4
```
Pilot tests: one pytest process per file of `tests/pilot` and `tests/laws`, best in a copy of the tree so that work can go on.
Raw logs that stay: tr-r21 to tr-r25, tr-v9, tr-s01 to tr-s12, tr-f01, ev-1, and all games of the owner. Clean-up: `docs/pool/CLEANUP.md`.
