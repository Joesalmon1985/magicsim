# Continuous training programme: how it runs

Brief: `docs/briefs/continuous-training-v1.md` (Joe, 18 Dec 2026). Branch `cedh-agent-v1`, never `main`. This file
is the standing instruction for every agent in the programme. Results go in `SCOREBOARD.md`, findings in
`FINDINGS.md`, both in this folder.

Methodology v3: `docs/briefs/training-methodology-v3.md` (Joe, 19 Dec 2026), in force with v2. A round is the start of an
investigation. Before the next round: every goldfish losing seat gets its earliest credible alternative winning turn and
exact line; every substantive fix reproduces its original failure, is replayed on the original seed (cell replay under a
new round id, `scripts/compare_games.py`) and, where the replay diverges, demonstrated by a `scripts/line_bench.py`
scenario; the goldfish acceptance gate replays the previous round's 24 goldfish deals on the candidate build and
compares seed by seed (`scripts/gate_compare.py`). Registers: `REGRESSION-REGISTER.md` (every confirmed mistake, its
test and validation status) and `ISSUES.md` (everything open, with blockers). Report proposed / implemented / tested /
replayed / fully validated separately. Known limit (19 Dec): seeded replays are exact only about half the time because
of XMage's random object ids (docs/performance/p9-reproducibility.md); engine patch 0013 (deterministic random picks)
is being built in a separate engine copy.

Brief v2: `docs/briefs/autonomous-training-v2.md` (Joe, 19 Dec 2026). From 19 Dec Opus is the overseer (orchestration,
review of fixes); Sonnet does game analysis and implementation; Haiku does log triage, classification and statistics;
scripts run simulations. Additions to the round report: losing decks' potential winning turns where replay
establishes them, fastest / slowest / self-elimination examples kept replayable, model usage per round. Seed sets:
fixed regression (the seen half), rotating training (fresh R seeds), and a reserved unseen evaluation set that is
replaced once examined (see `docs/cedh/seeds.md`).

Methodology v4 (owner brief 19 Dec 2026, saved verbatim at docs/briefs/training-methodology-v4.md; applies after the
current round of work, i.e. from round 8): rounds are 24 games (goldfish and interactive, single and duplicate pods,
3 seen + 3 unseen seeds each; duplicate pairs rotate so every deck pairing is balanced across rounds); every fifth round
is a 48-game evaluation on unseen seeds. The aim is permanently resolved defects per hour: every losing seat is still
reviewed against the three questions, findings are grouped by root cause, fixes are general (no seed-specific patches),
goldfish win-finder first (missed combos, development, mana sequencing, tutors, mulligans), interactive changes may
not slow the fastest-win engine. Acceptance: deterministic replays (engine patch 0013) of the affected seeds, mistake
gone, sooner win checked, permanent regression test, parity check across decks, and the previous accepted build vs
the candidate on the same 12 goldfish games; unit tests alone never advance a round. A second human Sisay benchmark
(10 games, reviewed losses or slow wins with no demonstrably faster line, varied hands and engines) is prepared on the
newest accepted build, pinned, with an AI-only baseline on that build first. Lower-cost agents run games, extract logs
and do routine reviews; Opus oversees, analyses and verifies fixes.

## Joe's decisions (18 Dec 2026)

