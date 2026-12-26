# Review v9, part B: mana, payment, reservation

Tree: wip/arch-mig 312491f9. Recordings: the 36 interactive games of round 22 (144 seats, 52,570 prompts, pilot bdfd5d3, 63 commits older). Paths are under commander_lab/agents/csi unless another folder is named. "Measured" is counted here; "read" is from the code only.

## 0. In short

1. **Payment itself is sound.** Measured: 5,461 spells and mana abilities sent, 4,906 with an explicit plan, **none of those undone**. 14 were undone (0.26%), all 14 sent without a plan, because nothing of ours could pay.
2. **The pipeline hardly ever changes a planned payment.** In 641 non-win actions replayed, one plan was replaced, one dropped and 14 reordered. So a new payer would not win games by itself. Its value is one place for the constraints.
3. **The gap is before payment:** which mana is kept, for what, and on which model. What is held is worked out on the *card model*, which was written for Blue Farm and RogSi. It misses Basalt and Grim Monolith, Elvish Spirit Guide, green from Command Tower and Cryptolith Rite's creatures. **How often this hides an answer: rarely.** 10 of the disagreements with a normal hand (15 cards or fewer), in 36 games.
4. **There is no common reservation.** About a dozen holders each use their own form. `reserve.takes`, "one question for all six decks", is called only by tests. `coordinator.set_reserve` is called by nobody. Staple's mana reservation is read but never created.
5. A committed win's payment bypasses the pipeline and its keeps. That is right for a win, and wrong for a set-up (F-254).

## 1. Do the models agree?

**Why scripts/arch_payers.py seemed to hang.** Three reasons, all repaired:
* It let the pilot decide again at every prompt. Six games hold 480 s of recorded decisions, RogSi's 326 s of them (one seat 147 s), before the slowdown of other work on the machine; a seat reported only when it was finished. It now builds the position as `decide` does and stops at `_committed_win`, before any planner.
* Its memo was keyed by `id(ctx)`. A freed context's id is used again, so a later prompt could get an earlier prompt's mana: wrong disagreements. It is now one memo for each prompt.
* It asked again about the same card on the same mana at every pass. It is now asked once per turn and mana.

It now takes **57 s for all 36 games with 3 processes**. New: `--only-played`, `--json`, and what the engine did (`observation.cancelled`). Limits: spells with {X} or another way to pay are left out, and mana set aside for creatures' abilities is not known (only a decision writes it).

| Deck | questions | disagree | rate | main causes |
|---|---:|---:|---:|---|
| Kinnan | 14,534 | 1,445 | 9.9% | 1,389 of them with the deck drawn (over 15 cards in hand): Monoliths, Packbeast |
| RogThras | 453 | 28 | 6.2% | Cryptolith Rite, Enduring Vitality, Elvish Spirit Guide |
| Sisay | 2,957 | 91 | 3.1% | Dismember's life, Elvish Spirit Guide, Cursed Totem |
| Blue Farm | 874 | 25 | 2.9% | Mental Misstep's life, Rain of Filth, Cavern of Souls |
| RogSi | 1,042 | 13 | 1.2% | life, Drum without a creature |
| Hashaton | 542 | 3 | 0.6% | life, Urza's Saga |

"shared" = resources.pay, "card" = model.pay on AState, "search" = win_search._pays, "reference" = competitive/mana.py.

**Sent spells against the engine (all models, 691 spells):**

| Model | said yes, paid | said yes, undone | said no, paid | said no, undone |
|---|---:|---:|---:|---:|
| shared | 664 | 0 | 18 | 9 |
| card | 660 | 0 | 22 | 9 |
| search | 670 | 0 | 12 | 9 |
| reference | 663 | 0 | 19 | 9 |

No model promised a payment for a sent spell that failed. The nine undone spells (one RogSi game) were "no" in all four. **Whatever was undone, every model knew it.** Mistakes are on the "no" side: plays and answers not seen.

