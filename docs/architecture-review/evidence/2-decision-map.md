# How a decision is made, who owns what, and how much is needed

**Status: stopped early.** Sections 1 to 6 are written. Not done: the end of the test coverage run, and a last check of every line number. See "Not done" at the end.

Paths are under `commander_lab/agents/`. `csi/` is the pilot.

**How this was measured**

- Static counts: scripts over the syntax tree of 5,253 functions (92,894 lines, 76,243 in `csi/`).
- Replays: 32 seats of eight round-24 games, at most 200 decisions each. 3,567 of 3,627 answers equalled the recorded ones; the code has changed since the round.
- Tests: line coverage of the 329 fastest of 427 test files, stopped at about 79%.
- *Estimate* marks a judgement. Counts by name include false positives.

## 1. One prompt from question to answer

```mermaid
flowchart TD
  E[Engine asks, through the bridge] --> S["seat._handle (commander_lab/seat.py:203): notes, forced answers, empty priority"]
  S -->|"answered at once"| OUT
  S --> D["CsiPlayer.decide (csi/player.py:380)"]
  D --> W["Committed win (player.py:883, coordinator.py:641)"]
  W -->|"has a step"| P2
  W --> EP["Empty pass (player.py:431)"]
  EP -->|"nothing to do"| OUT
  EP --> TP["Turn plan (player.py:1286)"]
  TP -->|"holds the answer"| P1
  TP --> A["42 specialists propose and veto; csi is one (specialist.py:244)"]
  A --> F["9 filters delete proposals; about 15 guards add vetoes; hold_back (interact/hold.py:148)"]
  F --> V["validate.settle: up to 6 refusals (validate.py:486)"]
  V --> I["intent.answers, bound.hold, bound.own (intent.py:214, bound.py:164, 207)"]
  I --> T["_turn_owner, then calls.settle (player.py:980, calls.py:21)"]
  T --> AR["arbitrate_levels (arbiter.py:50)"]
  AR --> P1["Payment built (player.py:1382 on)"]
  P1 --> P2["Payment repaired (payment.py:948) and rewritten"]
  P2 --> OUT["seat._send (commander_lab/seat.py:373): check, one revise, fallback"]
  OUT --> B["Bridge: pays from the held plan or taps by itself"]
  B --> X[Engine auto-payment]
```

| Prompt | Main proposers | Can veto or replace | What links it to the play |
|---|---|---|---|
| Main phase play | `specialist._priority`, deck planners, staple, competitive, generalist | all guards, `hold_back`, `settle`, `_turn_owner`, `calls.build` (calls.py:81) | it is the play |
| Reply on the stack | `interact/answers.py:211`, `counters.py`, `stop_win`, `protect_win` | the same; `counter_by_clock`, `shield_found` | Intent, read from the winning reason (intent.py:42, 103) |
| Target | `coordinator._chain` (coordinator.py:264), `interact/aim.py`, competitive targets | `settle._land_found`, `intent.answers`, `bound.hold` | `bound.Aim`, if one was made |
| Mode | `modes.py`, `coordinator._chain`, bridge (pending patch) | `settle`, `intent` | nothing typed; prompt text |
| Payment | about 30 stages, below | each may replace the last | `mana_plan` string; `csi_payment` (specialist.py:4760) |
| Discard | `_lose_from`, `given_up`, `turbo`, staple | `given_up.discarded`, `settle` | card worth |
| Search choice | `_planned_card`, `_library_pick`, deck planners | `search_waits`, `bound.hold` | `csi_tutor_for`, `csi_search_for`, or Aim |
| Attack | `combat.py`, `attack_set`, `bf_board`; 8 modules write `attack_plan` | `calls.attack` (calls.py:62), `attack_set.hold` | `attack_plan` |
| Mulligan | `keep.py`, `handplan.py`, `bf_keep.py`, generalist | `_land_mulligan` | the seven kept is noted (specialist.py:4061) |

