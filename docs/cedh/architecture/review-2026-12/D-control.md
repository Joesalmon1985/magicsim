# Review D: control, interaction, strategy weights, records for learning
Read-only review of `commander_lab/agents/csi`, 26 Dec 2026. Line numbers are those of commit 497dea50; the tree was being edited, so they can shift. Figures come from round 22, interactive games only: 144 seats (24 a deck), 52,570 rows, 13,370 priority decisions that reached the arbiter. "Replay" means recorded prompts put to the pilot again, no engine. No tracked file was changed.

## The main points
1. The control order is clear at the top (committed win, turn plan, then one arbiter), but more than a dozen checks between the advisers and the arbiter can delete, veto or replace proposals, and up to seven after it can change payment or X. None of the later steps changes *which* action was chosen.
2. A spell's decided target is remembered but **not binding**. 44 of 381 intentions with a named target (11.5%) were answered with something else, 43 of them by another module of csi itself. This is the clearest control fault.
3. Vetoes are common (63% of decisions) but mostly silence level 6 wishes of the reference layer. A strongest proposal of level 5 or better was vetoed 254 times (1.9%).
4. **There is no strategy layer that matters today.** `strategy.choose` puts a name on each decision; forcing "develop" everywhere changed 1 of 745 replayed answers. Four decks have identical weights in the configuration, two have none.
5. No hidden information was found in the observations of six audited games. The audit does not check the library, nor the seat's own cards in an opponent's hand.
6. One bug found on the way: equal colours in a mana payment are chosen by Python's set order, so the same build can pay differently from run to run (section 8).

## 1. Who speaks, vetoes and rewrites
Order inside `player.decide` (player.py:358):

| # | step | line | power |
|---|---|---|---|
| 0 | before the pilot: `try_resolve` in seat.py:222 | - | answers forced prompts; the pilot sees only `on_prompt` |
| 1 | intent.sweep, intent.recall | 394-395 | brings back what the asking object was cast for |
| 2 | **committed win** `_committed_win` | 396 | answers and returns: no adviser, no veto, no settle, no arbiter |
| 3 | empty priority list | 401 | passes |
| 4 | **turn plan** `_plan_execute`, then `_loop_wait` | 404-406 | its answer replaces every proposal; vetoes and settle are skipped |
| 5 | interact.loop_defence | 408 | defence against a loop |
| 6 | context and win searches | 417 | the costly part |
| 7 | strategy.choose | 426 | a name and three weights |
| 8 | a verified win becomes a turn plan | 445 | may put a shield or a tax first |
| 9 | specialists in list order, csi last | 461 | proposals; `interact.replaces` removes the "stack" adviser |
| 10 | goldfish vetoes | 477 | three rules, goldfish only |
| 11 | misread filters (interact, ability_named, convoke, coordinator.void_reserves, pact) | 486-494 | **delete** proposals |
| 12 | card_use, own_pieces, waiting, hold_back (51 rule results in one expression, then overload and rescue), own_draws, shield_found | 486-495 | vetoes, and some new proposals |
| 13 | validate.settle | 500 | refuses up to 6 first choices that do nothing |
| 14 | intent.answers | 505 | added after settle, so settle never checks it |
| 15 | **arbiter** through controller.choose | 507 | the choice |
| 16 | `_plan_found` | 508 | may commit a plan after the choice |
| 17 | mana plan, bad_plan, auto_tap, convoke, guard_x_cast, retry_payment, clear_old_plan | 617-656 | change payment, taps or X, never the action |
| 18 | seat: loop guard (8 equal answers), skips | seat.py:226-227 | loop guard flips the answer: 3 rows in the round |

Who overrules whom at the arbiter (arbiter.py, `arbitrate_levels`):
- The lowest level with a positive score wins; within a level the sum of weighted scores decides, then the total, then the order.
- A level 2 veto beats everything but level 1. A level 3 veto leaves levels 1-2. A level 4 veto leaves levels 1-3.
- A negative score at level 5 or 6 is only a deduction.
- **If every answer is vetoed, all are open again** (arbiter.py, `open_keys`). A veto is thus no guarantee; nothing counts how often this happens.
- The controller (controller.py:111) only labels. It never adds or changes a move, whatever its part names suggest.

