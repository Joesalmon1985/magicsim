# Where the training loop stands

Brief v5 applies (docs/briefs/goldfish-architecture-v5.md): layered architecture, goldfish-only training, replays of
the 24 round 9 deals (tr-r09, seed 1726) until no step improves them. One code branch at a time: `wip/arch-mig`
(worktree ..\CommanderAILab-mig, ports 46000-47999), merged into `cedh-agent-v1` after each accepted step.

## Resume here (26 Dec 2026, evening: everything built, last checks before round 23)

The architecture programme of brief v9 (`docs/briefs/pilot-architecture-v9.md`) is built; the noon section below still holds for baseline, switches and checks.

* **The owner's word for round 23 is given** ("start round 23 once it's clean"): it starts as soon as the checks and the comparison are clean, without asking again.
* **Rulings of 26 Dec** (F-287, F-288, `csi/drawpain.py`, `csi/tax_ways.py`): against opponents a deck with a certain win draws itself first, to protect it, unless each draw gives an
  opponent something; an opponent's optional tax is paid only where the win stays safe, else the spell is cast all the same, and nothing waits for the mana. Waiting for it is the eleventh
  number of the posture (`taxes`, 0 = this rule), for the later training.
* **On** in `configs/agents/parts.toml`: every part but `posture`. The failure register has no open entry.
* **Build under test:** `5e0da4ff`. Comparison: `tr-v9`, round 22's 48 deals (played there by `v9-base`), in `..\CommanderAILab-perfbase`, read with `scripts/round_stats.py tr-v9 --against tr-r22`.
* **Engine patch 0025** (the pilot chooses a spell's mode) is not in the shared engine yet: games get it from the folder named by `COMMANDER_LAB_PATCH_CLASSES`. Install it together with an
  update of the owner's older playable copy, never while a game of the owner's runs.
* **Then:** `main` forward, round 23 (seed 1740, `--layout dev96`), every game examined, four random reports, repairs, tournament 1 (seed 1761).

## Noon of 26 Dec 2026 (architecture programme, brief v9)

Read `docs/briefs/pilot-architecture-v9.md` (the owner's brief, it leads), then `docs/cedh/architecture/REVIEW-2026-12.md` (assessment, roadmap, and in section 6 what each part has shown),
then `METHOD.md`. The owner's orders of 26 Dec: architecture before single misplays; the brief's go-ahead covers the rounds of 96 games; at most four agents at once, all on the one
branch `wip/arch-mig`. The rule that no round starts while an earlier mistake is open stays.

* **Baseline** to compare with: `v9-base` = `bdfd5d3a` (`scripts/baseline.py check v9-base`, `data/training/frozen-builds.json`).
* **main** = `3cdc1ea4`: all repairs of round 22 joined, `card_facts` and `pay_request` on. Full suite 5,921 passed and none failed, 83 row scenarios, no old mistake back.
* **Switches** of the new parts: `configs/agents/parts.toml`. A part is judged switched on against switched off (`COMMANDER_LAB_PARTS`), then goes on by a commit that states the numbers.
* **Checks** before `main` moves: `runs/handover-20261226/r22/check.sh HASH PROCS BASE` (suite, rows, 337 + 184 old mistakes, replay of round 20 against the state BASE).
* **Parked:** tags `r22-w1-danger` (F-257) and `r22-w4-spending` (F-254, F-269). The checkouts `..\CommanderAILab-w1` to `-w6` can go once those two are settled (junctions `runs` and
  `upstream` first, without recursion).
* **Round 23:** seed 1740, `--layout dev96`; validations 1763 and 1764 (`val192`), tournaments 1761 and 1762: all held out.

## Before that (26 Dec 2026, 00:35: closed down for the night on the owner's word; joined since)

Read `METHOD.md` (method v8), then `ROUND-22.md` and `FIX-GUIDE.md`. The owner's orders of 25 Dec: 48 games a round; no round before every earlier mistake is dealt with; every game
examined; nothing solved before may break. **Round 23 does not start before the owner says so**, even when everything is ready. At most three agents at a time, lifted for the repairs
of round 22 only ("as many sub agents as needed").

**State.** Round 22 (seed 1739, 48 games, on `bdfd5d3`) is played, and every game and every incident is reviewed. `main` = `bdfd5d3`, fully checked. `wip/arch-mig` holds the repairs of
the three agents of this work tree; six more agents worked in checkouts of their own. **Nothing after `bdfd5d3` has seen the full suite, the row scenarios or a replay.** All agents were
stopped on purpose; they can be woken by id with their memory intact. No game, server or test of ours was left running.

**Where the rest lies**

* Tags on GitHub, one for each checkout `..\CommanderAILab-w1` to `-w6` (detached from `bfeeacc`): `r22-w1-danger`, `r22-w2-targets`, `r22-w3-kept`, `r22-w4-spending`,
  `r22-w5-searches`, `r22-w6-lines`. A commit that starts with "WIP (unfinished)" is not to be joined before it is finished. Delete the tags once all is joined.
* `r22-tree`: the unfinished edits of this work tree as they were at closing time (they are also still in the tree, uncommitted).

* The scratch tools and lists of round 22 (`check.sh`, `ledger.py` and `ledger-extra.json`, `sight.py` with its lists, `bring.sh`, the agents' own scripts) are kept on this machine in
  `runs/handover-20261226/`; the working copies lie in the session's scratch folder. `r22/check.sh HASH PROCS` runs all the checks of step 4.

**Do in this order**

1. Finish or drop what is open (list below), then join: `git cherry-pick` of each checkout's commits after `bfeeacc` onto `wip/arch-mig`, work tree clean. A trial merge at 00:23 found two
   conflicts only: `interact/hold.py` (w1) and `turn_order.py` (w5). Remove a checkout only after deleting its junctions `runs` and `upstream` without recursion.
2. The replay of round 22 with and without F-277 (`0a6308a5`) was cut off: the whole replay of step 4 covers it; look at RogSi and Blue Farm there.
3. Ledger: the new entries F-277 (RogSi, `0a6308a5`), F-278 (a removal turned elsewhere), F-279 (which card pays for Force of Will: `3d044fff` in w3), F-280 (planeswalkers, `d806a74d`), F-281 (an
   ability aimed by a later step's card, `a472b3c` in w6), F-282 (cards the catalogue does not know, open, see below); commits and tests of all the others; `scripts/failures.py --check`.
4. Full suite, row scenarios, replay of round 20, the check that old mistakes stay repaired and the one for round 22's: all of them to the end before `main` moves. Then the owner's playable copy.
5. Engine games for the repairs that only a recorded position has shown (each agent's list), and worn mana in goldfish (`tr-r22-gf-seen-04` 0:26; then `granted_mana` in `state.py`).
6. Round 23 (seed 1740) made ready; it waits for the owner's word. After it tournament 1 (seed 1761), after round 28 tournament 2 (seed 1762); both are held out.

**From the owner's own games (26 Dec)**

* **F-282, open: the pilots know only the cards of our six decks.** 43 of the 99 cards of a list the owner brought were unknown to them (Tevesh Szat, Obliterate, Sire of Insanity, Blood Moon,
  Trinisphere): what a permanent in play says reaches them from the engine, but not its card type, nor what a spell does. Plan: `scripts/race.py` looks the unknown cards of the chosen list up once
  (`catalogue.dump_cards`, cached in `runs/human-race/`), and `Catalogue.load` adds them from a file named in the environment, never in place of an entry it has. The pilots look cards up by
  name only, so this tells them nothing about a hand or a library; keep it so.
* To check: does Sisay's search use Loki's Scepter on an *opponent's* creature (`win_chain._untaps` knows it as an untapper that gives haste)? The owner won with it on Derevi.
* Finished games in `runs/human-race/play-2026122[56]-*` may be read for lessons. While one is open: no engine changes, no update of `..\CommanderAILab-race-tested`, a light load.

**Open repairs, by agent**

* **Winning lines** (a6addfebe643c153e; this tree): all done but **F-140** (Tainted Pact for Ad Nauseam), uncommitted in planner, turbo, context, bf_dig, bf_go, nauseam, win_order, specialist
  (its three hunks: `pact=by`, `tuple(a.extra)`, `under_the_search`), `tests/test_r22_lines.py`, `tests/fixtures/r22-wins.json`. The Pact is cast at both recorded positions; left: the stop at the
  last four cards has never run, drop the fixture case "pact after the land", run `test_r22_lines`, `test_r21_older_turbo`, `test_r21_answers`, `test_r21_bluefarm_answers`, `test_kin_work` and the
  tests that name nauseam, bf_dig or bf_go, commit, then replay ia-fresh-11 at 3:71. Never played: F-039 F-246 F-252 F-255 F-262 F-264 F-268 and `e2edea8d`.
* **Mana and development** (aea830a5f82bb90cc; this tree): all eight settled. Two refinements uncommitted: A, F-080, `turn_order.answer_kept` (its test passes; run `test_r21_develop` and
  `test_r21_planning`, commit); B, F-046, `validate.due_next_turn` and `with_land(read=)`: its new check fails, cause unknown (print `settle`'s refusals), and until then
  `test_a_borrowed_card_does_not_take_the_mana_of_the_next_turn` fails in the working tree and passes as committed. Engine games open for F-046 and F-080.
* **Answers to opponents** (a75536a7767826c79; this tree): all twelve done; no engine game yet for any, first F-142 (does the bounce that waits then go on the opponent's turn?).
* **w1, danger** (a1839ce46688b41d7): done F-260, F-176, F-249. WIP F-257 (`pile.py`, not called yet: `Piles.opp_choice` and tests are missing). Open without code: F-270 (`coordinator.win_step`: a set-up
  that does not win yields when an opponent's board wins next turn and we can pay for an answer), F-243 (`departs.frees` reads tonight's clock for the active opponent), F-259 (an engine that
  multiplies tokens has no clock).
* **w2, targets** (a78b4e3fdcb2b1b28): done F-263, F-266 (its test needs `beb7467d` from this branch), F-265, F-001 at ia-seen-15; F-227 is no mistake; F-278 may stay as it is (0.33 against 0.50). Open without
  code: F-258 (Ertai waits on our turn while an opponent's clock is ahead; the bridge answers its mode question itself, a Java repair), F-160 (`AIMED`, `elsewhere`, `turn_which`, `ability_worth`), and
  why Redirect Lightning went before the free Swat at ia-seen-07 s2 r166 (print `opts` there).
* **w3, kept** (ad2b52126c94cb05b): done F-279 (`3d044fff`), F-070 (`8825e8c5`). WIP `63d2f2c4` (F-153, F-130): its eight tests pass; left: the neighbouring tests (spare_answer, r21_answers, hand_cost,
  given_up, held_mana, kin_keep_answer, pact_debt, rescue, interact_separate, reference_freeze, r21_interact, r21_develop, r21_older_planning) and a goldfish comparison (`is_blue` has many callers). Open
  without code: F-271 (ia-seen-15 s2 r127-128: a ritual for the answer it makes payable), F-272 (ask the pilot at r89, 92 and 93), F-103 (why `V.value` in `turbo.imprint` rates those cards lowest).
* **w4, spending** (ab0a7fb95c732dab7): done `1d15e430` (a commander cast a second time is still our commander; a set-up is played on after Kinnan), F-250 (`71a8eeec`); F-091 is no mistake. WIP commit
  `22f692b5`, not to be joined yet: F-273 (own test passes; `test_held_mana` and `test_pay_legal_mana` lost one test each, suspect `payment.spare_once`), and never run: F-251 (ia-seen-03 s2 r185), F-254
  (ia-seen-03 s3 r156), F-269 (ia-fresh-09 s1 r48, counter-example ia-fresh-15 s2 r74), F-245 and F-208 (ia-fresh-05 s1 r122, ia-seen-02 s3 r36), F-011 (ia-fresh-16 s0 r273 and r286, ia-fresh-09 s0 r185).
  Each needs: the row asked again, fixture, test, counter-example. `test_csi::test_a_decision_past_its_wall_time_cuts_next_turn_searches_short` failed once, not looked at.
* **w5, searches** (a27abc4ec2cfc299b): done F-111, F-159, F-115 (a tutor to the top now waits for the end step before our turn: 16 of 21 recorded casts change, so play it first: `branch_replay` of
  ia-seen-02 at 2:71). Open: F-248 (edit script ready, never run), F-047 (a real missed win at ia-fresh-16 s0 r227; `bf_go.nothing_to_borrow` must refuse what we cannot pay for), F-247 (Mirage Mirror
  cast this turn counts as able to tap), F-261 (idea only). The place of F-046 it names (ia-seen-12 s3 r226) is done in this tree.
* **w6, RogThras wins and Sisay loops** (adcb990b996ac906b): done F-027 (`043611c3`), F-281 (`a472b3c3`), and a new one that needs its entry: a fetch land also finds the basic Forest that Earthcraft
  untaps (`c7bba097`, ia-fresh-13 s0 r164). WIP `5a722879`: F-208, Nature's Rhythm for Dryad Arbor (own tests pass; run the rest of the older RogThras tests). Finale of Devastation out of the
  graveyard is done (F-286, `5b3bff6c`). Open: Gamble left out of the whole-turn search (ia-seen-04 s2 r249); F-106
  (27 of 35 looks put on the bottom: `_scry` keeps only finishers and their tutors); ia-seen-07 s0 r246 (no move found with twelve mana). ia-seen-02 s2 r255 is no mistake. Not looked at: Kinnan
  gf-fresh-06 s3 r340 (looked at: the draw-out win at instant speed is not reached there, still open), Blue Farm ia-seen-16 s1 r128, RogThras ia-seen-18 s0 r108-115, ia-seen-10 and ia-seen-11.
* A test that fails at `bfeeacc` already, so in every checkout: `test_r22_develop.py::test_a_commander_that_costs_only_its_tax_leaves_the_mana_to_better_cards`; see whether it still does here. So do
  `test_goldfish_m3` "channelled Skyturtle" (two cases) and `test_held_mana` "spares the blue land of the best answer".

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
