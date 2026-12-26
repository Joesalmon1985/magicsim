# Review v9, part C: development planners, win planners, executors

Read only. Code: wip/arch-mig at ba4ed661 (26 Dec 2026). Games: round 22 (all 192 seats, `runs/tr-r22-*`), played by older code.
File names without a folder are in `commander_lab/agents/csi/`. "Family 1" = card model (Blue Farm, RogSi); "family 2" = search on the
real board (Kinnan, Sisay, Hashaton); "family 3" = `rogthras.py` + `rog_setup.py`.
**Two dates matter.** Counts of who acts come from round 22. Whether a mistake still happens was replayed on today's code; several do not.

## 0. The answer in ten lines
1. Do not merge the three families. Each finds wins that another cannot (section 4, table), and family 2 is the steadiest.
2. Join them at the edges: one record for a plan, one forward check, one mana payer, and a list of win finders any deck may ask.
3. The cheapest real defect: three payers disagree about the same card on the same board. Three differences are proven below and stand today.
4. The most frequent planning fault is not a wrong search. It is that a play is valued alone and its follow-up is not bound to it.
5. The second: after a set-up ends, no planner owns the turn. In 69 of 91 ended Kinnan set-ups nothing more was cast that turn.
6. The purpose of a play is prose. `intent.py` recovers target and X from it with regular expressions.
7. Hashaton leaves mana, lands and draw engines to the reference layer on purpose. The gap is that nobody checks what that layer does.
8. The low reference shares of Sisay and Kinnan (4%, 3%) are flattered by loop steps; outside loops the shares are much larger.
9. About 3,000 lines of older loop code took no action in round 22. They are candidates for removal, not proven dead.
10. Fixes made since round 22 already moved ideas between families (`win_order.py`, `shield_first`). That is the pattern to follow.

## 1. Who plans what, per deck

| Deck | Win | Development | Tutor target | Loop | Executes |
|---|---|---|---|---|---|
| Blue Farm | `planner.search_win` 295 on `model.AState` | `planner.Valuer` 535, `bf_far` | `model._tutor` 1360; prompt `specialist._library_pick` 3647 | `specialist._station_step` 2360, `_mill_step` 2427, `_petal_step` 2498, reference `competitive/breach.py:71` | `turnplan.next_action` 323 |
| RogSi | the same, with `turbo.actions` 750 | the same, with `turbo_far` | the same + `turbo.search` 869 | the same | the same |
| Kinnan | `win_search.prove` 2428 | `kinnan_dev.setup_route` 1670, `evaluate` 767 | `win_search._tutor_moves` 1718, `kinnan_dev.tutor_way` 154 | `win_search` engines 544, `win_exec.tick` 229 | `coordinator.win_step` 527 + `win_exec` |
| Sisay | `win_search.prove`, `win_chain.find` 1384, `win_loops.solve` 1328 | `sisay_dev.evaluate` 1216, `sis_ahead` | `sisay_dev._tutor_rec` 1813, `sis_ahead.tutor_pick` 608 | `win_loops.Sim` 462 | the same |
| Hashaton | `win_enters.Search` 254 | `hashaton_dev.evaluate` 155 | `hashaton_dev.ranked` 132, `_pick` 803 | none (tokens in `win_enters`) | `enters_exec.step` 405 |
| RogThras | `rogthras._kill_plan` 1469 | `rogthras`, `rog_setup` | `rogthras.tutor_finds` 133, `_assign` 4697 | `rogthras.engine_step` 2199 | `rogthras._next_step` 2726 |

A second development path exists but is off: `player._plan_development` 1071 (`csi_dev_plan = 0`). So family 1 commits only to wins;
everything short of a win is chosen again at every decision.