After the arbiter nobody can overrule the choice of an action. A payment step can still make it fail: 13 casts were undone (RogSi 11).

### Prompts of an action already decided
7,154 real prompts followed an action. `scripts/arch_measure.py` reports far more prompts answered by "another adviser", because it also counts about 21,000 rows of the forced-answer layer, which has no adviser. That count should be corrected.

| began with -> answered by | prompts |
|---|---|
| executor -> executor | 3,796 |
| csi -> csi | 1,551 |
| csi -> reference | 667 |
| reference -> csi | 547 |
| reference -> reference | 415 |
| executor -> reference / csi | 138 / 34 |
| other | 6 |

So 1,392 (19%) were answered by a layer that did not decide the action, and 30% of the prompts of actions begun by csi go to the reference layer. After an action of level 1-3 the reference answered 640: "put into your hand?" of Tainted Pact (137), "up to one creature" (115), trigger order (79), copies of Brain Freeze (48), alternative cost (36).

| deck | prompts | csi -> ref | ref -> csi | executor -> other | named target ignored ("against") | said no, or nothing, to its own card ("unanswered") |
|---|---|---|---|---|---|---|
| BlueFarm | 1,189 | 281 | 116 | 0 | 9 | 96 |
| Hashaton | 312 | 38 | 71 | 16 | 11 | 3 |
| Kinnan | 520 | 46 | 31 | 40 | 4 | 5 |
| RogSi | 881 | 141 | 253 | 0 | 9 | 106 |
| RogThras | 364 | 94 | 49 | 0 | 6 | 0 |
| Sisay | 3,888 | 67 | 27 | 116 | 5 | 0 |

(1,405 intentions, 381 with a named target.) "Unanswered" is mostly the staple adviser declining a Tainted Pact card or a Brain Freeze copy: the right answer from the wrong owner.

"Against" examples (tr-r22 cell, seat, row):
- ia-seen-15 s2 r89 BlueFarm: Diabolic Intent cast for Thassa's Oracle, took Gifts Ungiven. ia-seen-02 s2 r69: for Necropotence, took Intuition.
- ia-fresh-02 s3 r69 RogSi: Mystical Tutor for Cabal Ritual, took Ad Nauseam. ia-fresh-17 s2 r161 Kinnan: Crop Rotation for Gaea's Cradle, took Ancient Tomb.
- ia-seen-13 s2 r218, ia-seen-07 s0 r250 RogThras: This Town Ain't Big Enough for Rhystic Study, went to Sisay.
- ia-seen-02 s1 r298 Hashaton: Force of Will for Diabolic Intent, went to Deflecting Swat.

Two causes: a search is valued afresh when it resolves, and `aim.py` aims again at whatever slows a win most. `intent.answers` holds only an *ability's* target and an alternative price; `intent.heard` just notes the rest. Some changes may be right (the board moved), but none gives a reason. Two RogThras Snap cases are errors of the note.

## 2. Conflicts and overlap
**Vetoes.** 8,452 of 13,370 decisions had at least one; 13,328 vetoed answers (develop 9,794, interact 3,003, win 12). The strongest proposal was vetoed in 3,306 (25%):

| deck | strongest vetoed / decisions | of level 5 or better |
|---|---|---|
| BlueFarm | 465 / 2,690 | 89 |
| Hashaton | 791 / 2,125 | 71 |
| Kinnan | 658 / 1,930 | 1 |
| RogSi | 633 / 3,457 | 55 |
| RogThras | 133 / 1,680 | 32 |
| Sisay | 626 / 1,488 | 6 |

Most frequent pairs: "develop creature X" against evoke_vetoes 536; removal against small_target_vetoes 858 (two reasons); ramp against "waits for our win" 343. The pairs of level 5 or better show **one part proposing what another says cannot be paid**: staple "stop an imminent win" against "no blue card to exile" (34) and against "next upkeep cannot pay" (23); csi stopping a win against several "not payable" reasons (about 40). One payment check before the proposal would remove these.

