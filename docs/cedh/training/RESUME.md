# Where the training loop stopped (19 Dec 2026)

The owner asked for the loop to stop after rounds 5 and 6 and their fixes. Nothing is running.

## State

- Branch `cedh-agent-v1`, build tag **`tp-b8`** (pushed). Whole suite on it: 1274 passed, 2 skipped, 5 deselected
  (`python -m pytest -q -p no:cacheprovider`, main checkout, 19 Dec).
- Rounds played: tr-r01 .. tr-r06. Last round played: **tr-r06 on `tp-b7`** (48 of 48 games finished).
- **`tp-b8` has not been played.** It adds three bundles, all tested only by replay of recorded rows:
  - Blue Farm round-5 bundle (`wip/bluefarm-r5`): Gifts pile no longer outranks Oracle + Tainted Pact, payment order
    for Beseech/Mox Opal, Station loop no longer interrupted by its own trigger, Cavern of Souls mana and a rollback
    guard, ritual use, Ad Nauseam held in interactive play below p = 0.6 (`csi_adn_dig_p`), cleanup keeps protection.
  - RogThras third pass (`wip/rogthras-lines-3`): the planner holds a target line and emits a development step every
    turn (32 -> 122 of 136 recorded goldfish turns by replay); Green Sun's Zenith X; Squirrel engine readiness;
    Spellseeker targets.
  - Kinnan (`wip/kinnan-r5`): development planner `csi/kinnan_dev.py` (docs: KINNAN-DEVELOPMENT.md), Tezzeret -X,
    harmless triggers no longer drop a plan, untap veto with Finale in hand, Stonework Packbeast no longer a free
    source, bodies before Finale, Deafening Silence.
- Targets (approved 18 Dec, do not lower without the owner): see PROGRAMME.md and SCOREBOARD.md. After round 6:
  interactive win shares are near the 20-30% band; goldfish is far off (Blue Farm 62% of goldfish wins at a median of
  turn 5; Kinnan, RogThras and Sisay win on turn 7 or later; RogThras 2 of 24 in each of rounds 5 and 6).

## To restart

1. In the frozen worktree `..\CommanderAILab-ldd`: `git checkout --detach tp-b8`.
2. From that worktree, with the main checkout's venv:
   `python scripts/train_round.py --round tr-r07 --seed 1724 --number 7`, then
   `python scripts/train_report.py runs/tr-r07 --out runs/tr-r07/report.md --json runs/tr-r07/report.json` and
   `python scripts/train_digests.py runs/tr-r07`. Seed 1724 is registered in docs/cedh/seeds.md. About 50 minutes.
   A stopped round resumes with the same command (finished cells are kept).
3. Review losses with one first-pass reviewer per deck and mode, using `runs/tr-r06/review-brief.md` as the
   template (adapt the "in this build" section). Review all four decks: every deck changed in `tp-b8`.

## What to look at first in round 7

- Did RogThras's every-turn planner and Kinnan's new planner move their goldfish winning turns? This is the main
  open question; replay counts show the planners now act, not that they win.
- Unproven prompt handling: Tezzeret's -X prompts, Oboro/Talon payment format, Kinnan's dig paid through Packbeast,
  the rollback guard on real engine rollbacks, Sisay's exact mana plan for dual lands.
- Whether holding Ad Nauseam costs Blue Farm interactive wins.
- Sisay's and the interactive losses of round 6 were not reviewed (usage limit).

## Known open items (not fixed)

- Sisay plans a single loop line; Selvala and other converters are not planned.
- Grand Abolisher / Voice of Victory leave the pilots no window (several seats each round).
- Free counters spent on low-value spells (F-027/F-031 family).
- Keep rule (wip/keep-rule-3): Arcane Signet and the other {2} rocks are NOT counted on a lone land (they need two mana; with Sol Ring or a Mox beside the land they already are); Lion's Eye Diamond counts only for land + Underworld Breach + Brain Freeze + LED (the Breach line).
- Countering an opposing The One Ring to keep a kill available is not implemented.
- Stack order: records list the stack top first, some CSI comments assume top last; only the rules touched so far
  were corrected. Worth an audit.
- Usage: the account's weekly limit stopped the loop on 18 Dec. Run two or three review batches at a time.
- Agent worktrees `..\CommanderAILab-*` (other than `-ldd` and `-play`) and their `wip/` branches are merged and can
  be removed.
