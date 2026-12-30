# Short assessment before any planner is built

30 December 2026. This replaces the order of work in [ROADMAP.md](ROADMAP.md), which stays as background. Rules for stopping are in [PREMORTEM.md](PREMORTEM.md), the evidence in [the root cause analysis](../rca/README.md).

## Verdict
**No new planning layer yet.** What loses games is shown to be plays that the new pilot does not know it has, engines it judges wrongly, wins it does not finish and spells it does not protect. A look further ahead was repaired and tried on 25 turns before a win: it foresaw 10 wins more, and changed one play in twelve. So the parts that exist are repaired and measured one at a time; a plan over several turns is begun at gate G2 or later, and only for positions where it is shown to choose better.

## The nine responsibilities
| Responsibility | Where it is now | State | Next |
|---|---|---|---|
| Analysis of the position | `model/state.py`, `execute/memory.py` | good: 1.6% of quiet plays end otherwise than foreseen | Gaea's Cradle in the pool, mana from squirrels |
| Knowledge of cards | `cards/`: 335 cards, typed effects | good; nothing missing in the six decks | none. No classification of the card pool |
| Generation of legal plays | `model/actions.py`, `model/pay.py` | was the weak place: 44 of 1,855 winning plays never listed, now 7 | the 7; then count it at every gate |
| Branching search | `tactics/planner.py` | enough for one turn; it ends by itself in under a second in the turns taken apart | more plays let in, not more depth |
| Valuation | `strategy/`, `weights.toml` | weak and known to be guesses; engines were worth the same whether or not they turn, now judged by that | the rest after G2, judged by who won |
| Choice of a way | `strategy/choose.py` | works; seed decides near ties only | unchanged until training |
| Plan in progress | `execute/pilot.py`: `Plan`, `Progress` | one plan of this turn and the next, compared step by step | extend this very object. No second plan beside it |
| Execution | `execute/send.py`, `reply.py`, `unplanned.py` | four faults found today, one of which left every spell of ours unprotected | targets nobody planned |
| Comparison with what came, new plan | `execute/pilot.py` `_compare` | works, gives a reason each time | its reasons are the source for faults |

## Reuse, do not rebuild
- State, payment, proof of a win, the step-by-step comparison and the record of reasons stay.
- From the old pilots: their **wins** are the answer book (94 positions), their winning patterns are moved over one by one, each with a test.

## Missing
1. Plays let into the win search: digging with Thrasios, copies, Finale of Devastation.
2. Winning patterns: Hullbreaker Horror with Kinnan, Breach through Sevinne's Reclamation.
3. A valuation that has been checked against results.
4. Steps with a condition ("if the draw is a land"). Needed for plans over turns only.

## Interfaces, when their time comes
One plan object: a sequence of steps, each with its turn, its action, and optionally a condition and what is done otherwise. Unknown draws are conditions, never facts. The present `Plan` is that object with all steps in this turn; it gets two fields more, not a companion.

## Risks
| Risk | Watch |
|---|---|
| More plays let in, search ends early | wins lost against the last version on the same positions: none allowed |
| Fitting to the cases looked at | 27 closed positions, opened only at G1; new deals at G3 |
| Games spoiled by load | failed and never-played games counted by name; no large analysis beside games |
| Slow decisions | 95% under 0.25 s, none over 10 s |

## Steps and what each must show
| Step | Must show | If not |
|---|---|---|
| Handover, pilots as they were | the size of the gap in finishing a win | gap small: go to preparation instead |
| Handover, repaired pilot (G2) | a third of that gap closed, no wins lost | undo |
| Handover one turn earlier | the gap in *preparing* a win; positions where a plan over turns helps | no plan over turns |
| Valuation | the higher valued turn wins more often | keep the present one |
| 96 games, new deals (G3) | 40% of wins or more, 29% before | stop; the choice is the owner's |
