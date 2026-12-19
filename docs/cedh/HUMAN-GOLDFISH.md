# Human goldfish benchmark (19 Dec 2026)

Joe pilots a deck in XMage on **the exact deal an AI seat of that deck lost** in a recorded goldfish game, against the
same opposing AI decks and pilots, to test whether a human finds a faster line than the reviewed AI. Generic per deck:
`scripts/human_goldfish.py` (sisay now; bluefarm, kinnan, rogthras need no new code).

## Confidentiality (Joe's rule)
Joe must not be told his opening hand, library order, which deck originally won, when an opponent wins, the original
AI's mistakes or the review's analysis. All of it lives in `runs/human-goldfish/<deck>/key.json` (gitignored) and in
`compare-<n>.md`. Launcher output is limited to: game number, seat name to join as, his deck, opponents' deck names,
played / not played. Never print, commit or relay `key.json`. Numbers are assigned by a seeded shuffle so the order does
not reveal the tier. Public state: `set.json`, `progress.json`.

## Pieces
- **Play worktree** `..\CommanderAILab-hgold`, detached at the round's build (tr-r07 = tag `tp-b8`, `f6232f24`), with
  junctions `upstream`, `data\xmage-client`, `engine-tools\target` into the main checkout. The launcher warns if its
  commit differs from the round manifest's build. Untracked there: `human-goldfish.cmd`, `exe-src\GoldfishBench.cs`,
  `Play Sisay Goldfish Benchmark.exe` (copies of the cmd/source are in `scripts\goldfish-exe\`).
- **State** (main checkout) `runs\human-goldfish\<deck>\`: `set.json`, `key.json`, `progress.json`, `configs\`,
  `compare-<n>.md`, `dealcheck\`.

## Commands (main checkout `.venv`; Joe uses the hgold launcher)
```
python scripts\human_goldfish.py select --deck sisay --round tr-r07 --n 10   # choose games, write set.json + key.json
python scripts\human_goldfish.py list|status|play|record|compare|dealcheck|startcheck --deck sisay ...
```
Joe: double-click `Play Sisay Goldfish Benchmark.exe` (menu: type a number, Enter = next unplayed, q = quit), or in
PowerShell `cd ..\CommanderAILab-hgold; .\human-goldfish.cmd sisay list | next | <number>`. After each game the run is
linked to the number automatically and the menu returns.

**Selection** (`select`): the deck's reviewed seat lost a goldfish (`gf`) game, verdict `q1 == no`, class `nothing` first
(high, medium, low confidence) then `reasonable`; `yes`/`uncertain`/`mistake` verdicts are excluded; records complete
(game.json, every seat's decisions, privileged events) and an engine seed. One seat per game, with variety in opposing
decks, seat position and single/duplicate table. key.json records `tier` = `nothing` or `reasonable/uncertain`.

**Reproduction**: `[sim] seed = engine_seed`, `rotate_seats = false`, seats in the recorded order with the same names,
the original run's resolved decklists, the original goldfish `agent_config` per seat (the other Sisay of a duplicate
table stays AI), the original `[game]` limits but 240 min runtime / 120 stall, bridge caps 3000 / 9000, full recording.
Only the chosen seat becomes `human` under its own name. Ports `39171 + 40n`. While Joe plays, a watcher compares his
opening seven with the recording and prints only OK / FAILED (nothing when he mulligans).

**Caveats**: the engine's starting-player choice and hash-ordered lists (partner commander order, mana colour lists)
are not seed-controlled; the AI picks by index from them, so the deal is reproduced exactly but a later AI colour pick can
differ. Once Joe's actions differ, shuffles and draws diverge naturally; `compare` reports the first divergence of each opponent.

**Deal check** (`dealcheck`): the original AI pilot is put back in the chosen seat for 4 game turns; every seat's
decision records must match the original for at least 10 decisions (opening seven, mulligans, first plays), partner-commander
order, object ids of partner commanders and hidden-card hashes being masked. Result 19 Dec 2026, games 1-3 of the sisay
set: PASS (seat decisions identical for 23-40 decisions; first differences only a mana-colour index pick or partner ordering).

**Compare** (`compare <n>`, private): per own turn human vs original actions, mulligans, opening seven, earliest
difference, opponent divergence, outcome. Mana payment and trigger targets are in the human run's
`privileged\server_game_events.jsonl`.

## Repeating for another deck
1. `python scripts\human_goldfish.py select --deck kinnan --round <round> --n 10` (needs `runs/<round>/verdicts/<Deck>-gf.jsonl`,
   cell configs and manifest, in the same format as tr-r07).
2. Move the play worktree to the round's build if different (`git -C ..\CommanderAILab-hgold checkout --detach <tag>`), only
   when no game is running.
3. `dealcheck --deck kinnan 1 2 3`; copy the exe as `Play Kinnan Goldfish Benchmark.exe` (the deck comes from the name; source
   `exe-src\GoldfishBench.cs`, `%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:winexe /reference:System.Windows.Forms.dll`).

## Benchmark 2 (methodology v4)

A second Sisay benchmark (built with five games, below) on the newest accepted build, kept apart from benchmark 1 (whose state, set and play
worktree `..\CommanderAILab-hgold` at tp-b8 are never changed by these commands).

```
python scripts\human_goldfish.py --set v2 select --deck sisay --round tr-r07 tr-r08 tr-r09 --n 10 --include-slow-wins --build tp-b10
python scripts\human_goldfish.py --set v2 dealcheck --deck sisay 1 2 3 ...      # short AI-in-the-seat deal check
python scripts\human_goldfish.py --set v2 baseline --deck sisay 1 2 3 ...       # full AI-only games, private
python scripts\human_goldfish.py --set v2 play|list|status|compare --deck sisay ...
```
- **`--set v2`** (or the `HUMAN_GOLDFISH_SET` environment variable) puts the state in `runs\human-goldfish\sisay-v2\`;
  the launcher `human-goldfish.cmd` that `select --build` writes into `..\CommanderAILab-hgold2` sets it, so Joe's command is
  `cd ..\CommanderAILab-hgold2; .\human-goldfish.cmd sisay next`. The exe works too: the cmd next to it pins the set (see "Benchmark 2 as built").
- **`select --round R1 R2 ...`** takes the reviewed games of several rounds. **`--include-slow-wins`** adds reviewed games the
  Sisay seat won on an own turn above `--slow-turn` (default the deck's goldfish target, 6); the review filter is unchanged
  (verdict `q1 == no`, class `nothing` or `reasonable`, complete records), so a slow win needs a verdict row. Variety: after tier
  and confidence, a candidate is penalised for the same opponents, seat position and table type as a chosen game, the same
  engine (the planner's last non-dormant `plan.line` in the seat's decision records, else a card name in the review text) and an
  opening hand sharing 40%+ of its cards. key.json records `kind` (`loss` / `slow-win`), `engine` and the game's own `round_cfg_round`.
- **`--build <tag>`** creates or moves `..\CommanderAILab-hgold2` to the tag (detached, clean tree only), links `upstream`,
  `data\xmage-client` and `engine-tools\target`, and records `play_tree` and `build` in key.json; every command then uses that
  tree (play, dealcheck, startcheck, baseline), and `play` warns if it is not at the pinned commit. The pin is the benchmark's
  fixed build: later automated rounds must use other worktrees.
- **`baseline <n...>`** plays each game with all four seats on their AI pilots on the pinned build, for the whole game, with
  the same in-process server and `seed = engine_seed` that `dealcheck` uses (not `commander_lab sim`, whose game seed differs),
  `PYTHONHASHSEED=0` (it restarts itself with it) and the human game's limits (60 min, 20 min stall unless changed). The result
  (winner, own turns, the seat's win turn, mulligans, opening seven, engine, whether the deal equals the recorded one, build) is
  written under `"baseline"` in key.json and nothing but "baseline recorded" is printed. `compare <n>` shows it beside the human's game.
- Confidentiality is as for benchmark 1: set.json and `list` carry only number, seat, opponents and played / not played.

## Benchmark 2 as built (19 Dec 2026): five Sisay games on tp-b9

- **Set**: `runs\human-goldfish\sisay-v2\` (`--set v2`), five games from round tr-r07, chosen with
  `select --set v2 --deck sisay --round tr-r07 --n 5 --allow-uncertain --exclude-set sisay --order longest --build tp-b9`:
  reviewed goldfish games the Sisay seat lost with no faster line found (verdict `q1` = `no` or `uncertain`, class
  `nothing` / `reasonable`; never `yes` / `mistake`), none of benchmark 1's games (read from its public `set.json` only),
  longest losses first with the usual variety penalty. What the games are stays in `key.json`.
- **Play tree** `..\CommanderAILab-hgold2`, detached at `tp-b9` (`6bfbfe03`). Untracked there: `human-goldfish.cmd` (sets
  `HUMAN_GOLDFISH_SET=v2`), `exe-src\GoldfishBench.cs`, `Play Sisay Goldfish Benchmark 2.exe`.
- **Pinned engine**: the tree's `upstream` is a real folder whose `mage-bench` is a junction to
  `C:\Users\joesa\Documents\Cursor\mage-bench-hgold2`, a copy of the built live engine as it stood with engine patches
  0001-0013 (before 0014). Its `classpath.txt` files point at a private Maven repository `C:\Users\joesa\.m2-hgold2`, so
  rebuilding the live engine or `~\.m2` does not change the benchmark's deals. `engine-tools\target` is a real copy too.
  `pin-engine` does the same for another tree:
  `python scripts\human_goldfish.py --set v2 pin-engine --deck sisay --dest <new engine folder> --m2 <new repo folder>`.
  key.json records `engine_root`; `play` warns if the tree's engine is not that one. Never rebuild or patch the copy.
- **Same AI as the baseline**: the human game and `baseline` both run the opponents with `PYTHONHASHSEED=0` and
  `COMMANDER_LAB_DETERMINISTIC=1` (pilot limits counted, not timed).
- **Ports**: games use `39171 + 40n`, checks and baselines `39800 + 40n`, clear of training rounds (30000-36999).

### Recording that survives a closed window (I-041)
`play` (and the exe menu) now starts a small detached runner with no console of its own. The runner opens the game in
its **own window** and waits for it. When the game ends, the runner writes the attempt to `progress.json`. It also writes
the attempt as soon as the run folder exists. Closing the menu window therefore neither stops the game nor loses its record.
Closing the game window abandons the game: the attempt is then recorded as `interrupted` with the last turn reached, and
`compare` still compares it as far as it goes (marked PARTIAL). Decision files are written per decision
(`buffered_recording = false` in the generated config). Only one game runs at a time (`running.json` lock); the list shows
`running now` for it.

### Joe's launch
Double-click `C:\Users\joesa\Documents\Cursor\CommanderAILab-hgold2\Play Sisay Goldfish Benchmark 2.exe`, type 1-5
(Enter = next unplayed). Or in PowerShell: `cd C:\Users\joesa\Documents\Cursor\CommanderAILab-hgold2; .\human-goldfish.cmd sisay next`.

### Running the script from a worktree
`HUMAN_GOLDFISH_ROOT=<main checkout>` makes the script use that checkout's `runs\` (state and reviewed rounds), so a dev
worktree's copy can work on the real state before it is merged.

### Readiness gate
`human-goldfish.cmd` refuses to start anything, and says the benchmark is not ready yet, while a `NOT-READY.txt` sits next
to it (create it while preparing a set; delete it when `baseline` and `startcheck` pass). Benchmark 2's cmd also refuses
while the main checkout's `scripts\human_goldfish.py` lacks the detached runner (`def cmd_run`), i.e. until this branch is
merged, because the launcher always runs the main checkout's script.

### Checks done for benchmark 2 (19 Dec 2026)
- Engine copy against the live 0013 engine: the same two deals, four game turns each, on tp-b9. The decision streams of
  every seat were identical, and every seat's opening hand equalled the original recording.
- `baseline 1-5` recorded (private). No deal was replaced.
- `startcheck 1-5`: the table is ready, the human config matches the baseline config, and the pinned engine is in use.
- A closed-window test on a throwaway copy of the set. With the menu killed, the runner and the game kept going. With the
  game window killed, the attempt was recorded as `interrupted` and the lock was cleared.
