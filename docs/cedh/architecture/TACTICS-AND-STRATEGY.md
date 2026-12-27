# Tactics and strategy apart: assessment and plan

Brief: `docs/briefs/tactics-and-strategy-v10.md` (26 Dec 2026). Guiding rule: **hardcode competence, not strategy.** This page says where the pilot stands
against it, what is built in which order, and what was assumed where the brief leaves room. No training is started.

## Where we stand (measured 26 Dec 2026)

| what the brief asks | today | gap |
|---|---|---|
| strategy moved by attributes | eleven numbers (`posture.py`), off. At a full setting each changes 0 to 11 of 7,443 recorded answers; `commitment` and `acceleration` act nowhere | strategy is nearly all fixed rules |
| alternatives kept for the strategy to choose | `controller.py` takes proposals of three parts (win, develop, interact), but each part sends its single best. In 148 planning points of two games of tr-v9, 18 had two parts alive: about two a seat and game | the others are weighed or vetoed away before anyone could choose |
| structured proposals | `controller.Proposal` (action, purpose, score); routes and plans with full steps in `win_search.Route`, `turnplan.TurnPlan`, `planner.Valuation`, `turbo` | five shapes; none has cost, exposure, what is kept, and known apart from estimated |
| the choice on record | `plan_point.py` writes state, options, posture, choice and label; off in play. The controller's own list of proposals is not in the game logs | no probability of the choice, no proposals |
| forced tactics | `scripts/line_bench.py` sets positions up in XMage for winning lines; 250-odd scenario files; `scenario_suite.py` asks recorded rows | wins mostly; hardly any "protect", "recover", "remove the lock", or "this cannot be done" |
| Type 1 and Type 2 | register with class, capability and cause; 10 of 324 have the cause "strategy", 163 have none | now typed (`data/training/failure-types.json`): 36 of 324 hold a strategic choice, 28 were settled by a fixed preference |
| recorded levels | most plays carry out a plan already chosen | right: the choice belongs at the planning point, as the brief says |

## The line between the two types

One test, in this order (worded again after all 324 entries were typed, `docs/cedh/training/FAILURE-TYPES.md`):
1. Could it not work, or was it carried out otherwise than meant by the part that had the decision? One part spending what another holds belongs here. **Type 1.**
2. Did it rest on a wrong or missing *fact*: a card, mana, life, a piece the seat had seen? **Type 1.** How much *weight* a right fact gets is Type 2.
3. Was another way open to the *same objective* that is no worse in chance, time, cost, risk and what is kept, and better in one of them, from what the seat could
   see? **Type 1** (dominated). Two set-ups share an objective only if they lead to the same board.
4. Was a useful tactic open that no part of the pilot proposed? **Type 1** (not found), whatever would have been chosen. A tactic that was weighed and turned down is not
   "not found": the record has to show it, which it does not today.
5. Everything else is **Type 2**: recorded with the alternatives and the attributes that should decide, not patched.

Never left to chance: a win of this turn that no opponent can answer (no open mana, no free answer possible, or a shield of ours in place; the model's "certain"
leaves answers out, so "certain" but answerable is the question `win`: now, behind a shield, or wait); the only answer to a win that is about to resolve; surviving a deadly attack that is on the table. The owner's rulings (Silas
Renn, the limits) are facts of the project, neither type. A loss is no evidence for either.

**What the register holds:** 288 entries of Type 1, 20 of Type 2, 16 mixed; 23 are unsure. So most repairs were competence. 28 entries were settled by a fixed preference; those
rules are the first to become alternatives. Met most: an answer now or for a greater threat (39 sightings), developing or holding the answer's mana (20), which engine or
upkeep first (16). An attribute for what our play gives the others (`sharing`: wheels, group draws, shelter) is missing.

## Design

* **`csi/tactics.py` (built, with the comparison; asked by nothing yet), one `Tactic`:** objective, needs (cards, mana, others), steps as they are executed, cost, outcome, chance, turns, uses, keeps, exposure,
  replan-when. Every number is marked known or estimated. Adapters build it from the shapes above (`csi/proposals.py`, **built**, not in play); none of those is rewritten, and a figure they do not hold is unknown.
* **`tactics.frontier`:** within one objective, drops what is worse in something and better in nothing. The rest goes on, unscored between objectives.
  **On real records it drops nothing yet:** 0 of 3,913 proposals at 1,179 planning points. Most lack the mana, cards or answers kept, and an unknown decides nothing.
