# Where the training loop stands (19 Dec 2026, evening)

The loop is running under brief v2 and methodology v3 (docs/briefs/). Opus oversees; agents do the fixes. The owner
stopped human benchmark play for now and asked for the fixes from his games (with a parity check across all four
decks), then the normal goldfish and interactive rounds.

## State

- Branch `cedh-agent-v1`. Round 7 (tr-r07, seed 1724 n7, build tp-b8) played and fully reviewed: 144 losing seats,
  verdicts in runs/tr-r07/verdicts/. Registers: docs/cedh/training/REGRESSION-REGISTER.md and ISSUES.md (I-001..I-036).
- Candidates: tp-b9rc1 (7 fixes R-001..R-007), tp-b9rc2 (plus engine guard off for Kinnan in goldfish). Gate log in
  REGRESSION-REGISTER: before patch 0013 a 24-game gate has about +-2 wins of noise per deck, so tp-b9 is not tagged.
- Engine patch 0013 (exact seeded replays) is merged (2d23705) but NOT yet built into the live upstream. Deploy when
  nothing uses the engine: `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` from the main checkout, then
  check `git -C upstream\mage-bench apply --reverse --check patches\mage-bench\0013-deterministic-object-ids.patch`
  and a twice-replayed cell with `compare_games.py --strict` (docs/performance/p9-reproducibility.md).
- Human goldfish benchmark (Sisay): docs/cedh/HUMAN-GOLDFISH.md, play folder ..\CommanderAILab-hgold (tp-b8).
  Game 3 done: the owner reached a winning position own turn 4 vs the original winner's own turn 9 (I-035,
  runs/human-goldfish/sisay/compare-3.md, private). Game 4 showed I-036 (Kinnan) and the tax rule.

## Branches in flight (merge only after tests, scenarios and a goldfish gate)

- wip/mana-cushion (..\CommanderAILab-cushion): owner rules: 50 of each colour once mana is unbounded; Finale X=500
  (Kinnan after drawing the deck: X=100); Kinnan draws the whole deck with Thrasios, protection, creatures keeping GG,
  then Finale; pay opposing Tithe/Rhystic/Sentinel/Remora taxes while the loop runs; Finale never taps its attackers;
  Mount Doom pings from the pool; parity pass for Blue Farm, RogThras, Sisay.
- wip/mulligan-keep (..\CommanderAILab-mull): keepable sevens thrown back (I-035), audit of all round 7 mulligans,
  all four decks.
- wip/rog-planner-commit (..\CommanderAILab-rogplan): RogThras line commitment (I-001); overlaps rogthras.py with
  wip/mana-cushion (Finale branch of next_step, simulate, evaluate).

## Next steps

1. Merge the three branches (resolve rogthras.py), whole suite, tag tp-b9rc3.
2. Deploy patch 0013 to the live engine (nothing running), verify exact replays.
3. Rebaseline: replay tr-r07's goldfish deals on tp-b8 and on tp-b9rc3, both on the new engine; gate_compare.
   Deterministic A/B for any fix in doubt (engine guard per deck).
4. Tag tp-b9; update SCOREBOARD, FINDINGS, registers; v3 report.
5. Round 8: register a new seed in docs/cedh/seeds.md, `train_round.py --round tr-r08 ...` from ..\CommanderAILab-ldd
   at tp-b9; report, digests, reviews (review brief must check discarded mulligan hands, I-035).
