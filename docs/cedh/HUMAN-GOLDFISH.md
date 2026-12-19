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
