# Where the training loop stands (20 Dec 2026, about 23:10; closing down for the night)

Brief v5 applies (docs/briefs/goldfish-architecture-v5.md): layered architecture, goldfish-only training, replays of
the 24 round 9 deals (tr-r09, seed 1726) until no step improves them. One code branch at a time: `wip/arch-mig`
(worktree ..\CommanderAILab-mig, ports 46000-47999), merged into `cedh-agent-v1` after each accepted step.

## Resume here (23 Dec 2026: six decks, mixed rounds, one branch)

This section replaces the older ones below where they differ.

* **One branch: `wip/arch-mig`** (worktree `CommanderAILab-mig`). No new branches, switches or worktrees. Parallel agents work on it, each on its
  own files, and commit only their paths. **Tested states go to `main`**; at the time of writing `origin/main` is `1fc9fd2` and later commits on the
  branch are not yet on it.
* **Six decks:** Blue Farm, Kinnan, Sisay, RogThras, RogSi, Hashaton. Brief: `docs/briefs/six-deck-training-v7.md`; round layout: `PROGRAMME.md`
  "Round layout v7" (`train_round.py --layout six24`, seeds in `../seeds.md`). No six-deck round has been played.
* **Registered:** RogSi and Hashaton are named everywhere a deck is looked up and play the basic pilot until their own pilots are in. The card
  catalogue has their cards except Dack Fayden, Helping Hand (engine patch 0020; `tests/test_catalogue_six.py` expects it missing until added).
* **Rounds so far:** `ROUND-09.md` to `ROUND-15.md`; the last mixed round is tr-r15 (seed 1732, build `db002b8`). Numbers: `SCOREBOARD.md` (i);
  open faults: `ISSUES.md` I-052 on. Fixes after `db002b8` have not been played in a round.
* **Before a round:** commit (no dirty build), install the engine only when no `commander_lab play` or `race.py` process exists, about five games at
  once, `goldfish_gate.py --benchmark` for a per-deck baseline on fixed deals (not yet run).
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
