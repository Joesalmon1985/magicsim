# V12 roadmap: plans over several turns

Draft of 29 December 2026, written while the swap test is being played; to be revised after the root cause analysis. No pilot code was changed for it.
Brief: `docs/briefs/planning-architecture-v12.md`. Evidence is round A (tr-r25, 48 four-player games, 96 seats of each kind) unless said otherwise. Paths without a folder are under `commander_lab/pilot/`.

Every claim carries one of three marks: **[DONE]** exists in the code, **[SHOWN]** a deficiency that was measured or read in the code, **[HYPOTHESIS]** not shown.

## 1. What the evidence says so far

| Question | Finding |
|---|---|
| How far does the new pilot plan? | This turn and the next **[SHOWN]** (`tactics/ahead.py`, `planner._prepare`). Beyond that only fixed weights for held pieces (`weights.toml`: `hand_piece`) |
| How often does it plan even that far? | Of 419 own turns, 9 had a next-turn plan as their highest plan. 312 had nothing above "a good turn", 22 a win **[SHOWN]** |
| Does it forget such plans? | Seldom. Of 10: 4 carried out, 1 replaced by a win, 1 lost its card to Gamble's random discard, 1 game over, 1 search cut short, 1 unclear, **1 dropped with the card in hand** (seen-11-b Blue Farm: Wheel of Fortune scored 1.0 against 4.7 for "a good turn") |
| Does it waste searches? | Searches followed by another own turn whose card was still unused at the end: new 13 of 70, old 8 of 100. Suggestive, not proof. The old searched more: 216 against 125 |
| Does it fall behind? | By the planner's own rough distance (`planner._left`) both kinds are level to own turn 4; at turn 5 the mean is 5.1 for the new and 2.7 for the old (medians 5.7 and 3.9; 36 and 38 seats). Progress per own turn 0.69 against 1.02. Decks are mixed and only seats still playing count |
| Would that distance do as it is? | No. It tells winners within two more turns from others with AUC 0.55 to 0.59 (0.5 is a coin); the present position value 0.58 to 0.64, at turn 6 0.85 on 12 wins **[SHOWN]** |

**Consequence for the brief.** The hypothesis as first put, a missing *persistent* plan, is too broad. The gap that is shown is that longer plans are hardly ever *formed*. To store plans that are not made would change little.
So: first a distance that predicts, then plans made with it, then persistence. If no distance predicts better than the present value, the hypothesis is in trouble, and work stops there (gate at M2).
Against the hypothesis stands also: in 0 of 43 searches would another card have made the seat ready within two turns (`round-a/b-development.md`). It says nothing about wins further off.

## 2. Audit against the brief

| Brief | Exists, reuse | Incomplete, extend | Missing |
|---|---|---|---|
| Action plan | `Action` with targets, modes, X, searches, exact `Payment` (`model/state.py:168-218`); proof (`tactics/proof.py`) | choices on resolution are partly unplanned (`execute/unplanned.py`: 681 of 16,451 answers in the sample timed) | |
| Turn plan | `Plan` and `Progress`: follows steps, compares with the position foreseen, breaks and replans (`execute/pilot.py`) | the win in progress is not told to `defence.py`: own spells protected 0 of 28 to 30 times | |
| Multi-turn plan | next turn only | | one stored sequence of plays by turn, conditions for unknown draws, fates |
| Distance | `_left`, `complete`, `_affordable`, `ends.ways_left`, `threat.Role.missing`: five partial answers to one question | | one shared evaluation; probability by turn |
| Certainty | `Plan.certain`, `chance`, `cut` (searches that ended early) | `cut` is recorded but decides nothing; "certain" was read as "nobody can stop it" | graded evidence |
| Ledger | `payments(reserve=, exclude=)` (`model/pay.py:244`), `Wishes.keep` and `.reserve` (`model/actions.py:35`), restricted and one-shot sources (`model/mana.py:20`) | `reserve` is mana costs only, silently dropped when mana is short (`pay.py:268`); no reserve for costs paid on resolution (`pilot.py:374`, `effects.py:123`, `:591`); `keep` is all recipe names, always (`numbers.needed`) | commitments with owner and price; life, land drop, graveyard fuel, activations |
| Opponents | public zones, known hand, open mana (`risk.py`), shared recipes read as roles (`threat.py`) | judged only when something is on the stack; the danger of a passing turn is one constant, 0.93 (`a_turn_of_theirs`); engines count by a flat weight | standing assessment, readiness by turn |
| Efficiency | half the decisions take 2 ms, 95% under 8 ms | worst 47 s | budgets by importance |
| Knowledge | typed effects, costs, conditions; 335 cards by hand, 0 of 304 deck cards missing; generic reader; 34 recipes as pure data | recipes name cards, never capabilities; loop steps scripted | pattern recipes, search for loops |
| Tactics and strategy | `strategy/choose.py` sees numbers only; styles | weights are guesses | attributes for patience, risk, interaction |

