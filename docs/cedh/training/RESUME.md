# Where the training loop stands (19 Dec 2026, late evening; stopped for the night)

Brief v2 plus methodology v4 apply (docs/briefs/training-methodology-v4.md): 24-game rounds, a 12-game exact-replay
goldfish gate before each new build is accepted, and a 48-game unseen evaluation every fifth round (round 10). Opus
oversees; Sonnet and Opus agents run the reviews and fixes. The owner asked for rounds 8, 9, 10 and onwards, with
every losing seat reviewed after each round and the pilots improved.

## State

- **Branch:** `cedh-agent-v1` (pushed).
- **Accepted build: tp-b9** (6bfbfe0).
  - The gate log is in REGRESSION-REGISTER.md under "v4 acceptance gates".
  - rc6 was accepted with Kinnan:wins and BlueFarm:median explained: all 5 changed games first diverge at another
    seat's choice, i.e. drift through the shared RNG.
  - The old-build reference for gates is tag tp-b8det, in worktree ..\CommanderAILab-b8.
- **Exact replays:**
  - Engine patch 0013 is deployed.
  - COMMANDER_LAB_DETERMINISTIC=1 is set by train_round and accept_gate. Wall-time cuts become counts, including
    RogThras's dig clock.
- **Engine patch 0014 (one random stream per seat) is merged but NOT deployed.**
  - Deploy it after this cycle's gate and before round 9. Nothing may be using the live engine; run
    `scripts\setup.ps1` from the main checkout.
  - After deploying, rebaseline: tp-b9 on the gate deals becomes the new reference, and older games stop being
    comparable.
  - The human benchmark has its own pinned engine (mage-bench-hgold2), so it is unaffected.
- **Round 8 (tr-r08, seed 1725, tp-b9):** played and fully reviewed (69 losing seats). Report and verdicts:
  runs/tr-r08/report.md and runs/tr-r08/verdicts/. The fix brief is runs/tr-r08/fix-brief.md.
  - Goldfish wins out of 12 seats: BlueFarm 7 (median own turn 6), Kinnan 3 (8), RogThras 1 (5), Sisay 1 (6).
  - Interactive wins: Sisay 5/10, BlueFarm 4/12, RogThras 2/12, Kinnan 0/10.

## Branches in flight (round 8 fixes; merge all three, suite, then gate vs tp-b9)

- **wip/r08-mana** (..\CommanderAILab-r08mana): DONE, suite 1492. 9 fail-before/pass-after tests.
  - Optional payments only from surplus (optional_pay.py, Mana Vault untap).
  - Payments counted from untapped sources (Transmute, counter taxes).
  - Chrome Mox and Mox Amber colours in Sisay's plan.
  - keep.py colour rule counts mana pieces.
  - Open: the Kinnan loop costs 2-3 s per decision; there is a 150-activation cap; engine_stall in 2 replays.
- **wip/r08-finish** (..\CommanderAILab-r08finish, head 2469409): checkpointed. 15 fail-before/pass-after tests.
  - The lethal split is no longer capped, and trample is handled. Replay c227: RogThras wins own turn 7. Replay 59fb:
    Kinnan wins own turn 6.
  - No "verified win" under Deafening Silence or Lavinia; the card model applies Lavinia's limit for all decks.
  - New kill_turn_budget param. Replay 2c4f: Sisay wins own turn 6.
  - No Thrasios draw at a life total that Bowmasters-style triggers would kill.
  - The Kinnan loop now redoes only the win search each step (about 0.14 s per decision); the dig for Finale's green
    gets the find budget.
  - Bridge caps raised in configs/cedh/pod-csi-v1.toml (decisions per seat 20000, interactions per turn 6000). This
    changes the round baseline.
  - NOT verified: the last replay (tr-r08fix-finish3) was stopped part-way, and no replay yet shows the turn-5
    engine_stall is gone. To resume: in ..\CommanderAILab-r08finish-rep, run `git checkout --detach 2469409`, then
    with PYTHONHASHSEED=0 and COMMANDER_LAB_DETERMINISTIC=1 run `train_round.py --build-root <rep> --round
    tr-r08fix-finish4 --seed 1725 --number 8 --size 24 --only ia-seen-single,ia-fresh-single --port-base 40500`.
    Then check ia-seen g02 (now BlueFarm T17, was Sisay T32) and run the whole suite WITHOUT the deterministic flag
    (wall-time tests fail with it). Remove the extra worktrees r08finish-base and r08finish-rep afterwards.
