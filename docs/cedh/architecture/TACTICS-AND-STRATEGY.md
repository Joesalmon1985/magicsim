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
  replan-when. Every number is marked known or estimated. Adapters build it from the five shapes above; none of those is rewritten.
* **`tactics.frontier`:** within one objective, drops what is worse in something and better in nothing. The rest goes on, unscored between objectives.
* **`csi/choice.py` (built, asked by nothing yet; 12 questions, `STRATEGIC-RULES.md`), the only place that chooses between objectives,** at a planning point, with one of three policies:
  `baseline` (today's order, the default, same answers row for row), `explore` (seeded and even), `posture` (the attributes; later a network). The choice is held as the
  intent (`bound.py`, `intent.py`) until the state changes materially, and is keyed by the state so that asking again gives the same answer.
* **Tempo and judgement rules now written as vetoes or margins** are listed (`STRATEGIC-RULES.md`), then moved one by one from "forbidden" to "an alternative that
  baseline does not take". The baseline must not change while they move: `pilot_replay.py`, 0 rows.
* **Forced tactics:** a pilot is told an objective and either does it or says why it cannot. On recorded and built positions offline (fast), and in XMage through
  `line_bench.py`. Each catalogue entry has a plain case, a short-of-mana case, a lock, an answer from an opponent, and an impossible one.
* **Record:** `plan-point/v2`: the tactics offered, attributes, policy, choice and its probability; after the game carried out, achieved, outcome. Seeds, deal names and hidden
  cards stay out as they do now.

## Order of work

1. Close the running repairs; full checks; `main`; round 23 with today's strategy, as the last round of the old method and the measure for the new.
2. Types in the register and in the reviewers' guide. Lists: strategic rules, tactics of each deck.
3. `Tactic`, adapters, dominance; the record. Baseline unchanged row for row.
4. Forced-tactic tests, deck by deck; Type 1 repairs come from here.
5. `choice.py` with `explore`; coverage report; the first exploration round of 96.
6. Attributes on what step 2 listed; a sweep shows that each one moves choices and breaks no execution.
7. Validation (192) against `v9-base` once the Type 1 rate is low and flat.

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
| mulligans | not part of it (paused by the owner) |
| rules already built that are Type 2 | kept as the `baseline` policy, not deleted |