Floating restricted mana, general delayed triggers and X or modes of opponents' spells are not in `State`: faults of the model, repaired there, not in the planner.

## 3. Comparing pilots: `pair_digest.py` is not good enough **[SHOWN]**

- Its key holds turn, step, active player, prompt, card names by zone and life. It leaves out tapped, sickness, counters, power, mana pool, stack, combat, hand and library sizes, exile, command zone, legal actions, restrictions, looked-at and shown cards, history and what the pilot knows.
- Over 45,415 decisions it matched 198 positions; 21 of these differed in left-out fields (sizes 16, exile or command zone 3, other 2). Of 54 "first forks" 14 were not the same position; the 40 others had the same own history too.
- Worse: all 54 forks lie on turn 1 and at least 40 are mulligans or cards to the bottom. Two live games part at once, so paired games **cannot** show how the kinds differ later. Reviewers' labels from them are leads only.
- Its missing fields hardly showed here because so few positions met; in later comparisons they would.

**Replacement: shadow decisions.** Both kinds are given the *same recorded prompts* in order; each only watches until asked. Position, legal actions, prompts and observed history are then identical by construction. `scripts/relay_check.py` does this for one kind
(same-kind error: new 0 of 3,523, old 5 of 4,826); `scripts/pilot_replay.py` replays builds. To add:
1. Both kinds side by side, over records of *both*, since each kind reaches other positions.
2. Compare the *effect*, not the text: card, targets, mode, X, search, sources used up. Payments that leave the same sources are equal; a different order that ends the turn in the same place is a difference of order, reported apart.
3. A strict fingerprint for any join across games: the whole observation, ids renamed by first appearance, legal actions, restrictions, and a hash of prompt and answer history. No match, no claim.
4. The one thing that cannot be equal is private memory: a watcher did not choose the past. State it: first differences are clean; after one, each later prompt is a separate question, not a continuation.
5. What a difference is *worth* needs play from there: `scripts/branch_replay.py`, or a swap like the present one.

## 4. Follow-through as a measure

An objective is opened by a play made for later (search, ritual held, engine piece) and closed with exactly one fate:
`COMPLETED`, `REPLACED(by, both estimates)`, `INVALIDATED(what changed)`, `INFEASIBLE`, `EXPIRED(game over)`, `LOST`. `LOST` = still feasible, not better replaced, no reason recorded. Target: 0. (These are the fates of a purpose, counted from old records. The fates of single steps in 5.2 replace them once the pilot writes them; `LOST` is then `UNEXPLAINED`.)
"Offered but valued lower" is `REPLACED` only if the estimate for the new plan is higher *in the same measure*; the Wheel case compares a guess for next turn with board value today, so it is a fault of valuation, not of memory.

The first count above was made from plan names and has two known errors of its own kind (one play carried a second recipe's name; one card's path is unclear). From M3 the pilot writes the fates itself, step by step (5.2).
For the old pilots only card fates can be counted, not purposes.

## 5. Design