- **wip/r08-rog** (..\CommanderAILab-r08rog, head 4060916): checkpointed, suite 1496. 13 new tests. Only rogthras.py,
  the tests and ROGTHRAS-LINES.md changed.
  - Tutors follow the plan's assignment; Thrasios digs come before off-line casts, and also happen off-turn.
    Candelabra and Magus untap Cradle before digs. The planner casts development permanents itself (F-119).
  - Wan Shi Tong's X is set from payable mana (F-075). Chatterstorm is kept and cast with Squirrel Girl (F-074).
    Library-search cards count as development.
  - Replay tr-r08fix-rog3 was stopped part-way. 8de6 still wins own turn 5, and the other finished seeds keep their
    winners: so far NO new RogThras wins in the 11 losses. ecdf reached a Snap/Witness dig loop on turn 5 but hit a
    time limit without a kill (check whether that limit is wall-time in deterministic mode).
  - To resume: rerun with `--round tr-r08fix-rog4 --port-base 41000 --max-games 4`, and compare using the agent's
    cmp3.py in the session scratchpad (or compare_games.py).
- **wip/hg2-sisay3** (..\CommanderAILab-hg2s3, head c70db78; includes wip/r08-mana): checkpointed, suite 1504,
  8 new tests.
  - Game 3 is analysed (runs/human-goldfish/sisay-v2/compare-3-analysis.md, private). The owner's own-turn-4 line:
    Loki's Scepter steals Lotho; Sisay chains searches for Selvala, Derevi, Tyvar and Emiel; Emiel flickers Derevi,
    untapping Selvala (+3 a loop); then Mount Doom, 38 pings.
  - The AI kept the same seven but lost. It first diverged on own turn 1 (Wooded Foothills over Starting Town), then
    Eladamri's Call was rolled back twice on a colour payment.
  - Fixes:
    - Starting Town counts as untapped early;
    - csi/colour_pay.py (costs kept payable, Chrome Mox imprint read);
    - the Emiel loop executor (decline Emiel's optional counter, fetch Mount Doom only when a flicker stays
      affordable, re-anchor);
    - sisay_loops can start the loop by untapping a mana source.
  - The scenario from the owner's board fails on cedh-agent-v1 and wins on 341c7a3; not re-run on the tip.
  - All-AI replay of the deal: Sisay won own turn 6 on 341c7a3. On the tip, BlueFarm won own turn 5 (not analysed).
  - The AI is still about 2 turns slower than the owner: haste (Samut), Enduring Vitality's taps and Loki's Scepter
    are not valued.
  - NOT started: game 1 and docs/cedh/training/SISAY-WIN-LINES.md. Driver: scripts/hg2_replay.py.

## Round-8 integration (20 Dec): wip/r08-integrate, candidate tp-b10rc2 (7fbb79a), NOT accepted yet

- **Merged** wip/hg2-sisay3 (with r08-mana), wip/r08-finish and wip/r08-rog into cedh-agent-v1 with no textual
  conflicts. One budget mechanism: r08-finish's kill_turn_budget (csi/killbudget.py) is the only per-turn extra;
  hg2-sisay3 added no competing budget (its convert re-anchoring is patience, not interactions). The one semantic
  clash was test_b5cf_305 (it expected 20/34 pings; with the kill budget the re-plan holds 34/34): test updated.
  Configs regenerate unchanged. Suite: 1543 passed, 2 skipped.
- **Fixes on the branch:** (1) RogThras's dig has no counted clock in exact-replay mode (rogthras.dig_clocks): the
  300-interaction "100 s" clock contradicted the line planner (ecdf deal: 6 of ~15 planned draws). (2) The lethal split
  re-issues the planned attackers still offered (L2) and sweeps once none is offered: the engine guard had dropped two
  attackers and the All attack never came (gate game gf-fresh-dup-Kinnan+RogThras).
- **3a** (tr-r08fix-int ia singles): 6/6 completed, no engine_stall. ae54-equivalent (ia-fresh g03 fbd3): Kinnan dug
  under Sisay's Deafening Silence + Lavinia, built a 100-mana cushion for an uncastable Finale, then handed over
  silently (row 3385); no win existed, but the dig/cushion do not consult the locks. Open.