**validate.settle** refused something in 153 decisions (1.1%; 174 refusals), changed the first choice in 151 and ended in a pass in 129. By deck: Sisay 41, Hashaton 40, RogSi 38, BlueFarm 29, RogThras 4, Kinnan 1. 158 refusals were of level 6, 13 of level 5, 3 of level 4.

**The rules of interact/.** Replay of 72 seats, 4,610 arbitrated decisions, with each rule removed in turn. Rules fired in 1,428 (31%); removing all of them changes 674 choices (15%).

| rule | fired | alone decides | | rule | fired | alone decides |
|---|---|---|---|---|---|---|
| small_target_vetoes | 644 | 461 | | spare_answer | 10 | 6 |
| counter_by_clock | 490 | 59 | | not_yet | 81 | 4 |
| evoke_vetoes | 80 | 44 | | dear_hand | 27 | 4 |
| card_use_vetoes | 121 | 31 | | hush | 3 | 3 |
| shuts_all | 28 | 14 | | source_out | 2 | 2 |
| keep_mana | 22 | 7 | | waiting.guard | 44 | 1 |

- One case each: refill, fetch_answer, brace, spare_cleanup, tax_in_vain, draws_for_life, overload, rescue.
- Fired and never decisive alone: no_slower 33, covered_vetoes 13, engine_out 8, own_pieces.guard 7, gives_cards 6, keep_hand 3, ours_only 3, last_call 1.
- 28 never fired in this sample, among them strike, early, gift, calm, one_spell, flash_waits, keep_home, shelter, keep_lock, last_use, our_wheel, opens_us. The sample is small and favours short seats; each was written for a real failure, so this is a reason to count them over a full round, not to delete them.
- Overlap (same answer, same direction): not_yet + small_target_vetoes 57; no_slower + small_target_vetoes 33, which is **every** firing of no_slower; counter_by_clock + covered_vetoes 10; not_yet + waiting.guard 5. These four ask one question, "is this worth an answer now?", and could be one valuation.
- Contradiction (same answer, opposite direction): not_yet / small_target_vetoes 10; engine_out / small_target 3; card_use / small_target 3; counter_by_clock / covered 3; counter_by_clock / evoke 2.

## 3. What is strategy, what is rule, what is search limit
**Is `strategy.choose` read by anyone who matters? Hardly.** Its readers:
- bf_board.py:211 (tapped land first), hold.py:96 (conserve, only in lethal combat), hold.py:128 and :141, answers.py:442 (which of two reasons to stop), protect.py:108 (only when the name is "protect"); controller.py:169 only records it. Nothing in valuation or development reads it, and nobody reads `utilities` or `.expert`.
- Names given: develop_cards 6,399, conserve 5,376, disrupt 821, develop_mana 394, win 133, protect 10. Under "conserve" the pilot still made 389 developing actions.

Replay of 745 rows in 20 seats (no RogSi, whose seats were too slow for the time allowed), each knob turned hard:

| change | answers changed | note |
|---|---|---|
| strategy weights forced to "develop" | 1 | a Hashaton protection of its win |
| csi_progress_margin doubled | 6 in 2 seats | BlueFarm, order of early mana; one is a payment |
| life floors set to 20 | 0 | |
| WORTH and DEVELOPS doubled | 1 | Sisay |

Three further payment differences appeared in every comparison and also when the unchanged pilot was compared with itself (section 8); they are left out. The sample is small and mostly early turns, so it shows that the knobs are weak there, not that they never act.

Split of the parameters (configs/agents/csi-001.toml: 195 [params] and 27 [weights]; many deck parameters are read with a default and **stand in no configuration file**):
- **Search limits**, not strategy: csi_depth, *_budget, csi_decision_ms, csi_decision_nodes, csi_target_shortlist, loop caps, csi_far_nodes.
- **Rules**: csi_keep_* land rules, engine_attack_guard, ask_repeat_cap, max_same_choice, all disable_* and on/off switches.
- **Strategy**: the table below. My own naming: brief section 6 lists nine pairs, the task says ten; I add "life as a resource" as the tenth.