### 5.1 One evaluation of requirements

A **route** is a way to an objective. Winning lines, engines, development and interaction use the same form:

```python
class Evidence(Enum):            # never merged into one flag
    PROVEN, CONDITIONAL, ESTIMATED, SPECULATIVE, INCOMPLETE     # INCOMPLETE: a search ended early; it proves nothing
    # PROVEN: every step works if nobody acts; that opponents can answer is in ``exposure``, not here

@dataclass(frozen=True)
class Requirement:
    need: CardFilter | Capability | Quantity      # "Underworld Breach" | "untaps a mana source again and again" | "6 mana, UB"
    where: Zone
    by: int                                       # 0 = when the route is carried out, else own turns before
    keeps: bool                                   # still needed afterwards (loop piece) or used up

@dataclass(frozen=True)
class Route:
    objective: Objective                          # WIN | ENGINE | MANA | CARDS | ANSWER | SURVIVE
    needs: tuple[Requirement, ...]                # all of them; alternatives are alternative routes
    order: tuple[tuple[int, int], ...]            # which must come before which
    source: str                                   # recipe or pattern it came from

@dataclass(frozen=True)
class Distance:
    turns_at_least: int | None                    # optimistic bound; None = shown impossible, never "not found"
    by_turn: tuple[float, ...]                    # chance to be ready within 0, 1, 2, 3 own turns if left alone
    missing: tuple[Gap, ...]                      # requirement, ways to fill it, their price
    mana_short: Cost
    exposure: float                               # chance that it is stopped, from the opponents' assessment
    evidence: Evidence
```

How it is worked out, cheapest first:
1. **Status** of each requirement: met, in hand, reachable by a held search (`facts.finds`), drawable (`model/chance.in_library`), gone.
2. **Assignment**: each search, land drop and card fills one gap. A small matching; without it one tutor counts for two pieces.
3. **Lower bound**: sum of cheapest prices against the mana curve (`value.mana_next_turn` plus land drops). Every doubt decided for "possible", as in `bound.py`.
4. **Chance by turn**: known draws, searches in time, draws of unknown cards by count, mana by turn. No sampling at first.
5. **Proof**, only for the best few routes and only this turn or next: the present `search` and `prove`.

It replaces `_left`, `complete`, `_affordable`, the counting in `ends.ways_left` and `threat.Role.missing`. If those stay beside it, the work has failed.
The same function reads an opponent's public side, with their hidden cards as unknown draws.

### 5.2 The plan: one sequence of plays, by turn

Revised at the owner's wish: the plan *is* the list of plays intended for each coming turn. The `GamePlan` record proposed before (milestones, guards, commitments, alternatives beside the plays) is dropped; all of that is worked out from the sequence.

```
T1  play Command Tower; cast Sol Ring
T2  play Mana Confluence; cast Bloom Tender; cast Kinnan if 2 mana is left
    until T3: hold Swan Song (U) against a win
T3  if a land was drawn (41%): play it
    cast Emiel; cast Derevi; run [Derevi untaps the source] until 12 mana; cast Sisay; search Mount Doom; run [burn] until the table is dead
```
(The form only. Whether these plays can be paid for is what the generator has to work out; the figure is made up.)

```python
@dataclass(frozen=True)
class Step:
    play: Action | Intent | Run | Hold            # Action: complete, with payment. Intent: kind, card, target or search wish; payment still open
    when: tuple[Condition, ...] = ()              # all must hold; empty: certain as far as we know
    otherwise: "Step | None" = None               # one level, no trees
    serves: RequirementId = ""                    # which gap of the route it fills: the reason, from data
    evidence: Evidence = Evidence.ESTIMATED

Run  = (recipe, bound pieces, until)              # a reference to a recipe or pattern; its plays are not copied in
Hold = (card, cost, against, until)               # an answer kept ready is an intended play too
Condition = Drew(filter) | Have(card) | CanPay(cost) | InPlay(filter) | Unanswered(step) | NoLock(kind) | Opponent(who, fact)

@dataclass(frozen=True)
class TurnPart:
    turn: int                                     # our own turns, counted
    steps: tuple[Step, ...]
    distance: Distance                            # expected at its end: what "on time" means

@dataclass(frozen=True)
class Sequence:
    route: RouteId                                # what it is for
    turns: tuple[TurnPart, ...]                   # at most 4
    passed_over: tuple[tuple[RouteId, Distance, str], ...]     # at most 2: name, distance and why not. No second sequence is stored
    version: int; cause: Change                   # what made this version
```

