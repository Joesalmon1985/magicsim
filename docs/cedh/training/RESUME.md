# Where the training loop stands (20 Dec 2026, about 23:10; closing down for the night)

Brief v5 applies (docs/briefs/goldfish-architecture-v5.md): layered architecture, goldfish-only training, replays of
the 24 round 9 deals (tr-r09, seed 1726) until no step improves them. One code branch at a time: `wip/arch-mig`
(worktree ..\CommanderAILab-mig, ports 46000-47999), merged into `cedh-agent-v1` after each accepted step.

## Resume here (23 Dec 2026, midnight: round 16 half played, round 17's fixes half committed)

This section comes first where it differs from the ones below.

* **Branch and main:** all work is on `wip/arch-mig`. `main` = `762fc89` (full suite: 3,790 passed, 11 skipped, 0 failed). The commits after it are
  for round 17 and have their own tests only; run the full suite before they go to `main`.
* **Round 16** (`tr-r16`, seed 1733, in `CommanderAILab-perfbase`, detached at `762fc89`): 12 of 12 goldfish games played on `850a5c8` and reviewed
  (`runs/tr-r16/verdicts/`); 1 of 12 interactive games finished (`ia-seen-05`, Kinnan won on game turn 54). Continue with, in that worktree:
  `../CommanderAILab-mig/.venv/Scripts/python scripts/train_round.py --round tr-r16 --seed 1733 --number 16 --layout six24 --only ia-seen-01,ia-seen-02,ia-seen-03,ia-seen-04,ia-seen-05,ia-seen-06,ia-fresh-01,ia-fresh-02,ia-fresh-03,ia-fresh-04,ia-fresh-05,ia-fresh-06 --max-games 3 --port-base 46000`
  with `PYTHONHASHSEED=0 COMMANDER_LAB_DETERMINISTIC=1`. It skips finished games. Do not move that worktree to another commit before the round is over.
  While the user plays: one game at a time (`--max-games 1`), as the user chose.
* **Then:** turn-by-turn reports on 4 of the 12 interactive games, drawn by `random.Random(1733).sample` over the sorted cell names
  (`scripts/game_story.py`), then `ROUND-16.md`, the scoreboard and the reviews of the losing seats. The two halves were played on different commits: say so.
* **Round 17, committed:** Hashaton `ef0196f`, RogThras `8ae3ed3`, Sisay's payments `635ea5a` and `9b7c590`, Silence against a Thrasios dig `6621f7c`
  (one position won in the engine), a tax above a Mox `f7502c5`.
* **Round 17, not committed:** in `runs/handover-20261223/` (git-ignored, this machine only), one folder per agent with a README: `sisay`, `bluefarm`,
  `kinnan`, `interaction`, `rogthras`, `hashaton`. Commit order: Sisay, Blue Farm (development, wheel, Breach loop under a tax), Kinnan, the rest.
  Decided: 2a (what an answer costs our own turn) may go on, 2b (engine piece countered as cast) needs no change except the Pact of Negation
  question. Not proved yet: Kinnan's fixes do not slow goldfish (the new side of its comparison is 4 of 47 seats); `hand-size-next` won in the
  engine with the goldfish configuration only.
  RogSi's goldfish findings of round 16 (`gf-fresh-04`, `gf-seen-03`, `gf-seen-06` in the verdicts) have not been worked on yet.
