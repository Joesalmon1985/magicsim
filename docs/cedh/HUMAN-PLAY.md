# Human play against the cEDH AIs: setup, games and hand-over (17 Dec 2026, about 23:45)

Written by the coordinating session as it stops. It covers Joe's own games against the AIs. The development state
(the loss-driven rounds, builds, reviews) is in `docs/cedh/HANDOVER.md` and `docs/cedh/pods/REPORT.md`.

## The play folder

`C:\Users\joesa\Documents\Cursor\CommanderAILab-play` is a git worktree of this repo, **detached at `c36b76e`**,
so the development session's work can't change the AIs mid-game.
- Junctions (gitignored targets shared with the main checkout): `upstream` → `..\CommanderAILab\upstream`,
  `data\xmage-client` → `..\CommanderAILab\data\xmage-client`, `engine-tools\target` →
  `..\CommanderAILab\engine-tools\target`.
- It runs with the main checkout's `.venv`. Python imports `commander_lab` from the play folder, because the
  launchers start there.
- Untracked files there, written by the coordinating session:
  - `joe-vs-top3.cmd`, `joe-vs-3-bluefarm.cmd` and `human-seat.cmd`;
  - `configs\cedh\joe-vs-top3-<deck>.toml` (4 files), `joe-vs-top3-current.toml` (rewritten every launch) and
    `joe-vs-3-csi-bluefarm.toml`.

**Moving it to a newer build:** do this only when no game is running (check for `commander_lab play` processes).

```powershell
cd C:\Users\joesa\Documents\Cursor\CommanderAILab-play; git checkout --detach <commit>
```

Check `git diff --stat <old> <new> -- patches` first. If the engine patches changed, the shared
`upstream\mage-bench` must be rebuilt to match, so ask the development session.

**Pending:** move the play folder to `ldd-b5` (`983579d`, validated: 316 tests passed). That's the build round 5
runs on, so same-seat games replay with identical opponents. It wasn't done because Joe was mid-game.

## Launchers

| Command (in the play folder) | What it does |
|---|---|
| `.\joe-vs-top3.cmd <deck>` | Joe plays `<deck>` (bluefarm, kinnan, rogthras or sisay; default bluefarm) against the three best current decks: Blue Farm and Kinnan on CSI-001, RogThras on CSI-001-basic. Each game gets a fresh random seed, kept in the record. Ports from 31171. |
| `.\human-seat.cmd next <deck>` | Joe plays exactly an AI seat of a finished pod game: same seed and seating, the other seats' AI pilots. It's blind until played. It reads `runs\pod-rN-manifest.json` (`scripts/human_seat.py`, committed `72a898f`). It warns when the play folder's build differs from the round's. Progress is kept in `runs\human-seat\`. |
| `.\human-seat.cmd compare` | Joe's result against the AI's in every same-seat game played. |
| `.\joe-vs-3-bluefarm.cmd` | Joe (Blue Farm) against three AI Blue Farms (the first evening game). |

`human-seat` is tested only up to the config it writes: the seed and seat order match a round-4 game. A full game
through it has not been played yet. Round 5 had finished Sisay seats at 23:30.

## Joe's games against the AIs (17 Dec)

| # | Run (play folder `runs\`) | Joe's deck | Opponents and build | Result | Notes |
|---|---|---|---|---|---|
| 1 | play-20261217-212001 | Blue Farm (record says Kinnan: he picked the deck in the join dialog) | BlueFarm, RogThras, Sisay; 99690f6 | Won, game turn 20 | Voice of Victory, then Oracle and Consultation; the AIs couldn't respond. |
| 2 | play-20261217-212947 | Blue Farm | same; 99690f6 | Won, game turn 20 | Same seed as game 1 (a fixed seed then). Fierce Guardianship on the AI's Gifts, then a long chain into Oracle. |
| 3 | play-20261217-215105 | Blue Farm | same; 99690f6 | Won, game turn 24 | Found answer-casting bugs: Sisay's Force of Will was paid in part and cancelled, and RogThras declined Louisoix's Sacrifice's sacrifice option. Both fixed in `a9a7f39`. |
| 4 | play-20261217-225020 | Sisay | BlueFarm, RogThras, Kinnan; c36b76e | Won by loop, conceded to avoid playing it out | `human-note.json`. A counter war at the end was case 5 (no stop). Possible miss: Kinnan's Pact on Cryptolith Rite (the "Rite watch item"). |
| 5 | play-20261217-230240 | Sisay | same; c36b76e | Won by loop (Silence), conceded | `human-note.json`, confirmed by Joe. Rite uncontested again. |
| 6 | play-20261217-231539 | Sisay | same; c36b76e | Won by loop, game turn 17, conceded | `human-note.json`. RogThras's Flare of Denial hit Selvala on turn 13. |
| 7? | play-20261217-232650 | (started about 23:26) | | not checked | Started as this session stopped. |

In conceded-loop games the AIs played on, so `game.json` names an AI winner. The `human-note.json` beside the
record is the authority on Joe's result.

## The blind goldfish benchmark (`runs/human-bench`, `scripts/human_bench.py`, `human-bench.cmd`)

- Joe played 7 of the 29 games (H01–H07), then ended it early. The results are in
  `docs/cedh/bluefarm/human-benchmark-results-1.md` (Joe won 5 of 7).
- **22 games (H08–H29) are still blind.** `runs/human-bench/key.json` is the hidden key. Under the addendum this
  set is the independent human benchmark: never used to tune the AI, and its key stays unopened.
  `human-bench.cmd next` resumes it.

## Other sessions at hand-over

- The development session ("Magicsim: line execution, then all 4 cEDH pilots") was told to stop at its next safe
  point and update `docs/cedh/HANDOVER.md`.
- Joe started a **Fable** analysis session, read-only on code. It writes `docs/cedh/pods/fable-review-r4.md`
  and -r5. Its prompt is in the coordinating chat.

## Human goldfish benchmark (19 Dec 2026)

Joe replays reviewed AI goldfish losses on the same deal: see `docs/cedh/HUMAN-GOLDFISH.md`
(`scripts/human_goldfish.py`, play worktree `..\CommanderAILab-hgold` at tp-b8, `Play Sisay Goldfish Benchmark.exe`).
Its key (`runs\human-goldfish\<deck>\key.json`) is private: do not show it to Joe.

## Racing the three fastest pilots (22 Dec 2026)

`race.cmd <deck>` in the play worktree `..\CommanderAILab-race` (detached at a tested commit; `upstream` -> `mage-bench-b16-up`, the engine the
rounds use, so no setup.ps1): Joe against Kinnan, Blue Farm and Sisay on their goldfish settings (they race and stop nobody;
`--interactive` gives them their answers), on a seed no recorded game used, in a random seat. `scripts/race.py`.

- Records: `runs/human-race/play-*/<game>/`. Joe's own decisions, hands and boards are in `privileged/server_game_events.jsonl`.
- A line typed into the console while the game runs is a note (`notes.jsonl`), placed at its move in `review.md`.
- `race.cmd review` rewrites the newest game's review; every entry has a number (`12.3`) that a remark can name.
- Do not show Joe hands or winners of games not played yet. `runs/human-race` is never pruned.
- Move the folder to a newer commit only after a full suite and only when no `commander_lab play` / `race.py` process runs.