**Only the present turn is exact.** `turns[0]` holds complete `Action`s, proven by the model. Later turns hold `Intent`s: *what*, not how it is paid. An unknown card is never named: it is a condition with its chance (`Drew(land)`), and what depends on it is worth that much less.

**Can the turn planner run it? Yes [SHOWN in part].** `Progress` already follows a tuple of steps, compares, breaks and replans; `bind.py` already fits a step to the present position; `ahead.next_turn` already gives the position in which T2 begins. So:
- `Progress.plan` becomes `Sequence`, and the plays it follows are `turns[0].steps`. When our next turn begins, T2 moves up and the turn planner turns its `Intent`s into `Action`s: it starts from them and may improve on them.
- Today's `Plan` stays as what the planner offers to strategy, a candidate that is thrown away after the choice. Strategy chooses among whole sequences by numbers, as now.
- So **one** copy of the intentions is stored. The ledger, milestones and the text for people are read from it.

**Trial, read only** (`v12/scripts/roll.py`; 12 games, 48 seats, 191 own turns). The present planner was called on the turn, then on the position it leads to, twice more, with known cards only.

| | this turn | next | the one after |
|---|---|---|---|
| Plays written down, new pilots' seats | 384 | 113 | 22 |
| of these made in that turn | 96% | 84% | 55% |
| Share of all plays made that were written down | 46% (loops are counted play by play) | 14% | 10% |
| Old pilots' seats: written plays that the old pilot made | 58% | 36% | 24% |

- 143 of 191 reached a third turn; those that did not mostly stop at unknown draws.
- What is written comes true rather often; the trouble is that **little is written**. With known cards only, later turns are often empty: a hand short of land says "wait, wait, wait" where a player says "a land, then Tymna". Conditions are therefore the core of the format, not an extra.
- Median 190 ms, but 7.3 s at the 95th percentile, 13 s at most (while games were being played on the same computer). Calling the full planner for each later turn is too dear.
- The 96% flatters: for the new seats it is the same planner asked twice. It is no sign of quality. The rows of the old seats show how differently that pilot plays.

**How it is made.**
1. Routes with their distances and gaps (5.1): at most 3 candidates.
2. For each, the present turn by today's beam, valued also by distance.
3. Later turns by a cheap scheduler, `tactics/schedule.py`: the steps the gaps ask for are put into the earliest turn whose lands, mana and colours carry them, and checked by `apply` as far as cards are known. No beam. What waits for a card gets its condition and chance.
4. Strategy picks one. The random draw that explores between near equals is made once per sequence and kept, or the plan would flip at each prompt.
5. A new sequence replaces the old only for a named cause and a better estimate beyond a small margin.

**Reading it afterwards.** Each step ends with exactly one fate, written at once, with the event behind it: `DONE`, `MOVED(turn)`, `CONDITION_FALSE(which)`, `OVERTAKEN(better version, both distances)`, `DISRUPTED(event)`, `REFUSED(engine)`, `GAME_OVER`, or `UNEXPLAINED`. Each play that was *not* planned names its cause too: new card, answer, forced choice.
The report of a game shows for every turn: planned at the end of the turn before, planned as the turn began, played, and the reasons for each difference. `UNEXPLAINED` must be 0.
Following the plan literally is **not** the aim and not a measure of quality; a good pilot changes its mind when a better card comes. What is measured is whether each change has a reason and whether the distances come true.