* **`csi/choice.py` (built, asked by nothing yet; 12 questions, `STRATEGIC-RULES.md`), the only place that chooses between objectives,** at a planning point, with one of three policies:
  `baseline` (today's order, the default, same answers row for row), `explore` (seeded and even), `posture` (the attributes; later a network). The choice is held as the
  intent (`bound.py`, `intent.py`) until the state changes materially, and is keyed by the state so that asking again gives the same answer.
* **Tempo and judgement rules now written as vetoes or margins** are listed (`STRATEGIC-RULES.md`), then moved one by one from "forbidden" to "an alternative that
  baseline does not take". The baseline must not change while they move: `pilot_replay.py`, 0 rows.
* **Forced tactics:** a pilot is told an objective and either does it or says why it cannot. On recorded and built positions offline (fast), and in XMage through
  `line_bench.py`. Each catalogue entry has a plain case, a short-of-mana case, a lock, an answer from an opponent, and an impossible one.
* **Record:** `plan-point/v2` (**built** beside version 1, `csi/plan_point_v2.py`; what is carried out and achieved is still version 1's label): the tactics offered, attributes, policy, choice and its probability; after the game carried out, achieved, outcome. Seeds, deal names and hidden
  cards stay out as they do now.

## Order of work

1. Close the running repairs; full checks; `main`; round 23 with today's strategy, as the last round of the old method and the measure for the new.
2. Types in the register and in the reviewers' guide. Lists: strategic rules, tactics of each deck.
3. `Tactic`, adapters, dominance; the record. Baseline unchanged row for row. **Built, not wired:** see "Wiring" below.
4. Forced-tactic tests, deck by deck; Type 1 repairs come from here.
5. `choice.py` with `explore`; coverage report; the first exploration round of 96.
6. Attributes on what step 2 listed; a sweep shows that each one moves choices and breaks no execution.
7. Validation (192) against `v9-base` once the Type 1 rate is low and flat.

## How often there is a choice today (measured 26 Dec 2026)
`scripts/choice_points.py`, 24 interactive seats of tr-v9, four a deck, replayed with the working tree of that evening. An occasion is one question about one thing in one turn.
"Two sound": two options that can be carried out, a gain below .05 turns or a chance below .05 counting as none. The gap is relative to the larger figure (`win`: chances).

| question | occasions | two sound | both figures | gap to .1 | to .25 | to .5 | what the second figure is |
|---|---|---|---|---|---|---|---|
| `win` | 4 | 3 | 1 | 0 | 0 | 0 | `wait` is worked out only against a win that fails more than .35 |
| `set_up` | 16 | 2 | 0 | 0 | 0 | 0 | Kinnan alone; the held answer has no worth in the board's unit |
| `open_mana` | 1 | 0 | 0 | 0 | 0 | 0 | asked only with an opponent's win inside one turn |
| `answer` | 77 | 47 | 47 | 2 | 7 | 16 | the price of the card, from constants |
| `removal` | 88 | 77 | 77 | 3 | 11 | 29 | **a fixed bar** (.25 or .5), no worth of keeping it |
| `reserve` | 12 | 3 | 3 | 0 | 0 | 0 | the same moments as `answer`, with a win of ours likely enough |
| `build` | 61 | 17 | 9 | 0 | 2 | 6 | the advisers' scores, no common unit |
| `find` | 13 | 2 | 2 | 1 | 1 | 1 | the five best cards of a search, decks with the card model |
| `line` | 17 | 17 | 17 | 5 | 7 | 16 | RogThras alone: the estimates of two lines |
| `life` | 3 | 3 | 2 | 0 | 0 | 1 | the planner's value of the pass |
| `attack` | 56 | 55 | 55 | 1 | 1 | 4 | **a fixed bar** (score .5), no worth of staying home |
| `new_hand` | 4 | 0 | 0 | 0 | 0 | 0 | what the others gain |

So `answer` and `line` are ready for a coin; `removal` and `attack` have two ways but one figure and a bar. `win`, `set_up`, `open_mana` hardly ever offer two, not because there is nothing
to choose but because nobody works the second out. A small sample: no frequency by deck should be read from it, and none says which way is better.

## Wiring (to do in one step once round 23 has started; lines at `83772b34`, the files of the other agent uncommitted)
A helper `put(ctx, question, today, options, matters)` calls `choice.ask` with the seat, the turn and the posture the player left in memory. Under `baseline` it returns `today` and writes nothing.
`options` is a function, so nothing is worked out for the baseline.

1. **Before `_committed_win`: `player.py:408`**, after `early = ...`: at a priority prompt, leave seat and posture in memory for `put`. The questions themselves stand where a route is held:
   * `coordinator.py:713`, beside `tax_ways.starts`: `win` or `set_up` by `route.rank`, today "now" ("shield" where line 699 put one first), key `route.labels()`. "wait" or "hold": return as for the taxes.
   * `enters_exec.py:481` the same (Sisay, Hashaton); `player.py:1119` beside `tax_ways.begins` in `_plan_start` for the card model.
   * `win: wait` needs more than a line: `csi.base.win_now` must be taken away as `planner.py:948` does, or the level 3 plays "verified win" begin the win all the same, and `_plan_found` commits it.
   * `win: wait` may be offered only where an opponent can answer (`answer_risk` above 0) and `choice.worth_a_coin` allows it; its chance has to be worked out for Kinnan, Sisay and RogThras first.
2. **Inside the rules with both figures**; each comparison becomes `put(...)`, rule and level stay:
   * `answer`: `counters.py:358` `if case.gain < cost: continue`, key the object on the stack. Only in the branch of line 356, so never against a spell that wins now.
   * `open_mana`: `keep.py:373` and `502`. The loop asks for each card: ask once, before it, with the best play's gain, and use the answer for all.
   * `new_hand`: `keep.py:529` and `585`. `removal`: `aim.py:471`, key (card, permanent).
   * `win` behind a shield: `protect.py:360`, the answer as `forced`, where `forced` is empty.
   * `line`: `rogthras.py:5530`, not inside `target_line`, which is also asked about boards that are only imagined (5885, 5893, 5913).
   * `life`: `specialist.py:3239`. `find`: `specialist.py:3681` `_library_pick`, before the ranking, by class: only the best card leaves it, so place 3 is too late.
   * `planner.py:948` `_better_later` is reached for imagined positions and its value is remembered: ask only where `s.key() == self.own`, and put the answer in the key of the valuer.
3. **Before `controller.choose`: `player.py:530`**, at a priority or attack prompt with `plan_rec is None`: `build` and `attack`. Take the positive level 5 and 6 recommendations of the other kinds away
   (`proposals.kind_of`); vetoes and the pass stay. `reserve` is drawn once a game.
4. The record: `player.py:128` `plan_point.Points()` becomes `plan_point_v2.PointsV2()`. `take` runs after the choice, so the answers and their probability are in the line.

First `answer` and `line`, one commit each, with `pilot_replay.py` at 0 changed rows under `baseline`. `test_nothing_in_play_uses_them_yet` (tests/test_plan_point_v2.py) goes with the first.

## Risks
* **Fifty-fifty shows whether both ways can be played, not which is better.** With about two contested points a seat and game, a round of 96 gives some hundreds of choices over
  a dozen questions: enough for coverage, too few for a verdict.
* **A lower win rate hides regressions.** So every exploration round is read beside baseline replays of the same deals, and Type 1 mistakes are counted, not wins.
* **Independent coins make an incoherent player** (all in at noon, cautious at one). Held intent helps; a style drawn once a game may be the better second step.
* **Over-wide choice:** the more vetoes become alternatives, the more nonsense is on offer. Dominance and forced tests come before exploration for that reason.

## Decided by the owner (26 Dec 2026, the first four; the last two are ours)
| question | decision |
|---|---|
| round 23 | with today's strategy; exploration from round 24 |
| the owner's limits (Necropotence and Ad Nauseam life and cards, draw first, optional taxes) | stay as they are, outside exploration. Silas Renn is deck knowledge and stays banned |
| when a win attempt is viable enough for the coin | estimated chance of at least one in four, or no better chance expected later |
| who explores | all four seats |
| 27 Dec 2026: strategy calls | drawn from the seed of the game, so a pilot plays a deal the same way every time; later an evolutionary training with a network makes them |
| 27 Dec 2026: every way of a plan | each pilot must be able to carry out both ends: hold a win until it is protected or the others have fewer cards, and win as fast as it can |
| mulligans | not part of it (paused by the owner) |
| rules already built that are Type 2 | kept as the `baseline` policy, not deleted |