* **Human games:** `race.cmd <deck> --interactive` deals a new game against three other decks; `CommanderAILab-race-tested` is the user's play folder
  (`850a5c8` plus `race.py`, `race.cmd` and `test_race.py`). Since `3275c15` a closed game takes its programs with it and has its own port. The user won
  `play-20261223-233601` as Sisay (game turn 17, by the user's own note); the AI has not played that deal yet.
* **Engine:** 0022 is still not installed; the built files and the script are in `runs/handover-20261223/engine-0022/` (its paths point to the old scratch folder).

## Before that (23 Dec 2026, 22:05: six decks, mixed rounds, one branch)

This section replaces the older ones below where they differ.

* **One branch: `wip/arch-mig`** (worktree `CommanderAILab-mig`), brought to `main` by fast-forward only. No new branches. Parallel agents work on
  it, each on its own files, and commit only their paths.
* **Tests:** full suite clean on `6fba990` (3,634 passed, 11 skipped). The commits after it, up to `137ac7d`, are on `main` for review with their
  own tests passed; the full suite on `137ac7d` was still running when this was written.
* **Six decks:** Blue Farm, Kinnan, Sisay, RogThras, RogSi, Hashaton. Brief: `docs/briefs/six-deck-training-v7.md`; layout: `PROGRAMME.md`
  "Round layout v7". Both new pilots have won with their main lines in the engine on committed code: Hashaton 28 of 28 winning positions
  (`HASHATON.md`), RogSi 17 of 18 (`ROGSI.md`). RogSi's failure was a fetch land cracked at 1 life; fixed in `b106fd8`, positions being replayed.
* **Next: round 16** (`tr-r16`, seed 1733, `--layout six24`), the first with six decks. Not played yet. Its "seen" deals are earlier game seeds
  with new pods, so they cannot be compared with old results. It waits for the suite, RogSi's positions and Sisay's position sw17 in the engine.
* **After round 16:** turn-by-turn reports on 4 of its 12 interactive games, drawn at random; then reviews, fixes, round 17.
* **Rounds so far:** `ROUND-09.md` to `ROUND-15.md`. Numbers: `SCOREBOARD.md` (i); open faults: `ISSUES.md` I-052 on and the end of `ROUND-15.md`.
* **Engine:** patches to 0021 are live. 0022 (Lim-Dul's Vault shows the cards looked at) is built and not installed. Install only when no
  `commander_lab play` or `race.py` process exists. About five games at once is the memory limit.
* **Not done:** `goldfish_gate.py --benchmark` (per-deck baseline), human benchmark banks for RogSi and Hashaton, interactive mulligans (paused).
* Never open `runs/human-*`.

## Speed (22 Dec 2026): read before testing anything

A 24-game round takes 10 minutes, not 23 (`docs/performance/REGISTER.md`). Check a pilot change on recorded games first
(`scripts/pilot_replay.py <round>`, under 3 minutes, no engine), then boards, then a round; compare rounds with
`scripts/compare_rounds.py`. The current position of the Sisay work is in `docs/cedh/architecture/AUDIT.md`, "Resume here".

## State

- **Branch:** `cedh-agent-v1` (pushed). Accepted build: **tp-b10m4** (M4 v1, merged as 86a4d36).
- **Live engine:** patches 0001-0014 (0014 = one random stream per seat). The I-047 agent may deploy 0015 tonight;
  check `docs/cedh/architecture/AUDIT.md` "Resume here" for whether it was deployed and verified.
- **Migration done:** M0 metrics, M1 payer, MK mulligans, M2 untap-loop contract, M3 goldfish as a component
  selection, M4 v1 stack coordinator (refactor plus logging). Scoreboard: `ROUND-09.md` (wins, median and mean).

| Build | BlueFarm | Kinnan | RogThras | Sisay |
|---|---|---|---|---|
| tp-b10m3 = tp-b10m4 (tr-r09m3, tr-r09m4) | 10 wins, 4.0 / 4.4 | 4, 5.0 / 5.5 | 4, 6.0 / 6.0 | 6, 5.5 / 5.83 |

(wins out of 24, median / mean own winning turn)

## Owner's order for tomorrow (20 Dec, evening)

The owner's goldfish benchmark 3 games showed the AI opponents failing to execute wins they had. These now come before
any further architecture step:

1. **I-047 F-key skips** (engine patch 0015 plus a deterministic skip policy per deck): running tonight on
   wip/arch-mig (target tag tp-b10sk). Check its report and the AUDIT.md resume note first.
2. **I-048** Kinnan: Prophet of Distortion as a draw outlet.
3. **I-049** Sisay: Agatha's Soul Cauldron for Selvala's {G} (engine behaviour unconfirmed; check first), the search's
   leftover mana, Mount Doom's own mana, no draw-step spells that spend a live loop's mana.
4. **I-050** Kinnan: the stale 300-interaction dig limit; a held finisher sends the loop back to drawing; owner's
   rule: with the deck drawn and unbounded mana, clear blockers with Hullbreaker Horror, then attack.
5. **Gate (owner's):** the pilots must WIN the exact positions they failed in, in real engine games. Scenarios are
   ready: `hg3-g1-t6-prophet`, `hg3-g1-t8-prophet`, `hg3-g2-t5-blockers` (Kinnan), `hg3-g1-t8-cauldron-doom`,
   `hg3-g1-t9-cauldron-doom`, `hg3-g1-t9-draw-chord` (Sisay), built by `scripts/hg3_scenario.py` from the pilot's own
   observations. Then the 24-deal replay against tr-r09m4, then the tag (tp-b10fx).
6. **I-051 process:** the independent win audit (`scripts/win_audit.py`, from the card and combo catalogues, not
   pilot code) over every round and benchmark game; reviewers judge missed wins against card text; win-blocking known
   gaps are priority 1; composition tests (every engine x every outlet per deck); stop rules name the limit they guard.

Root causes of all five: `docs/cedh/training/HG3-GAME1-ISSUES.md`; register rows I-047 to I-051 in `ISSUES.md`.

After those: M4 step 2 (register the loop intents as the live step's handlers; unexpected-prompt counts are noisy),
M5 plans, M6 tutor binding, M7 one combo catalogue, M8 card gaps; then a new gf24 round (register seed 1727 first).

## Goldfish benchmark 3 (owner's human games)

- Worktree ..\CommanderAILab-hgold3 at tp-b10m2, pinned engine ..\mage-bench-hgold3 (jars in ~\.m2-hgold3). Never
  rebuild or patch these. Launchers: `Play RogThras / Kinnan / Sisay / Blue Farm Goldfish Benchmark 3.exe`.
- 10 slowest round 9 deals per deck (`--any-result --order longest`); every opening hand checked; startcheck passed.
- RogThras game 1: unfinished (winning board on own turn 8; closed because of the trigger flood, I-047).
  RogThras game 2: winning board reached; record the result with
  `human_goldfish.py --set v3 record --deck rogthras 2` once the owner confirms it.
- Baselines (AI in the human seat, private) were running in the background for all four decks; check
  `runs/human-goldfish/<deck>-v3/baseline-run.log`. Never show the owner hands, winners or turns before he plays.
- Benchmark 2 (Sisay, tp-b9) games 2, 4 and 5 are still unplayed.

## Housekeeping

- Raw logs of superseded runs may be deleted without asking (keep reports, summaries, game.json, agents.json,
  losses.json, verdicts; never runs/human-*, the current or previous run). Kept: tr-r09 (benchmark keys point at it),
  tr-r09m3, tr-r09m4.
- Old agent worktrees still to clean up; leave `sis_tmp.txt` alone.
