# Playing a moment again: `scripts/branch_replay.py`

A recorded game is played again in XMage from its seed. All four seats give their recorded answers (`commander_lab/agents/scripted.py`) until a chosen
decision; there one answer is changed, or the pilots simply take over, and the game goes on for real. This is steps 4 to 6 of `METHOD.md` section 4.

```powershell
$g = "runs\tr-r17-ia-fresh-05"                                          # a game folder, or a run folder with one game
python scripts\branch_replay.py $g --at 0:55                            # today's pilots from line 55 of decisions/seat0.jsonl
python scripts\branch_replay.py $g --at 0:55 --live --alt 'wait={"choice": "no"}' --alt 'song={"pick": "Swan Song"}' --until turn 12
python scripts\branch_replay.py $g --at 0:55 --code f0cea1b --repeat    # the pilots of that commit; each game twice, compared
python scripts\branch_replay.py $g --at end                             # the whole record, no pilot
python scripts\branch_replay.py --spec moments.json --label mine        # many moments
```

**Answers.** `{"pick": "name"}` takes the option with that name or text (`"action": "cast"` narrows it); anything else goes to the bridge as it stands
(`{"choice": "p14"}`, `{"attackers": "all"}`). A list, or `--answer` again, goes on to the seat's next prompts; one with `"when": "target"` waits for the
next prompt that holds those words, and the pilot answers the prompts between. A choice that is not offered, or that XMage refuses, ends the trial.

**Who plays afterwards.** All four seats: today's pilots, or those of `--code`. `--keep others` (in a spec: `keep`, or `new` for the opposite): these seats go on
giving their recorded answers for as long as their prompts are the recorded ones; then the pilot takes them over too.

**The check.** Every prompt is compared with the record: kind, words, round and step, place in the engine's event count, options, board, stack. At the first difference
the game stops, both prompts are shown and the moment counts as *not reached*. Object ids may differ if each keeps standing for the same object; two fields newer
engines add (patches 0021, 0022) are left out. Afterwards the new record is compared with the old one up to the takeover, answers included.

**What the pilots remember.** Behind each scripted seat its pilot is asked every prompt, in the game's order, and its answer is thrown away. With the recorded build
that is exactly the pilot that played. With other code it may have wanted something else on the way and remember a plan that never happened:
`pilots_on_the_way` counts those answers and names the first. When that number is large, or the first is on the same turn, choose an earlier row.
The pilot is not asked about a changed answer; it sees what came of it at its next prompt.

**Result:** `runs/branch-<label>/results.json`, one entry a game in the order asked:

| key | |
|---|---|
| `reached`, `why` | the position was reached and the game after it can be judged; else the reason |
| `game`, `source`, `at` | the new record (an ordinary game folder; `game.json` has `branch_of`), the old one, the decision |
| `takeover` | `seq` (first engine event after it), `turn` (the round, as in rows), `game_turn`, `seats`: each seat's first own row |
| `status`, `winner`, `turns`, `recorded` | the end, and the recorded end. `stopped` (`--until turn N`, spec `turns`): no winner, the seats conceded; ignore events from `stopped.seq` on |
| `after` | what each seat did, from the engine's log, not from what the pilot said |
| `same_game`, `against_record` | prompt by prompt; the first difference with both answers |
| `changed`, `not_given` | the changed answers sent, and those whose prompt never came |

From Python: `from branch_replay import run; run(specs, label, port_base, code=None)`. Spec: `id`, `round` and `cell` (or `game`), `seat`, `row`, optional `change`,
`new` or `keep`, `turns` (players' turns after this one). One bad moment does not stop the others; games with the same four decks share one engine.

**Limits.**
- It needs the record: `game.json`, all four decision files, the round's config and the deck files. A pruned round cannot be played again.
- Same engine, same deal. An engine patch that changes prompts or their order makes old records *not reached*; that is a true answer, not a fault of the pilot.
- After the takeover the deal and each seat's random stream are the same, but another action can use up random numbers and so change later draws. One trial shows what
  can happen, not how often.
- Refused: `runs/human-*`, deals of a tournament whose seed is not marked spent in `seeds.md`, and any start while a person plays.
- Only when the coordinating session has given the engine slot (`METHOD.md` section 8). Processes run below normal priority; `branch.log` warns if one does not.

**What is proved** (24 Dec 2026; `tr-r17-ia-fresh-05`, 228 prompts, Hashaton wins on turn 9; engine and pilots of its own commit, f0cea1b)

| | |
|---|---|
| the whole record, no pilot | the same game: 228 of 228 prompts and answers, same winner, same turn |
| its own pilots from Hashaton's row 30 | the same game: 228 of 228; from Kinnan's row 25 too |
| one answer changed: no copy of Dack Fayden (row 62) | another game: Kinnan wins on turn 19 |
| one answer changed: Lion's Eye Diamond held (row 55) | cast later in the same turn: other prompts from row 55 on, the same winner on the same turn |
| cut off two turns after row 30 | stopped there, no winner |

Played since with other games and later builds (24 and 25 Dec, `runs/branch-v8-*`): interactive and goldfish games of rounds 17 and 18, taken
over by pilots of a later commit; every one reached its row with the record's own prompts before it. Four concessions at once left one cut game standing, which cost three
minutes and the engine session; they are now repeated one by one, and the next cut game ended at once.

Without an engine, all 24 games of tr-r17 (30,531 prompts) ran through the scripted seats against their own records with no difference. Not yet seen in the
engine by this page's author: a false record caught. Seen on 25 December: `--keep` (a kept seat leaves its record at the first question that differs) and a replayed game played on again.