**Checked against what the engine then did** (seat, row; the spell was paid unless noted):

| Row | Spell | Right | Wrong, and why |
|---|---|---|---|
| fresh-06 Kinnan 27 | Badgermole Cub, Ancient Tomb + Command Tower | shared, search, ref. | card: Tower is `WUBR` for every deck (knowledge.py:78) |
| fresh-06 Kinnan 87 | Crop Rotation, Command Tower | shared, search, ref. | card: the same |
| seen-08 Kinnan 20 | Grim Monolith, land + Spirit Guide | shared, search | card, ref.: Elvish Guide unknown (model.py:34 has Simian only) |
| fresh-13 Sisay 6 | Shang-Chi, Mana Vault + Spirit Guide | shared, search | card, ref.: the same |
| seen-10 RogThras 11 | Samut, Spirit Guide + Drum | shared, search | card, ref.: the same |
| seen-18 RogThras 80 | Thrasios, two creatures under Enduring Vitality | shared, search, ref. | card: creatures' granted mana not counted |
| seen-10 Blue Farm 89 | Face-Breaker with Simian Guide | shared, card, search | reference: no guide |
| fresh-09 Sisay 33 | Dismember for life | card, search | shared, ref.: life for {B/P} is not in `resources.pay` |
| fresh-05 Blue Farm 3 | Mental Misstep for life | card, search, ref. | shared: the same |
| seen-16 Blue Farm 133 | Tainted Pact under Rain of Filth | card | the rest: a tapped land may still be sacrificed for {B} |
| fresh-03 RogThras 74 | Valley Floodcaller, Wild Growth | none | all four; only rogthras.py:360 calls `resources.grow` |
| fresh-17 Kinnan 158 | Crop Rotation, 8 {C} + Packbeast | none | all four: a filter without {T} is no source |
| seen-08 Sisay 151 | Swan Song by Relic + sick Tataru Taru | (card, ref. by luck) | they counted Birds under Cursed Totem; shared leaves Relic out unless `relic=True` |

By rule, not by a sent spell: Oracle with Cavern naming Wizard (fresh-05 Blue Farm 105), only shared is right; Flesh Duplicate with one creature for both Drum and Rite (fresh-05 RogThras 151), shared and search are right; a Spirit Guide paying for its own cast (181 questions), search is wrong, and card with Simian; Ad Nauseam at 1 life with City of Brass (seen-09 Blue Farm 297), shared and reference say yes because the life floor is optional.

**Causes over all 1,605 disagreements:** Monoliths missing in the card model 484; Packbeast's filter 448; life for Phyrexian mana 313; a guide paying for itself 181; other sources the card model lacks 140; the rest 39.

**Result: resources.pay is the best base**, after four additions: life for Phyrexian pips, Rain of Filth, Wild Growth, Relic by default. The card model should not decide what Kinnan, Sisay or RogThras can still pay. With normal hands the four models disagree 196 times in 36 games that are not sent spells, so this is a repair of correctness, not a large gain.

## 2. Planned payment against the one sent

**All recordings (measured):**

| Kind | with plan | auto_tap | nothing | undone |
|---|---:|---:|---:|---:|
| committed win | 4,036 | 34 | 0 | 0 |
| committed set-up | 106 | 18 | 0 | 0 |
| turn plan | 58 | 13 | 9 | 0 |
| everything else | 706 | 155 | 326 | **14** |

(The recordings do not hold the first plan, only the one sent. So the stages were wrapped and the pilot decided again in full.)

**Replay with the stages wrapped** (a sample of 61 seats, 60 with such an action; most of the slow RogSi seats left out; 641 actions, land drops included; 19,938 of 20,044 answers were the recorded ones):

| First plan | same | reordered | replaced | dropped |
|---|---:|---:|---:|---:|
| the chooser's own (109) | 98 | 11 | 0 | 0 |
| the model's book or trace, competitive (110) | 105 | 3 | 1 | 1 |
| none (422) | - | - | 60 got a plan later | - |

