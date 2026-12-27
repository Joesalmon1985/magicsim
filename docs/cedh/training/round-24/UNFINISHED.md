# What was left when round 24's repairs stopped (27 December 2026, 23:15)

Repairs stopped at the owner's wish, for the architecture review (docs/briefs/architecture-review-v11.md). Nothing here is in main.

- `unfinished-I.patch`: findings 17 (Necropotence stops at 19 life by the staple module's own rule), 51 (we die next turn, yet the search is held), and a speed attempt for gf-fresh-06 RogSi row 72. It breaks one test of test_enters_exec and one of test_bf_tutors; its own tests were not seen green.
- `unfinished-J.patch`: the Damping Sphere tax for spells with X and for retried payments. Untested.
- 9: open. RogSi spends both lands on Orcish Bowmasters before Jeska's Will.
- 27: cause found, no code. 66, 99, 29: see the R24-DONE files.
- 77, second part: a fault of the bridge (an exhausted convoke plan cancels the next payment); proposed change in the notes of agent B, not tried.
- Speed: gf-fresh-06 RogSi row 72 takes 50 to 90 s against 24 to 35 s on main.
- The register (data/training/failures.json) does not hold round 24's findings yet.
