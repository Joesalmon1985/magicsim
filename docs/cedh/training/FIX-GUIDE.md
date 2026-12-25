# Guide for a repair agent (round 21 on; `NN` is the round being repaired)

Several agents work in this one checkout on `wip/arch-mig`. Never another branch, never `git stash`, `checkout`, `reset` or `add -A`: commit your own files by path
(`git commit -m ... -- <paths>`), and look at `git diff -- <file>` first when a file is shared.

**For each failure on your list** (entry in `data/training/failures.json`, the reviewers' lines in `runs/tr-rNN/verdicts/findings-*.jsonl` and `games-*.md`):

1. Look at the recorded rows yourself. A reviewer can be wrong: then the answer is `no_mistake` with the evidence.
2. A repeat of a repaired failure means the first repair was too narrow. Find out why it did not act here (read its commit) and widen the rule; do not add a second one beside it.
3. Repair the general capability. No seeds, turns, game states or opponents' hidden cards in the code; what a seat cannot see does not count. No card is added to or taken from a deck.
4. Ask the pilot again at the recorded row; for a win line play it in the engine (`scripts/branch_replay.py`, one game at a time, your own port base), because a win that is right on paper has
   failed there before.
5. A test with the recorded position that fails without the repair, and a second one where the old play was right. Then the test files next to what you changed.

**Not to be broken:** goldfish decisions stay as they are unless the failure is a goldfish one; winning and developing modules do not import `interact` (`tests/test_interact_separate.py`); the frozen
reference files (`tests/test_reference_freeze.py`); Necropotence's limits; mulligans.

**Commits:** one for each repair or small group, naming the F-ids, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Do not push, and leave the ledger alone: hand over
`id | fixed or no_mistake | commit | test file | one line why` instead.

**Never:** `scripts/setup.ps1`, Maven, anything in `CommanderAILab/upstream` or `~/.m2`, `runs/human-*`, stopping a process other than one you started, by its exact PID.