* Stages that did something: `_repair` 60 times (nearly always making a missing plan), `asks_last` 16, `keep_hand` 3. `spare_once`, `untapped_after`, `spare_life`, `another_way`, `pact.spare`, `extra_cost.plan`, `own_index`: **0**. They guard rare cases.
* The replacement: seen-03 Hashaton 136, one source changed for Mindbreak Trap. The drop: a Wishclaw activation.
* 160 of 808 casts with a mana cost went without a plan, 94 of them for two mana or more; there the engine chooses the sources.
* Nine committed wins were given up ("no route is left after ..."; Kinnan 5, Hashaton 4). None had a spell undone for mana. Four rows show the reason: Force of Negation (fresh-05, fresh-07), Red Elemental Blast (seen-09), Commandeer (seen-02); in fresh-09 Silence was on the stack. Where a {4} tax was declined (fresh-05, fresh-16), and in the other three, I did not trace the cause. 69 set-ups "abandoned" are mostly set-ups **finished** (land, Kinnan, nothing more to do): the abandonment count is misleading.

**The 14 undone** (all "no mana source left"): RogSi fresh-16, 11 times (Culling the Weak 4, Mnemonic Betrayal 2, Infernal Plunge 2, Beseech 2, Dark Ritual 1); Snapback; Waterlogged Grove; Endurance. Asked again on the present tree, `unpayable.reason` refuses 7. The other 7:
* Beseech (2) and Mnemonic Betrayal (2): `OTHERWISE` (unpayable.py:23) reads "without paying" in the spell's *effect on other cards* as another way to pay for itself. A clear small repair.
* Waterlogged Grove: `_ability` gives up when any permanent has "less to activate"; Otawara's channel speaks only of itself.
* Snapback, Endurance: they do have another price; the offer is right and the choice of price is wrong.

## 3. The payment pipeline

```
A committed win or set-up (player.py:808): win_step's own plan --------------------------> sent as it is, no stage below

B everything else (player.py:638 _mana_plan)
  _mana_plan_for (1167)      a convoke plan: returned as it is
   _mana_plan_for_raw (1176) FIRST that answers: ordered plan > _modelled_plan (book, guide, turbo) > _rain_plan > _pool_plan
                             > competitive (+ _checked_plan) > _trace_plan for a commander > _explicit > none; then _tap_order
   payment.repair (860), innermost first:
     1 _repair         make or replace: legal mana, filters fed         (cast_plan, ability_plan, filter_plan)
     2 spare_once      no Petal or Treasure while something else pays
     3 keep_hand       named answers, then the hand, stay payable
     4 untapped_after  Dramatic Reversal paid with the rocks
     5 spare_life      never the last life
     6 another_way     not the plan the engine has just undone
     7 pact.spare      the debt that loses the game
     8 extra_cost.plan the kicker counted in
     9 asks_last, own_index    order, bridge's index
  then: name_filters; sisay_dev.bad_plan; auto_tap; convoke.cast_plan; rogthras.guard_x_cast; _retry_payment; _clear_old_plan
```

**Later stages that can undo earlier ones (read; not seen in the 641):**

| Stage | makes a new payment without knowing | file |
|---|---|---|
| untapped_after | the answers kept by keep_hand | payment.py:836 (`_pay`, no keep) |
| spare_life | the answers, the Petal spared, the rocks preferred | payment.py:787 |
| another_way | answers **and the last life** (no life, no floor) | payment.py:808 |
| pact.spare | all of these; it pays anew **even when the plan already leaves the debt**, and may return the plan just undone | pact.py:336, 216-222 |
| extra_cost.plan | all but the debt | extra_cost.py:86 |
| guard_x_cast, _retry_payment | everything; they come after repair | player.py:669, 676 |
| asks_last | the order `_written` chose (sacrificed and twin-ability sources last) | payment.py:402, 214 |

