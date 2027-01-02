# The native pilot ("E"): architecture

Started 2 January 2027 from the brief in `docs/briefs/native-pilot-2jan.md`. The pilot is a player inside XMage's engine
(`commanderlab.pilot.NativePilot`), about 4,500 lines of Java in `native-pilot/src`. Results are in `RESULTS.md`; this note says what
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
| Opponents' cards | `Beliefs` | What an opponent may hold: whole decks guessed from its colours, the cards it has shown and what decks are made of |
| Opponents' play | `SimPlayer` | At a tried table they play their turns, attack and counter what matters, in the plainest way |
| Same position? | `Same` | Two imagined positions are the same only if the rules would treat them alike from here on |
| Lasting tactical plan | `Course` | The steps of the coming turns, what they need, and what follows if the others answer differently |
| Strategic objectives | `Race` | Own clock against the clock of every other player; what winning, attacking, stopping, defending or building adds to the chance to be first (off by default until shown to help) |
| Synergy | `Links` | What cards give and what they live on, read from rules text (off by default until shown to help) |
| Test bench | `arena/` and the scripts beside it | Matches without a server, set positions, kept positions |

## Decisions and reasons

- **One class for the real and the imagined player.** What was simulated is then what is played.
- **Hidden information.** Before any thinking, opponents' hands and libraries are mixed, the own library is shuffled except for cards
  legitimately known to be on top, and all of these are marked unknown. Cards coming from the unknown count as an average card. The
  random numbers and object ids of imagined games are kept apart from the real game's.
  Opponents' hidden cards are replaced by guesses (`Beliefs`): decks from `data/native/pools.tsv`, the likelier the more of the cards shown they
  hold, never a list with the same commander. Cards that have lain open stay known. The opponent's own list is not used.
- **The same position means the same position.** `Same` compares permanents with counters, attachments, damage and limited uses left,
  graveyards, exile, the stack, waiting triggers, lasting effects, notes of the rules about objects and everything counted this turn. Equal
  amounts of resources only change the *order* in which lines are tried. A loop is cut short only when one more round, carried out by the
  rules, has changed nothing but added mana in no colour less. `-Dpilot.audit=true` checks both shortcuts against the rules; `check.py` always does.
- **A line has to stand up to the others.** The search looks for the best lines with passing opponents, which is cheap. The best few are then
  carried out at several guessed tables where the others answer and take their turns, up to the own next turn. Every line meets the same
  tables. A win is taken by the share of tables at which it gets through, against what waiting or protecting first would bring.
- **Plans are kept as steps.** What the tried tables make of the next turns is kept: steps, the zones its cards must be in, and a
  continuation for each way the others were imagined to answer. When that turn comes, the stages that still stand are carried out first in the
  new search, and stay only if nothing better is found. `-Dpilot.horizon=N` sets how many own turns it reaches over (2 by default).
  What is left of a line that met something unforeseen is used again in the same way.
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

- While lines are being found the others pass; only the best few are tried against them. Their play there is plain: no combinations, no tricks.
- How likely a deck is, and how readily an answer is used, are set by hand and not fitted to games.
- The evaluation is hand-made and its weights are not fitted to results.
- One thread per decision. Very large boards can take far longer than the time allowed.
- Endless mana is not always turned into a win (`positions/`: `kinnan-basalt`, `breach-freeze`).
