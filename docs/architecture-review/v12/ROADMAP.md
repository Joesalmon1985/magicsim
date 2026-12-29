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
| Multi-turn plan | next turn only | | game plan, milestones, alternatives, fates |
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
`COMPLETED`, `REPLACED(by, both estimates)`, `INVALIDATED(what changed)`, `INFEASIBLE`, `EXPIRED(game over)`, `LOST`. `LOST` = still feasible, not better replaced, no reason recorded. Target: 0.
"Offered but valued lower" is `REPLACED` only if the estimate for the new plan is higher *in the same measure*; the Wheel case compares a guess for next turn with board value today, so it is a fault of valuation, not of memory.

The first count above was made from plan names and has two known errors of its own kind (one play carried a second recipe's name; one card's path is unclear). From M3 the pilot writes the fates itself.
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

### 5.2 Game plan

```python
@dataclass(frozen=True)
class GamePlan:
    main: Route; others: tuple[Route, ...]        # at most 3 in all
    distance: tuple[Distance, ...]
    milestones: tuple[Milestone, ...]             # requirement and own turn; what "on time" means
    commitments: tuple[Commitment, ...]
    guards: tuple[Requirement, ...]               # protection wanted, answers to hold, against whom
    void_if: frozenset[FactKey]                   # facts whose change makes us think again
    made: Turn; why: tuple[Change, ...]           # history of fates, bounded
```

It holds no actions. It is not a script: it says what is wanted and by when. A turn plan is judged by how it changes `distance`, besides the present value. The text for people is generated from these fields.

### 5.3 Ledger

```python
@dataclass(frozen=True)
class Commitment:
    what: SourceRef | CardRef | Life | LandDrop | GraveyardCards | Activation | Cost
    for_: RouteId | Guard
    until: Turn
    price: float                                  # loss of distance if broken, in the measure of 5.1; not a veto
```

`Ledger.view(state)` gives, from one place: floating, available now, potential, restricted, committed, held for answers, free. It computes from `State` and stores only commitments, so it cannot disagree with the board.
The payment solver stays the only one that pays. It gets commitments through `reserve` and `exclude`, and must *report* what a payment breaks instead of dropping the reserve in silence. Costs paid on resolution (taxes) go the same way.
Breaking a commitment is always allowed at its price; survival outweighs any.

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
| `model/` | state, rules, payment, `ledger.py` view | know plans or weights |
| `cards/`, `decks/` | capabilities; routes as data | hold decisions |
| `tactics/routes.py` (new) | requirements, distance, for us and for them | choose |
| `tactics/opponents.py` (new; takes over most of `threat.py`) | assessments | react to single card names |
| `tactics/planner.py` | turn plans, now also towards milestones | store anything |
| `execute/intent.py` (new) | the one stored `GamePlan`; opens, updates, closes with a fate | evaluate |
| `strategy/` | which game plan and turn plan, from numbers and attributes | see cards |
| `execute/pilot.py` | `Progress`, sending | a second memory of purposes |

Three new modules, one enlarged view. Every module above it deletes what it replaces in the same milestone.

### 5.6 Cost

`model/compare.differences` already tells what changed. Each requirement notes the facts it read; a change that touches none leaves its status alone.

| Moment | Work | Budget at the 95th percentile |
|---|---|---|
| pass, nothing relevant changed | compare keys | +0.5 ms |
| a relevant fact changed | refresh the routes touched | 5 ms |
| own turn begins, a key piece lost, an opponent nearly ready | all routes, new game plan, proofs | 250 ms |

Limits count positions, not time, so games stay reproducible. Total planning time per game at most 1.3 times today's; no decision above 5 s.

## 6. Order of work

Each milestone sits behind a switch, is measured alone, and leaves the frozen old and new pilots (7fce167a) as they are. M0 to M3 change no decision, except M1.

| | Work | Accepted when |
|---|---|---|
| **M0** Measure | shadow comparison, strict fingerprint, fates counted from records | changing any single field of a position changes its fingerprint; same-kind error at most 0.1%; every round A decision compared |
| **M1** Faults that are not planning | stack identity; the running win told to `defence`; reserve for taxes; full-throw-away when dying; answers beside the top of the stack | each has a law whose variations fail before and pass after; own win pieces protected at least as often as by the old pilots; Spellskite loop gone |
| **M2** Distance, read only | `routes.py`, computed and logged, used by nothing | never "impossible" where a win was then made, over all recorded positions; on held-out deals AUC for a win within two more turns at least 0.70 and at least 0.05 above the present value, in no deck below 0.60; time as in 5.6. **Otherwise stop and rethink** |
| **M3** Persistence, read only | `intent.py` keeps a game plan and writes fates | stored plan equals one made afresh wherever nothing relevant changed; `LOST` = 0; fates agree with a reader in 45 of 50 drawn cases |
| **M4** Ledger | commitments into payments, discards, sacrifices, taxes | with no commitments all answers are as before; no payment breaks a commitment unreported; failures 5 to 8 below repaired |
| **M5** Distance decides | turn plans and searches valued by change of distance | seats ever ready at least 32 of 96 (now 22, old 41); progress per own turn at least 0.9; fewer than half the turns with only "a good turn" (now 74%) |
| **M6** Opponents | assessment into risk, answers, timing | hidden-card test; readiness predicts opponents' wins on held-out deals better than the constant |
| **M7** Recovery | alternatives taken when the main route dies | after a stopped win a new route within one own turn wherever one is feasible |
| **M8** Knowledge | routes from capabilities beside named recipes | all 14 loop recipes found again without their card names; every loop found passes `loops.run`; no false one in 1,000 drawn sets of cards |
| **M9** Strategy | attributes: haste, daring, patience, answer readiness, value of stax | for each attribute both extremes give different legal play in the same position with equal tactical estimates |

Then the round A decisions are asked again, the round A deals replayed, and deals not used before are played.
M8 may move forward if the root cause analysis finds unknown wins to be common. The two checked so far did not hold (`SWAP-NOTES.md`).

**What the swap test changes.** Weak later play (60 or more): order as above. Weak opening (36 or fewer): M5 starts with mulligans and turns 1 and 2, and a horizon beyond next turn loses weight. No clear answer: M1 is played alone first, since its faults may be a good part of the gap.

### Ablations
Switches: faults (F), distance (D), persistence (P), ledger (L), opponents (O).
1. Baseline, then F alone, then F+D, F+D+P, F+D+P+L, F+D+P+L+O.
2. From the full set, each one taken out: does it still earn its place? **P against D without P is the direct test of the owner's hypothesis.**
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

Scripts behind the figures: `v12/scripts/` (`strict.py` section 3, `follow.py` and `purpose.py` section 4, `dist.py` section 1). They read the round's logs, which are not in the repository, and helpers of `wip/v11-swap`.