**One constraint set** for `resources.pay`, which already takes `keep`, `exclude`, `life`, `floor`, `prefer`: 1 (legal sources), 2 (rank: sacrificed last), 3 (keep costs, in order), 4 (prefer what untaps), 5 (floor), 6 (forbidden plans), 7 (a hard keep cost), 8 (a larger cost). **To stay outside:** 9 (how a plan is written for the bridge), convoke, the ordered loop plans and X for clones.

Missing in `resources.pay`: every kept cost shares one source list and one spend rule; keep_hand's per-card legal sources (payment.py:646) cannot be said. That is why keep_hand has its own loop.

**No stage handles Flashback or Escape.** `spell_sent` wants "Cast ..." (payment.py:178), `activated` wants a colon (78). F-273 is this: "Flashback {2}{R}" went with `auto_tap` and the engine took the Treasure while Arcane Signet stood.

## 4. Reservations

| Holder | What, form | Respected by | Not by |
|---|---|---|---|
| interact/keep.py `keeps`, `keep_mana` | mana of an answer, by the clock; veto at level 3 or 4 | keep_hand, choices of level 4 and below | committed set-ups beyond `worth_keeping`; level 1-2; judged on the card model |
| coordinator.worth_keeping (429) | the same as (answer, cost) | win_search ordering, kinnan_dev:680 | the other planners |
| payment.wanted / keep_hand | mana of the hand, six cards | pipeline B | path A; leaves out every card with a pitch price (509) |
| reserve.held_answers, spared, pay_beside | mana of answers | sisay_dev:1711, sis_ahead:264 | the other five decks |
| **reserve.takes** | debt, engine, card: one question | **tests only** | everybody |
| pact.hold | debt; mana, one-shot permanents | veto (level 2), pact.spare, optional, extra_cost | path A; planners' own simulations |
| coordinator.loop_reserve | floating mana for the next untap | veto on casts, live_pay | abilities. **`set_reserve` (842) has no caller** |
| cushion.loop_running | colours for the kill | tax questions only | payments |
| turnplan.reserved -> ctx.csi_reserved | names of cards | discard, escape cost, bf_board, refill, treasure_cards | payments; no mana, no permanents, no life |
| own_pieces | cards of a near win | guard on pitch, discard, sacrifice | tutors; goldfish |
| interact/spare.py, given_up.py | answers and their fuel, in turns | discard and exile questions | tutors, and the turn the fuel is found (F-272) |
| waiting.py | all mana while our draw resolves | choices, level 4 | steps of level 3 and above |
| competitive ReservationSpecialist (1752) | mana of the line of lines.toml, -8 | general choices | void_reserves takes it back by **reading its sentence** (coordinator.py:882) |
| staple ReservationBook | cards, graveyard, protection, ritual | staple; penalties | others. Kind "mana" is read (specialist.py:158) but **never created** |
| last_life, spare_life, LIFE_FLOOR | life | several, each its own floor | another_way, pact.spare |

**Which gap explains which open failure**

| Failure | Gap |
|---|---|
| F-074 answer's mana taken | the holding is a veto that competes by level with planners that never heard of it; and for Kinnan, Sisay, RogThras it is worked out on the card model (keep.py:86 `_plan_state`). That model part is small: 115 disagreements are answers shared can pay and card cannot, but 105 of them with the deck drawn. The levels are the main part. Several seen places are priced trades (its note): do not expect zero |
| F-011 not payable, undone | not a payment fault: `unpayable` answers "do not know". 7 of 14 repaired since, 4 are one expression, 1 is Otawara |
| F-251 Ritual paid with the blue land | the ritual's purpose ("enables Force of Will") is a sentence. `wanted` leaves Force out because it has a pitch price (payment.py:509), so nothing keeps {U}{U} |
| F-254 Cradle taps for Nyxbloom | path A: a set-up's payment skips every stage; win_search:933 pays lands first because Kinnan doubles the others, but Nyxbloom triples lands too. Needs "keep source S" by what it makes *after* the spell |
| F-269 Dash | the casting mode is not in the plan or the intent; `alternative_cost` protects only a committed win (`_promised`) or an unpayable Dash |
| F-271 ritual makes an answer payable | `_payable` (interact/fetch.py:100) pays from sources only. The reverse exists for debts: `pact.rituals` |
| F-272 the fuel eaten later | card reservation: the tutor does not say why it brought the card, so a turn later nobody holds it |
| F-273 Treasure before a rock | Flashback is seen by no stage (section 3) |
| F-275 life for a useless untapped land | no payment asks: "for this turn's mana" is assumed. A request with no purpose should pay no life |

