# Restart here (1 January 2027)

**In force:** `docs/briefs/continuous-programme-31dec.md`: cycles until the owner says stop. One branch, `arch-review`, checkout `CommanderAILab-v11`; games are
played from `CommanderAILab-rounds`, moved forward to `arch-review` by fast-forward only and never while games run. No merge into `main` without the owner's
permission, no training of networks, no decks beyond the 288 of the two Battle Box folders. At 97 % of the weekly limit work slows down; it never stops by itself. Nobody runs `scripts/setup.ps1`.

| Version | What | Build |
|---|---|---|
| A | the old pilots; for the 156 other decks the general pilot GCA-001 | this work tree, never changed |
| B | new pilots before the repairs | `v11-a` |
| C | with the repairs of 30 December | `v11-c` |
| D | in development here; every generation and its letter: `data/training/frozen-builds.json` and `BUILDS` in `scripts/wide_layout.py`. Best on the development deals: d-7 (G, 59 of 159) and d-9 (L, 58) | being played: `d-11` (N, b0a67755) and `d-11h` (P, 398f2867); next free letter Q |

**First of all (since 1 January, evening): `docs/briefs/specialist-parity-1jan.md`.** D must match each of the six specialists before decks or networks are added.
- Baseline: specialists (A) against **d-13** (S), 288 deals, round **tr-p01** (seed 1770), played from `CommanderAILab-rounds`; read with `scripts/parity_report.py tr-p01 --versions AS`.
  `train_round.py --round tr-p01 --seed 1770 --number 1 --layout parity --versions AS --max-games 8`; the same command goes on where it stopped. Next generation on the same deals: `--again tr-p01`.
- Validation deals, never looked at before parity shows in development: seeds 1771 and 1772 (`--number 2`).
- Every winning line of the six in XMage: `scripts/line_bench.py --deck X --agent-config configs/agents/pilot-v11.toml`, and without that option for the specialist.
- A person's winning deal as a target: `scripts/human_targets.py` (Teneb, own turn 5).
- Fast engine: `docs/performance/REGISTER.md`, P-07 to P-11. Held-out result of d-11: 121 of 318 against 93 (`docs/pool/BASELINE.md`).

**Stopped on the owner's word on 1 January, 23:40. Nothing runs. The plan with its reasons: `docs/NEXT-STEPS.md`. In this order:**
1. Point `d-13` in `data/training/frozen-builds.json` to the newest commit whose full suite passed (`d400dc46` lacks the two repairs below; d-13 has played no game yet), move `CommanderAILab-rounds` forward,
   and start **tr-p01** (command below; 576 games, not one played, 3½ to 5 hours).
2. The persons' deals again with the newest code, from `CommanderAILab-v11`: `scripts/human_targets.py --only edgar-vampires --label X --workers 2`, then Baral, Araumi, Teneb.
   With d-13: Edgar 2 of 6, not the person's own deal. Baral 0 of 6 with an earlier build. Araumi not finished, Teneb not played.
3. The match against XMage's own AI at skill 10, the same 24 deals as at skill 1: `scripts/against_xmage_ai.py --label xai-10 --skill 10 --workers 2` from `CommanderAILab-v11` with
   `COMMANDER_LAB_MORE_CARDS=runs/new-decks-546/more-cards.json` and `COMMANDER_LAB_PERF="one_process=true"`; it goes on where it stopped. Skill 1: 9 of 15 won (an equal would win 3.8). Skill 10: 0 of 2 so far,
   one of them a game that froze in XMage (Odric, Master Tactician) after we were out of it. The decks are the owner's, kept out of the repository.
- Repaired on 1 January, late: a piece of a combination is kept when cards must go (`tactics/small.py`), planeswalkers come with their printed loyalty (`cards/generic.py`; 89 of 94 came with none).
- Results so far against the specialists and XMage's AI, with a report of each game: `docs/results/README.md`.
- Open: Baral's storm turn (High Tide before Mystic Sanctuary, search for mana first), rows 3, 4 and 7 of `docs/pool/MISSED-WINS.md`.
- The owner's table against XMage's AI: folder `CommanderAILab-race-xmage`, `race.cmd play --xmage-b3`.

What follows is the state before that.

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
1. **tr-w01d11** runs from `CommanderAILab-rounds` since 1 January, noon: d-11 (repairs) and d-11h (the same, and an opponent's life counts by how strong that one is) on the
   159 development deals. `--round tr-w01d11 --seed 1766 --layout wide --seen-from tr-w01 --versions NP`; the same command goes on where it stopped.
   Results so far: `docs/pool/BASELINE.md`. Since d-4 the wins stay between 52 and 59 of 159 (A 25); why games are lost: `docs/pool/LOSSES.md`.
2. The better of the two against d-7 and A on held-out deals: second pass of tr-w02 (seed 1767). Judge by it, never tune.
3. Generic decks tr-w03 (`--pool all --seed 1768`), held out tr-w04 (1769).
4. Two turns ahead (`d-5h` won no more games than `d-5`) once more with the better build, and plans kept over turns against plans made anew, with equal thinking time.
5. After a change of the card reader: `scripts/combo_proof.py --jobs 4`, `scripts/combo_competence.py --md`; new ones in XMage with `scripts/combo_engine.py --label X --again --most N`
   from `CommanderAILab-v11`, when no round plays. Not done since the readings of 1 January, noon.
6. Cards that play from the top of the library need the bridge to say which card lies there (about 90 deck slots); waits.

## How
```
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8
../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-w01d --seed 1766 --number 1 --layout wide --seen-from tr-w01 --versions D --max-games 4
```
Pilot tests: one pytest process per file of `tests/pilot` and `tests/laws`, best in a copy of the tree so that work can go on.
Raw logs that stay: tr-r21 to tr-r25, tr-v9, tr-s01 to tr-s12, tr-f01, ev-1, and all games of the owner. Clean-up: `docs/pool/CLEANUP.md`.
