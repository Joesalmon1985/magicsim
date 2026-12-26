# Interactive games: brief for reviewers

READ ONLY: no code changes, no commits, no engine, no games, nothing stopped, no file deleted. Write only your two result files (below) and
scratch files in your own new subfolder of the session scratchpad you are given. Python: `.venv/Scripts/python`, one process at a time, below
normal priority. Never open anything under `runs/human-*`, or a `key.json`.

The aim is better play, not an explanation for every loss. A seat that decided reasonably on what it saw and lost to better cards or better play has
**nothing to improve**: that is a valid verdict, and a common one. Do not invent mistakes. Write "unsure" with what would settle it.

## First: is the deck played to its plan?

Before the single plays, one line for each seat: did it do what its deck is for, and by when? A play can be legal, paid and harmless and still be wrong for the deck. The plans are
in `docs/cedh/strategy-guides.md` and `PRIMERS.md`. Enter a departure under question 0.

* **RogSi** is a turbo deck: a win attempt, Ad Nauseam or Necropotence on turns 1 to 3. A seat without one by turn 3 needs its cause named: no mana, no card, or a play not
  found. **Silas Renn cast is always a mistake** (owner's ruling, 26 Dec 2026; F-324): 18 of 32 seats of tr-v9 did it, and six reviewers read past it.
* The same question for the others: Blue Farm's engine or fast win, Kinnan's big mana, Sisay's searches, RogThras's engine, Hashaton's discard and token.

## Where to start

1. `docs/cedh/training/FAILURES.md`: the distinct failures already known, with their ids (F-001 ...).
2. `runs/<round>/incidents.md`: what `scripts/incidents.py` found in all interactive games, NEW signatures first. Rows per game are in
   `runs/<round>/incidents.jsonl`. When the file is not there yet, start from the game itself. An incident is a pointer, not a verdict: it can be wrong, and it does not see
   everything (a line nobody recognised, a slow plan, a wrong target with a plausible reason).
3. The game: who won, by which key steps, and the last moment each could have been stopped.

Spend your time on **new, distinct, significant** failures. A known one gets its id, seat and rows, one line, and nothing more, unless it happens although the build
of the round has its fix (say so: it is opened again), or the case shows a different cause. A fix that worked in the game is worth one line too.

## The five questions, for every losing seat

Answer each with record rows (1-based lines of `decisions/seatN.jsonl`).

1. **Could it have won sooner?** The first turn a win was available with what the seat had, and the exact sequence and mana. Run the pilots' own win search
   offline, with its quick gate open as well as shut (`may_win`, `near`); it shares the pilot's blind spots, so also ask what the board does that no known line names.
2. **Would that attempt have succeeded against the available interaction?** Who could have stopped it, with which untapped mana and cards; and what of that the seat could know.
3. **Could it have prevented the winner's victory?** Go through the winner's tutors, engines, shields and finishers. At each: what did the seat hold, what could it pay,
   did the engine offer it, what reason did it give? One of: threat not recognised; recognised too late; answer held, not identified; answer spent earlier on something
   smaller; no answer held, though one could have been searched for or kept; nothing possible. If another seat was better placed, say which.
4. **Could it have better protected its own attempt?** What stopped it, and which protection was in reach: in hand, in play, or a search away.
5. **Could it have recovered or developed more efficiently?** After a stopped attempt or lost pieces: what the next turns were used for. Mana and cards left unused, turns lost
   holding back without a gain, or racing on with the winner's threat on the table.

## What may be held against the pilot

* Judge by what the seat could see at that row: its hand, all boards and graveyards, the stack, open mana, cards shown or searched for in the open, deck lists' commanders.
* Hidden hands and library order are for hindsight only: to say whether an attempt would have worked or what would have happened. Mark such sentences "hindsight". They never make a
  choice a mistake, and never go into a proposed improvement.
* A choice that was right on the odds and lost is no mistake. One that was wrong and did not matter is still a finding (cost: small).
* Mulligans are paused: judge from the hand that was kept.
* Never name a deal, seed, turn or board as the thing to fix. The improvement is a general capability.

## Tools

`scripts/rec_view.py <game folder> <seat name> --turn A-B [--full]`; the server's own record in `<game folder>/privileged/server_game_events.jsonl` (what really happened, which may differ from
what the pilot said it did); `runs/<round>/stats/summary.json`, `summary.md` and `quality.jsonl`; `runs/<round>/audit`. Answers and their scope: `commander_lab/agents/csi/cardfacts.py`
and the staple registry. Lines: `data/cedh/lines.toml`, `docs/cedh/combination-catalogue.md`. Deck lists: `decks/benchmark/cedh-pod-v1/`; never assume a card that is not in the list. Card texts
come from the repository's data, not from memory.

## What to write

**1. The verdict**, `runs/<round>/verdicts/<cell>.md` (or the folder you are given): how the winner won (key steps by row and turn, last moments), then one section for each losing seat with the five answers and one
general capability that is missing, or "nothing to improve". For each failure its class and ledger id, or "new". Known failures in one line. The winner's own mistakes, if any, in a short list.

**2. One JSON line for each finding**, in a file of your own, `runs/<round>/verdicts/findings-<your letter>.jsonl`:

```
{"cell": "ia-fresh-02", "seat": 1, "deck": "RogSi", "question": 3, "turn": 4, "rows": [170, 171], "sure": "certain", "class": "shared_planner", "failure": "F-052", "title": "", "capability": "reserve_means"}
{"cell": "ia-fresh-02", "seat": 0, "deck": "RogThras", "question": 5, "turn": 5, "rows": [201], "sure": "on odds", "class": "resources", "failure": "new", "title": "A general sentence that names the behaviour", "capability": "development"}
{"cell": "ia-fresh-02", "seat": 3, "deck": "BlueFarm", "question": 0, "turn": null, "rows": [], "sure": "certain", "class": null, "failure": null, "title": "nothing to improve", "capability": null}
```

* `question` 1 to 5; 0 for a whole seat or for an odd play outside the five. `turn` is the table round (the `turn` field of the rows). `rows` count from 1.
* `sure`: `certain` (the records prove it), `on odds` (right on average, or it rests on cards not seen), `unsure`. Unsure ones are listed and not entered in the ledger.
* `class`, where the cause lies, one of: `engine` (engine or bridge), `game_state` (the pilot's picture of the game is wrong), `card_specialist` (one card), `deck_planner`, `shared_planner`,
  `execution` (decided rightly, done wrongly), `threat_assessment`, `resources` (mana, cards, life). When unsure of the cause, say so in the verdict and give the likeliest.
* `failure`: an id of the ledger, `"new"`, or `null` when there is nothing to improve. Before `"new"`, look for the behaviour in `FAILURES.md`: the same cause with another card is the same failure.
* `title` only for new ones: the behaviour in general words, no deal, no turn. The same words from two reviewers make one entry.
* `capability`: one of the names at the end of `FAILURES.md`.
* Add `"works": true` with a ledger id when you saw a fix work in this game.

Every losing seat has at least one line. Check your file with `.venv/Scripts/python scripts/failures.py --add <round> <your file>`: it writes nothing without `--write`, and names lines it cannot take.

## Final message

At most 400 words: for each game the winner, the turn and the decisive step; every NEW finding with seat, rows, question and how sure; known failures as counts by id; fixes that failed or worked; the number of seats with
nothing to improve.