| dimension (+1 end / -1 end) | constants that carry it today | decision points that exist | missing |
|---|---|---|---|
| aggressive / defensive | attack_trade_tolerance, crackback_weight, attack_keep_blockers_life, aggression_per_turn, block_trade_tolerance | generalist/combat.py:232, :273; csi combat window | who to attack by table position |
| proactive / passive | csi_progress_margin, pass_score, keep.DEVELOPS .45 | `_priority` (specialist.py:3150) | value of waiting, as a number |
| daring / cautious | combo_risk_tolerance .6, scs_*risk*, csi_rain_risk .35, turbo ROUND/SURER, nauseam.RISK .1, SHIELD_RESIDUAL .15 | protect.win_mode, competitive `_risk` | one risk model: two formulas exist for "will they answer" |
| win now / develop | planner win_now 1000, win_next 100, WAIT_COST .10, csi_next_turn_execution .6 | planner.py:934, win_mode | speed against strength beyond next turn (bf_far, BlueFarm only) |
| spend / conserve | WORTH .25, ELSEWHERE .5, spare LESS/LIKE, handplan CARD_COST .3, csi_veto_margin 4 | aim, spare, handplan | one price of a card |
| interaction / own development | keep GAINS and DEVELOPS, clock.NEAR 1.0, counter_threshold 5, instant_removal_hold | keep_mana (keep.py:268) | holding mana for a threat further than one turn |
| commitment / flexibility | rogthras SWITCH_MARGIN 1.0, csi_next_turn_execution, csi_turn_plan | rogthras.py:5198; level at specialist.py:3233 | switching cost for the other five decks; a counted reason for each replan |
| disrupt others / protect own | counters LATER, COMES, FIRM; SHIELD_COST .05 | counter_by_clock, win_mode | the choice of one card for either use |
| fast mana / lasting resources | ramp_base, ramp_late, rock_early_bonus, scs_*early/late | reference layer only | csi `progress` is one sum; it cannot tell mana from cards |
| spend life / keep life | life.floor 10-25, csi_necro 10, scs_necro 12, necro_life_floor 14; Ad Nauseam 10 / 20 / 8 / 25; tymna 20 | life.floor (life.py:36), Necropotence and Ad Nauseam handlers | **one** floor per card: several exist now |

## 4. A strategy interface
```
@dataclass(frozen=True)
class Posture:           # each -1.0 .. 1.0; 0.0 = the pilot of today, exactly
    aggression, proactivity, daring, immediacy, expenditure,
    interaction, commitment, disruption, acceleration, life : float = 0.0
    why : tuple = ()     # (dimension, signal, contribution)
```

**Setting it.** `posture.of(signals, weights)`: each dimension = clamp(sum of weight x signal, -1, 1), rounded to 2 decimals. Signals come from numbers that already exist, each scaled to 0..1: nearest opposing win (clock), our p_next, answer_risk, life against life.floor, cards in hand against the table, turn number, share of sources in play, whether our commander is out. Weights live in the configuration as `ps_<dimension>_<signal>`, with `ps_<deck>_...` over them. All are absent at first, so the posture is zero. Goldfish: always zero.

**When.** Once per planning point: a priority decision with no committed win, no turn plan and no open intention of ours. Key: turn, active player, stack size, our hand, both boards, clock rounded to .25. The posture is then **held** through every prompt, payment and step until intent.sweep closes the intention or the plan ends. A committed win ignores it.

**Where it acts first** (eight functions). `f(x) = 2 ** (k * x)`, k per dimension from the configuration, .5 to start; f(0) = 1.0 exactly, so each product gives today's number.