**Where the simple form reaches its limits.**
- It is one line, not a tree. Two equal hopes ("land or rock") need `otherwise` or a wider filter; more than that is left to replanning.
- Turns 3 and 4 are mostly direction and reservations. They must never overrule a clearly better play now.
- Loops and long wins stay one `Run`; written out they are hundreds of plays.

### 5.3 Ledger: a view of the sequence, not a store

Every card, source, land drop, life or fuel that a later step or a `Hold` needs is committed *because the step needs it*. `Ledger.view(state, sequence)` works out: floating, available now, potential, restricted, committed (to which step, at what price), free. Nothing else is stored, so it can contradict neither the board nor the plan.
The price of breaking a commitment is the loss of distance if that step falls away. It is a price, not a veto; survival outweighs any.
The payment solver stays the only one that pays. It gets commitments through `reserve` and `exclude`, and must *report* what a payment breaks instead of dropping the reserve in silence. Costs paid on resolution (taxes) go the same way.

### 5.4 Opponents

```python
@dataclass(frozen=True)
class Assessment:
    who: str
    facts: PublicSide                             # zones, known hand, hand size, mana now and next turn
    routes: tuple[tuple[Route, Distance], ...]    # evidence at most ESTIMATED unless all of it lies open
    ready_by: tuple[float, ...]                   # chance to win by their next turn, the one after
    stoppable_by: tuple[CardRef, ...]             # of ours, castable then
    answers: float                                # chance that they stop us
    restrains: tuple[str, ...]                    # locks that bind us, and those that bind others for our good
```

It replaces the constant 0.93 and the flat worth of what opponents have. `threat.of` for a spell on the stack becomes "how much nearer does it bring them". Only `State.others` may be read; a test gives two states that differ in hidden cards alone and demands equal output.

### 5.5 Ownership

| Layer | Owns | Must not |
|---|---|---|
| `model/` | state, rules, payment (told what to spare, reports what it breaks) | know plans or weights |
| `cards/`, `decks/` | capabilities; routes as data | hold decisions |
| `tactics/routes.py` (new) | requirements, distance, for us and for them | choose |
| `tactics/opponents.py` (new; takes over most of `threat.py`) | assessments | react to single card names |
| `tactics/planner.py` | the exact plays of the present turn, starting from what the sequence intends for it | store anything |
| `tactics/schedule.py` (new) | writes sequences from routes; the ledger view | choose or store |
| `strategy/` | which sequence, from numbers and attributes | see cards |
| `execute/pilot.py` | `Progress` with the one stored `Sequence`; follows it, versions it, closes each step with its fate | hold a second record of purposes |

Three new modules, no new store. Every module above it deletes what it replaces in the same milestone.

### 5.6 Cost

`model/compare.differences` already tells what changed. Each requirement notes the facts it read; a change that touches none leaves its status alone.

| Moment | Work | Budget at the 95th percentile |
|---|---|---|
| pass, nothing relevant changed | compare keys | +0.5 ms |
| a relevant fact changed | refresh the routes touched | 5 ms |
| own turn begins, a key piece lost, an opponent nearly ready | all routes, new sequence, proofs | 250 ms |

Limits count positions, not time, so games stay reproducible. Total planning time per game at most 1.3 times today's; no decision above 5 s.

## 6. Order of work

Each milestone sits behind a switch, is measured alone, and leaves the frozen old and new pilots (7fce167a) as they are. M0 to M3 change no decision, except M1.

