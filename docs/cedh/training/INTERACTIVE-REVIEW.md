# Why did this seat lose? Brief for reviewers of interactive games

READ ONLY: no code changes, no commits, no engine, no games, nothing stopped, no file deleted. Write only your verdict files and
scratch files in your own new subfolder of the session scratchpad you are given. Python: `.venv/Scripts/python`, one process at a
time. Never open anything under `runs/human-goldfish` or `runs/human-race`, or a `key.json`.

Interactive games: every seat may counter, remove and protect. For EACH LOSING seat answer, with record rows:

1. **Could it have attempted a win sooner?** The first turn a win was available with what the seat had, and the exact sequence and mana.
   Run the pilots' own win search offline, with its quick gate open as well as shut (`may_win`, `near`).
2. **Would that attempt have succeeded?** Say which opponents could have stopped it (untapped mana, cards you can see in the records)
   and whether the seat could have known. You may read hidden hands to answer this, never to call the seat's choice a mistake.
3. **Could it have stopped the winner?** Go through the winner's key spells and abilities: tutors, engines, shields, finishers. At
   each, what did the seat hold, what could it pay, did the engine offer it, and why did it pass (the pilot's stated reason)?
   Which of: threat not recognised; recognised too late (an earlier piece was the one to stop); answer held but not identified;
   answer spent earlier on something smaller; no answer held, though it could have tutored for one or kept one; nothing possible.
4. **Could it have better protected its own attempt?** Attempts that were stopped: by what, and what protection was in reach.
5. **Was the balance right?** Turns or mana lost holding back, protecting or disrupting without a gain, and the opposite: racing on
   when the winner's threat was on the table. Compare with how fast the seat could have been in goldfish play.

Judge by what the seat could see. Another seat might have been better placed to answer: say so. Mulligans are paused: judge from
the hand that was kept. A loss with nothing to improve is a valid verdict. Do not invent mistakes; write "unsure" with what would
settle it. An odd play is a finding even when it did not decide the game.

Tools: `scripts/rec_view.py <game folder> <seat name> --turn A-B [--full]`; decision rows in `<game folder>/decisions/seat<N>.jsonl`;
the server's record of what really happened in `<game folder>/privileged/server_game_events.jsonl`; `runs/<round>/stats/summary.json`
(missed disruption candidates); `runs/<round>/audit` or win_audit's output. Answers and their scope: `commander_lab/agents/csi/cardfacts.py`
and the staple registry. Lines: `data/cedh/lines.toml`, `docs/cedh/combination-catalogue.md`. Decklists: `decks/benchmark/cedh-pod-v1/`;
never assume a card that is not in the list. Card texts from the repo's data, not from memory.

Verdict file: `runs/<round>/verdicts/<cell>.md`: how the winner won (its key steps by row and turn, and the last moment each could have been
stopped), then one section per losing seat with the five answers and one general capability that is missing (never a deal, seed or turn).

Final message, at most 400 words: per game the winner, turn and decisive step; every finding with seat, rows and question number, marked
certain / on odds / unsure; then the capability gaps seen more than once, with the number of seats.