| # | function | today | with posture |
|---|---|---|---|
| 1 | protect.win_mode (protect.py:61) | r; WAIT_COST | r * f(-daring); WAIT_COST * f(immediacy) |
| 2 | keep.keep_mana (keep.py:328, 366, 393) | gains against chance * buys | gains * f(-interaction) against the same |
| 3 | counters.counter_by_clock (counters.py:307) | gain < cost | cost * f(-expenditure) * f(-disruption), or f(+disruption) when `case.ours` |
| 4 | aim.small_target_vetoes (aim.py:393-396) | WORTH, ELSEWHERE | both * f(-disruption) |
| 5 | specialist `_priority` (specialist.py:3150-3151) | margin 1.0; veto margin 4.0 | margin * f(-proactivity); veto margin * f(expenditure) |
| 6 | planner valuation (planner.py:934) | win_next * p + progress | win_next * f(immediacy) * p + progress |
| 7 | life.floor (life.py:36), interactive branch | floor | max(3, floor - round(5 * k * life)) |
| 8 | generalist combat (combat.py:273) | crackback_weight | crackback_weight * f(-aggression) |

Notes:
- commitment and acceleration have no honest place yet. commitment needs a switching cost that all decks share (today rogthras.py:5198 only: SWITCH_MARGIN * f(commitment)). acceleration needs `progress` split into mana and cards. Until then record both and let them act nowhere.
- In 1, protection is **forced** when anybody can respond and the speed weight is not above the protected one (protect.py:347). Daring cannot act there unless that rule is made part of the posture.
- In 7 the necropotence and Ad Nauseam handlers have floors of their own; they must first read life.floor. The recorded ruling that those limits stay unchanged still holds at neutral.
- Any cache of a valuation must have the posture in its key, or live no longer than the decision.
- Posture never touches levels 1 and 2, legality, payment, or a verified win.

**Proof of neutrality:** replay a full round with the posture code in and all weights absent: 0 different answers, under the same PYTHONHASHSEED. Then one test per function: +1 and -1 move the number in the stated direction. Then a knob is worth training only if turning it changes a fair number of answers; section 3 shows that several of today's do not.

`strategy.choose` can then go: its name becomes a label derived from the posture, and its six readers take a dimension instead.

## 5. A record for learning
One JSON line per planning point, in `training/seatN.jsonl` beside the decisions:

```
{"schema":"commander-lab/plan-point/v1", "point":"<random id>", "deck":"RogSi", "build":"<commit>", "params":"<hash>",
 "state":  {turn, step, my_turn, life, hand[], board[], graveyard[], exile[], mana, library_size, stack[],
            opponents:[{seat_offset, commander, life, hand_size, shown[], board[], graveyard[], exile[], mana}]},
 "derived":{p_next, p_now, answer_risk, clock:[{seat_offset, turns, pressure}], strategy signals},
 "options":[{action, target, part, level, score, value, p_next, vetoed_by}],       # every legal one, valued or null
 "posture":{ten numbers, "why"}, "chosen":3, "intention":{purpose, card, target, plan_id}, "expected":{win_turn, p_win, gain},
 "label":  {carried_out, target_as_meant, replanned_because, won, win_turn, own_next_turn_reached, countered}}     # written after the game
```

`label` is written by a separate step after the game and must never be read as input. Today's records already hold state, legal answers, up to a few proposals, p_next and the clock. Missing: a value for *every* option (the controller stores only some proposals and at most 4 vetoes with a count), the parameters' hash, the sub-module of csi, and the label. `plan` is cut at 24,000 characters. `commander_lab/export.py` already writes observation + legal + decision + outcome without opening `privileged/`; it is the place to extend.

### Does anything hidden enter today?
| where | finding |
|---|---|
| `observation` | whitelist `_OBS_KEYS` in decisions.py. `audit_hidden_info` on six interactive games: 0 violations. 157,710 opponent entries in the round: none has a hand, only its size |
| `shown_hands`, `looked_at` | 5,091 and 33 rows: from the public log, or cards we were allowed to look at. Legitimate |
| what the pilot is given of opponents | name and commander only (runner.py:358) |
| `next_observation` | **the future**: the state after the decision, own draws included. Not hidden from the seat later, but poison as an input. The "training" recording mode drops it |
| `privileged/` | every hand, in both event files. Library as a count only: no order is recorded anywhere |
| `game.json` | all four deck lists, seeds, winner |