| | Work | Accepted when |
|---|---|---|
| **M0** Measure | shadow comparison, strict fingerprint, fates counted from records | changing any single field of a position changes its fingerprint; same-kind error at most 0.1%; every round A decision compared |
| **M1** Faults that are not planning | stack identity; the running win told to `defence`; reserve for taxes; full-throw-away when dying; answers beside the top of the stack | each has a law whose variations fail before and pass after; own win pieces protected at least as often as by the old pilots; Spellskite loop gone |
| **M2** Distance, read only | `routes.py`, computed and logged, used by nothing | never "impossible" where a win was then made, over all recorded positions; on held-out deals AUC for a win within two more turns at least 0.70 and at least 0.05 above the present value, in no deck below 0.60; time as in 5.6. **Otherwise stop and rethink** |
| **M3** Sequence, read only | `schedule.py` writes T1 to T4, `Progress` keeps it in the shadow, fates and the planned-against-played report | a kept sequence equals one made afresh wherever nothing relevant changed; no unknown card is ever named; `UNEXPLAINED` = 0; fates agree with a reader in 45 of 50 drawn cases; conditions come true as often as stated (within 5 points on held-out deals); plays foreseen one turn ahead, conditional ones counted, at least twice the 14% of the trial; budget of 5.6 |
| **M4** Ledger | commitments into payments, discards, sacrifices, taxes | with no commitments all answers are as before; no payment breaks a commitment unreported; failures 5 to 8 below repaired |
| **M5** The sequence decides | the present turn is played from `turns[0]`; plays and searches valued by change of distance | seats ever ready at least 32 of 96 (now 22, old 41); progress per own turn at least 0.9; fewer than half the turns with only "a good turn" (now 74%) |
| **M6** Opponents | assessment into risk, answers, timing | hidden-card test; readiness predicts opponents' wins on held-out deals better than the constant |
| **M7** Recovery | alternatives taken when the main route dies | after a stopped win a new route within one own turn wherever one is feasible |
| **M8** Knowledge | routes from capabilities beside named recipes | all 14 loop recipes found again without their card names; every loop found passes `loops.run`; no false one in 1,000 drawn sets of cards |
| **M9** Strategy | attributes: haste, daring, patience, answer readiness, value of stax | for each attribute both extremes give different legal play in the same position with equal tactical estimates |

Then the round A decisions are asked again, the round A deals replayed, and deals not used before are played.
M8 may move forward if the root cause analysis finds unknown wins to be common. The two checked so far did not hold (`SWAP-NOTES.md`).

**What the swap test changes.** Weak later play (60 or more): order as above. Weak opening (36 or fewer): M5 starts with mulligans and turns 1 and 2, and a horizon beyond next turn loses weight. No clear answer: M1 is played alone first, since its faults may be a good part of the gap.

### Ablations
Switches: faults (F), distance (D), persistence (P: the sequence is kept, against made anew each time), ledger (L), opponents (O), and the horizon H of 1, 2, 3 or 4 turns.
1. Baseline, then F alone, then F+D, F+D+P, F+D+P+L, F+D+P+L+O.
2. From the full set, each one taken out: does it still earn its place? **H = 1 against H = 3, and P on against off, are the direct tests of the owner's hypothesis**: does looking further help, and does keeping the plan help?
3. A control: distance with its requirements shuffled among routes. If that helps as much, the gain is not understanding.

**What games can tell.** In 96 four-player games with two seats of each kind, chance alone moves wins by about 10 either way (95%). Single switches will seldom show in wins. They are screened on shadow decisions, readiness and progress;
games are for F, for F+D and for the full set, at 96 each, the full set again on unseen deals. Wins of single switches are reported with their range and not called better or worse inside it. Every figure of M2 and M5 is set before it is measured, on deals the design was not tuned on.

## 7. Failures to test with

Each becomes a recorded case with machine-made variations (`tests/laws/vary.py`). **No round A failure has a case today**, and no existing case spans turns; both are part of M0. A quarter of the variations stays held back.