| Question | Answer |
|---|---|
| Places that can choose a play | **14 stages**: 4 in the seat, 3 early owners in `decide`, the arbitration, 6 that can decide again. Behind the arbitration **776 sites in 388 functions** make a proposal (staple's own calls not counted) |
| Places that can veto | **254 sites in 170 functions**, plus 9 filters that delete proposals. Known levels: 4 (101), 2 (58), 3 (16), 1 (6) |
| Can change target or mode afterwards | every such prompt is decided anew by all stages; only **3 stages** know what the play was for |
| Can change payment afterwards | **about 30 stages**: 10 builders, 11 repairs, 6 rewrites, then `revise`, bridge, engine. `mana_plan` is written in 40 places in 18 modules |

**In the replays**

| | |
|---|---|
| 5,765 decisions by owner | seat 37%, arbitration 36%, committed win 23%, empty pass 3%, **turn plan under 1%** |
| Proposals per arbitrated priority decision | 6.4, of which 2.6 vetoes |
| Pick changed by a later layer | **165 of 1,452 priority decisions (11%)**: guards 135 times, `settle` 32 |
| Decided at level 6 ("general") | 1,233 priority decisions; most are passes |
| Arbitrated target prompts with any intention to follow | **91 of 180** |
| Arbitrated plays with a payment string | 109 of 288; in 14 the builders disagreed |

`intent`, `bound` and `calls` changed no pick in this sample. They may only have agreed; it does not prove them useless. A payment is part of the action key in the arbiter, so one spell with two payments competes with itself.

## 2. Implicit state machines

`memory.__dict__` is untyped, with **189 keys**: 17 written by more than one module, 45 read outside the writers, 34 ever deleted, 157 stamped with a turn or position, 15 with neither end nor stamp (some rightly last the game).

**The turn stamp is unsafe.** `view.turn` counts rounds: all four players' turns share a number (coordinator.py:404, player.py:1057). About 78 keys are stamped with it alone, about 50 with the active player too (*heuristic*). A note from our turn stays valid on the next three turns unless its reader also asks whose turn it is. Two such faults were repaired one key at a time (`_own_turn_counts`, `WinPlan.whose`); the others were not checked singly.

**Writes outside the owner:** `turn_plan` by player.py, coordinator.py and turnplan.py; `WinPlan` by coordinator.py and enters_exec.py; `player.csi_top` by enters_exec.py:322; `player.specialists` by goldfish.py:244. The live view is altered for a time in turn_order.py, own_pieces.py, rog_setup.py, coordinator.py and player.py. There are 16 module-level mutable values, mostly caches, and 60 `lru_cache` functions.

SM: explicit typed state machine. PF: pure function.

| Area | State now | What goes wrong | Best |
|---|---|---|---|
| Turn planning | `player.turn_plan` (turnplan.py), `sisay_dev`, `kinnan_dev`, `rog_lines`, `sis_ahead` | one shared record and one per deck; the shared one is cleared in 5 places and owns under 1% of decisions | PF, SM for progress |
| Mulligans | `csi_keep_seven` | four sources in turn | PF |
| Combo execution | `csi_win` (coordinator.py:399); about ten older records (specialist.py:1390, 2465, 2545, 2606; rogthras.py:268; competitive/player.py:161) | two families; the old one runs when no win is committed | one SM |
| Loops | step counts, `PROGRESS_STALL`, budget, seat guard (commander_lab/seat.py:248) | separate stall counters; the seat's flips an answer without knowing the plan | part of that SM |
| Mana and payment | `csi_payment`, `csi_ordered_plan` (3 writers), `csi_plan_held`, `csi_paid_with`, `cedh_paying`, the bridge's plan | `cedh_paying` ends by a countdown of 16 (competitive/combo.py:349); pilot and bridge can hold different plans | PF to solve, SM to pay |
| Tutoring | `csi_tutor_for` (2 writers, no end), `csi_search_for`, `csi_fetch_for`, Aim | four notes for one fact | field of the action |
| Spell casting | `csi_cast_try`, `csi_sent`, `csi_failed_pay`, `csi_rolled_back`, `csi_retry_pay` | "the cast failed" noted in five places | SM |
| Modes | nothing typed | decided again from prompt text | field of the action |
| Targets | Aim and about six `csi_*_target` or `csi_*_for` notes | one note per kind; half the prompts have none | field of the action |
| Triggers | `trigger_order`, `csi_moment` (3 writers) | the answer is a new decision | PF |
| Stack | read afresh; `csi_stack_win`, `csi_storm`, `csi_answer_intent` | our purpose for an item is a note by name | PF |
| Counter wars | `csi_defend`, `csi_win_shield` (2 writers each) | no record of the exchange | small SM |
| Resource reservation | ledger, `csi_reserved`, `csi_holds`, `hold_back` | the ledger is one good book, but vetoes reserve apart from it | PF |
| Interrupted plans | `WinPlan.live`, `waiting`, `over`; `csi_pending` (3 writers) | the win handles it; other plans infer it | same SM |
| Recovery, abandonment | `WinPlan.refused`, `csi_win_refused`, `csi_win_off`, `csi_not_taken`, `csi_refused` | kept per layer; one may propose what another gave up | same SM |
| Strategic commitments | `csi_choice`, `csi_pace` | seeded choice is clean; preferences also sit in scores and vetoes | nothing but a typed input |
| XMage communication | seat, `csi_held_mana`, `csi_elsewhere`, bridge | request and result are not one object | SM: sent, accepted, asked, done, undone |

About 18 records hold a plan. `csi/plan.py:44` joins them for the game record only.

**Main finding:** about nine of the 17 areas each keep a fragment of one missing object: an action in progress, with purpose, targets, modes, payment and result.

## 3. Facts computed in more than one way

| Fact | Implementations |
|---|---|
| Can this be paid, and how | at least 8 solvers: resources.py:852, model.py:367, `turbo.pay`, `win_chain.Payer`, `win_loops.Sim.pay`, keep.py:77, competitive mana, staple `can_pay`; then bridge and engine |
| Cost of a spell | about 12 readers, among them resources.py:75 and model.py:588 |
| Opponents' open mana | 5: staple threat, `interact/answers.py`, `threats.py`, `clock.py`, competitive/player.py |
| Is this card an answer | 9 or more. **Measured** on 298 deck cards with four functions that ask much the same question: 54 are an answer to at least one, 33 to all, **21 disputed** (Silence, Orim's Chant, Snap, Trickbind, Subtlety among them) |
| How near is a win | 11 or more: planner.py:802, 920, 1335; win_search.py:557; one per deck; others |
| Life limit | more than 25 constants or parameters |
| Is a land spare | 9, with different questions under one name |
| Value of a card | about 20 rules for giving up, 15 for searching (earlier review, not recounted) |

**One Necropotence payment** meets three floors under the present settings: csi 10, raised to coming damage plus 1, at most 25 (life.py:42); staple 12, raised to visible power plus 3, and 3 more for Orcish Bowmasters (staple/categories/cards.py:549); competitive 14 (competitive/specialists.py:945). `_pay_life` in specialist.py does not mend this: it raises the level of the csi proposal so that it beats the staple veto, and finds that proposal by its reason text.

## 4. Logic that reads explanations

About 73 places read a reason text; about 9 only for records, so **about 64 can change an answer**. Another 394 places in 72 modules match the engine's prompt text. That is partly unavoidable, but belongs in one parser at the border.

| Where | What is read |
|---|---|
| intent.py:103 to 146 | purpose, announced cost and aim |
| arbiter.py:128 | the level that decided |
| player.py:891, 901, 947; coordinator.py:434 | whether a "win" is only a set-up |
| validate.py:196, 205, 483 | what a play enables; what a veto holds for |
| coordinator.py:823, 1081 | the key that counts refusals; the card a veto keeps |
| interact/aim.py:229 | the target, by a card name in the sentence |
| rogthras.py:1353, 3590 | the level of a step |

Rewording an explanation can change play.

## 5. How much is needed

**What never ran**

| | Functions | Lines in them |
|---|---|---|
| In the replays (and one trial seat) | 1,184 of 5,253 | 12,353 of 73,578 (17%) |
| In replays or the tests that ran | **420** | **3,478 (5%)** |

By statement, 83% of lines ran in one or the other. The 5% is an upper bound, because the slow tests and the last fifth of the run are missing. No function of `plan_point_v2.py` ran, nor of `frozen_child.py` (a child process, which this tracer cannot see). **So little of the code is dead.** Its size comes from many live rules.

| Other measures | |
|---|---|
| Card names in code | 282 names, 1,997 literals, 749 of them inside functions; 117 names in five modules or more. Lotus Petal 55 times in 18 modules, Thassa's Oracle 50 in 19, Lion's Eye Diamond 44 in 21 |
| Functions that cite a failure or game | 878, holding 25,887 lines; 206 failure numbers |
| Copies | 20 groups of equal functions, 12 pairs of near copies. Text is not duplicated; meaning is |
| Longest functions | `_priority` 422 lines, `rogthras._develop` 375, `decide` 369 |
| `hold_back` | about 60 rules in one method |

Rules laid over an earlier rule: `_pay_life` over staple's floor; `ledger.pay` before the older payment chain, kept as fallback (payment.py:1022); `card_worth` beside `given_up` and `role_worth`; `bound` over `intent`; `WinPlan` over the loop executors.

**What could go for the same ability** (*all estimates; "now" is rounded and partly by judgement*)

| Group | Lines now | Low | High | Reason |
|---|---|---|---|---|
| generalist, competitive, staple advisers | 15,800 | 4,000 | 9,000 | csi repeats or overrules much, but they still decide combat, simple targets and most passes |
| Older combo executors | 5,300 | 2,000 | 4,500 | the committed win replaces them where the search proves the line |
| Deck development planners | 11,000 | 1,500 | 5,000 | one planner with deck data |
| Vetoes, holds, late stages | 8,500 | 2,500 | 6,000 | become terms of a value or conditions of a plan |
| Payment outside `resources` | 3,200 | 900 | 2,200 | one solver, one book |
| Text and card readers | 3,500 | 800 | 2,000 | one capability table |
| Worth, life limits, nearness | 2,500 | 500 | 1,500 | one function per fact |
| **All** | **49,800** | **12,200** | **30,200** | **13% to 33% of 92,894** |

This is not deletion of dead code. Lines go only after something shared replaces them and the replays agree. Earlier shared layers left the old path in place, so the code grew.

## 6. What should survive

- `resources.read`, `pay`, `Payment`: pure, already shared.
- `win_search.prove`, `win_loops.solve`, `win_enters.solve`, `win_chain.prove`: steps that can be checked.
- `WinPlan`: the nearest thing to a real state machine. In the earlier check none of 4,036 committed-win payments was undone; the ordinary path had 14.
- `turnplan.Step` (state before and after), `model.AState` with `apply`, `planner.search_win`.
- `capability.facts`, `cardfacts` and the data tables.
- The `ledger` holds; `bound.Aim`; `trigger_order`; the `LegalSpec` checks.
- `interact/clock`, `resolve`, `stackread`: they read the table without deciding.
- `choice.py`: strategy from the seed, the natural place for a network.
- `pilot_replay.py`, the decision records and the regression tests.

## Three structural causes

1. **No action in progress.** A play is chosen as a choice with a sentence. Target, mode, search and payment are decided again later by other code.
2. **Facts have no single owner.** A repair reaches one implementation of several.
3. **Correction by addition.** A wrong proposal is answered by a veto, a higher level or a later stage over shared untyped memory. Whether it works depends on order, level and mode.

`1-failures.md` finds "rule in one of several paths" the leading cause in round 24. Causes 2 and 3 are how those paths arise.

## Not done

- **Test coverage:** run all 427 test files under a line tracer (`sys.monitoring`), add the replays, and replace the 5% above.
- **Line numbers:** about 90 were checked against the code; those in `calls`, `interact/answers.py` and the seat were taken from notes.
- **Turn stamps:** read each of the 78 keys and list which readers forget whose turn it is.
- **Group sizes in the estimate:** count them by module; some groups may overlap.
- Eight games do not reach every line of six decks, and replays cannot show what a changed answer would lead to. The bridge was read, not run.