- **3b** (RogThras gf cells of tr-r08): 8de6 still wins own turn 5; no new RogThras wins in the other 8 deals. ecdf
  (now g03-29e9): the Snap/Witness/Cradle loop nets 0, not the modelled N-4: Witness is paid by tapping Cradle while
  Witness is on the stack (N-1), so Cradle never taps with Witness on the battlefield (rows 1535-1586). Open: a
  resource-accounting defect in engines()/engine_step.
- **3c** hg2-g3 line bench on the merged tip: PASS, won own turn 1 of the scenario, 1772 decisions (round caps: 6000
  interactions a turn, 20000 decisions a seat).
- **Gate** tr-r07acc3 vs tp-b9 (runs/tr-r07acc3-accept-tp-b10rc2-vs-tp-b9.md in the gate-rc2 tree): BlueFarm 6->5,
  Kinnan 3->4, RogThras 2->1, Sisay 1->2 (Sisay median 9->7.5). The four changed pairs all first diverge at a rule
  change of another seat: Sisay's keep rule (fresh-single 0), RogThras's dig-before-Rhystic (seen-single 2),
  RogThras's GSZ as development (fresh-dup Kinnan+RogThras: Kinnan2 T7->T8). rc1 stalled that pair (Kinnan2's dig at
  about 5 s an interaction beside RogThras2's 156 tokens hit the 20-minute watchdog): the stall watchdog is wall time
  even in exact-replay mode. Also open: the split does not read player protection (The One Ring).
- Worktrees: ..\CommanderAILab-r08int (branch), ..\CommanderAILab-gate-b9, -gate-rc1, -gate-rc2 (detached).

## Brief v5 (20 Dec): docs/briefs/goldfish-architecture-v5.md supersedes the round plan above

Finish the outstanding fixes, then suspend interactive training. Audit the architecture and move to layers: card
specialists, resource modules, combo planners, turn planners, executors and a stack coordinator, with committed
plans. Train with goldfish-only 24-game rounds: one of each deck per game, 12 seen and 12 unseen seeds.

## Human benchmark 2 (Sisay, 5 games, pinned tp-b9 plus its own engine copy)

- **Launcher:** ..\CommanderAILab-hgold2\Play Sisay Goldfish Benchmark 2.exe. State is in
  runs/human-goldfish/sisay-v2/ (key.json is private: never reveal it before the owner plays).
- **Game 3:** the owner reached a winning board on own turn 4. The line: Sisay fetches Emiel; Emiel flickers Derevi,
  whose trigger untaps Selvala (7 for G); unbounded mana, then Mount Doom.
- **Game 1** (replayed; I assisted with the mana count, so mark it assisted): Kinnan doubles 3 Treasures, plus 5 lands,
  for 11 mana: Sisay fetches Samut, then Selvala, with G kept for Selvala; then the Emiel loop.
- **Game 2:** started, not finished. **Games 4 and 5:** not played.
- **Requirement from the owner:** the AI must win games 1 and 3 at least as fast as he did.

## Next steps (tomorrow)

1. Read the four agents' checkpoint reports and commits. Finish anything they left unverified.
2. Merge wip/r08-mana, wip/r08-finish, wip/r08-rog and wip/hg2-sisay3. Run the whole suite and tag tp-b10rc1.
3. Run the 12-game gate against tp-b9, on the current 0013 engine (both sides): `scripts/accept_gate.py`, with the
   old tree a worktree at tp-b9. Accept as tp-b10 when every lost win is explained.
4. Deploy 0014 (nothing running), verify replays, rebaseline tp-b10 on the gate deals.
5. Round 9 (register seed 1726 in docs/cedh/seeds.md; `train_round.py --round tr-r09 --seed 1726 --number 9`
   from ..\CommanderAILab-ldd at tp-b10). Review every losing seat, fix, gate.
6. Blue Farm's one-off mistakes from round 8 (Lavinia ignored by the win check, an Ad Nauseam line dropped mid-way,
   Necropotence overpay) are deferred to the next cycle.
7. Benchmark 2: continue when the owner plays; compare each finished game.