So one reservation book reaches F-074, F-251, F-254 and F-272; the payment request reaches F-251, F-254, F-269, F-273 and F-275; F-271 needs rituals counted as sources; F-011 needs its expression repaired.

## 5. Design: one book, one request

New file `csi/ledger.py`, no rules of its own. Parameter `csi_ledger`: 0 off, 1 record only, 2 used.

```python
@dataclass(frozen=True)
class Hold:                      # what is kept
    who: str                     # "interact", "pact", "engine", "win", "hand", "own_pieces"
    why: str                     # "Silence against Kinnan, 0.8 turns"
    kind: str                    # "mana" | "source" | "card" | "life"
    cost: str = ""               # mana: "{U}{U}"
    sources: tuple = ()          # mana: the entries that may pay it (None known: all); source: permanent ids
    cards: tuple = ()
    amount: int = 0              # life
    rank: int = 3                # 0 loses the game, 1 our win, 2 stops a win, 3 worth a card; within a rank by worth
    worth: float = 0.0           # turns, as the clock counts them
    until: str = "turn"          # "pool" (this phase) | "turn" | "their_turn" | "next_upkeep"

@dataclass(frozen=True)
class Request:                   # what is to be paid
    card: str; cost: str; mode: str       # cast | flashback | escape | commander | ability | dash | kicked
    payer: str = ""; x: int = 0
    purpose: str = ""; serves: str = ""   # "Force of Will": its cost is a hold of rank 1 for this request
    prefer: tuple = (); avoid: tuple = (); undone: tuple = ()     # plans the engine has undone

def holds(player, ctx) -> tuple[Hold, ...]          # once a decision, cached on ctx
def pay(ctx, request, holds) -> Paid                # Paid(plan, colours, kept, given_up, why)
```

**Order in `pay`:** legal sources for the request -> cost with tax and mode -> rank 0 and life are hard -> add the other holds one by one, by rank and worth, keeping each that still leaves a payment -> among equals: nothing sacrificed, no life, what untaps again, the least useful colours -> write it for the bridge (`_written`, `asks_last`, `own_index`, unchanged). A hold that cannot be kept is **reported in `given_up`**, not silently lost. The choosing part can then weigh it once: "costs Silence, 0.8 turns".

**Record** in the plan JSON, about 200 characters: `"pay": {"for", "mode", "plan", "kept": [...], "given_up": [...], "first": plan of the chooser}`. It answers "was the plan replaced, and why", which the recordings cannot say today.

### Step 1: one state of mana for what is held (small, first)