Configuration trap: round 22 ran RogSi with `csi-001` (card model on; `scripts/train_round.py:132`, and the run's `agents.json`), but
`configs/cedh/pod-six-v1.toml:60` gives RogSi `csi-001-basic` (model off). A game started from that file plays a different RogSi.

### What still falls to the reference advisers (round 22, own count of non-pass priority actions)
| Deck | Reference / all | Of these: land | staple | creature, commander | rest |
|---|---|---|---|---|---|
| Hashaton | 188 / 323 | 86 | 61 | 19 | removal 14, card advantage 7, activated 1 |
| RogSi | 211 / 485 | 80 | 67 | 36 | activated 11 (7 equip), card advantage 7, ramp 4, removal 4, wipe 2 |
| Blue Farm | 141 / 484 | 70 | 48 | 20 | 3 |
| RogThras | 94 / 438 | - | 40 | 31 | ramp 12, activated 7, other 4 |
| Sisay | 95 / 2,306 | - | 58 | 12 | ramp 18, other 7 |
| Kinnan | 129 / 4,208 | - | - | - | 76 are payments out of the pool, 53 are real plays |

- Sisay made 1,964 and Kinnan 3,740 of those actions inside a committed win. Leave the loops out and the reference share is roughly
  28% for Sisay and 11% for Kinnan (real plays only). The headline percentage should always be given without loop steps.
- For Hashaton and RogSi about 40-45% of the remainder is the plain land drop.

### Hashaton: what precisely, and is it by design?
Yes, by design. `hashaton_dev.py:1-7`: "Mana, lands and the draw engines stay with the shared pilot"; `evaluate` (155) returns nothing
where the shared pilot decides. Left over: land drops and fetches, Mana Vault, Petal and other rocks, Mystic Remora, Rhystic Study,
Wishclaw Talisman and Tezzeret as "develop", Grand Abolisher, and removal (Swords, Deadly Rollick, Into the Flood Maw).
The design is sound for a plain land. It is weak where such a card is part of the plan: the draw engines and Abolisher are named by the plan
only as vetoes for chosen roles; every other play of that layer carries no link to the line. Example: ia-fresh-12 seat 1 row 80,
the reference creature adviser "developed" Wishclaw Talisman; **today** `win_enters` begins a committed win with the same card.
Hashaton is the best deck in the interactive games (9 of 24), so this is a gap to watch, not one to rebuild.

## 2. Operations written more than once
Lines are function lengths (rounded sums of the main functions). "-" = the family has none.

| Operation | Family 1 | Family 2 | Family 3 | Others |
|---|---|---|---|---|
| Board state | `AState`+`build_state` 217 | `win_search.Pos` 270, `win_enters.Table` 63, `win_loops.Board` 177, `win_chain` 132 | `Board` 110, `SetupPos` 48 | `sisay_convert` 89, `sisay_loops` 96, `sisay_dev` 101, `handplan._Seat` 100 |
| Legal moves | 131 | `win_search` 169, `win_enters` 173, `win_chain` 44 | `_next_step` 211 | `sisay_loops` 75, `win_deckout` 51, `handplan` 50 |
| Apply a move | 400 | `win_enters` 207, `win_chain` 125, `win_loops.Sim` 829 | `_simulate` 87 | `sisay_convert` 146 |
| Pay a cost | `model.pay` 48 + plan 93, `turbo.pay` 38 | shared `resources._pay` 485 (757); `win_chain.Payer` 103 | `rogthras.pay` 34, a front to `resources` with its own source list | `sisay_loops` 37 |
| Land drop, fetch | 36 | 47 + 14 | 37 | `sisay_dev` 101, `kinnan_dev` 34, `hashaton_dev` 37, reference `land` |
| Rituals | inside 152 + 36, pairs 39 | 22 + 64 | - | `hashaton_dev` 37 |
| Tutors | 101 + prompt 141 | 91 + 21 + 38 + 16 | 65 | `sisay_dev` 52, `sis_ahead` 51, `hashaton_dev` 80, `kinnan_dev` 45, `modules` 42 |
| Untap engines | `specialist._kinnan_step` 291 | 130 + `win_loops.Sim` | 155 | `sisay_convert`, `sisay_loops` 40, `kinnan.engine` 15 |
| Copying | photo effect only | 80 + 13 | 86 | `kinnan_dev` 36, `specialist` 13 |
| Draw engines, digs | `planner.dig_chance` 17, `necro_value` 16 | looks in `win_search` | `draw_deck` 31 | `hashaton_dev` 34, `_kinnan_dig` 79 |
| Breach loops | 90 + 188 steps | **none** | - | reference `breach.py` |
| Exile the library, Oracle | model | `win_enters` roles; `win_deckout` | - | - |
| Finale and combat kills | `_finale_plan` 76 | `finish`, `_finish_at` 95 | 155 | `kinnan` 50, `modules.finale_x` 23 |
| Prompt answers | 43 + 141 | 161 + 94 + 87 | 291 | `sisay_loops` 56, `kinnan_dev` 79 |

The board is described about eleven times. The payer is the one large part already shared: families 2 and 3 both end in
`resources._pay`; only the card model has its own. Prompt answers are repeated as often as searches and are rarely mentioned.

### Proven differences: the same position, the same cost, both called (all repeated on today's code)
1. **Command Tower.** `knowledge.py:78` gives it the colours W U B R (Blue Farm's), for every deck. Kinnan, gf-fresh-04 seat 0 row 10, Elvish
   Mystic {G}: `model.pay` no, `win_search.pays` yes; the engine offered it and it was cast. Arcane Signet has the same entry (line 98).
2. **Elvish Spirit Guide.** `win_search` counts it as {G}; `rogthras.Board` does not (`rog_setup.SetupPos`, 63, does: one deck, two answers), and the
   model knows only Simian (`model.py:34`). RogThras, gf-seen-05 seat 3 row 4, Crop Rotation {G}: search yes, `rogthras.pay` no, engine offered it.
3. **Paradise Mantle on Rograkh.** RogSi, gf-seen-04 seat 0 row 25, Birgi {2}{R}: `model.pay` no in goldfish mode, yes in interactive mode;
   `resources` yes; the engine offered it and it was cast, by the *reference* ramp adviser. Cause: `state.py:125` counts granted mana only
   when `csi_goldfish` is off. (The interactive half was repaired after round 22, F-039.) Goldfish timing is measured with less mana than there is.
4. **Rain of Filth.** The model counts lands that can be sacrificed for {B}, the shared payer does not: Blue Farm ia-seen-10 seat 3 rows 161 and
   171 (Lotho, Cabal Ritual, both offered). Here the model is right. *(Measured before the last commits, not repeated.)*

How often the payers disagree on "can this card be paid" (own main phase, empty stack; model / shared / RogThras compared, time-limited samples).
A difference is not always an error: the RogThras payer is not used by the other decks, nor the model by RogThras, Sisay or Hashaton.

| Deck | Positions | Questions | Differ | Main cause |
|---|---|---|---|---|
| RogSi | 535 | 2,342 | 37 | 10 model alone says no (6 of them offered by the engine); 27 only the unused RogThras payer |
| Blue Farm | 501 | 2,211 | about 49 | Rain of Filth, others |
| Hashaton | 443 | 1,825 | 13 | - |
| RogThras | 584 | 2,220 | about 145 | Elvish Spirit Guide |
| Kinnan | 617 | 3,941 | about 208 | model: Command Tower, Guide |
| Sisay | 747 | 2,628 | about 223 | model colours (model not in use for Sisay) |

So for the decks that really use the model (RogSi, Blue Farm) the differences are few, 0.4% to 2%. This argues for repairing the
sources the model is given, not for replacing its payer.

### The same position, two win finders
| Deck | Positions | Own finder | Other finder | Result |
|---|---|---|---|---|
| RogSi | 535 | model 52 | `win_enters` 22, `prove` 0 | all 22 inside the 52 |
| Blue Farm | 501 | model 42 | `win_enters` 9 | all 9 inside the 42 |
| Hashaton | 443 | `win_enters` 43 | model 5, `prove` 0 | model sees only Oracle + Consultation |
| Kinnan | 221 | `prove` 156 | model 84 | 72 only by `prove`, 0 only by the model |
| Sisay | 647 | `prove` 216 | `sisay_convert` 89 | 87 shared, 129 only `prove`, 2 only the old one |
| RogThras | 584 | `rogthras` 3 (combat) | `prove` 0 | too few to judge |

These count what a finder *claims*; no engine game was started to test the claims. The two wins seen only by `sisay_convert` are not real gains:
at ia-seen-09 seat 1 row 297 it counts a win although RogSi is protected by The One Ring; at ia-fresh-06 seat 1 row 204 I called it without its
gates, with Emiel not in play. "Win" therefore has two meanings in the code: all opponents dead, or all that can be reached.

Two positions where the other family had the **better line** in the recorded game:
- F-252, Blue Farm ia-seen-03 seat 1 row 205: the model spent Tainted Pact as a searcher for Oracle; `win_enters` took Demonic Tutor and kept the Pact.
- F-262, RogSi ia-seen-06 seat 3 row 58: the model cast three spells (Mox Amber first); `win_enters` two, so Mindbreak Trap is not free.

**Both are repaired today** by `win_order.partner_kept` (51) and `leaner` (24), called at `player.py:1005`; the replay gives the better line in both.
They are still marked open in the register.

## 3. Logic of one deck that would help another now

| What | Gains | Recorded failure | State |
|---|---|---|---|
| Shield before the win (`win_enters.shielded` 1016, `interact.shield_win` at `coordinator.py:656`) | Blue Farm, RogSi | F-049, F-264, F-255 | Largely there: `shield_first` (`interact/protect.py:308`) and `shield_found` (195). F-264 replayed: Silence is now cast first. RogThras has its own step (`rogthras.py:2503`) |
| One reading of mana sources (`resources.perm_sources` 476, from the card's text) as input to the model | RogSi goldfish, Kinnan's model values | F-011, F-242, F-039 | Open; differences 1 to 3. Smallest useful step |
| `resources.HAND_GUIDES` in `rogthras.Board` | RogThras | seen by comparison; no failure number of its own | Open; a few lines |
| Playing a set-up to its end and re-planning (`kinnan_dev.setup_route` 1670) | RogSi, Blue Farm; Kinnan itself after a counter | F-245, F-261, F-268 | Kinnan partly repaired (86cc5da3); family 1 has nothing like it |
| Timing of instant searches for the top card (`upkeep_tutor.py`) | Hashaton, Blue Farm | F-115 | Repaired in both recorded rows (ia-seen-02 seat 2 row 70, ia-seen-17 seat 2 row 25: both now pass) |
| Search for a haste enabler (`win_search`/`win_chain` treat haste as a way to win now) | RogThras | F-274 (Chord for Samut before Squirrel Girl) | Open |
| Weighing pairs of plays (`specialist._ritual_follow_up` 520, `_spell_follow_up` 4173) made general | RogSi, Hashaton | F-091, F-261 | Open |
| `win_enters` as a second opinion when `win_enters.deck_can` (140) holds | Blue Farm, RogSi | F-252, F-262 | Not needed for those two any more. Keep it as an offline check first (2.6 s for 535 positions) |

Not worth sharing now: the Breach loops (only Blue Farm and RogSi have the cards) and Squirrel Girl's arithmetic (RogThras only).

## 4. Should the three families be merged?
**No.** Honest account:

| | Cost and risk | Benefit |
|---|---|---|
| Merge all | About 22,000 lines (the 14 planner, search and executor files) rewritten; every recorded row re-proved; Breach, piles and Ad Nauseam (family 1), endless engines (family 2) and Squirrel Girl (family 3) have different state needs, so one state is the sum of all three and slower | One place for a fix |
| Merge 1 into 2 | Family 2 has no Breach, piles, Necropotence or Ad Nauseam at all. Blue Farm and RogSi would lose most of their wins at first | Text-read cards instead of a table |
| Share the edges | Adapters of perhaps 400-700 lines (my estimate), each behind a switch in `configs/agents/parts.toml` | Fixes the causes in section 5, which are nearly all outside the searches |

### The records there are today, field by field
| Field wanted | `turnplan.TurnPlan` 58 / `Step` 49 | `coordinator.WinPlan` 364 | `win_search.Route` 201 / `Step` 173 | `intent.Intent` 39 | `rogthras.Plan` 1268 / `Step` 2082 |
|---|---|---|---|---|---|
| Objective | `objective`, `kind` | prefix of the route's text | `why` (text) | - | `kind`, `line`, `finisher` |
| Rank (win, set-up, development) | `kind`: victory or development | **text prefix** (`word`, 393) | - | `level` | `kind` |
| Purpose of the step | no | no | `text` | `purpose` (from the reason) | `text` |
| Card, action | `act.kind`, `act.card` | `act` | `kind`, `name`, `pid` | `card`, `key` | `kind`, `choice` |
| Mode, X | `act.extra` | - | `x`, `act` | `ability`, `x` (regex) | `x`, `ability` |
| Target | `act.target` (name) | - | `picks` | `target`, `target_id` (regex or note) | `targets` (ids), `names` |
| Payment | no (worked out again) | `colours` | `cost`, `pay` | - | `payment` |
| Extra cost | in `act.extra` | - | `give` | `how` | `give` |
| Resources needed | only in the state before | - | - | - | `budget` |
| Expected result | `before`, `after` | - | `sigs` (only for some engines) | - | - |
| Next steps | `steps`, `idx` | in `route` | `steps` | - | no: one step at a time |
| Kept cards | `reserved()` 79 | `hand`, not as "reserved" | - | - | - |
| When to give up | code in `next_action` | code in `win_step`; `stale`, `banned` | - | `ended` notes | code |

No record has all fields. **No record has the conditions for giving up as data, nor the opposing answers the line can survive.** The best parts are
already there: `TurnPlan`'s expected states, `Route`'s cost and what is given up, RogThras's target ids and payment.

### Smallest shared interface
```
PlanStep: purpose, action, card, card_id, mode, x, targets (ids and names), timing, payment, extra_costs, needs, expect
Plan:     owner, rank (win | set-up | development), objective, steps, at, reserved, abandon_if, survives, risk, log
```
1. **Adapters only.** Each planner fills this from its own record. No search changes. `Intent` is built from the step, the regular expressions remain
   only for reference plays. An unknown field stays empty and is counted.
2. **One forward check** `verify(plan, position)`: replay the steps on the real board with `resources._pay`, compare `expect` after each step, and say which
   step fails and why. First only recording. `turnplan.next_action` (states) and `win_step` (proves the rest anew) each do half of this already.
   It must not veto a Breach line it cannot read: the answer is "cannot tell", not "no".
3. **A list of win finders** with `can(deck)` and `find(position)`, compared by risk, number of spells, and cards kept. `win_order.py` is where that comparison began.

Order: sources first (section 2, differences 1 to 3), then 1, then 2 in recording mode, then rank and re-planning (section 5), then 3 only if the
offline comparison shows wins that the deck's own finder misses. My samples show none for Blue Farm and RogSi.

## 5. Why the recurring planning failures come back
Register: 276 failures, 70 seen in round 22, 33 of them re-opened after a repair. "Today" = the recorded position replayed on current code.

| Failure | What the code does | Today |
|---|---|---|
| F-001 aim does not follow the reason | The prompt is answered by another adviser than the one that chose the card; reason kept as text, target recovered by `FINDS` (`intent.py:31`). 33 places, all six decks | not replayed |
| F-049 win begun without the shield | The shield is not part of the search in families 1 and 3 but a step around it (F-264 was the same) | F-264 repaired |
| F-091 ritual with nothing to spend it on | ia-seen-13 seat 1 row 161: Cabal Ritual for +3.6 (next-turn win 0.24 against 0.21); the play it was for is not bound | **same play again** |
| F-115 top-of-library search in the main phase | Timing is not part of the action; the planner knows "this main phase" and "next turn" | repaired in both rows |
| F-245 turn given away after a counter | ia-fresh-05 seat 1 row 121: set-up over; best candidate 6.4 against passing 6.5; `kinnan_dev` names no next play | row 121 **still passes**; the steps before it were changed |
| F-261 stuck hand not exchanged | ia-seen-05 seat 0 row 38: Culling 3.68, Brain Freeze 3.57, passing 4.37: each half loses alone, the pair is never a candidate | **still passes** |
| F-268 tutor passed over, rock wasted later | ia-seen-14 seat 1 row 36: Diabolic Intent for Oracle 3.57 against passing 3.19, yet passed (held back); in combat the reference `staple` cast Borne | row 36 **still passes** |
| F-270 set-up hides an opposing win | ia-fresh-16 seat 3 row 225: a committed set-up is returned from `decide` before the interaction part is asked | **same play again** |

Common causes, most frequent first:
1. **Value of one play, not of a short sequence** (F-091, F-261, F-268; finished: F-035, F-122, F-124, F-128). `planner.Valuer` weighs a play by the state
   after it. Pairs are added by hand, one failure at a time.
2. **Plan data kept as text and side notes** (F-001; finished: F-003, F-051). `intent.NOTES` (`intent.py:27`) lists ten memory keys, and there are more
   outside it (`csi_pending`, `csi_enters_pick`). Every new adviser must know the right key.
3. **A set-up has the rank of a win** (F-270, F-245). `coordinator.WinPlan` holds both; only the text differs. It is asked before interaction.
4. **Nobody owns the rest of the turn after a plan ends** (F-245; finished: F-007). Round 22 Kinnan: 91 set-ups ended early in our own turn records;
   69 were followed by passes only, 22 by some ordinary play. Some of the 69 may have had nothing castable; I did not separate them.
5. **A hold ends with the phase** (F-268, F-074). What the card model kept back in the main phase is free for the reference layer in combat.
6. **Repairs land in one family** (F-049, F-115). 33 re-opened failures are the price; each repair was right for its deck.

Finished lines: of 70 win attempts in round 22, 36 finished, 25 were stopped, 9 were broken off by the pilot itself: 5 Blue Farm, 4 RogSi, none in family 2.

## 6. What works and should be left alone
- `win_search`, `win_loops`, `win_chain`, `win_exec` for Kinnan and Sisay: the most actions, and none of the 9 self-broken attempts.
- `win_enters` + `enters_exec` for Hashaton: 9 of 24 interactive wins, 43 wins found where the model finds 5.
- `resources._pay`: agreed with the engine's offer in all proven differences but Rain of Filth. Add that source; do not rewrite it.
- `planner.search_win` + `turnplan` for Breach, piles, Ad Nauseam: nothing else can do it, and no other finder found a win it missed.
- `win_order.py` and `interact/protect.py`: small, work on a finished line, keep the old line if the new one does not pay. The model for shared parts.
- `sisay_dev`, `sis_ahead`, `kinnan_dev`'s choice of set-up: 226 development actions for Sisay; no cause in section 5 lies in their searches.
- `rogthras.py`'s engine arithmetic: weak results (2 of 24 interactive), but only 6 certain wins to learn from. Give it the Guide and a check first.

Possible removals, each only after a gate that shows equal play:
- `specialist._kinnan_step` 1308 and its helpers (about 870 lines): no action in round 22. **Not dead code:** `specialist.py:388` and `:393` still call it when a
  Kinnan loop is live in the model, and `player.py:351` uses it too.
- `sisay_convert`, `sisay_loops` as executors (2,175 lines together): no action in round 22, but `sisay_dev`, `win_search`, `combat` and `modules` import from them.
- The card model for Kinnan's *wins*: 0 wins that `prove` lacks. Its development values are still used.
- `coordinator.py:396`: `self.base = 0` stands after a `return` and never runs. Harmless today (`win_step` sets it); misleading.

## 7. Limits of this review
- Samples were cut by a time limit of under a minute per run, so "about" numbers are lower bounds for coverage, not for the whole round.
- No engine game was started. "Offered by the engine" is the only referee used for payments; claimed wins were not played out.
- "No action in round 22" rests on the adviser names written in the decision records.
- The replay of a single row shows today's choice at that position, not that the failure is gone in new games.