| Question | Answer |
|---|---|
| The earlier development session ("Magicsim: line execution, then all 4 cEDH pilots") | It has stopped. The Fable session is the only one changing `cedh-agent-v1`. Its round 4 and 5 data, findings and fixes are the starting point. |
| Machine | The simulations may use the whole machine at all times. |
| Autonomy | Joe, 18 Dec 2026: "please don't stop for any more questions, I'm happy for you to lead on decisions and for this loop of training to keep going until I need to interrupt it. No more pauses". So: Fable decides (targets within the approved set, rig settings, architecture, what to fix next) and reports without asking; the loop runs until Joe interrupts. Joe's standing rules still hold (never main, decklists unchanged, no paid API, no key.json). |
| Targets | Approved by Joe on 18 Dec 2026, measured cumulatively over at least four rounds: goldfish median winning turn (winner's own turn) Blue Farm 5 or earlier, Kinnan 5 or earlier, RogThras 6 or earlier, Sisay 6 or earlier; 90% of each deck's wins by turn 10; share of goldfish wins Blue Farm and Kinnan 20-35%, RogThras and Sisay 15-30%; share of interactive wins 20-30% each. No target against human play yet. Do not lower any of these without Joe's approval. |

## Who does what

| Role | Model | Work |
|---|---|---|
| Overseer | Fable | Strategy, significant findings, hard lines, specialist design, architecture, accepting or rejecting changes. Reads compact summaries, not whole logs. |
| Simulation | Scripts first; Haiku only to triage a failed or stalled run | Launch and monitor rounds, seed register, results, regression suites, statistics. |
| Game review | Sonnet | First pass on every losing seat from its digest: Questions 1, 2 and 3. Groups similar failures and escalates uncertain ones. |
| Implementation | Sonnet; Opus for hard engine or search work | One well-specified fix each, with its regression test, in its own worktree on a `wip/` branch when more than one runs at once. |

No LLM takes part in gameplay.

## Round format

48 four-player games in eight groups of six: mode (active goldfish, interactive) x seeds (seen, fresh) x table (one
of each deck, duplicated pairs). Every deck has 48 seats a round.

- **Active goldfish** uses the goldfish agent configs (`csi-001-goldfish.toml`, `csi-001-basic-goldfish.toml`): the
  same win engine with protect, disrupt and conserve off and the speed win mode. All four seats play to win.
- **Interactive** uses the normal configs.
- **Duplicated tables:** the six 2+2 pairings, one game per pairing per group, so four games a pairing a round.
- **Seen seeds** are the same 24 games every round, for build-to-build comparison:
  - one of each, goldfish: sim seed 1716, games 1-6 (pod round 4's deals);
  - one of each, interactive: sim seed 171701, games 1-6 (pod round 5 A's deals);
  - pairings, goldfish: sim seeds 180001-180006; interactive: 180101-180106. These are first played in training
    round 1 and count as seen from round 2.
- **Fresh seeds** come from the round's registered seed R (`docs/cedh/seeds.md`, registered before play): R*100+1
  and +2 for the one-of-each groups, R*100+11..16 and +21..26 for the pairings.
- **Concurrency:** 4 games at once. The 17 Dec calibration found 6 gave no more games an hour and doubled Blue
  Farm's decision latency (REPORT.md, phase 1). Re-benchmark only if the game mix changes that picture.
- The build is frozen for the round: the round's manifest records the commit, and the round runs from a clean tree.

## Round layout v4

From the round after tr-r07 (brief: `docs/briefs/training-methodology-v4.md`), `scripts/train_round.py` defaults to
`--size 24`: eight groups of three games (mode gf/ia x seats seen/fresh x table single/dup), cells `<mode>-<seeds>-single`
(3 games) and `<mode>-<seeds>-dup-<X>+<Y>` (one game each). The seen single games are games 1-3 of the registered seen
seeds (1716 gf, 171701 ia); seen dup games use the registered 180000+p / 180100+p deals; fresh seeds are the round seed R as
before. `--size 48` is the old layout: rounds 1-7 regenerate their manifests identically (tested against `runs/tr-r0N`).
- **Dup rotation** (`dup_rotation(number)`, recorded in the manifest as `dup_rotation`): the six pairings, in the order
  BF+K, BF+RT, BF+S, K+RT, K+S, RT+S, are cut into a window of three starting at `(number-1) % 6` and the other three. gf-seen and
  ia-fresh play the window, gf-fresh and ia-seen the rest. In one round every pairing is played once by goldfish and once
  by interactive; over six consecutive rounds each dup group plays each pairing three times.
- **Every fifth round** (`number % 5 == 0`, manifest `eval_round`) is an evaluation: `--eval` plays 48 unseen games (gf and
  ia x single [12 games] x dup [each pairing twice, with different seeds and seatings]); starting such a round without
  `--eval` prints a warning. Manifests of v4 rounds also carry `layout` (`v4-24`, `v4-eval48`), `size` and `eval`.
- **Dry run**: `train_round.py ... --manifest-only --runs-dir <scratch>` writes configs and manifest to a scratch folder and
  launches nothing.
- **Acceptance** (`scripts/accept_gate.py`): the round's 12 goldfish games on two builds (worktrees detached at tags,
  PYTHONHASHSEED=0, separate port bases), then `gate_compare`. Rules are parameters (no deck loses wins or median speed;
  target decks improve or stay equal; completeness); the printed result is advisory and the overseer decides acceptance.
  `--dry-run` prints the commands only.
- **Human benchmark 2**: `human_goldfish.py select --round ... --include-slow-wins --build <tag> --set v2`, then
  `baseline` (AI-only full games on the pinned build), see `docs/cedh/HUMAN-GOLDFISH.md`.

## Round layout v5 (goldfish only)

Owner brief `docs/briefs/goldfish-architecture-v5.md` section 8. A round is 24 goldfish games, no interactive games and
no duplicate pods: every game has one BlueFarm, Kinnan, RogThras and Sisay. Run with
`scripts/train_round.py --round tr-r09 --seed R --number 9 --layout gf24` (`--manifest-only` to check).

- **Seats.** A deal is (game seed, seat order); the seat order is the base order BlueFarm, Kinnan, RogThras, Sisay
  rotated left by k = 0..3. The 12 seen deals take each k three times and so do the 12 unseen ones, so every deck sits
  in every seat 6 times (the manifest records `seat_balance`).
- **Cells.** One 1-game cell per deal (`gf24-seen-NN`, `gf24-fresh-NN`, alternating, so a partial round stays balanced).
  The sim plays the deal's own game seed (`COMMANDER_LAB_GAME_SEEDS`, `commander_lab/sim.py`); seat rotation by the sim is
  off. PYTHONHASHSEED=0 and COMMANDER_LAB_DETERMINISTIC=1 apply as before, so the same seed replays the same game.
- **Seen deals (chosen per round, recorded in the manifest as `seen_from`, `seen_rule` and each game's `origin`).**
  Pool: the earlier rounds named by `--seen-from` (default: every earlier round of the series, newest first, so the
  previous round first; tr-r08 for tr-r09). From each, its goldfish single-pod games (one of each deck), that round's
  unseen deals before its seen ones, a game seed counted once. Walk the pool and take a deal while its seat rotation has
  been taken fewer than 3 times, until there are 12. Deals keep the seed and seats they were played with. A gf24 round
  is itself a source (its 24 deals qualify), so round n+1 reuses round n's deals (its unseen ones first). Only
  deals actually played and reviewed belong in the named rounds.
- **Unseen deals.** Game seeds 1-12 of `Random(R*100 + 50)`, R the newly registered seed (docs/cedh/seeds.md), seat
  rotation (i + N) % 4.
- **Replay.** `--replay-of tr-r09 --round tr-r09b` plays that round's exact 24 deals and seats (any round layout) under the
  new id; `--seed`/`--number` default to the source's. Use it to replay the same 24 games after an improvement and compare
  seed by seed.
- Layouts v3 (`--size 48`), v4 (default) and `--eval` are unchanged; rounds 1-8 regenerate identically.
  Tests: `tests/test_rounds_v5.py`.

## Round layout v6 (current: goldfish and interactive)

Owner brief `docs/briefs/mixed-rounds-v6.md`, from round 13 on. It replaces v5 and its rule that interactive training
waits for perfect goldfish play. Run with `scripts/train_round.py --round tr-r13 --seed R --number 13 --layout mix24`.

- **Games.** 24 one-game cells, one of each deck: `gf-seen`, `gf-fresh`, `ia-seen`, `ia-fresh`, six each, taken in turn so
  that a partial round stays balanced.
- **Seats.** Six games cannot use four seat rotations equally. The unseen six of a mode take two rotations twice and the
  seen six the other two, so in each mode every deck sits in each seat 3 times (`seat_balance` in the manifest).
- **Unseen deals.** `Random(R*100 + 60)`: draws 0-5 goldfish, 6-11 interactive. The script refuses a deal whose game seed is
  in any other manifest under `runs/`.
- **Seen deals.** Rounds newest first, that round's unseen deals first. Interactive ones come from earlier interactive
  deals, then from goldfish deals. No deal is played twice in a round.
- **Goldfish review.** Every seat, the winner included: `FASTER-WIN-REVIEW.md` (mulligans paused, 22 Dec 2026).
- **Interactive review.** Every losing seat: the five questions of the brief.
- **Results.** The two modes are never added together: `scripts/round_stats.py`.
- **Speed check.** The goldfish deals of rounds 10 and 11 are replayed after changes that can touch development or winning;
  a slower deal is explained (draws changed by another seat's play) or fixed.
  Tests: `tests/test_rounds_v6.py`.

## Round layout v7 (six decks)

Owner brief `docs/briefs/six-deck-training-v7.md`. Run with `scripts/train_round.py --round tr-rNN --seed R --number N
--layout six24`; register R first (`docs/cedh/seeds.md`). mix24 and `--replay-of` stay as the four-deck benchmark.

- **Games.** `gf-seen`, `gf-fresh`, `ia-seen`, `ia-fresh`, six each, four of BlueFarm, Kinnan, RogThras, Sisay, RogSi and
  Hashaton in each game. In every group each deck plays four times, once in each seat; pods are searched so that pairs
  meet evenly within a round and over rounds (`tests/test_six24.py`, rounds 16 to 30).
- **Seen deals.** The previous six24 round's unseen deals with their own pods. The first six-deck round takes earlier game
  seeds with new pods, marked "seen seed, new pod".
- **Results.** `scripts/round_stats.py`: each deck by mode and seed group; a figure nothing measures reads "not measured".
- **Goldfish benchmark.** `scripts/goldfish_gate.py --benchmark`: each deck alone on 12 fixed deals against three inert
  seats, its own winning turns, whoever would have won a race.

## The cycle

1. Tag the validated build `tp-bN`.
2. `scripts/train_round.py --round tr-rNN --seed R --number N` (writes the manifest first, then plays).
3. `scripts/train_report.py` and `scripts/train_digests.py`: scoreboard numbers, one digest per losing seat, and
   `runs/tr-rNN/losses.json`.
4. Sonnet review agents take the digests in batches by deck and mode and return structured verdicts.
5. Fable checks every finding that could lead to a change against the decision records, and groups them by root
   cause in `FINDINGS.md`.
6. Fable writes a specification per root cause; implementation agents build the fix and its test.
7. Validation: the test fails on the old build and passes on the new; the suites pass; the affected lines still
   win; the seen-seed half of the next round is the build-to-build comparison.
8. Commit, push, update `SCOREBOARD.md`, start the next round.

## The three questions (every losing seat)

1. Could the player have attempted a win sooner? From the opening hand: mulligan, lands, mana sequencing,
   development, tutor targets, draw, every win condition in the list, wins on opponents' turns.
2. Would that attempt have succeeded? Legal, payable, executable by the engine, cards available, and in interactive
   games whether opponents could stop it and whether protection or a better window existed. Label each line
   demonstrated, plausible or unsupported.
3. (Interactive only) Could the winner have been stopped? Every window in the game, not only the last one: the
   threat not recognised, the answer not identified, the answer not executed, or resources spent earlier.

No rule may depend on hidden hands, library order, future draws or a seed. Never assume a card that is not in the
decklist (`decks/benchmark/cedh-pod-v1/`).

## Review verdict format

One JSON object per losing seat, appended to `runs/tr-rNN/verdicts/<batch>.jsonl`:

```
{"game": "...", "cell": "...", "seat": "Kinnan1", "deck": "Kinnan", "mode": "gf",
 "q1": "yes|no|uncertain", "q1_turn": 4, "q1_line": "own turn 4: ... (decision rows 120-131)",
 "q2": "demonstrated|plausible|unsupported|n/a", "q2_note": "...",
 "q3": "yes|no|uncertain|n/a", "q3_note": "...",
 "category": "missed_win|failed_execution|development|mulligan|tutor_target|mana_sequencing|missed_disruption|
              protection|selection|self_inflicted|none|unresolved",
 "responsible": "card specialist|win planner|win|protect|disrupt|conserve|develop_mana|develop_cards|selector|
                 mulligan|combat|general rules",
 "root_cause": "one general sentence, no game-specific wording",
 "evidence": ["seatN.jsonl row 131: ..."], "escalate": true, "confidence": "high|medium|low"}
```

## Priorities

1. Winning speed and development in goldfish, for all four decks (brief section 8). Development turn plans were
   switched off on 16 Dec because the one batch run with them won no more games; whether a goal-directed version
   does better is an open research question for Fable.
2. Mistakes that recur across decks, fixed at the shared level.
3. Interactive play: threats, protection, disruption, combat.

## Rules

Engine authoritative. Never claim a test or check ran if it did not. Never invent cards, decklists or results. No
paid API use. Never commit credentials. Do not change decklists. Stop only processes you started. Do not open
`runs/human-bench/key.json`.