* `state.build_state` (state.py:73) and `model.source_for_permanent` (455): not touched. Blue Farm's and RogSi's planners depend on them.
* `interact/keep.py`: `_mana_state` (83) gives a small object from `resources.read(ctx, hand=True, relic=True)` instead of `_plan_state` for Kinnan, Sisay and RogThras; `_held` (131), `worth_keeping` (180) and `interact/fetch.py:_payable` (100) ask `resources.pay` through **one** helper `ledger.can_pay(state, cost, card)`. `keep_mana` still needs `apply` for what a play brings: it keeps the card model for that part only.
* `resources.py`: `life_for_pips` (off by default); `read`: Rain of Filth's lands, and `grow` where the Aura's land is known (the observation does not name it: seen-03 RogThras 74; one basic with one Aura is certain enough).
* `unpayable.py:23`: "without paying" counts only when the sentence speaks of this spell; `_ability`: "less to activate" of a card in play speaks of itself.
* Tests: the 13 rows of section 1 and the 7 of section 2 as fixtures.
* **Effect:** small. About 10 more answers seen in 36 games (normal hands), and 5 of the 7 undone casts still not refused (F-011). It comes first because step 2 needs one trusted "can pay". It is not expected to change results by itself. **Risk:** more vetoes for Kinnan, whose tempo is his strength. Turn on per deck, and count vetoes on the recordings with pilot_equiv before any game.

### Step 2: the request inside `payment.repair`, first only recorded

* `payment.request(ctx, action) -> Request | None`: joins `spell_sent` (178) and `activated` (78), and adds Flashback and Escape.
* `ledger.holds`: collects pact.hold, `keeps`, `wanted` and the life floor. It asks the existing functions; no rule moves.
* `payment.repair` (860): at level 1 the old chain decides and `ledger.pay` only writes its answer beside it. At level 2 `ledger.pay` replaces steps 2-8; 1 and 9 stay. `wanted` (509) no longer drops a card with a pitch price when the request `serves` it.
* `staple` Dark Ritual and Culling the Weak: `serves` from the card they name in "enables ..." (as data, beside the sentence).
* **Effect:** F-251, F-273; no later stage can undo an earlier one. **Risk:** low at level 1; at level 2 the plan changes where the order of keeps differs. Accept when the difference on 144 seats is read row by row: my guess is a few per cent of actions, because the old stages 2-8 acted 3 times in 641. **Cost:** `keep` tries; cap by KEEP_TRIES (resources.py:58).

### Later steps, each by itself

3. Set-ups (path A, "committed set-up" only) send their payment through `ledger.pay` with their later steps as holds of rank 1. Adds "source" holds valued after the spell (F-254). Verified wins stay untouched. Risk: middle.
4. `mode` and `purpose` in intent; `alternative_cost` and the "pay 2 life?" question read the request (F-269, F-275). Risk: low.
5. Card holds with a purpose from tutors (F-272); rituals as sources with a cost for answers (F-271, reuse pact.rituals). Risk: middle: more to search.
6. The planners read `holds` before they rank (F-074's other half): a play carries what it gives up, and the arbiter compares turns with turns instead of level with level. This gives the strategy interface its "conserve" weight. Risk: high; last, one deck at a time.
7. Remove what is dead: `set_reserve`, staple's mana kind, `reserve.takes` (or make it `ledger`'s question), the sentence parsing in `void_reserves`.

**Not recommended:** one payer for all search code now. rogthras.py alone has 75 calls of its own `pay` family (already on resources.pay underneath), and sisay_convert simulates its own. They showed no undone payment. Nor a change of the card model's `pay`: greedy, fast and cached for RogSi and Blue Farm.

## 6. What works and should stay

* `resources.pay` and `Source`: exact and never wrong on a sent payment here; per-permanent facts in one place (M1).
* Committed wins with their own explicit plans: 4,036 payments, none undone.
* `cast_plan`, `_written`, `filters_last`, `asks_last`, `own_index`, `next_colour`: hard-won knowledge of how the bridge spends. Move, do not rewrite.
* The model's book (`csi_payment`): planned is sent, 11 of 11 in the replay.
* `pact.hold`: the only hold with cost, sources, life time and a proof that it can be met; the pattern for `Hold`.
* The clock's price in turns (`keep_mana`, `spare_answer`): the right currency for `worth`.
* The rollback guard: the engine's own word (`observation.cancelled`) stops a second try.
* model.pay in the Blue Farm and RogSi planners, inside its own decks.
