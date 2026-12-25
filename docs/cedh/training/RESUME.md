# Where the training loop stands (20 Dec 2026, about 23:10; closing down for the night)

Brief v5 applies (docs/briefs/goldfish-architecture-v5.md): layered architecture, goldfish-only training, replays of
the 24 round 9 deals (tr-r09, seed 1726) until no step improves them. One code branch at a time: `wip/arch-mig`
(worktree ..\CommanderAILab-mig, ports 46000-47999), merged into `cedh-agent-v1` after each accepted step.

## Resume here (25 Dec 2026, about midnight)

Read `METHOD.md` (method v8), then `ROUND-22.md` and `FIX-GUIDE.md`. The owner's orders of 25 Dec: 48 games a round; no round before every earlier mistake is dealt with; every game
examined; nothing solved before may break. **Round 23 does not start before the owner says so**, even when everything is ready. At most three agents at a time, lifted for the repairs
of round 22 only ("as many sub agents as needed").

* **Round 22** (seed 1739, 48 games, on `bdfd5d3`) is played and every game and every incident is reviewed: `ROUND-22.md`, four reports in `reports/r22-*`. `main` = `bdfd5d3`.
* **Repairs under way** (`FIX-GUIDE.md`), nine agents. Three in this work tree: winning lines (`tests/test_r22_lines.py`), answers to opponents (`tests/test_r22_interact.py`), mana and
  development (`tests/test_r22_develop.py`). Six in checkouts of their own, `..\CommanderAILab-w1` to `-w6`, detached from `bfeeacc`, each with its own test file `tests/test_r22_<area>.py`:
  their commits are cherry-picked onto `wip/arch-mig` once this work tree is clean. Remove such a checkout only after deleting its junctions `runs` and `upstream` without recursion.
* Then: ledger, full suite, row scenarios, replay of round 20, the check that old mistakes stay repaired (all four finished before `main` moves), `main`; then round 23 (seed 1740) is made
  ready and waits.
* **The owner plays against the three best pilots** with a launcher of their own (`HUMAN-PLAY.md`, "Playing the three best pilots"): `..\CommanderAILab-race-tested`. Its deals lie above
  2^31 and are never used for a round or a test. While such a game runs: no engine changes, no update of that checkout, a light load.
* After round 23: tournament 1 (seed 1761); after round 28: tournament 2 (seed 1762). Both are held out.

## Before that (24 Dec 2026, about 14:25)

Read `METHOD.md` first (method v8, the owner's brief of 24 Dec). `main` = `363928f` (full suite 4324 passed). All agents were stopped on purpose; their
unfinished files are uncommitted in this work tree and must be kept. They can be woken by id with their memory intact.

* **Round 18** (`tr-r18`, seed 1735, six24, on `363928f`) was still playing from `CommanderAILab-perfbase`; see `runs/tr-r18/round.out`. If it was cut off, the same
  command goes on with the games that are missing. Reports to write: ia-seen-01, ia-seen-04, ia-seen-05, ia-seen-06 (`runs/tr-r18/report-cells.json`).
  Then audit, statistics, reviews by `INTERACTIVE-REVIEW.md`, `scripts/failures.py --add tr-r18`, `ROUND-18.md`, `SCOREBOARD.md`.
* **Round 19** is development round 1 of 10 (seed 1736, `--layout dev24`): needs that layout, the full suite on a clean export, then `main`.
* **Parts of the brief, and who has them:** rounds, tournament, frozen builds a6a231c649c0bfb6d; quality figures a80e4877a57e5a8a6; incidents and ledger
  a7373ba2edec4d4a9 (ledger and review guide in, `incidents.py` next); branch replay aeb344836e57a0723; scenario library aa896666e3d8df108; intent and
  validate aa3075f778edf14f6; completed combinations ae8f978a911d20dec; reserve a7d751b1d573d84a6; interactive judgement a86ea9259285f2366; goldfish
  benchmark ade6615ecf49a379a.
* **Deck fixes for round 19:** Blue Farm aa3a0c886d0fe124e (reserved mana, Mnemonic Betrayal), RogSi aca28131313645644 (Ad Nauseam), Hashaton
  a49b2e79dd3a66f02, Kinnan a772b8d2c58b381c0 (Orim's Chant parts, Totem loop, own mana; comparison unfinished), RogThras ae2b5d2ea5a532f9d.
* **Answers owed:** to a7d751b1d573d84a6: its map and its commits (a) to (e) are approved, the general payment rule (gap 1) is its own, aca28131313645644 keeps
  only the Talisman and hands it over; the intent agent is aa3075f778edf14f6.
* **Unproven rule switched on in the work tree:** fetch colours (`csi_fetch_near`); switch it off by default before measuring anything here.

## Before that (24 Dec 2026, 09:25: round 16 complete, round 17 in the making)

* **Branch:** all work on `wip/arch-mig`; `main` = `762fc89` (full suite passed). Round 17's commits after it need the full suite before `main`.
* **Round 16 complete, 24 of 24** (goldfish half on `850a5c8`, interactive half on `762fc89`). Interactive wins: Kinnan 4, Blue Farm 2, RogThras 2,
  RogSi 2, Hashaton 2, Sisay 0 of 8 seats. Turn-by-turn reports on 4 games: `docs/cedh/training/reports/`. Reviews of the losing seats come next.
* **Engine:** patch 0022 (Lim-Dul's Vault names the cards looked at) installed on 24 Dec 2026 after the round; check games `chk22-*` in
  `CommanderAILab-perfbase/runs`. The replaced files are in `~/.m2-b16/before-0022`.
* **While the user plays:** one round game at a time beside the game. Uncommitted work saved on 23 Dec: `runs/handover-20261223/` (this machine only).

## Every round, from round 17 on (owner's orders, 24 Dec 2026)

Go from round to round without asking, until every deck wins fast, protects its own wins and disrupts the others' in interactive games.

1. Fixes committed one by one; the full suite passes on a clean export; `main` moves forward to that commit.
2. The round: 24 games, `--layout six24`, on that same commit for all 24.
3. **Turn by turn reports on 4 of its 12 interactive games, drawn at random before any result is read**
   (`random.Random(<round seed>).sample` over the sorted names of the interactive cells). Same form as round 16's in `reports/`: the hand and board
   of the active player each turn, what the pilot took the table to be, what it did and why, and a table of mistakes.
   Name them `reports/r<round>-<cell>.md`, add them to `reports/README.md`, check their main claims on the rows, commit and **push** them, and give
   them to the owner. Never a human benchmark game that is still unplayed.
4. Figures and the scorecard (speed, protection, disruption) in `ROUND-<n>.md` and `SCOREBOARD.md`.
5. A verdict for every losing seat of all 12 interactive games, and for every seat of the goldfish games: could it have won sooner?
6. The findings go to the fixes of the next round.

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
