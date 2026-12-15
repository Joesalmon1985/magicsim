# SCS-001 handover (brief complete, 15 Dec 2026)

Start with [REPORT.md](REPORT.md), which has every deliverable, the commands and the integration status. Then read
[diagnostic/round1-report.md](diagnostic/round1-report.md) for the round, its findings and the backlog.
Architecture and file ownership are in [README.md](README.md); the instructions given to subagents are in
[agent-brief.md](agent-brief.md).

## State

* Branch `staple-card-specialist` (pushed), worktree `C:\Users\joesa\Documents\Cursor\CommanderAILab-scs`.
  Merged into `cedh-agent-v1` on 15 Dec 2026 (fast-forward to c57488a, which includes iterations 05-09). Not in
  `main`. SCS is off by default.
* All 136 catalogue cards have advisers. 719 tests pass, including 12 engine-prompt tests from round 1.
* One diagnostic round has been played: `runs/scs-round1` (local, gitignored), SCS at ba6f032, CCA at dda320e.
  Six problems it exposed are fixed and tested: two self-inflicted Pact losses, Sol Ring lost to supersession,
  pitched Force of Will at value spells, Imperial Seal for a Signet, and pain-land value.
* `..\CommanderAILab-scs-replay` is a detached worktree at ba6f032, used to replay the round with the exact code
  that played it. Remove it with `git worktree remove ..\CommanderAILab-scs-replay` once round 1 needs no
  re-analysis.
* The agent worktrees `..\CommanderAILab-scs-<name>` (wip branches, all merged and pushed) can be removed the same
  way.

## Agreements with the cEDH lead (keep)

* SCS owns its catalogue cards' behaviour. When CCA state exists, SCS defers on line-piece cost protection and on
  tutor targets that reach the plan's missing piece. Deck-specific intelligence (commanders, lines.toml, Sisay
  tiers, Kinnan outlets, Thrasios) stays with CCA.
* Lab sharing: the lead's runs use ports 17400 and up, one at a time; SCS uses 17171. Ask the lead before starting
  a round, and start only after its runs log "session ready".
* The lead fixed CCA's own Pact bug in ce7f274; the SCS-side veto remains as a second guard.

## Next steps (owner's choice)

1. Decide whether SCS should be on by default. Further SCS work goes on `staple-card-specialist`; coordinate with
   the cEDH lead before pushing to `cedh-agent-v1` again.
2. Backlog items 1-3 from round1-report.md: draw-punisher penalties on self-paying activations, combination
   grading that requires an outlet, and per-reservation statistics with a verdict cache.
3. A second diagnostic round with the fixes (`--run-id scs-round2`), then add engine-prompt picks from it.
