# The native pilot ("E"): architecture

Started 2 January 2027 from the brief in `docs/briefs/native-pilot-2jan.md`. The pilot is a player inside XMage's engine
(`commanderlab.pilot.NativePilot`), about 3,000 lines of Java in `native-pilot/src`. Results are in `RESULTS.md`; this note says what
the parts are and why.

## The idea

Pilot D plans outside the engine and asks it over a connection what may be done. The native pilot thinks where the rules are: it copies
the game, carries an action out on the copy with XMage's own code, and looks at what happened. There is no second rules model that
could disagree with the first. A win found by the search is a game that the engine itself has ended.

## The parts

| Concern | Where | What it does |
| --- | --- | --- |
| Rules and state | `World`, `SimPlayer`, engine patches | An imagined game: copied, hidden cards mixed, run until the pilot has something to decide |
| Execution | `Tape`, `Seat`, `Payment`, `Combat` | Every choice inside an action goes through a tape. The real player replays the tape of the line it chose |
| Card knowledge | `Profile` | What a card is for, read from its rules text; no list of card names |
| Ways to win, lasting plan | `Plan` | The combinations the deck's own cards allow (`data/combos/base.json`), how near each is, and the one being worked on |
| Evaluation | `Judge` | What a position is worth, in points; a won game is 10,000 |
| Tactical search | `Search` | Best first over whole lines for the turn, then the best ones are played on for several turns |
| Decisions | `NativePilot` | When to think, when to follow the line already chosen, mulligans |
| Opponents | `Plan.threat`, `Judge` | How near each opponent's table is to a way to win, and what they can do in combat |
| Test bench | `arena/` and the scripts beside it | Matches without a server, set positions, kept positions |

## Decisions and reasons

- **One class for the real and the imagined player.** What was simulated is then what is played.
- **Hidden information.** Before any thinking, opponents' hands and libraries are mixed, the own library is shuffled except for cards
  legitimately known to be on top, and all of these are marked unknown. Cards coming from the unknown count as an average card. The
  random numbers and object ids of imagined games are kept apart from the real game's.
  Assumption: the pilot knows which cards are in each opponent's *deck*, not where they are.
- **The plan outlives the turn.** It is reviewed at the start of each own turn and kept unless lost or another way is clearly nearer.
  It says what is worth having; the search decides how to get there.
- **Repeats are found, not listed.** When a position comes back with more of something, the steps between are a loop and are repeated as
  one move. A win still has to be played out in the engine.
- **Thinking can be counted in moves.** `-Dpilot.rate=N` replaces the clock, so that two builds can be compared thought by thought.
- **Positions are kept.** With `pilot.snaps` the whole game is saved at each own main phase. `missed.py` thinks again, with more time,
  about lost games and lists wins that were not taken.

## Retained, replaced, removed

- Retained: the lab's server, decks, seeds, reports and combination file; all earlier pilots, unchanged.
- Replaced for this pilot only: the Python planner, its rules model and its per-deck logic.
- Removed: nothing. The older pilots stay until this one is shown to be better.

## Known limits

- Opponents pass in imagined games, apart from blocking and a counted danger. Their answers are not simulated.
- The evaluation is hand-made and its weights are not fitted to results.
- One thread per decision. Very large boards can take far longer than the time allowed.
- Endless mana is not always turned into a win (`positions/`: `kinnan-basalt`, `breach-freeze`).