Limits of today's audit (commander_lab/audit.py): it checks only `observation`; it skips cards that are also in the seat's own list, so a leak of a shared staple goes unseen; it does not look at `legal`, `plan`, `rationale` or `next_observation`; it does not check the library.

**Leave out of the inputs:** all of privileged/; from game.json the opposing lists, seeds, deck paths and winner; next_observation; game id, seed, timestamps and latency (a seed names a deal that was played before); engine object ids (number them anew per record); rationale and plan text, unless rebuilt from the fields above.

**Test that nothing hidden can enter** (`build_point(request, valuations, posture)` takes the whitelisted request only, never a path):
1. *Poison:* put a marker word in every key outside the whitelist, in opponents' `hand`, in a `library` list, in next_observation and in game.json. The marker must not appear in the line.
2. *Same view, same line:* two games equal in what the seat sees, different in opposing hands, library order, seed and winner, must give byte-identical lines apart from `point` and `label`. This is the real proof; run it from the raw engine message through build_request, the pilot and the builder, so that valuations are covered too.
3. *Audit of real files:* every opposing card named must stand in a public zone, on the stack or in `shown` at that moment, shared cards included. Compare with privileged snapshots only inside the test.
4. *Split by deal,* not by row, for held-out data: "seen" deals repeat across rounds.

## 6. The metrics of brief section 9
| metric | state | source |
|---|---|---|
| interactive win rate | exists | round_stats.py -> stats/summary.json `by_deck.win_pct` |
| goldfish winning turn distribution | exists | summary.json `winning_rounds`, `median_winning_turn` per deck |
| verified win discovery rate | derivable | quality.py `win_recognised` over `win_available`; no single rate printed |
| win conversion rate | exists | win_audit.json, `conversion_certain`. Round 22, taken/available: Kinnan 9/10, Sisay 9/10, BlueFarm 4/5, RogThras 1/6, RogSi 8/8, Hashaton 10/10 |
| missed winning opportunities | exists | `missed_wins` certain/likely; quality `win_missed` |
| unnecessary self-defeats | exists | self_losses.py; quality `unforced_loss` |
| objective misplays per game and per 100 decisions | partly | incidents.py lists candidates; **needs** a fixed list of objective kinds and a count of relevant decisions as divisor |
| targeting accuracy | derivable | quality `wrong_target_or_mode`; intent `against` / intentions with target (44/381) |
| payment accuracy | exists | quality `payment_failed`, undone_casts.py. A payment that works but takes the wrong colour: new counter |
| resource preservation | **new counter** | quality `wasted_action` covers a part; cards, mana and life spent for nothing are not summed |
| disruption of opposing wins | exists | scorecard and quality `disruption` (taken/used/missed) |
| protection of own wins | exists | quality `attempt_protected`, `protection` |
| plan abandonment | exists | agents.json csi.m0 plans committed/completed/handed_over/abandoned; quality `win_abandoned`. Without reasons outside turn plans |
| execution fidelity | derivable | intent heard: against + unanswered over all; m0 `unexpected`, `rolled_back` |
| decision latency | exists | latency_ms on each row. Per deck percentiles: not in the round report |
| computational cost | exists | perf_bench.py / perf_table.py; m0 `modules` |
| resolved failures that recur | exists | failures.py reopens fixed entries; scenario_suite.py names regressions |

Errors of judgement and errors of execution can be kept apart: against, unanswered, payment_failed, win_misverified and undone casts are execution; the disruption, protection and wait/go items are judgement. **Counters to add:** all-vetoed fallback, firings and decisive firings of each rule, replans with a reason, payment colour regret, relevant decisions per seat.