| # | Failure | Class | Opposite case, where the reverse is right |
|---|---|---|---|
| 1 | Wheel searched for, then "a good turn" (seen-11-b Blue Farm #35) | valuation of later turns | a better win appears: drop the Wheel |
| 2 | One way to win stopped, all spent on Ad Nauseam (fresh-11-a Blue Farm T10) | recovery | the last turn before death: spend it |
| 3 | Nothing left after a countered Finale (fresh-12-a Kinnan) | recovery | no other route exists: hold |
| 4 | Waits under Necropotence at the life limit, turns 6 to 61 (gf-seen-01 Hashaton) | distance | life is needed against a visible attack |
| 5 | Tax paid with the mana of the win (seen-04-b Blue Farm; fresh-10-a Kinnan) | ledger | mana to spare: pay |
| 6 | Mana Vault untapped with Ad Nauseam's mana (`witnesses.jsonl:11`) | ledger | Nauseam cannot be cast this turn |
| 7 | Opposition Agent sacrificed (seen-01-a Blue Farm) | ledger, opponents | it buys a certain win |
| 8 | Dying pilot exiles its library (fresh-08-a) | ledger, survival | the one card that saves is a win piece: spend it |
| 9 | Force of Will on a Petal after passing on Breach (seen-01-b) | opponents | the Petal is the last mana of a visible win |
| 10 | No removal on an opponent's turn (fresh-06-a, seen-06-b) | opponents | the loop cannot win: save the answer |
| 11 | Win piece not protected (fresh-11-a) | turn plan | the piece is a lure and the next one matters more |
| 12 | Wrong stack targets, Spellskite loop (fresh-12-a) | **interface**, not planning | |
| 13 | Outlet not known (`c-win-attempts.md:108`) | **card knowledge** | |
| 14 | Land not played on 9 turns | **search or execution**, not yet traced | hold the land for a discard cost |

Variations: other names with the same capabilities, seat and order, colours, one mana more or less, piece in another zone, an idle card added, the opponent one piece nearer or further, a hidden card changed (must change nothing).
Beside them properties on made positions: an extra useful card or mana never makes `turns_at_least` larger; `by_turn` never falls with time; removing a piece never brings a route nearer; the ledger's parts always add up to what is there.

## 8. Towards the whole card pool **[HYPOTHESIS]**

1. **Cards are described, not programmed.** XMage stays the authority; the reader of rules text grows by phrase, most frequent first. A card it cannot read is marked (`Unsaid`), counts as unknown and is listed by how often it is played. The share read is reported per deck; no deck is called supported by feeling.
2. **Routes from patterns.** Named recipes turn into patterns over capabilities: "source making n, untapper of that source, repeatable trigger for less than n". Four of the loop recipes of Sisay and RogThras look like one pattern already.
3. **Loops by arithmetic.** Each repeatable play is a vector of changes: mana by colour, cards, life, tapped sources, triggers. A loop is a combination that ends no worse in every part and better in one. Candidates come from a small integer programme over the deck's plays, once per deck, offline and cached; `loops.run` proves each.
   Pairs are only looked at if one makes what the other needs, so interactions are not listed by hand.
4. **Outlets** are routes with a quantity as input ("any amount of mana", "library in the graveyard") and a win as output, matched the same way.
5. **Special cards** get their code at the card or capability, never at a deck.
6. **A new deck** is a list, the gaps its cards show, and attributes of style.

Limits, said plainly: interactions in Magic cannot be decided in general, so this will miss combinations; "none found" is `INCOMPLETE`. Generic routes will at first be worse than hand-made ones, so named recipes stay as test and fallback until M8 passes.

## 9. Open questions for the root cause analysis

1. Is the fall-behind after turn 4 caused by valuation (D), by the shown faults (F), or by what opponents do? Swap test, then shadow decisions on turns 3 to 5.
2. How often is a win unknown rather than far? Needs checked cases; reviewers' labels are not enough.
3. Do the old pilots plan ahead, or do their many rules only push towards pieces? They rate a predicted winning turn in places. If a plain preference for pieces explains their lead, D may do without P.
4. What of the old pilots is worth taking over as a fact or a bound, not as a preference?

Scripts behind the figures: `v12/scripts/` (`strict.py` section 3, `follow.py` and `purpose.py` section 4, `dist.py` section 1, `roll.py` section 5.2). They read the round's logs, which are not in the repository, and helpers of `wip/v11-swap`.
