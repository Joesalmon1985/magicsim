# Fable session: resume plan (written 17 Dec 2026, late evening)

For Joe and for the next Fable session. Branch `cedh-agent-v1`, never `main`.

## Roles from tomorrow (Joe, 17 Dec)

- **Fable (controller):** does the loss analysis itself and makes the AI improvements.
- **Opus subagents:** run the games (pod rounds, goldfish gates, benches, replays) and report where the results are.

This replaces the read-only analyst role in the brief pasted at the start of this session.

**Open question for Joe, to settle before any code is touched:** the session "Magicsim: line execution, then all 4
cEDH pilots" is developing in this same folder (uncommitted edits to `commander_lab/agents/csi/specialist.py` and
`tests/test_csi_pods.py` were present at 23:45, and round 5 was running from `..\CommanderAILab-ldd`). Two sessions
must not edit the same checkout. Either that session stops and hands over, or Fable works in its own worktree on a
`wip/` branch and merges into `cedh-agent-v1`.

## Done so far (nothing analysed yet; no findings to report)

- Read: both loss-driven briefs, `docs/cedh/pods/REPORT.md`, `docs/cedh/HANDOVER.md`, `docs/cedh/HOW-THE-AI-DECIDES.md`.
- Checked the data layout:
  - `runs/pod-r4`: 48 games. `runs/pod-r4/reviews/` holds 144 loss digests from the development session, plus its
    own `findings-BlueFarm.md`, `findings-Kinnan.md` and `findings-RogThras.md` (not yet read; Sisay's was missing).
  - `runs/pod-r5-A`: 26 entries at 23:45; compositions B to G had not started.
  - Each decision record holds the seat's full view (hand, all battlefields and graveyards, stack, legal choices,
    choice, rationale, strategy and turn plan). `privileged/game_events.jsonl` has state snapshots with every hand.
- Scratch tool (gitignored, local only): `runs/fable-analysis/rec.py GAME_DIR DECK [--turn A-B] [--rows A-B] [--full]`
  prints a seat's decisions compactly. It was written but its output has not been checked yet: test it first.
- `runs/fable-analysis/tl/g02.md`: one sample timeline from `scripts/game_timeline.py` (about 16 KB a game).

## Plan for tomorrow

1. **Start-up.** `git pull`. Settle the open question above. Read the development session's three findings files and
   any REPORT changes, so work is not repeated. Do not open `runs/human-bench/key.json`.
2. **Round-wide scans (Fable, scripted, read only)** over rounds 4 and 5, written to `runs/fable-analysis/`:
   - verified-win plans per deck: made, finished, dropped and why;
   - every opposing spell a seat held a castable counter over, and what it chose, marking the winner's key spells
     and shields (Voice of Victory, Grand Abolisher, Cryptolith Rite);
   - combat: damage by attacker and defender per game, blockers left unused, chip damage against swarms;
   - each loser's last hand and untapped mana.
3. **Questions A and B for every losing seat (Fable).** Use the scans to sort the 144 round-4 seats, then read the
   digests and records. Every finding gets the game turn, the decision row, the visible state and a label: proven,
   plausible or speculative. Round 5 follows the same way.
4. **Sisay comparison (Fable).** Joe's loop wins in `..\CommanderAILab-play\runs\play-20261217-225020`, `-230240` and
   later (a `human-note.json` means a conceded loop, counted as Joe's win) against AI Sisay in the pods: does it ever
   assemble Selvala, Emiel, Agatha's Soul Cauldron, Bloom Tender, Cryptolith Rite or Mount Doom lines? Count how
   often opponents let Cryptolith Rite resolve while holding a counter.
5. **Write `docs/cedh/pods/fable-review-r4.md`** (then `-r5.md`): the brief's section 7 counts per deck, then each
   confirmed finding with state, decision, better line, cause, responsible executioner, general fix and scenario.
6. **Fixes (Fable).** One root cause at a time, at the shared level where several decks have it. Each fix needs a
   regression test that fails on the old build and passes on the new one. No decklist changes, no LLM in gameplay.
7. **Games (Opus subagents).** After each batch of fixes, one subagent at a time (pods and goldfish do not fit in
   memory together, at most 4 games at once):
   - goldfish gate, 48 a deck, compared seed by seed with the previous accepted build;
   - a 48-game varied-table pod round on fresh registered seeds (`docs/cedh/seeds.md`);
   - `pod_report.py`, `pod_losses.py`, `exec_bench.py` and `loss_review.py` on the result.
   The commands are in `docs/cedh/HANDOVER.md` under "Round procedure". The subagent reports paths and counts only;
   Fable checks the results before telling Joe anything.
8. **Report to Joe** in plain English: the biggest avoidable mistakes per deck and what fixed them.

## Rules (Joe's, unchanged)

Engine authoritative. Never claim a test or check ran if it did not. Never invent cards, decklists or results. No
LLM inside gameplay. No paid API use. Never commit credentials. Do not change decklists. Stop only processes you
started. Commit only your own files; push to `cedh-agent-v1`.