## 7. Decision time
| deck | median | 95% | 99% | max (ms) | s per seat | share of its time in the slowest 1% of rows |
|---|---|---|---|---|---|---|
| BlueFarm | 3 | 192 | 1,385 | 8,631 | 21.3 | 46% |
| Hashaton | 0 | 26 | 71 | 5,479 | 2.3 | 32% |
| Kinnan | 3 | 156 | 706 | 6,672 | 16.7 | 42% |
| RogSi | 10 | 870 | 4,338 | 12,607 | 58.6 | 31% |
| RogThras | 0 | 30 | 269 | 27,896 | 8.4 | 76% |
| Sisay | 3 | 18 | 194 | 18,119 | 7.3 | 60% |

Slowest rows: RogSi ia-seen-05 s0 r104-106, ia-fresh-17 s3 r73; RogThras ia-seen-13 s2 r162, 169, 171; Sisay ia-fresh-15 s2 r120, ia-fresh-16 s2 r191-195; BlueFarm ia-seen-09 s0 r92; Kinnan ia-seen-18 s1 r164; Hashaton ia-seen-01 s0 r33. RogSi has 364 rows over 1 s, which hold 78% of its time.

| row | where the time goes |
|---|---|
| RogSi ia-fresh-17 s3 r73 (22.4 s under the profiler, 9.4 recorded) | `_csi_context` 19.8 s, of it context.tutor_targets (context.py:167) 16.3: each library card valued in full, 114 valuations, 355 win searches, 362,000 model steps |
| Sisay ia-fresh-15 s2 r120 (36.7 s profiled, 18.1 recorded) | sis_ahead.recommend (:219): `_search` and `_lucky` each about 18 s, so nearly the same search twice; inside, win_chain.prove -> win_loops 28.5 s, 921,000 calls of modules.outlet |
| RogThras ia-seen-13 s2 r162 (28.6 s, sampled, on the round's build) | rog_setup.solve 85% of samples: moves 79, `_girl` 71, sources 63, `_ability_pays` 61, resources.perm_sources 57 |

The RogThras row takes .5 s on 497dea50 with a different answer: already cured since the round. `csi_decision_ms` (400) does not bound RogSi: the clock is read only by the next-turn search (planner.py:568-575), and is off in deterministic mode. Suggested, in this order:
1. tutor_targets: one node budget for the whole pass, cheap ranking first, full value for the best few (`limit` exists already).
2. sis_ahead: let `_lucky` start from the result of `_search`.
3. One node budget per decision, counted in nodes, never in time, so that replays stay equal. The interact rules are not the problem: about 35 s over the whole 72-seat replay (counter_by_clock 6.9, keep_mana 5.7).

## 8. Bug: payment colour depends on the hash seed
`commander_lab/agents/competitive/combo.py`, in the "color of mana" prompt: `wants = sorted({col for pip in rest for col in pip}, key=...)`. Equal keys keep the order of the set, which changes with PYTHONHASHSEED. Two replays of the same unchanged pilot, differing only in that seed, gave different colours in 3 of 745 rows (W against B: BlueFarm twice, Hashaton once). Adding `col` as the last sort key cures it. Any A/B replay without a fixed seed carries this noise.

## 9. What I would do, in order
1. Make the intention binding for a spell's target and a searched card: the prompt is answered with it if it is still legal, unless the deciding module gives a replan reason, which is recorded.
2. Let the module that began an action own its prompts (Tainted Pact, Brain Freeze copies, alternative cost first). Record the sub-module, not just "csi".
3. Fix the payment order (section 8) and the prompt count in arch_measure.py.
4. Turn the hold_back sum into a table of rules: name, question, level, counter. Count a full round, then merge not_yet, no_slower, covered_vetoes and small_target_vetoes into one valuation.
5. One payment check before any proposal of level 2-4.
6. One table of life floors and one answer-risk model; both are needed before a posture can act cleanly.
7. Add the Posture at neutral with the replay proof; then the plan-point record; then heuristics, one dimension at a time.

## What was not established
- Whether each "against" answer was worse than the intended one; only that it differed.
- How often the all-vetoed fallback occurs. Nothing records it.
- Knob sensitivity for RogSi and for late turns.
