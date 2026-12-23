# Architecture audit of the four cEDH pilots (brief v5, sections 1-5, 7, 10 and 13)

20 Dec 2026. Read-only audit: no game, engine run or code change. Mandate: `docs/briefs/goldfish-architecture-v5.md`.
It supersedes the 18 Dec capability map (`docs/cedh/training/ARCHITECTURE.md`) as the architecture reference. That
map's main warnings ("three representations of a winning line", "Sisay and RogThras have no win search") still hold, and
both have grown worse since.

**Code references.** `file:line` refers to `cedh-agent-v1` at `d87704f`. `[int] file:line` refers to `wip/r08-integrate`
at `0eb32a1`, which merges `wip/r08-finish`, `wip/r08-rog` and `wip/hg2-sisay3` (that branch includes `wip/r08-mana`).
Paths are under `commander_lab/agents/` unless they say otherwise. **Evidence IDs**: F-NNN (`training/FINDINGS.md`),
I-NNN (`training/ISSUES.md`), R-NNN (`training/REGRESSION-REGISTER.md`).

---

## 0. Summary

The pilots are a **committee of 42 advisers** (20 generalist + 20 cEDH + SCS + CSI), each scoring the engine's legal choices, under a **level arbiter**.
Since 16 Dec a **turn plan** sits on top of that committee, but only for Blue Farm and Kinnan, only for a win verified
this turn, and it hands over to separate loop executors part of the way through. Every deck-specific improvement since
round 1 has been added as one more adviser, guard, veto or executor at a higher level, because the reference layer is
frozen (`BlueFarm-Reference-v1`). The result:

* **No layer owns a decision end to end.** An executor's step is only a recommendation at some level, so a higher-level
  veto or another executor can override it in the middle of a loop. This happened at r08 2c4f: Chord of Calling was
  cast out of a verified Mount Doom kill's pool.
* **Resource accounting is implemented about 16 times.** There is no shared mana or resource model. Payment defects
  are the most frequently recurring class (F-012, F-071, F-078, F-085, F-102, F-105, R-005, I-005, I-006, I-007,
  I-019, I-027, I-028, I-038).
* **Each loop is its own complete winning system.** Sisay has three deck-specific executors (Derevi/Emiel convert,
  untap loops, development) plus the frozen reference engine. Kinnan has two loop executors. RogThras has a separate
  3,400-line module. Each re-reads the board into its own private model and re-simulates the whole line at every
  decision.
* **Combo knowledge lives in at least five places**: `data/cedh/lines.toml`, `data/csi/rogthras-lines.toml`,
  `csi/planner.Route`, `csi/kinnan.py`, and Python constants in the Sisay modules. The four card-knowledge registries
  (`competitive/roles.py`, the staple categories, `csi/knowledge.py`, and names hard-coded in executors) do not share
  a capability vocabulary.
* **Goldfish isolation is a veto applied after arbitration**, not a configuration of which components run. Reference
  win-window waiting, protection-first casting and reservations still act in goldfish (section 2.8).

None of this argues for a rewrite. The turn plan (`csi/turnplan.py`), the abstract model (`csi/model.py`), the
per-deck simulators (`sisay_convert.simulate`, `sisay_loops.plan`, `sisay_dev.search`, `rogthras.simulate`), the cushion,
the combat split and the keep rule all work and are tested. The migration (section 4) puts them behind one capability
contract and one plan owner, one step at a time.

---

## 1. Current architecture map

### 1.1 How a decision flows: bridge prompt to action

`CsiPlayer.decide` (`csi/player.py:173-377`) handles every prompt:

| # | Step | Where | Notes |
|---|---|---|---|
| 1 | Build the seat view; reverse the stack (top last); classify the prompt (`priority`, `target`, `ask`, `amount`, `multi_amount`, `choose_choice`, `attackers` ...) | `player.py:175-181`, `generalist/core.classify_request` | |
| 2 | **Reference cEDH state** `CedhState`: zones, `ManaPlan`, every `lines.toml` line evaluated to READY/RISKY/TUTOR/DEVELOP/BLOCKED, win-window `risk` | `player.py:183` -> `competitive/player.py:96-130` | Runs on **every** decision, including payments and targets. Marks a READY line as RISKY from opponents' untapped blue (`competitive/player.py:118-123`) |
| 3 | **Turn-plan executor and monitor**: if a `TurnPlan` is live, `next_action` returns step, pass, defend, abandon, done or handover; prompt follow-ups (X, LED colour, Beseech, tutor pick) | `player.py:190`, `_plan_execute` `player.py:577-712`, `turnplan.next_action` `turnplan.py:228-326` | Only Blue Farm and Kinnan, because a plan needs the card model |
| 4 | **Strategic context** (card model decks only, `csi_model = 1`): `build_state` -> `AState`; `Valuer.value` (win-now DFS + next-turn draw enumeration); routes; 110 card evaluations; tutor what-ifs; dependencies | `player.py:201-207`, `_csi_context` `player.py:92-127`, `context.build_context` `context.py:168-228` | Cached only on an identical fingerprint; a new `Valuer` (empty cache) every turn (`player.py:98-101`) |
| 5 | **Strategy selector**: one of protect / disrupt / win / conserve / develop_mana / develop_cards by weight x signal | `player.py:211-219`, `strategy.choose` `strategy.py:364-373` | Advisory: read by four CSI functions (`specialist.py:553, 927, 989, 1161`), ignored by the other ~42 advisers |
| 6 | **Planning point**: a verified win -> `_plan_start` (optionally `_shield_first`); development plan if `csi_dev_plan` (off) | `player.py:230-241, 477-575` | |
| 7 | **Committee**: every specialist's `recommend` (20 generalist + 20 cEDH + SCS + CSI) unless a plan answered | `player.py:244-250`; lists at `generalist/specialists.py:1292`, `competitive/specialists.py:1791` | The CSI specialist's `evaluate` (`specialist.py:101-267`) is itself a dispatcher of about 70 sub-advisers and executors |
| 8 | **Post-hoc vetoes**: goldfish (counter/removal/pitch), card use (Rain of Filth, channel lands, Pact, evoke) | `player.py:258-267`, `goldfish.py:79-163`, `card_use.py:275` | Added as extra recommendations |
| 9 | **Level arbiter** | `csi/arbiter.py:50-116` | Level from an explicit `csi_level` tag, else **inferred from score magnitude** (`arbiter.py:33-47`) |
| 10 | Bookkeeping: tried casts, answer intent, win casts, storm/noncreature counts, tutor pick | `player.py:274-308` | Several deck executors also keep their own turn memory |
| 11 | **Payment**: explicit mana plan (`_mana_plan` -> `_mana_plan_for` -> `payment.repair`), Sisay's `bad_plan`, RogThras's `guard_x_cast`; else `auto_tap` | `player.py:349-373, 714-988` | Deck-specific hooks inside the player |
| 12 | `Decision` with rationale and a plan JSON (up to 24 KB: plan, strategy, csi snapshot, sisay_dev, kinnan_dev, rog_lines, cushion, kinnan_dig) | `player.py:309-377` | This is the only telemetry |

Follow-up prompts (targets, colours, X, splits, "untap that permanent?") go through the same pipeline. They are answered
by whichever adviser recognises the message: a stored intent (`competitive/combo.py:58-91`), the turn plan
(`player.py:648-712`), or a deck executor's own prompt handler (section 2.6).

### 1.2 Components mapped onto the brief's layers

| Brief layer | Existing components (what each actually does) |
|---|---|
| **Card specialists** | Generalist role advisers (`generalist/specialists.py`: Land, Mana, Ramp, Creature, CardAdvantage, Removal ...: generic scoring). `competitive/roles.py` (155 role entries: adviser kind and parameters). `competitive/specialists.CardAdviserSpecialist:715` (per-role cEDH scoring, e.g. Finale `:809`). SCS-001 (`staple/`: 9 category modules, bands, reservation book; it supersedes card_adviser/ramp/card_advantage/removal/board_wipe on its cards). CSI `knowledge.py` (110 entries, **Blue Farm and Kinnan only**) with `advisers.py` (17 adviser classes valuing a card by zone). Card effects for search: `csi/model.py:426 actions`, `:697 apply` (Blue Farm), `csi/kinnan.py` (Kinnan engine). Many one-card guards in `specialist.py` (`_vault_untap`, `_cavern_colour`, `_mox_diamond`, `_necro`, `_ad_nauseam`, `_bargain` ...) and `card_use.py`. Mana-ability parsing from oracle text in at least four places (`competitive/mana.source_options:91`, `sisay_dev._card_mana:141`, `sisay_convert._mana_lines`, `payment._mana_lines:27`) |
| **Resource modules** | None as a layer. Fragments: `competitive/mana.py` (`ManaPlan`, `explicit_mana_plan:540`, frozen); `csi/model.pay:193`; `cushion.py` (target pool, Finale X, interaction reserve); the per-deck mana simulators inside each executor (section 2.1); `combo.loop_guard:94`; `combo.finisher_target:124` |
| **Combo planners** | Reference: `competitive/plans.py` (`Line`, `evaluate_line:217`) on `data/cedh/lines.toml` (24 lines) + `WinPlannerSpecialist:380` + `AssemblySpecialist:522`. CSI: `planner.search_win:116` (DFS over the model, 5 Blue Farm `Route`s), `kinnan.check_win:70`. Deck simulators acting as combo planners: `sisay_convert.simulate` ([int] `:702`), `sisay_loops.plan` ([int] `:568`), `rogthras.simulate` ([int] `:989`) on `data/csi/rogthras-lines.toml` (7 lines), the Kinnan `_finale_plan` ([int] `specialist.py:1940`) |
| **Turn planners** | `turnplan.make_plan:78` / `plan_development:103` (off); development planners per deck: `sisay_dev.search` ([int] `:787`, uniform-cost over fetches), `kinnan_dev.plan:165` (rules), `rogthras.target_line` / `develop` ([int] `:2914, :2974`, distances and tutor assignment); Blue Farm: `specialist._priority:2579` (one-step value, level 5/4); `strategy.choose` (per-decision posture) |
| **Executors** | `player._plan_execute:577` + `turnplan.next_action` (BF/Kinnan, verified win); Kinnan loop: `specialist._kinnan_step:1258` **and** reference `LoopExecutionSpecialist` (`competitive/specialists.py:1552`); Blue Farm loops: reference `BreachLoopSpecialist` (`competitive/breach.py:71`) plus `specialist._breach_loop_running:1235`, `_wheel_escape:2488`, `_station_step:2172`, `_mill_step:2255`; Sisay: `sisay_convert`, `sisay_loops`, the reference `SisayEngineSpecialist` (`competitive/sisay.py:162`) and `DereviSpecialist` (`competitive/combo.py:697`); RogThras: `rogthras.next_step` ([int] `:1513`); combat: `csi/combat.py`, reference `SplitAttackSpecialist`, `HasteFinishSpecialist` |
| **Stack coordinator** | Spread across: `IntentSpecialist` (`competitive/combo.py:58`), the reference `PaymentSpecialist` (colour prompts, `combo.py:410`), [int] `colour_pay.py`, `_plan_execute`'s prompt branch (`player.py:648-712`), `turnplan.prompt_pick:329`, `sisay_convert.evaluate`'s prompt handlers ([int] `:909-962`), `sisay_loops._prompts` ([int] `:676`), `rogthras._prompt/_scry/_hold_stack` ([int] `:2128-2287`), `specialist._kinnan_prompt:2107`, `kinnan_dev.prompt:376`, `_station_prompt:2343`, `_mill_prompt:2318`, `_freeze_target:2424`, `cushion.tax_answer`, `_note_answer_intent` (`player.py:397`) |
| **Arbitration** | `csi/arbiter.arbitrate_levels` (L1 legality/plan step ... L6 general); `strategy.choose` (posture); the turn plan pre-empts the committee (`player.py:244, 251`); SCS precedence bands mapped to levels (`arbiter.py:30`) |

### 1.3 What each deck actually runs

| | Blue Farm | Kinnan | Sisay | RogThras |
|---|---|---|---|---|
| Config | `csi-001(-goldfish)` | `csi-001(-goldfish)` | `csi-001-basic(-goldfish)` | `csi-001-basic(-goldfish)` |
| Card model / win search / p_next | yes | yes (`kinnan.py`) | **no** | **no** |
| Turn plan (commit and verify) | yes | yes, then a handover to the loop executor (`turnplan.py:283-288`) | **never** (no `csi`) | **never** |
| Combo planner | `search_win` + `Route`s | `check_win`; `_finale_plan` | `sisay_convert.simulate`, `sisay_loops.plan` | `rogthras.simulate` |
| Development planner | one-step value (`_priority`) | `kinnan_dev` rules | `sisay_dev.search` | `rogthras.develop` |
| Loop executors | BreachLoopSpecialist + 4 CSI steps | `_kinnan_step` + LoopExecutionSpecialist | convert + loops + reference SisayEngine/Derevi | `next_step` |
| Private board model | `AState` | `AState` (+ `CedhState`) | `sisay_convert.Model`, `sisay_loops.Board`, `sisay_dev.Board` | `rogthras.Board` |
| Round 8 goldfish (12 seats) | 7 wins, median own turn 6 | 3 (8) | 1 (6) | 1 (5) |

Sisay and RogThras, the two decks without the card model, are also the two weakest goldfish decks. The decks with a
commit/verify loop are the decks that win.

---

## 2. Findings

Each finding: what, evidence in code, evidence of recurrence, and the layer responsible.

### 2.1 Duplicated resource accounting (the most frequent cause of defects)

**What.** No shared resource model. Each executor and planner reads the board into its own structure and pays costs
with its own matcher:

| # | Implementation | Where |
|---|---|---|
| 1 | Reference `ManaPlan` / `explicit_mana_plan` / `plan_if_needed` (frozen) | `competitive/mana.py:305, 540, 673` |
| 2 | Reference pool payer + colour-prompt answers | `competitive/combo.py:310, 380, 410` |
| 3 | Reference Sisay colour search, ping and fetch plans | `competitive/sisay.py:95, 135, 319` |
| 4 | CSI model `pay` (scarcest colour first) | `csi/model.py:193` |
| 5 | CSI player payment pipeline (raw, autotap rescue, pool, Rain, checked, modelled, trace, `_plan_pays`) | `csi/player.py:720-1045` |
| 6 | Activated-ability repair | `csi/payment.py:100` |
| 7 | Sisay development units and matching | `csi/sisay_dev.py:282-412`; [int] `search_payment:1337` |
| 8 | Sisay convert `_pay` / `_auto_pay` / `_ping_pay` | [int] `sisay_convert.py:440-630` |
| 9 | Sisay loops flex-mana `_take` / `payments` / `_pay_plan` | [int] `sisay_loops.py:282-402, 833` |
| 10 | RogThras `pay` / `pay_forced` / `pay_outside` / `finale_payment` / `safe_x` | [int] `rogthras.py:397, 1120, 1233, 1336, 2348` |
| 11 | Kinnan untap payments | `specialist.py:2038-2106` |
| 12 | Kinnan/Nyxbloom amounts | `csi/kinnan.py:38` |
| 13 | Keep-rule units | `csi/keep.py:77` |
| 14 | [int] dual-land colour inside a payment | `csi/colour_pay.py` |
| 15 | [int] optional payments from surplus (covering sets of sources) | `csi/optional_pay.py` |
| 16 | [int] planned plays for taxes | `csi/cushion.py:230` |

Each one reimplements the same facts: what a source makes, Chrome Mox's imprint, spell-only mana, the source being
paid for, Collector Ouphe, summoning sickness and haste, pain lands, one-shot sources, and the engine's auto-pay order
(C, B, U, G, R, W). Each fact has been fixed separately in several of them: Chrome Mox in `sisay_convert.imprint_colours`
[int] `:186`, `colour_pay.imprinted_colours` and keep.py (r08-mana); spell-only mana in `payment._spell_only` and
`sisay_convert._restricted`; Ouphe in `sisay_dev.ouphe_out`, `rogthras.read_locks` and F-010.

**Recurrence.** F-012, F-078 (a plan's first step pays with the colour a later step needs), F-071 (an upkeep tax paid
from coloured sources), F-085, then I-027 (the generic colour answer fails a Sisay search, which recurred after its fix),
F-102, F-105 (one creature counted twice), R-005 (paying with Sisay herself), I-005 (Beseech/Mox Opal, recurred after
tp-b8), I-006, I-007 (an unpayable spell retried), I-019, I-028 (Finale paid by tapping its own attackers), I-038,
F-111 (pain lands kill the seat), and in round 8 the r08-mana and hg2 game 3 fixes (Eladamri's Call rolled back
twice). This is about a third of all execution defects. It is the clearest sign of a missing shared component.

**Layer.** Resource modules (missing); the card specialists' mana capabilities (scattered).

### 2.2 Per-deck loop executors that are complete winning systems (unnecessarily specialised)

**What.** Each engine is one executor that does assembly, mana simulation, the outlet arithmetic, prompt answering,
budget accounting and abandonment, all for one combination of cards:

* **Sisay**: `sisay_convert` handles Derevi + Emiel + {Cradle | Bloom Tender | Selvala} -> Mount Doom.
  `sisay_loops` handles Ioreth / Marvin / Tyvar / Emiel untaps that build *that* board, then hands it to `sisay_convert`
  ([int] `sisay_convert.py:907-909`). `sisay_dev` handles development towards that board. The reference
  `SisayEngineSpecialist` and `DereviSpecialist` still run alongside at L6. The brief's examples of modularity
  (section 3) are exactly the lines added one after another: Selvala (R-001), Marvin/Ioreth (I-037), Tyvar/Relic (I-046).
  Each needed edits to all three modules.
* **Kinnan**: the reference `LoopExecutionSpecialist` (`competitive/specialists.py:1552`) loops for
  `kinnan_basalt`, `nyxbloom_basalt` and `nyxbloom_grim` with its own goal (`:1719`). The CSI `_kinnan_step`
  (`specialist.py:1258`, about 870 lines including `_kinnan_cushion`, `_kinnan_dig`, `_kinnan_body`,
  `_kinnan_attacker_step`, `_finale_plan`, `_untap_plan`) runs the same loop, and its comment says that where it has no
  step "the reference's loop executor runs" (`specialist.py:191-192`). Backup engines are missing (I-042: Hullbreaker
  Horror, Mirage Mirror, copy effects) because each would be another executor.
* **RogThras**: `rogthras.py` (3,132 lines; 3,403 on [int]) contains its own line table, `Board`, payer, engines
  (`engines:557`), kill plans, draw-the-deck, development, tutor assignment, X-spell guard and prompt handling.
* **Blue Farm**: the Breach loop is counted as one model action. The turn plan ends with "done: the loop executor takes
  over" (`turnplan.py:278-281`) and the reference `BreachLoopSpecialist` plus four CSI step functions run it.

The same operations appear in every deck: "repeat untap X until the pool holds P" (Kinnan Basalt, Derevi blink, Snap +
Witness, Oboro, Squirrel Girl), "draw to a card" (Thrasios in Kinnan and RogThras: `_kinnan_dig`, `rogthras.draw_deck`
[int] `:933`), and "Finale for X" (`_finale_plan`, `rogthras.finale_payment`, `cushion.finale_x`, `kinnan.finale_attackers`,
reference `finale_lethal`). Each is written separately in each deck.

**Recurrence.** F-007, F-008, F-020, F-084, F-086, F-098, F-099, F-100, F-102, F-111, F-112, F-117, F-120, I-030, I-036,
I-037, I-042, I-043, I-046. The cushion rule (I-029) had to be added to three executors (`cushion.py` docstring
"Shared by the three loop executors").

**Layer.** Combo planners and executors are merged into one per deck; no resource modules.

### 2.3 Conflicting advisers, and an arbiter that settles conflicts by level inflation

**What.** 42 advisers score every decision. The arbiter's levels are meant as a precedence order. In practice the
level is set by the adviser that wants to win: [int] `specialist.py` alone tags 35 recommendations L1, 33 L2, 22 L3, 32 L4 and
7 L5. Untagged recommendations get a level from their **score magnitude** (`arbiter.py:33-47`: an executor with
score >= 100 counts as L2 "victory", >= 40 as L3; any score <= -60 is an L4 veto). So rescaling a score changes its
precedence. Examples:

* Reference `WinPlannerSpecialist` waits on a RISKY line, or casts Silence/Grand Abolisher first at score 55, which
  makes it L3 "execution" (`competitive/specialists.py:449-460`). That ties with CSI executors at L3.
* The reference `SisayEngineSpecialist` scores 120 (`competitive/sisay.py:223-306`) but is not in `EXECUTORS`, so it
  is L6. `IntentSpecialist` answers a planned step's prompts at score 90, also L6 (`combo.py:80-89`), so any L5
  "progress" adviser outranks a stored intent.
* Executors fight each other through levels. With no turn plan for Sisay or RogThras, `sisay_convert` steps are L3.
  Any L2 recommendation and any L3 hard veto beats them, and L3 support from another executor ties with them. At r08
  2c4f row 303 the general advisers cast Chord of Calling with the pool a verified kill had reserved: the fix
  (`5ec5cef`) is another L3 "let our stack resolve" rule ([int] `sisay_convert.py:978-985`). F-086 is the same pattern
  with the reference Sisay engine: "control returns to the reference engine, which blinks Derevi about 120 times".
* `strategy.choose` names a posture per decision. Only four CSI functions read it, so "win" or "develop" does not
  constrain the reference advisers.

**Recurrence.** F-016, F-017 (a plan dropped for a harmless stack object), I-012 (recurred after the tp-b8 fix), F-020,
F-038, F-051, F-058 (planner +0.06 vs card adviser "refill only when empty"), F-086, F-095, F-103 (Finale cast by the
reference adviser as a small tutor), F-119 (RogThras planner silent, so the reference adviser decides), I-001, and the
tp-b9rc3 gate (BlueFarm protect-first vetoed a tutored Ad Nauseam in a goldfish game).

**Layer.** Arbitration. The deeper cause is 2.5: there is no plan owner.

### 2.4 Missing card capabilities, and no capability vocabulary

**What.** Card knowledge is spread across four registries with incompatible vocabularies: generalist roles; SCS
categories and bands; CSI `knowledge.py` (110 entries, Blue Farm and Kinnan only: Sisay and RogThras cards have no
CSI knowledge at all); and card names hard-coded in executors (`HASTE_FOR_ABILITIES`, `combo.py:31`; Sisay's
`TRIGGER_ANSWERS`; RogThras's `Line` table). None of them expresses what the brief asks for: "makes N of colour C",
"untaps a permanent / legendary creatures", "copies an activated ability", "grants haste to abilities", "turns X into
mana of any colour". So every new line means teaching an executor the card again.

**Known missing or partial capabilities** (from the registers and the hg2 game 3 analysis):

* Mana conversion and colour: Stonework Packbeast and the Signets as filters (F-098, partly in Kinnan only), Mirage
  Mirror, Treasure Vault (I-042), Chrome Mox imprint (F-094, I-008: Kinnan; fixed separately for Sisay in r08),
  Elvish Spirit Guide (F-059), Rain of Filth sacrifice mana (F-036).
* Untap and copy: Relic of Legends and the Tyvar line (I-046), Candelabra/Magus (done only for RogThras on wip/rog-routes),
  copy effects on Basalt/Nyxbloom (Metamorph, Clever Impersonator, Mirrormade: I-042), Marvin copying abilities
  (I-037, Sisay only).
* Haste and tempo: Samut (haste for abilities, valued only by `combo.HASTE_FOR_ABILITIES`), Enduring Vitality's taps
  and Loki's Scepter (the owner's turn-4 line, RESUME "hg2-sisay3": "not valued").
* Tutors and alternative modes: Transmute Artifact (F-057, I-009), Tezzeret's -X (F-114), Gifts/Intuition outcomes
  (F-046, I-002), Ragavan dash (F-091), Endurance evoke (F-055, I-013), Earthcraft + Squirrel Girl (I-043, blocked on the
  bridge), Hullbreaker Horror (F-064).
* Locks and hate applied unevenly: Deafening Silence (F-106, F-115, I-018: separately in Kinnan, RogThras and the model),
  Lavinia (F-080, now in the model [int]), Collector Ouphe (F-010, I-020), Teferi (F-063), "enters tapped" (F-120).

**Layer.** Card specialists.

### 2.5 Excessive replanning: the strategic planner runs per decision, and there is no plan owner for two decks

**What.**

* `CedhState` (all lines evaluated, `ManaPlan` built) is rebuilt on **every** prompt (`player.py:183`), including
  colour choices and loop triggers.
* The strategic context runs on every significant prompt whose fingerprint changed (`player.py:201-207`). With a loop
  running, the pool changes on every step, so the fingerprint changes on every step (`player.py:94` includes the pool).
  Each rebuild runs the win-now DFS, next-turn draw enumeration (up to `csi_decision_nodes` 15,000) and 110 evaluations.
  The `Valuer` cache is discarded every turn (`player.py:98-101`).
* Each deck executor re-reads and re-simulates its whole line at each priority step: `sisay_convert` ([int]
  `:990-993`), `rogthras._evaluate` ([int] `:1796-1810`, and again at `:1851, 2100, 2108`), `sisay_loops.plan`,
  `sisay_dev.search`. The Kinnan loop cost 2-3 s per decision until r08-finish carried the context across loop steps
  (`fd57490`; RESUME "r08-mana: the Kinnan loop costs 2-3 s per decision").
* Because the executor re-derives the plan at each step, the plan can change mid-execution. F-110: the Sisay plan named
  Gaea's Cradle at activation and took Tyvar or Lotho at the search prompt. I-001 / F-119: the RogThras target line
  flips from turn to turn. hg2-sisay3 341c7a3 had to add "convert patience measured from a re-planned estimate".
* The only committed plan (`TurnPlan`) exists for model decks and only for a verified win this turn. Development plans
  are off (`csi_dev_plan = 0`). Any opposing stack item that is not a recognised harmless trigger abandons the plan
  (`turnplan.py:255-268`). The plan also ends in a handover to an executor that does not commit (`turnplan.py:283-288`).

**Recurrence.** F-017, I-012 (plans dropped for harmless stack items, recurred), F-045, F-051, F-110, F-119, I-001,
I-017 (Sisay plans one search a turn), the planner wall-time cut (`csi_decision_ms`, section 2.7).

**Layer.** Turn planners and executors (no plan object outside BF/Kinnan victories); arbitration.

### 2.6 Unreliable execution of known lines (no stack coordinator)

**What.** No single component knows "which objective and which step am I serving" across the prompts of one
step. Each executor carries its own turn memory (`csi_kinnan`, `cedh_loops`, `sisay_convert`, `sisay_loops`,
`rog_*`, `csi_pending`, `csi_beseech`, `cedh_intent`, `csi_answer_intent` ...) and its own prompt handlers (listed in the
stack coordinator row of 1.2). When a prompt is not recognised, the committee answers it and nothing is logged as
unexpected. Engine behaviours handled separately in each place:

* **The bridge hides an ability for the rest of the turn after a failed payment** (`failedManaCasts`;
  `sisay_convert.py:10-11, 354-355, 704`). One wrong colour answer removes the outlet for the turn: F-085, I-027,
  R-005. This is why payments must be right first time, which 2.1 prevents.
* The engine's auto-pay order eats B and R before G (`sisay_convert` docstring).
* XMage empties the pool between steps (`cushion.py` docstring).
* "Choose spell or ability" for Marvin, colour splits for Selvala (`multi_amount`), X announced before the target
  (F-079), triggers whose target is by name rather than id (Derevi untapped an opponent's Enduring Vitality,
  `sisay_convert` [int] `:941-944`; I-032).
* Rollbacks are noted only for casts (`note_cast_try`, `player.py:276`). The turn-plan monitor detects "undone"
  casts (`turnplan.py:239-250`). Deck executors each detect stalls in their own way (`rogthras._stalled` [int]
  `:1990`, `loop_guard`, the cushion's "no progress").

**Recurrence.** F-044, F-045, F-051, F-079, F-085, F-098, F-100, I-010 (a plan names a tutor target not in the library),
I-011 (a refused Basalt cast not retried), I-027, I-030 ("verified win reported then dropped for a dig"), I-036 (Finale
drawn, then not cast), and the round 8 `engine_stall` in two replays (RESUME).

**Layer.** Stack coordinator (missing); executors.

### 2.7 Constraints that keep causing new defects

1. **The frozen reference layer.** `competitive/`, `generalist/` and `staple/` are frozen with BlueFarm-Reference-v1.
   So every correction is written as a CSI wrapper that overrides the reference answer: `payment.py` ("what the shared
   (frozen) planner gets wrong, repaired here"), `colour_pay.py` ("the shared payer ... is frozen"), `goldfish.py` ("The
   reference advisers (frozen) still recommend such casts, so this layer vetoes them"), `card_use.py`, `engine_guard.py`,
   `csi/combat.py`. This is the main driver of 2.1-2.3: the frozen component stays active and keeps making the old
   mistake, so the fix needs a higher level. **Freezing was right as a benchmark reference; it is wrong as the base of
   the live pilot.** The reference must stay reproducible as a tag (`BlueFarm-Reference-v1`), and live pilots should be
   free to retire parts of it.
2. **Per-turn interaction caps.** The bridge cap was 500, then 3000 (`configs/cedh/pod-csi-v1.toml:14`, "a Sisay Mount
   Doom kill needs 20-30 pings"), then 6000 on [int] with `kill_turn_budget` 5990 (`killbudget.py`: "13 blinks a ping,
   over 4,000 interactions"). Three separate budget counters exist (`sisay_convert._budget_left`, `rogthras._budget_left`,
   `cushion.budget_left`). The caps also bound `max_decisions_per_seat` (3000, 9000, then 20000 on [int]). Each raise
   changes the round baseline (RESUME). Underneath: loops are executed one engine interaction at a time with no
   module-level cost model (cost per iteration and per kill unit). So the budget is discovered by running out.
3. **Wall-time cuts.** `csi_decision_ms` 400 (`planner.py:277-282`), RogThras `dig_seconds` / `turn_seconds`
   (`rogthras.py:885-893, 918, 1003, 1414`), the Kinnan dig clock (`specialist.py:1280, 1582, 1638`). They switch to
   counts only in `COMMANDER_LAB_DETERMINISTIC` mode. So a decision can differ between a training replay, a normal run
   and the human benchmark, and the "wall-time tests fail with" the flag (RESUME r08-finish). Search results also depend
   on the order in which nodes are spent: the first adviser to search consumes the decision budget (`specialist.py:180-182`
   gives the action valuation "its own node budget" for this reason).
4. **Line locks versus tutor picks.** A tutor is cast by one adviser and its search prompt is answered by whoever
   recognises it: `turnplan.prompt_pick:329`, `specialist._library_pick:3037`, `sisay_dev._target` ([int] `:984`),
   `sisay_loops.search_pick` ([int] `:1017`), `rogthras.search_pick` ([int] `:3222`), `kinnan_dev.prompt:376`,
   reference `CedhTargetSpecialist:1079`. The target is re-derived at the prompt. Recurrence: F-004, F-053 ("chooses a
   different card from the one its own rationale names"), F-054, F-110, I-002, I-010; r08-rog had to add "tutors follow
   the plan's assignment".
5. **No representation of an unbounded resource.** "Infinite" mana is simulated one iteration at a time, up to the
   interaction budget, in each executor. The cushion (I-029: "50 of each colour") is a safety margin bolted on because
   quantities were not computed from the finisher's need. Brief section 3 requires the opposite: quantities from the
   requirement, and unbounded G, unbounded C and unbounded flexible mana kept distinct. Kinnan's loop is unbounded C,
   which needs a filter for Finale's {G}{G} (F-098). Cradle loops are unbounded G. Selvala is flexible. Today these
   facts are comments inside each executor.

### 2.8 Goldfish isolation (brief section 7)

`csi_goldfish = 1` does three things: it zeroes the protect, disrupt and conserve *strategy* weights (`player.py:163-167`),
it makes the win mode "speed" (`player.py:509-510`), and it adds post-arbitration vetoes on interaction casts and
pitch-evokes (`player.py:258-264`, `goldfish.py`). These still act in goldfish configs:

| Still active in goldfish | Where | Effect |
|---|---|---|
| Reference win-window **risk** marks READY lines RISKY from opponents' untapped blue | `competitive/player.py:118-123`; `combo_risk_tolerance = 0.6` unchanged in `csi-001-goldfish.toml` | `WinPlannerSpecialist` stops pushing the line ("ready but win window risky ... waiting", a 0-score pass, `competitive/specialists.py:449-451`): for Sisay and RogThras, which have no CSI win search, that removes the reference win step |
| Reference **protection first** (Silence / Grand Abolisher before going off), L3 by score 55, on lines with `protection = 1` | `competitive/specialists.py:452-460`; `data/cedh/lines.toml` | Silence is caught by the goldfish veto list (`goldfish.py:45`); Grand Abolisher is not, so it is still cast ahead of the line in goldfish |
| SCS **reservation book** (hard -60 = L4 veto; protection, card and mana reservations) | `staple/reservations.py`, `arbiter.py:30`; `scs_protection_required = 1` | Holds protection and cards for later |
| Reference `ReservationSpecialist` (keeps mana for the best line; counters and silences exempt) | `competitive/specialists.py:1752` | Mostly development-useful, but counts RISKY lines |
| Generalist removal / protection / threat / board_wipe weights 1.0; `instant_removal_hold = 1`; `attack_keep_blockers_life`, crack-back weights | `csi-001-goldfish.toml` [weights]/[params] | Removal held "for the end step" and blockers kept back; the vetoes catch casts but not holds or passes |
| The keep rule and the hand valuers count interaction as hand value | F-104 | Kept sixes with two or three playable cards |
| The turn plan abandons on any non-harmless opposing stack item, even in goldfish (opponents are active decks) | `turnplan.py:261-268`; `player.py:602` | I-012 pattern in goldfish |
| `_loop_defence` and `_shield_first` are off in goldfish (correct) | `player.py:384, 509` | |

The vetoes block an interaction *cast*. They do not stop an adviser *holding* mana or cards for interaction, or a
reference line *waiting* for protection. Recorded symptoms: F-050 ("goldfish mode is not disruption-free"), tp-b9rc3
("BlueFarm protect-first vetoed a tutored Ad Nauseam"), F-090 (Remora upkeep paid in goldfish), F-104. Brief section 7
wants a component selection: goldfish runs development, resources, win-finding and execution only.

### 2.9 Two smaller structural findings

* **Telemetry exists but is not aggregated.** `csi_stats` already counts full/incremental/cached context builds,
  turn plans made, steps, passes, done and aborted by reason, levels, strategies and win modes (`player.py:73-77,
  470-475`). Deck executors record `sisay_convert`, `rog_lines`, `kinnan_dig` and `cushion` into the decision JSON
  (`player.py:320-335`). Nothing turns these into per-round metrics, and nothing records "unexpected prompt".
* **The rationale is not the decision.** Several recurring defects are "the rationale names X, the action does Y"
  (F-053, F-057, F-082, F-103). Advisers justify their own recommendation, and the winning action can come from
  another adviser at the same level.

---

## 3. Target architecture

This keeps the brief's layers and the existing parts. The change is **ownership**. Once a plan is committed it owns
the decision, and the committee is consulted only where no plan applies (development value, tie-breaks, non-plan
prompts).

```
bridge prompt ──► StackCoordinator ──(plan step live?)──► Executor.answer(prompt, step)      ─┐
                      │ no                                                                    │
                      ▼                                                                       │
            Planning point? (turn start, step reached, replan trigger)                        │
                      │ yes                                                                   ▼
                      ▼                                                                   Decision
   TurnPlanner: objective ◄── ComboPlanner(requirements) ◄── ResourceModules ◄── Capabilities  ▲
                      │ commit Plan                                                           │
                      ▼                                                                       │
                 Executor.step ──► StackCoordinator (payments, targets, X, colours) ──────────┘
                      │ no plan (development turn): committee + arbiter (today's path, kept)
```

### 3.1 Capability contract (card specialists)

One typed vocabulary, produced by shared card specialists from the catalogue text plus per-card extensions.
`competitive/mana.source_options` and `roles.py` are the seeds.

```python
@dataclass(frozen=True)
class Capability:
    card: str
    kind: str          # produce | filter | untap | blink | tutor | recur | draw | reduce | copy_ability |
                       # grant_haste | damage | token | storm | win
    cost: Cost         # mana pips + tap + sacrifice + life + loyalty; 'payer_excluded' (never taps itself)
    yields: Yield      # e.g. Mana(n=X('greatest_power'), colours=FLEX|{'G'}|{'C'}, spend_only=None|'legendary_spell')
    targets: Filter    # 'another permanent', 'legendary creature', 'creature you control' ...
    timing: str        # mana_ability | instant | sorcery | loyalty_once_per_turn
    conditions: tuple  # summoning sickness unless haste; under Ouphe no artifact mana; Kinnan +1 on nonland tap ...
    engine_notes: tuple# bridge facts: 'not offered at priority (pure mana ability)', 'auto-pay order', 'split prompt'
```

The card specialists *expose* capabilities. They do not score actions. Unusual cards get extensions: Selvala's X and
split, Kinnan's trigger, Nyxbloom's tripling, Chrome Mox's imprint, Marvin's copied abilities, Agatha's Soul Cauldron,
Relic of Legends, Rain of Filth.

### 3.2 Resource modules

A module combines capabilities on the current board into a reusable operation with an explicit contract:

```python
@dataclass
class ModuleOffer:
    module: str                  # 'untap_loop', 'colour_pay', 'draw_to', 'tutor_for', 'finale_x', 'ping_outlet' ...
    produces: Resource           # Mana(G, unbounded) | Mana(C, unbounded) | Mana(FLEX, n) | Untaps(target, n) |
                                 # Cards(n | 'library') | Tokens(n) | Storm(n) | Damage(each_opponent, n)
    bounded: int | None          # None = unbounded this turn (net-positive cycle proven)
    per_iteration: Cost          # what one cycle consumes, by colour
    net_per_iteration: Mana      # what one cycle nets, by colour (distinguishes G-only, C-only, FLEX)
    interactions_per_iteration: int   # bridge prompts per cycle (from the step script)
    prerequisites: list[Need]    # pieces on battlefield, untapped, not summoning sick, colours available ...
    consumes: set[str]           # permanents it taps or sacrifices (so two modules cannot double-spend)
    limits: list[str]            # Ouphe, Silence, Lavinia, pain life, 'enters tapped', loyalty once a turn
    steps: Callable[[int], list[Step]]   # the engine script for n iterations (executor input)
```

Modules to extract first, each from code that already exists:

| Module | Produces | Extracted from |
|---|---|---|
| `pay(cost, keep)` | a mana plan that keeps later steps payable; one payer | `model.pay`, `sisay_dev.pay`, `rogthras.pay`, `colour_pay`, `optional_pay`, `payment.repair` |
| `untap_loop(engine)` | unbounded G / C / FLEX, or n untaps of a target | `sisay_convert.simulate` (Derevi+Emiel+{Cradle, Bloom, Selvala}), `sisay_loops` (Ioreth/Marvin/Tyvar), Kinnan Basalt/Grim/Nyxbloom (`_kinnan_step`, LoopExecutionSpecialist), RogThras `engines()` (Witness+Snap, Oboro+Talon, Squirrel Girl) |
| `filter(C -> colour)` | converts unbounded C to FLEX at a stated cost | Stonework Packbeast / Signets / Mirage Mirror (F-098, I-042) |
| `draw_to(card | library, safe_life)` | cards, with the draw-punisher check | `_kinnan_dig`, `rogthras.draw_deck`, [int] `drawpain.py` |
| `tutor_for(card)` | the card in hand or battlefield, with the tutor and its cost | `tutor_targets`, `sisay_dev` fetch search, `rogthras._assign`, `kinnan_dev` |
| `ping_outlet(Mount Doom)` | damage to each opponent per {1}{B}{R} + Doom untap | `sisay_convert` |
| `finale_x(attackers)` | +X/+X haste, X from lives and blockers | `cushion.finale_x`, `_finale_plan`, `rogthras.finale_payment`, `kinnan.finale_attackers` |
| `army(tokens, haste)` | lethal attack after blocks | `rogthras` Squirrel Girl, `csi/combat.plan_split` |
| `breach_loop` | library exile / storm / recursion | `BreachLoopSpecialist`, `_breach_loop_running`, `_mill_step` |

### 3.3 Combo planner

Given the objective "kill every opponent this turn", it asks the finishers (`ping_outlet`, `finale_x`, `army`, Oracle,
Brain Freeze, storm) for their **requirements**, computed from opponents' life, blockers and actual costs. For Mount
Doom the requirements are: B x n, R x n, generic n, n Doom untaps, and Sisay's search if Doom is in the library. The
planner then finds compatible modules whose `produces` cover them, with disjoint `consumes`, inside the
interaction budget (`sum(interactions_per_iteration x n)`). The output is a `Plan`. An unbounded engine with no route to
a finisher is reported as "engine, no kill". It is never reported as a win (brief s.3). The Blue Farm DFS
(`planner.search_win`) stays as the combo planner for spell-chain wins. It becomes one planner behind the same `Plan`
output.

### 3.4 Plan object and the commit/verify loop

Generalise `TurnPlan` (`turnplan.py:46`), which already has steps, an index, an issued-step monitor, a log and
abandon reasons:

```python
@dataclass
class Plan:
    objective: str                   # 'win:mount_doom' | 'develop:sisay_board_t+1' | 'assemble:kinnan_basalt'
    kind: str                        # victory | development | assembly
    turn: int
    steps: list[Step]                # each: action, payment (from pay()), expected prompts, postcondition
    invariants: list[Check]          # cheap: pieces present, untapped, pool >= reserved, budget left >= need
    reserved: Resources              # mana, cards, untapped creatures the plan owns (no other adviser may spend them)
    budget: int                      # interactions this plan may use (from the module contracts)
    replan_on: set[str]              # triggers below
    log: list[str]
```

**Planning points** (the only places the strategic planner runs): the start of our main phase; after a plan's
intermediate objective is reached; after a draw or reveal of an unknown card (a deliberate checkpoint, brief s.4); when
we get priority with an opposing object on the stack *that a check classifies as disruptive*.

**Replan triggers** (brief s.4), each a named check run by the executor:

| Trigger | Check |
|---|---|
| required action failed | step not offered, rolled back, or payment refused (`turnplan.py:239-250` "undone", generalised to activations) |
| opponent materially disrupts | an opposing stack object whose target or effect intersects `plan.reserved` or a step's card (from `turnplan._defence_of`); anything else is waited on, not abandoned |
| resource unavailable | an invariant fails (piece gone, tapped, lock appears) |
| new information | an unknown card drawn or revealed, or a library search result differing from the model |
| better opportunity | at a planning point only: a new plan is faster by at least one turn, or is a win when the current plan is not |
| intermediate objective reached | the step's postcondition is met (e.g. "engine unbounded", "Doom on the battlefield") |

Ordinary stack resolution, expected pool changes, routine triggers and successful steps run only the invariants. They
never run `build_context` or a deck simulator.

### 3.5 Stack coordinator

One component that receives every prompt while a plan step is live and knows `(plan.objective, step, sub-prompt
index)`. Each `Step` carries its **expected prompts**: `[pay(plan), choose_ability('exile another'), target(Derevi#id),
pass, trigger('untap', yes), target(Mount Doom#id)]`. The coordinator answers in order. It matches by permanent id
rather than name, and answers colour, split and X from the step's payment. For an unknown prompt it:

1. answers it with the safest legal default that keeps the plan's invariants;
2. logs `unexpected_prompt {objective, step, message, choices}`;
3. counts it, so that a repeated unexpected prompt becomes a regression item.

It also owns the per-turn interaction budget (one counter, replacing the three) and the bridge facts: hidden abilities
after a failed payment, auto-pay order, pool emptying between steps, `multi_amount` splits. Existing pieces become its
handlers: `IntentSpecialist`, the prompt branch of `_plan_execute`, `prompt_pick`, and the prompt functions of
`sisay_convert`, `sisay_loops`, `rogthras`, `kinnan_dev` and `specialist._kinnan_prompt`.

### 3.6 Arbitration in the target

* A live plan answers through the coordinator. No committee is called (today's `player.py:244` already does this for
  turn plans).
* Outside a plan, the committee and the level arbiter stay as they are for development value, but levels come only from
  explicit tags (the score-magnitude inference is removed after a parity test). Plan-owned resources (`plan.reserved`)
  become a single L4 veto, replacing the per-executor "let our stack resolve" rules.
* **Mode is a component selection.** `goldfish` loads development, resources, combo planner, executor and coordinator,
  plus only those advisers tagged `proactive`. It does not load protect, disrupt, conserve, reservation-for-protection,
  the RISKY wait or protection-first. Interactive mode adds those back.

### 3.7 Where each existing component goes

| Component | Verdict | Notes |
|---|---|---|
| `csi/model.py` (AState, actions, apply), `planner.search_win`, `Valuer` | **Keep**; wrap as the Blue Farm and Kinnan combo planner and development valuer | Use the shared `pay` once extracted (M1) |
| `csi/turnplan.py` (`TurnPlan`, `next_action`, `_defence_of`, `_harmless_trigger`) | **Refactor** into the general `Plan` + executor | Its monitor becomes the invariant/replan checks |
| `player._plan_execute` prompt branch, `prompt_pick`, `IntentSpecialist` | **Wrap** into the stack coordinator | |
| `sisay_convert.simulate`, `sisay_loops.plan` | **Refactor** into `untap_loop` + `ping_outlet` modules; their prompt handlers move to the coordinator | The arithmetic is kept; the scenarios selvala-l1, marvin-ioreth-selvala and hg2-g3-emiel-selvala are the parity tests |
| `sisay_dev.search` | **Keep** as Sisay's development planner; it consumes module prerequisites instead of hard-coded goals | |
| `_kinnan_step` and LoopExecutionSpecialist (kinnan lines) | **Refactor** into `untap_loop(basalt/grim/nyxbloom)` + `filter` + `draw_to` + `finale_x`; retire LoopExecutionSpecialist for Kinnan lines | `kinnan_dev` **kept** as the development planner |
| `rogthras.py` | **Split**: engines -> `untap_loop`; `draw_deck` -> `draw_to`; Finale/army -> finishers; `pay` -> `pay`; `target_line`/`develop`/`_assign` **kept** as the RogThras development planner | 3,400 lines into modules + about 1,000 lines of deck planner |
| `cushion.py` | **Wrap**: the target becomes a requirement margin set by the combo planner (`finale_x`, cushion = requirement + safety) | Keeps the owner's 50-each rule as a parameter |
| `csi/combat.py`, `engine_guard.py` | **Keep** (combat finisher, attack guard) | |
| `csi/keep.py` | **Keep**; later use `Capability` for mana units | |
| `payment.py`, [int] `colour_pay.py`, [int] `optional_pay.py`, the `player.py` payment pipeline | **Refactor** into `pay()` | |
| `card_use.py`, `goldfish.py` | **Keep** in the short term; `goldfish.py` becomes a component selection (M3) | |
| `strategy.py` | **Keep** for interactive mode; it picks the plan objective at planning points rather than labelling each decision | |
| Reference `competitive/`, `generalist/`, `staple/` | **Keep frozen as a tag**; the live pilot may *disable* specific reference specialists (already supported: `disable_<id>` params, `competitive/player.py:65-66`) when a module supersedes them | No edits to frozen files are needed |
| `data/cedh/lines.toml`, `data/csi/rogthras-lines.toml`, `planner.Route` | **Merge later** into one combo catalogue keyed by module requirements (M7) | |

---

## 4. Incremental migration plan

Each step is merged on its own, gated by the 12-game exact-replay goldfish gate (`scripts/accept_gate.py`) plus the
full suite and the named scenarios. The rules: no step removes a winning line; every step adds parity tests first
(the old and new code answer the same recorded rows); a step that changes behaviour is measured with the metrics of
section 5.

### M0. Instrumentation first (no behaviour change)

Add the counters of section 5 to `csi_stats` and the decision JSON. Extend `scripts/train_report.py` to aggregate them per
deck. **Benefit:** a baseline for every later step, and brief s.10's measurements. **Safe:** logging only; the gate must
show identical decisions.

### M1. One resource model and payer behind a contract (largest share of recurring defects)

1. Build `resources.py`: `Source` (from `competitive/mana.source_options` + the Chrome Mox, Ouphe, spell-only,
   payer-excluded, summoning-sick and haste facts gathered from items 6-16 of 2.1) and `pay(cost, sources, pool,
   keep=[later costs], exclude=payer) -> Payment | None` (an exact pip matching, as in `sisay_dev.pay` and
   `keep._pay`).
2. Parity tests: every existing payment test (test_sisay_search_payment, the r08-mana tests, colour_pay, optional_pay,
   Beseech/Mox Opal, F-105, R-005) runs against `pay()`.
3. Switch the consumers one at a time, each with its own gate: `player._mana_plan_for` and `payment.repair`, then
   `colour_pay` and `optional_pay` (these become thin callers), then `sisay_dev`, `sisay_convert._pay`, `rogthras.pay`,
   then the Kinnan untap plans.

**Preserves:** all payment tests and scenarios. **Measurable:** rolled-back casts, hidden-ability events ("payable but not
offered"), and payment-related abandonment reasons per round (M0 counters). Target: I-005, I-006, I-007, I-019,
I-027, I-028 closed without new per-card code.

**Status (20 Dec 2026, wip/arch-mig, tag tp-b10m1): done.** `csi/resources.py` holds `Source` (units, life, sac,
spend restriction, prompt, Kinnan extra, rank) and `pay(cost, sources, pool, keep, exclude, ...)`: an exact pip
matching where unbounded G, C and FLEX mana stay distinct (`group_units` never merges type-restricted or creature-ability
mana). Facts in one place: Chrome Mox by its imprint, Mox Opal metalcraft, Mox Amber legends, Relic legends (lines
that cost nothing), Gemstone Caverns without luck = {C}, Springleaf Drum needs another creature, Ouphe-locked sources
out, Kinnan one extra per nonland tap (not tripled by Nyxbloom), spirit guides in hand last (never for themselves).
All six consumers switched in order, one commit each with suite + `gf-seen-single` replay (`compare_games --strict
--plans`): M1.1 1614599, M1.2 96bb468, M1.3 a8392ed, M1.4 46713a8, M1.5 c9f0451, M1.6 719adb7. Replays s1-s4 and
s6 were identical to the step before; s5 changed one RogThras cast (Thrasios paid with Drum + Island, not Gemstone
Caverns' {C}). Not switched: the Finale GG payer in `specialist.py` (its count was already right; it still reads
`_taps`). Defects fixed through the model: RogThras Witness accounting (net N-4 only when Witness is paid off Cradle,
else N-5; tr-r08fix-int g03-29e9 rows 201/305), Kinnan's Treasure/extra count in the untap plans, round 9's Starting
Town auto-pay (BlueFarm 3416 Intuition), the extra-turn proof counting Tithe Treasures, guide-only casts, and Dash
chosen when unpayable. Parity: `scripts/m1_parity.py`; every difference triaged as a fact fix or order only. M0
counters: `gf-seen-single` rolled back 3 -> 0 (hidden 0 -> 0); `--replay-of tr-r09` on seen-11, seen-02, fresh-08,
fresh-12: rolled back 41 -> 12, hidden 0 -> 0. Line bench, tp-b10m0 vs tp-b10m1 (csi-001-basic-goldfish; the
scenarios whose notes name caps at `--interactions 3000 --max-decisions 6000`; the default 750 interactions cut the
Witness lines short on both sides): every scenario that wins on tp-b10m0 wins on tp-b10m1. hg2-g3 PASS/PASS (1772
decisions each); Sisay 5/5 both; Kinnan 3/11 both (cushion-finale, fin-l4, kb-l1-finale, kb-l1-thrasios, kb-l2,
kb-l3-fabricate, nb-l1-basalt, nb-l1-grim fail on both); RogThras 5/5 both, the Witness lines in fewer decisions
(chatterstorm 1072 -> 873, cushion-finale-witness 1380 -> 1232). Open: RogThras casts Vibrance when neither its cost nor evoke is payable;
Chrome Mox imprint choice unchanged (the white card was needed in r09 3416); Cavern of Souls' chosen type is not read.

**MK status (20 Dec 2026, wip/arch-mig, tag tp-b10mk): done (revised after review).** Round 9's largest
layer (ROUND-09.md). `csi/handplan.py`: `hand_turns(plan, hand, on_play, mode)` per deck (Sisay, Kinnan, RogThras,
BlueFarm) simulates goldfish turns on `csi/resources.py` (lands, fetches, Mox Diamond/Chrome Mox/Opal, Gemstone
Caverns, Cavern of Souls, rituals, tutors, Rhystic/Remora/Necro/Ad Nauseam, commanders) over 20 draws seeded from
the hand (no library peeking; interaction is worth nothing) and returns the estimated own turn of the deck's first
engine or win line, a confidence and the reason. Goals: Sisay's first fetch; Kinnan's loop or, mana-led
(kinnan_dev), Kinnan with {5}{G}{U} for its dig or Thrasios with {4}; RogThras's engine lines or its first engine
piece with Thrasios (Cradle making three or more, or a line's piece); BlueFarm's routes with their mana. `decide`
keeps when the estimate is within `csi_keep_plan_margin` (0.25) of the mulligan's value from
`data/csi/keep-plan-table.json` (`scripts/keep_plan_table.py`: 150 random hands per size and deck, backward
induction, independent re-estimates against the winner's curse; turns per card under seven 0.3, Kinnan and
RogThras 0.6). keep.py's no-land floor stays; five cards with land are kept; a RogThras paid seven with three lands
and two cheap creatures is kept (tp-b10m1 fresh-01's win). The London bottom uses the same evaluation. Interactive
configs unchanged; `csi_keep_plan = 0` restores keep.py. Tests: `tests/test_keep_plan.py` over all 50 prompts of the
14 round 9 mulligan seats: 14 of 18 verdict readings matched (loose keeps mulliganed 5/8, good throw-backs kept
5/5), the other 4 pinned with the planner's reason. Keep decision about 0.1 s median, under 0.6 s worst. Suite 1650
passed. Replay `tr-r09mk2` (12 cells with mulligan seats) against tr-r09m1 (wins, median winning own turn,
mulligans): BlueFarm 6 -> 6 (4.5 -> 4, 8 -> 8), Kinnan 2 -> 3 (7.5 -> 7, 8 -> 6), RogThras 1 -> 0 (7 -> -, 15 -> 5),
Sisay 3 -> 3 (6 -> 8, 12 -> 13). RogThras's lost win (fresh-01) is not its keep: it made the same two decisions as
tp-b10m1 and kept the same paid seven; BlueFarm kept a seven instead of going to five and won on turn 4. The first
version (tr-r09mk, e64c710) had Kinnan at 23 mulligans: its goal needed Basalt or Monolith. Open: RogThras goals
are coarse (the paid-seven bodies rule is a hand-written guard); Sisay's winning turns are later on these cells.
Full replay of all 24 round 9 deals on 2a0dec9 (free-seven margin 1.0, Sisay 0.6 per card), `tr-r09mkd` against
tr-r09m1 (wins, median winning own turn, mulligans counted from `[csi] keep ...: mulligan`): BlueFarm 15 -> 12 (4 ->
4.5, 11 -> 8), Kinnan 4 -> 4 (6.5 -> 6.5, 14 -> 12), RogThras 1 -> 4 (7 -> 6.5, 15 -> 7), Sisay 4 -> 4 (6 -> 5.5,
14 -> 16). The first 2a0dec9 baseline (tr-r09mkb on be5cafa) had Sisay at 32 and BlueFarm at 18 mulligans.

### M2. Loop engines behind one `untap_loop` contract; Mount Doom and Finale as consumers

1. Define `ModuleOffer` (3.2). Wrap the **existing** simulators unchanged as offers: `sisay_convert` engines (Cradle,
   Bloom Tender, Selvala) and `sisay_loops` (Ioreth, Marvin, Tyvar) report `produces/net_per_iteration/
   interactions_per_iteration/consumes`. Kinnan Basalt, Grim and Nyxbloom report C-only unbounded. RogThras Witness+Snap
   and Oboro+Talon report G-only; Squirrel Girl reports tokens.
2. Write two finishers as **requirement** functions: `ping_outlet` (Mount Doom: n = max opposing life after
   protection; needs B x n, R x n, 1 x n, n Doom untaps, Sisay search if needed) and `finale_x` (X from lives and
   blockers; GG; attackers untapped). Then a small combo planner: pick modules covering the requirement with disjoint
   `consumes` inside the budget. With C-only engines it must find a `filter` or fail with the reason.
3. The executor for a chosen (engine, finisher) pair is a script of module steps; `sisay_convert`'s step logic runs it
   at first (`steps(n)`).
4. Retire, behind a param and a gate each: the reference `SisayEngineSpecialist`/`DereviSpecialist` for Sisay
   (`disable_sisay_engine`, `disable_derevi`), and `LoopExecutionSpecialist` for Kinnan lines.

**Preserves:** scenarios selvala-l1, selvala-l1-five, marvin-ioreth-selvala, hg2-g3-emiel-selvala, search-cauldron-pay;
the Kinnan bench lines (kb-l1/kb-l2, fin-l4); `test_rogthras_squirrel`, the r08-rog tests. **Measurable:** module execution
success, kills per verified engine, interactions per kill (expected to fall, because quantities are computed instead of
cushioned), and the brief's composition test: Mount Doom satisfied by three different engines.

**Status (20 Dec 2026, wip/arch-mig, tag tp-b10m2): steps 1-2 done (contract, finishers as requirements, the three
decks' simulators wrapped); step 3 (one executor) and step 4 (retiring the reference specialists) open.**
`csi/modules.py` holds `ModuleOffer` (`produces` G | C | FLEX | tokens from M1's resource words, `net_per_iteration`,
`unbounded`, `interactions_per_iteration`, `cards_per_iteration`, `prerequisites` (pieces, haste or summoning sickness,
colours, outlet), `cost`, `consumes`, `limits`, `outlets`, `finishers`) and `Requirement`. `ping_outlet(lives,
excluded, doom, can_fetch)` and `finale_x(lives, blockers, attackers, locks)` compute the quantities (pings = the
largest reachable life; X = max(10, life); attackers past blockers; Deafening Silence and Lavinia block or cap X);
`check(offer, req)` refuses a G-only or C-only engine against a B/R or GG requirement unless a filter or outside
colour is named. The simulators are wrapped, not rewritten: `sisay_offer` (sisay_convert's Model; `Model.need` is
`ping_outlet(...).n`), `sisay_loops_offer`, `kinnan_offer` (kinnan.engine: C only), `rogthras_offers`
(rogthras.engines). Each plan records its offer and requirement in the decision JSON (`untap_loop`; ignored by
`compare_games --plans` like `m0`) and bumps `untap_loop.<deck>`, which the M0 counters keep apart from planning calls.

Round 9 defects folded in (tests: `tests/test_untap_loop_m2.py`, fixtures `tests/fixtures/untap-loop-m2.json`):
1. Kinnan taxes come from mana outside the loop's requirement: `cushion.tax_answer` keeps `modules.restart_need`
   (a tapped Basalt's {3}, Grim's {4} with Nyxbloom) (fresh-09, fresh-11; `test_c145_378` updated: with Basalt tapped
   and 3 floating the Tithe is declined, with 5 it is paid).
2. No loop runs as a dig without its outlet: `rogthras.outlet_missing` (seen-11 row 199 now develops instead of Snap).
3. RogThras keeps Finale's attackers (`loop_payment`, Squirrel Girl `protect`), sees Finale in hand (a dig for
   bodies, `Plan.bodies`), and the finisher veto allows X >= 10 only when a payment that leaves the attackers kills
   (fresh-08 row 787; `test_x_tutor_casts...` runs its 93e0 Finale part with the veto off).
4. Kinnan's dig (`kill_reach`) and cushion check Deafening Silence and Lavinia at the lethal X (abandon; X capped).
5. Sisay: The One Ring's protection is seen to end from our own turns (g01-d3c9); a Gaea's Cradle planned loop board
   must convert in sisay_convert's simulation (`sisay_dev.planned_converts`, g01-9ab1: no B/R supply), so a67a and
   d27d now plan Selvala before Emiel (tests updated); Sisay's search answers Selvala's colour split
   (`_split_answer`, found in the M2 replay of seen-12).
6. `kinnan.check_win_cached`: one evaluation per distinct state per thread (model.apply, search_win, resolve,
   specialist); hits are counted as `kinnan.check_win.cached`, outside planning calls.

Checks: suite 1662 passed, 2 skipped (no deterministic flag). Step replays (gf-seen-single, deterministic) after
Sisay, Kinnan and RogThras: identical to the step before, `--strict --plans` (those three short games reach none of
the changed paths). line_bench at 3000/6000, tp-b10mk vs M2: sisay 6/6 = 6/6, kinnan 3/11 = 3/11, rogthras 4/5 = 4/5,
every scenario's result unchanged. Full replay `tr-r09m2c` (`--replay-of tr-r09`, max-games 4) against `tr-r09mkd`,
own turns by the corrected `train_report` (a 'TURN 1' log line was double-counted; tr-r09mkd's published
medians/means carry it):

| Deck | Wins mkd / M2 | Median own turn | Mean own turn | Planning calls | Modules started / failed | Missed turns | Rolled back |
|---|---|---|---|---|---|---|---|
| BlueFarm | 12 / 12 | 4.5 / 4.5 | 4.75 / 4.75 | 452,578 / 447,251 | - | 1 / 1 | 2 / 2 |
| Kinnan | 4 / 4 | 6.0 / 6.0 | 5.75 / 5.75 | 2,771,217 / 1,690,622 | 5 / 1 -> 4 / 0 | 4 / 3 | 12 / 20 |
| RogThras | 4 / 4 | 6.5 / 6.5 | 6.5 / 6.25 | 1,749 / 1,673 | 19 / 8 -> 16 / 5 | 3 / 2 | 29 / 29 |
| Sisay | 4 / 4 | 5.5 / 5.0 | 5.5 / 5.25 | 2,995 / 2,234 | 10 / 6 -> 8 / 3 | 3 / 1 | 5 / 4 |

`kinnan.check_win` evaluations 2,327,309 -> 1,262,061. Two games changed: seen-12 Sisay won on own turn 5 (was 6),
fresh-12 RogThras on own turn 7 (was 8). Open: Kinnan's 8 extra rollbacks are the reference pilot's casts after the
lethal attack in seen-07 (same winner and turn); step 3 (one module executor) and step 4; the composition test (Mount
Doom from three engines) is a unit test of `check`, not yet a planner choosing between engines.

### M3. Goldfish as a component selection

Generate goldfish configs that `disable_` the interaction specialists (`stack`, `removal`, `protection`, `threat`,
`board_wipe`, `reservation` for protection, SCS interaction categories) and set `combo_risk_tolerance` to 1.0
(no RISKY wait) and `scs_protection_required = 0`. The frozen `WinPlannerSpecialist` cannot read `csi_goldfish`, so its
protection-first cast is handled on the CSI side: in goldfish, `goldfish.py` vetoes `strategy.SHIELDS` casts (Grand
Abolisher, Voice of Victory ...) unless they are a plan step, as it already does for Silence. Keep `goldfish.py` as a
last-line assertion: it logs any interaction recommendation or hold that still appears.
**Benefit:** brief s.7, proven by a gameplay test counting interaction casts, holds and RISKY waits in goldfish (all 0).
**Safe:** config-only plus a log; gated.

**Status (20 Dec 2026, wip/arch-mig, tag tp-b10m3): done.**
*Component selection.* `scripts/csi_config.py` now generates the two goldfish configs with `disable_stack`, `disable_removal`,
`disable_protection`, `disable_threat`, `disable_board_wipe` (the existing `disable_<id>` switch of `CompetitivePlayer`),
`scs_disable_interaction = 1`, `scs_remora_goldfish = 1`, `combo_risk_tolerance = 1.0` (a win window is never RISKY: the
frozen WinPlanner's `risk > tolerance` cannot hold), `scs_combo_risk_tolerance = 1.0`, `scs_protection_required = 0`.
Interactive configs get the same keys at the old values (0 / 0.6 / 1) and are byte-for-byte unchanged otherwise.
Not disabled, deliberately: the competitive `reservation` specialist. It reserves mana for the *line* in hand (and exempts
fast mana, Silence and counters); it is development, not protection. The protection reservations are the staple
reservation book's, and those are silent through `scs_disable_interaction`.
*Frozen files.* `staple/specialist.py` and `staple/categories/cards.py` are in the reference manifest
(`tests/test_reference_freeze.py`), so the staple switches live in the CSI layer: `goldfish.make_staple_goldfish` is a
subclass of `StapleCardSpecialist` that `CsiPlayer.__init__` swaps in when either switch is set. `scs_disable_interaction`:
no hook (cast, activate, modify, target, ask, reserve, mulligan) of an adviser in the categories counterspell, redirect,
targeted_removal, mana_land_removal, stax, board_wipe, protection; a land of those categories is still played as a land. This
also stops the staple mulligan hook valuing vetoed interaction cards in a hand (F-104's SCS half).
*Last line (`csi/goldfish.py`).* (1) `shield_cards()` = `strategy.SHIELDS | PROTECT_SPELLS`: Grand Abolisher, Voice of
Victory, Myrel, Dosan, Silence, Veil of Summer are vetoed as casts at level 2 unless a line step supports the same action
(Veil of Summer was cast "for card advantage" in tr-r09 e53f). (2) `goldfish_channel_vetoes`: Colossal Skyturtle offered as a
cast its creature cost cannot pay is a channel; vetoed (level 2) unless sisay_dev's own recommendation or a line step wants
it, so the bounce of an opposing creature (g01-d9ae row 28, g01-cfea row 41, g01-9971 row 15) is gone and Sisay's Mount Doom
recovery ("sisay dev: Colossal Skyturtle returns Mount Doom") stays. (3) `goldfish.audit`, called from `CsiPlayer.decide`
after the verdict in goldfish seats, counts into `csi_stats['m0']['goldfish']` four counters: `interaction_casts` (verdict
casts/activates an interaction card, shield or channel with no line step), `holds` (the verdict or a top contribution says
hold/keep/reserve/save/wait for protection, a counter or an answer), `risky_waits` ("win window risky" in any
recommendation) and `interaction_recs` (a recommendation of a switched-off specialist or staple interaction adviser). Each
breach keeps up to 20 samples. `scripts/train_report.py` shows them under the M0 table; `scripts/goldfish_audit.py <round>`
prints them per deck and exits 1 when any is not 0 or a goldfish seat has no record.
*Round 9 items for this layer.* Skyturtle (3 Sisay seats) and Remora (BlueFarm d3c9, Kinnan 90ff, 16ba, d51b, RogThras 004e)
as above; Remora's upkeep is now paid only from mana the hand cannot use this turn (`_spare_mana_use(n) == 0`, the staple's
own measure), declined with "goldfish: let Remora go" otherwise. Veil of Summer (RogThras e53f) as a shield. Looked at and
left, because they belong to other layers: Mox Diamond cast with no land to discard and Elvish Spirit Guide cast as a body
(card_knowledge), Mockingbird at an opposing creature instead of a Thrasios dig and Chord of Calling at X=1 (development
planning), a generic L6 adviser firing while a planned fetch is on the stack (the Skyturtle case is fixed by the veto; the
ordering itself is M5's plan ownership).
*Tests.* New `tests/test_goldfish_m3.py` (18 tests: config selection, specialists not loaded, Skyturtle rows of rounds 9
with and without the component selection, Sisay dev's graveyard channel kept, shield veto, Remora rows 66/95/123 of d3c9,
audit sensitivity, the goldfish staple's category gate) and `tests/fixtures/goldfish-m3.json` (rows taken from tr-r09).
Changed existing expectations, each one:
(a) `test_goldfish_mode.py`: the "unguarded pilot" probes (`goldfish=0` on a goldfish config) now put the interactive values
of the switched-off components back (`INTERACTIVE_PARAMS`), otherwise the config itself no longer chooses the interaction card
and the probe would test nothing; `test_the_goldfish_pilot_does_not_choose_it` runs twice, "configured" (component
selection) and "guard-alone" (components restored), the snapback support test uses the guard-alone agent. 
(b) `test_card_use_bundle.py::test_b2_unchanged_goldfish_still_hard_casts_endurance_and_subtlety`: row hard-ede0-302's hard
cast of Subtlety was the `stack` specialist's counter of an opposing Shang-Chi ("counter ... with Subtlety via mana"), an
interaction cast that the old guard never vetoed (it only vetoes evoke). With `stack` not loaded it is not made, so the test
now expects Endurance's hard cast (development, unchanged) and no Subtlety cast; the two "no alternative cost" prompt rows are
unchanged.
Suite (no deterministic flag): 1696 passed, 2 skipped, 5 deselected (M2: 1662 passed, 2 skipped).
*Line bench* (`csi-001-basic-goldfish`, 3000/6000, ports 46000+), M3 against the tp-b10m2 runs (bench-m2-*): sisay 6/6 = 6/6
(hg2-g3-emiel-selvala PASS own turn 1, 1772 decisions, identical), kinnan 3/11 = 3/11, rogthras 4/5 = 4/5; every scenario has the
same result and own turn; decisions identical but kb-l1-finale 368 -> 367, nb-l1-basalt 238 -> 239 and
drawall-witness-magus 1129 -> 1101.
*Gameplay test.* Full 24-game deterministic replay `tr-r09m3` (`--replay-of tr-r09`, max-games 4, build root the worktree,
PYTHONHASHSEED=0 COMMANDER_LAB_DETERMINISTIC=1; train_round refuses `--layout` with `--replay-of`). `goldfish_audit.py`:
96 goldfish seats audited, **interaction casts 0, holds 0, RISKY waits 0, interaction recommendations 0** for all four decks.
Independent cross-check on seven short games of tr-r09m2c / tr-r09m3 (4,229 / 4,236 decisions), counting every chosen cast
or activation of an interaction card, a shield or Skyturtle straight from the decision logs: M2 Skyturtle 2, Snap 43; M3
Skyturtle 0, Snap 43 (Snap is RogThras's loop piece, supported by its line steps, so it is not a breach).

| Deck | Wins M2c / M3 | Median own turn | Mean own turn | Planning calls | Modules started / failed | Missed turns | Rolled back |
|---|---|---|---|---|---|---|---|
| BlueFarm | 12 / 10 | 4.5 / 4.0 | 4.75 / 4.4 | 447,251 / 546,827 | - | 1 / 1 | 2 / 2 |
| Kinnan | 4 / 4 | 6.0 / 5.0 | 5.75 / 5.5 | 1,690,622 / 821,311 | 4 / 0 -> 5 / 1 | 3 / 4 | 20 / 9 |
| RogThras | 4 / 4 | 6.5 / 6.0 | 6.25 / 6.0 | 1,673 / 1,501 | 16 / 5 -> 18 / 5 | 2 / 2 | 29 / 18 |
| Sisay | 4 / 6 | 5.0 / 5.5 | 5.25 / 5.83 | 2,234 / 3,034 | 8 / 3 -> 9 / 2 | 1 / 1 | 4 / 6 |

Unexpected prompts: BlueFarm 32 -> 23, Kinnan 128 -> 80, RogThras 56 -> 41, Sisay 40 -> 57.
*Games that changed.* `compare_games --strict --plans` reports all 24 games DIFFERENT, because the staple mulligan line of
the first decision no longer lists interaction cards (e.g. "opening-hand staples: Force of Will +1.2, ..." gone) and the
"vetoed (protection)" rejected-reason text changes ("Swan Song: reserved" -> "goldfish mode"); in seen-03, -04, -06, -11 and
fresh-06 that is the only difference: with choices alone (`compare_games` without `--plans`) those five games are IDENTICAL
(same decisions, winner and length) and 19 diverge (the other 14 were not each traced to their first changed choice). Winners changed in five games, and for those the first real choice is:
seen-01 Kinnan (16 turns) -> Sisay (22): Sisay's turn-2 Colossal Skyturtle channel (row 28) is not made, Sisay comes down on
time. fresh-02 BlueFarm -> Sisay: Sisay's turn-4 channel (row 101) not made. seen-08 RogThras -> Kinnan (24 -> 18 turns),
fresh-07 BlueFarm -> Kinnan, fresh-10 Kinnan -> RogThras (26 -> 21): the first changed choice is the turn-2/3 Remora upkeep,
"Pay {1}? yes" -> "no" ("goldfish: let Remora go, the 1 mana develops the board"), the mana is spent on development.
fresh-08 BlueFarm kept the win and finished three turns sooner (24 -> 21 game turns). The BlueFarm loss of two wins is the
race the goldfish pods are meant to run: in both games another deck now wins first because Sisay lost its channel and Kinnan
its Remora payment; BlueFarm's own winning turns are earlier (median 4.0, mean 4.4).
*Open.* The audit found nothing in 96 seats; it is covered by `test_the_audit_counts_what_gets_through`
only, and a deliberate breach in a real game has not been staged. Remora's rule is a threshold on idle mana, not a model of
the draws (the generic ramp and sequencing advisers can still pay it for something else: Kinnan's 16ba dig). The csi
`strategy` executioners `protect`, `disrupt` and `conserve` are still weight 0 by the older csi_goldfish switch, not by
component selection. Kinnan's M0 `kinnan_loop` has 5 started / 1 failed (was 4 / 0): the failed run is not a goldfish
breach and was not investigated here. `csi_goldfish` itself stays (keep plan, pitch vetoes, the keep rule read it).

### M4. Stack coordinator v1 with unexpected-prompt logging

Create `coordinator.py`. Move the prompt handlers of `_plan_execute`, `sisay_convert`, `sisay_loops`, `rogthras._prompt`
and the Kinnan prompts behind it, keyed by `(objective, step)`, answering by id. Give it the single interaction-budget
counter. Every prompt during a live step that no handler recognises is logged as `unexpected_prompt`. **Preserves:** the
same scenarios as M2. **Measurable:** unexpected prompts per round (target: each one becomes an issue with a test), and
silent abandonments (target 0: every abandonment has a logged reason).

**Status (20 Dec 2026, wip/arch-mig, M4 v1 checkpoint, NOT tagged): the refactor and the logging are done and gated; the move of the
handler bodies is not.**
*What changed* (`csi/coordinator.py`, new):
1. One interaction-budget counter (`interactions_used` / `budget_left`): `cushion.budget_left`, `sisay_convert._budget_left` and
   `rogthras._budget_left` call it; a decision counts once however many modules ask (before: three counters, each counting its own
   calls). Counter starts at the first call in a (turn, active player), as each module's own did.
2. Abandonments with reasons: `abandon` / `end_loop(ctx, objective, mem, reason, kind)` replace the bare `mem["active"] = False` at every
   end of `sisay_convert` (4 sites), `sisay_loops` (3, two of them hand-overs), `rogthras` (4), the Kinnan loop (`_kinnan_abandon`, the dig
   stop) and the turn plan (`_plan_abandon`). `csi_stats['m0']['coord']` holds `abandoned` (count, by objective and reason),
   `completed` (hand-overs) and `ends` (`explained`, `silent`, `turn_ended_live`): M0 compares each live -> not-live transition of an
   executor with the coordinator's record, so a silent abandonment is one the executor made with no record.
3. Prompt dispatch: the specialist's prompt branches (the card-less decks' ask / target / choose / amount / multi_amount chains; Remora,
   cavern colour, Kinnan's prompts, stations, freeze and mill prompts) call `coordinator.prompt`, which holds the handler chain in the
   same order as before (`_chain`) and records which handler answered. `live_step(ctx, turn_plan)` reads the live (objective, step) from
   the executors' memory; `begin`/`finish` in `player.decide` count each prompt of a live step per handler and log `unexpected_prompt`
   (objective, step, kind, message, choices, who answered) when no registered handler answered. The turn plan's prompt branch was moved
   out of `player._plan_execute` into `coordinator.plan_prompt` (verbatim).
4. `scripts/train_report.py` shows the coordinator counters under each deck's M0 line.
*Not done in v1:* the handler bodies of `sisay_convert`, `sisay_loops`, `rogthras._prompt` and the Kinnan prompts stay in their modules
(registered, not moved); they also answer priority steps in the same functions, so a split by (objective, step) is M5's work with the Plan
object. The loop's own target prompts (Derevi's untap, Emiel's blink target) are answered through the `combo_intent` of the step by the
intent specialist, not by a registered handler, so they count as unexpected (Sisay 2,792 `blink/target`): the next step is to register
the intent answer as the coordinator's handler for the live step. Same for `turn_plan` `ask` prompts (66 `oracle_pact/ask`).
*Tests.* New `tests/test_coordinator.py` (9). Changed existing expectations: the tests that injected a budget by writing the executors' own
`n`/`seq0` (`test_gate_fixes_r07acc._used`, `test_r08_finish` x3, `test_r08_finish` a127) now call `coordinator.seed_budget` (the
counter moved; the numbers they seed are unchanged). Suite (no deterministic flag): see the checkpoint commit message.
*Line bench* (`csi-001-basic-goldfish`, 3000/6000, ports 46000+) against bench-m2: sisay 6/6 (decisions identical), kinnan 3/11 (kb-l1-finale
368 -> 367, as M3), rogthras 4/5. Two RogThras scenarios counted 799 and 916 decisions in the full run (873 / 1129 in M2): the dig runs on
wall time outside the deterministic mode, so the count follows machine load; run again alone (2 shards) twice both gave 873 and 876, and
the tp-b10m3 build (main checkout) gives 873 and 876 under the same command.
*Gameplay test.* Full 24-game deterministic replay `tr-r09m4` (`--replay-of tr-r09`, max-games 4, build root the worktree): **all 24 games
identical to tr-r09m3 by choices, winner and length** (`compare_games`, no `--plans`). BlueFarm 10 wins median 4.0 mean 4.4, Kinnan 4
5.0 / 5.5, RogThras 4 6.0 / 6.0, Sisay 6 5.5 / 5.83 (= tr-r09m3). `goldfish_audit.py`: 24 seats a deck audited, all 0.
*M0 counters, tr-r09m4 (24 games):* abandonments by the coordinator: Kinnan 21 (3 dig stops at 300 interactions, 2 "kill needs the dig and
it has stopped", 2 Grim Monolith not offered, 9 turn-plan "step not offered"), RogThras 15 (11 "no progress in 24 steps", 3 Oboro/Talon Gates
not offered), Sisay 3 (no progress), BlueFarm 7 (turn plan: Selvala on the stack). Executor ends: explained 20, **silent 0**, turn ended
with the loop live 0. Unexpected prompts in live steps: BlueFarm 98 (turn_plan `ask` 66, `target`/`choose_choice` rest), Kinnan 190 (dig
`target` 164: Thrasios's scry/land picks answered by the generic scry rule), RogThras 23, Sisay 2,967 (see above): triage list, not defects.
*Round 9 items:* Kinnan's failed loop in tr-r09m3 fresh-11 was the 300-interaction dig stop (not a prompt or coordinator fault): it is
I-050 (the dig stopped after about 20 draws at 15 interactions a draw under two opposing taxes, Finale never found). The post-kill
rolled-back casts of seen-07 are gone since M3 (0 Kinnan rollbacks in tr-r09m3 and tr-r09m4 seen-07; the M2c ones came from the pre-M3 goldfish).

### M5. Plans for every deck, with reserved resources and replan triggers

Generalise `TurnPlan` to `Plan` (3.4). Let module-based victories (M2) create plans for Sisay and RogThras, which today have
none. Add `plan.reserved` as one L4 veto that replaces the per-executor guards ([int] `sisay_convert.py:978-985`, the
Kinnan `finale_cast` short-circuit `specialist.py:183-188`). Implement the replan triggers. The disruption check uses
`_defence_of` for "aimed at the plan's reserved objects" and waits on everything else, instead of abandoning.
**Measurable:** plan abandonment rate by reason, winning-position conversion rate, planning calls per turn.

### M6. Tutor picks bound to the plan

A tutor cast as a plan or development step records its intended target in the step. The coordinator answers the
search prompt from it, and re-derives the target only if the card is absent, which is logged as new information.
Remove per-module re-derivation at the prompt. **Recurrence addressed:** F-004, F-053, F-110, I-002, I-010.

### M7. Development planners consume module prerequisites; one combo catalogue

`sisay_dev`, `kinnan_dev`, `rogthras.develop` and the Blue Farm `Route`s ask the module catalogue "what is missing for the
cheapest kill" instead of their own goal tests (F-109: planner and executor disagreed on "assembled"). Merge
`lines.toml`, `rogthras-lines.toml` and `Route` into one catalogue of `(engine module, finisher)` entries with tests at
the card, module, composition and combo levels (brief s.6). **Measurable:** earliest and median winning turn, missed
winning opportunities.

### M8. Capability inventory and the remaining card gaps

Express each deck's cards as `Capability` records, starting with the cards that block modules: Packbeast and Mirage
Mirror filters, Relic of Legends, Candelabra/Magus for all decks, copy effects, Samut, Loki's Scepter, Tezzeret's -X,
Transmute, Chrome Mox. Generate the card capability inventory document from the records.

**Order rationale.** M1 and M2 target the classes with the most recurrences (payment, and per-deck loops: 2.1 and 2.2)
and the two weakest decks (Sisay and RogThras, 1/12 goldfish wins each in round 8). M3 is cheap and is a precondition for
trusting goldfish rounds. M4 and M5 need M2's step scripts. M6 to M8 build on the plan object.

---

## 5. Metrics to instrument (brief s.10, s.13)

| Metric | Definition | Hook |
|---|---|---|
| Planning calls | full and incremental `build_context` builds per turn; deck simulator runs (`sisay_convert.simulate`, `sisay_loops.plan`, `sisay_dev.search`, `rogthras.simulate`) per turn | `player._csi_context` (`csi_stats` full/incremental already exist: `player.py:120-122`); add a counter in each simulator's entry |
| Unnecessary replanning | planning calls while a plan or loop is live and no replan trigger fired | the coordinator (M4); until then, count simulator runs while `mem['active']` is set |
| Plans made, completed, abandoned | by objective and reason | `csi_stats['turn_plans']` (`player.py:76, 470-475`); extend to executor abandonments (`_kinnan_abandon` `specialist.py:2012`, `sisay_convert` "abandon", `rogthras._stalled`), with one taxonomy |
| Unexpected prompts | a prompt during a live step that no handler expected | coordinator (M4); interim: `memory.unsupported` keys (`player.py:272-273`) tagged with the live executor |
| Module execution success | `(module, engine)` started, reached `produces`, failed (reason) | `ModuleOffer.steps` executor (M2); interim: the `sisay_convert` / `rog_lines` / `kinnan_dig` / `cushion` records already in the decision JSON |
| Payment failures | rolled-back casts (`note_cast_try`), "payable but not offered" (hidden ability), auto-tap rescues | `player.py:276`, `_autotap_rescue:790`, `sisay_convert` hidden-ability branch |
| Winning-position recognition | the first decision where a verified win existed (model: `win_now.won`; module planner: kill plan) vs the turn a reviewer or line bench establishes | `csi_stats['first_win_seen']` (`player.py:123-124`) + the module planner's first kill plan |
| Winning-position conversion | games where a verified win or kill plan existed and the seat won that turn | the plan log + the game result in `train_report.py` |
| Combo success rate | per catalogue entry: attempts, wins | plan objective + outcome |
| Win-turn distribution, earliest and median, matched vs unseen | per deck | already in `train_report.py`; split by seed class |
| Self-inflicted losses | life lost to own sources, decked, Pact upkeep | game end reason + seat records |
| Interactions per kill | bridge interactions from plan commit to game end | coordinator budget counter |
| Interaction-only goldfish breaches | interaction casts, holds and RISKY waits in goldfish | `goldfish.py` assertion log (M3) |

---

## 6. Risks and open questions

* **Exact replays.** Wall-time cuts must become counts in every mode before M5. Otherwise the plan executor's
  invariants will differ between training and human-benchmark builds (2.7.3).
* **Per-seat code isolation** (I-026) still limits A/B replays of a change to one deck. Param switches (`disable_*`,
  `csi_*`) on every migration step are the mitigation.
* **The bridge.** Earthcraft (I-043) and Marvin's copied mana abilities at priority (`sisay_loops` docstring: "unproven
  in the engine until the line bench scenario runs it") may need bridge changes. Neither blocks M1 to M5.
* **Scale of M2.** The step is large. Split it: Sisay first (three engines, one finisher), then Kinnan (C-only engines
  with a filter), then RogThras. Gate after each.

### Resume here (23 Dec 2026: six decks on one branch)
* One branch, `wip/arch-mig`; no other branches or worktrees. Tested states go to `main`. The current state (six decks, mixed rounds, what is open)
  is in `../training/RESUME.md`, first section. The notes below are history.

### Resume here (22 Dec 2026: Sisay step finished, everything on main; goldfish training rounds next)
* **Owner's order, 22 Dec:** all work to `main`; then new gf24 rounds (12 seen, 12 unseen deals, goldfish pilots), every game reviewed for a win a
  seat could have had sooner or executed badly, root causes fixed in the pilots; when a round is clean, interactive training: review the losing
  seats only (could they have stopped the win, protected their own attempt, or waited until they had it).
* **Win at instant speed** (`csi/win_deckout.py`, Kinnan, K-F3): on another player's turn a spell-bounce creature and two rocks make mana without bound,
  Kinnan digs, and an 'each player draws' ability decks the table while a recycled creature refills our library. All roles from rules text; the proof is a
  count (`outlasts`). Asked only on other players' turns, only for a deck that holds the shape. `perf-base` offline: 40,521 of 40,725 answers as before,
  every difference in one seat, the missed win of fresh-03. XMage: boards kp16 and kp17 won on Sisay's turn (`runs/bench-offturn2`), kn07 (parts exiled) claims
  nothing. A long win: 3,100 decisions against three 94-card libraries.
* Hullbreaker's trigger may return nothing: a step with `clear = NOTHING` sends `text = "done"`, the mode the bridge picks.
* `win_search.position`: a clone's own card (`original_card`) no longer counts as being in the library.
* **Start-up race: proved** (`runs/bench-race2`, deck-check cache cleared, three shards at once: 21 of 21 boards have a game record).
  Kinnan boards on the engine with 0018 and 0019: 21 of 21 (`runs/bench-perf-kpn`). `line_bench` for Kinnan needs `--agent-config
  configs/agents/csi-001-goldfish.toml`; its default pilot has no win executor and fails every kp board.
* Still open: the live engine has neither 0018 nor 0019, and the live smoke of 0017 has not been run. Run `scripts/setup.ps1` only when no
  `commander_lab play` runs, checked right before the jars are replaced.

### Older: 21 Dec 2026, 23:30 (finishing the Sisay step; stopped by the owner for the night)
**Update, 22 Dec 2026:** the performance work (`docs/performance/REGISTER.md`) came in between and changed no pilot's play. This worktree's engine (b16) now
also has patches 0018 and 0019 and its code needs them; the live engine stops at 0017. `scripts/pilot_replay.py` checks a pilot change
against recorded games without the engine. The steps below stand as they were.
Code on wip/arch-mig. Steps of the Sisay finishing brief, where each stands:
* **1. Deploy 0017: done at about 22:56, smoke NOT run.** `scripts/setup.ps1` from this worktree applied 0017 to
  `CommanderAILab/upstream/mage-bench`, rebuilt the patched modules, installed them into `~/.m2` and doctor passed. No java or python process
  was running when it was checked just before, but the owner started a game during the build and that game died with NoClassDefFoundError
  (mage-1.4.61.jar replaced under it). **Lesson: check for `commander_lab play` right before the jar-replacing step, not only at the start.**
  setup.ps1 also made a venv `CommanderAILab-mig/.venv` (git-ignored, editable install of this worktree; harmless, may be deleted).
  Still to do, only when no `commander_lab play` runs: the live smoke bench (sisay hg3-g1-t9-cauldron-doom, some sp/sw, some Kinnan kp, the
  RogThras bench) compared with the b16 results (`runs/bench-f1-*`, `bench-h77-*`).
* **Engine of this worktree:** `CommanderAILab-mig/upstream` is now a junction to `..\mage-bench-b16-up` (isolated build b16 with 0017 and its
  own Maven repository `~/.m2-b16`), not to the live engine. So **do not delete mage-bench-b16 / mage-bench-b16-up yet**; point the junction
  back at `..\CommanderAILab\upstream` (`rmdir upstream` then `mklink /J upstream ..\CommanderAILab\upstream`) once the live smoke has
  passed, then remove b16 after checking nothing else points at it.
* **3. Start-up race: cause found, fix committed, proof half done.** The H2 trace (`Mage.Server/db/cards.h2.trace.db`, 20:42:41 and 20:42:45
  on b16) shows it: deck checks open the card DB with AUTO_SERVER; a later JVM is a TCP client of the first; when the first DeckCheck exits,
  the client's automatic reconnect fails with "Lock file recently modified", XMage's card repository swallows the SQL error and returns
  nothing, so every card is unknown and DeckCheck still exits 0 (always the first deck of a shard started 4 s after another). Fix in
  `commander_lab/decks.py`: deck checks of one engine run one at a time across processes (a locked byte in
  `%TEMP%/commander_lab_enginecheck/deckcheck-<engine>.lock`), an answer that recognised no card of a deck that has cards is asked again
  (3 tries, then a tool error, never a deck verdict), and good answers are cached per deck bytes and engine build (classpath jar timestamps),
  so later shards start at once. Tests `tests/test_deckcheck_race.py` (5) and the engine tests of `tests/test_decks.py` pass. Proof run 1
  (`line_bench --deck kinnan --dir tests/fixtures/combo-scenarios-SPOILERS --only kp,kn --label race1 --shards 3 --port-base 46000
  --interactions 12000 --max-decisions 20000`, b16, cache cleared first): all three shards passed their deck checks and had sessions
  ready at 23:08:53-54; it was still running at the stop (read `runs/bench-race1.md`; every board must have a game record). Run 2
  (clear `%TEMP%/commander_lab_enginecheck/cache` first, label race2) not started.
* **2. Kinnan fresh-03 round 5 row 850: verdict, a real certain win, but by another line than the reader's; pilot fix NOT started.**
  The reader's line cast Thrasios in Sisay's turn: illegal (no flash; Valley Floodcaller gives flash to noncreature spells only). That
  reader bug is fixed in `scripts/combo_reader.py` (cast speed). With the fix the reader still finds a win there: dig Faerie Mastermind with
  Kinnan, then K-F3. Checked by hand from card text and the engine's card code (FaerieMastermind `{3}{U}: each player draws`, Endurance ETB,
  HullbreakerHorror, ValleyFloodcaller untaps Birds/Otters): pool W + Birds (2 with Kinnan) + Floodcaller (2, Otter, Vitality's ability, not
  sick); tap both, cast Lotus Petal, they untap: 11 mana, Hullbreaker (7) with flash; a cheap cast returns Sol Ring, then Sol Ring and Mana Vault
  return each other (infinite mana; Stonework Packbeast's {2} gives colours); Kinnan's dig sees the whole 33-card library within 7 digs
  (Endurance, Faerie Mastermind onto the battlefield); Mastermind decks Sisay (library 80) while Endurance, rebought by Hullbreaker, puts our
  graveyard back (our targetless instants and sorceries alone keep more than 10 cards circulating, so we never deck). The pilot cannot do
  this: `win_search.prove` returns None outside our main phase, all its finishers are attacks, "each player draws" outlets are goldfish-only,
  the Hullbreaker rock pair needs one rock in hand, and Floodcaller's untap-on-cast is not modelled. Needed, by role and with no deal named:
  off-turn proof with flash rules; untap-on-cast in the finite model; a bounce start from two rocks in play; a deck-out finisher (each-player
  draw outlet + graveyard recycler + spell-bounce rebuy, certainty bound: library + graveyard + targetless spells in hand minus the library's
  cards that cannot return >= opponents + 2); executor steps and prompt answers (Hullbreaker target = the recycler, searches find nothing,
  Smothering Tithe); a board of row 850 won in XMage; then the gate's 24-deal replay under a new round name and the win audit.
* **4. Gate: not run** for this code (full suite, live boards, replay).

### Resume here (21 Dec 2026, evening: Sisay through the committed win executor; bridge patches 0016 and 0017)
* **Shared code.** `win_loops.py` is the blink engine of the shared search: `solve(pos)` plays the turn out on paper, one mana at a time (grow the
  engine, then kill), and `win_search.prove` asks it first. Everything is known by role from rules text (`modules.py`): blinker, enter-untapper,
  several-mana source, haste, legend search, twiddler, crew, draw tax, mana doubler, outlet. `win_exec.py` turns a step into the engine's action and
  answers its prompts; `coordinator.win_step` commits it, at any step of any turn for a deck with such a line, and `held()` passes to keep a win that
  has to wait for our main phase or our own triggers. A win is proved again from the real pool before every action, never from a forecast.
* **Pool order matters.** The pool pays its oldest mana first, and under Agatha's Soul Cauldron a creature ability takes the first of B, U, G, R, W, C in
  it; `win_loops.track` keeps that order across decisions.
* **`sisay_convert` is now the reserve**: it plays only a kill it verifies and the executor did not, and counts it (`win_loops_missed` in the plan
  record). At present that is a table with an opponent under The One Ring, where it kills the others. Any other hit is a gap in `win_loops`.
* **Engine.** 0016 (payments, listing, the Cauldron) and 0017 (`mana:pN` floats a permanent's mana at priority, `text` names the ability, Selvala is
  tapped while the pool still pays for her, a lab scenario counts a land that entered tapped).
* **Boards:** `scenarios/sisay-win/` (sw01 to sw16), `scenarios/sisay/`, the sp and sn boards. Seeds and modes as for Kinnan.
* **Limits.** About 13 bridge interactions a blink; the pods stop a turn at 6,000. Three Ioreth holders (S-F3) and Tataru Taru as a draw outlet are not
  modelled. Decking with Splendor feeds the opponents cards: with flash and free mana one can answer (tr-r09si2 fresh-03: The One Ring); the search
  prefers Mount Doom when both are possible.
* **Where this stopped (21 Dec, 23:00, paused for an app update).** Code b36da14 on wip/arch-mig, all pushed. Gate done on that code: full suite without
  COMMANDER_LAB_DETERMINISTIC 2023 passed, 2 skipped; sp01-sp10 won and sn01-sn06 no claim; Sisay bench, sw01-sw16, cushion, hg2-g3 and the three hg3
  boards won at seeds 4242, 5 and 77 (deterministic) and 9, 1234 and 2024 (ordinary); Kinnan kn/kp/kw/kin/hg3 all right; RogThras 5/5 (witness at its
  noted 3000/6000 setting); replay tr-r09si3 24/24 (`docs/cedh/combos/win-audit-tr-r09si3.md`). Boards that never started (one shard's deck check
  read every card as unknown while several started at once) were rerun alone and passed; a harness race, not fixed.
  **Not done:** patch 0017 is NOT deployed to the live engine (`upstream` of CommanderAILab still has 0016 only; the isolated build is
  `mage-bench-b16`, deploy with scripts/setup.ps1 when no live game runs); then a smoke bench on live. **Open:** Kinnan 9 of 10 certain wins in
  tr-r09si3: fresh-03 round 5 row 850 (seat 2), a recognition miss in another player's turn (Hullbreaker line) that only exists because Sisay now
  plays differently in that deal; not yet traced. Scratch files `scratch_*` in the worktree are git-excluded and can be deleted.
* **For RogThras and Blue Farm:** put engines and outlets into `modules.py` roles, let `prove` find them, and keep the old executor behind it as the
  counted reserve until its counter stays at zero.

### Resume here (21 Dec 2026: committed win executor, Kinnan; supersedes the note of 20 Dec below for I-048 and I-050)
* **Shared code.** `modules.py`: card roles from rules text (engine halves, `engine_net`, converters, draw outlets, diggers, tutors,
  finishers, clones, `spell_bounce`). `win_search.py`: `position(ctx)`, `prove(pos)` finds a win this turn from the visible state only (blockers,
  summoning sickness, life totals, opposing locks), counts nodes, never time. `win_exec.py`: the next engine action for a proven step, and the
  answers to the prompts it raises. `coordinator.py`: `WinPlan`, `win_step`, `reserve_vetoes`. `player._committed_win` runs before every adviser.
* **How it holds.** A proven win is committed; each decision proves the rest again from the present state with the plan as hint, so a broken
  step means a replan, not development. A step the engine refuses `REFUSED` = 2 times is banned for the turn; `PROGRESS_STALL` = 60 decisions
  with positions already met end the plan; a dig that finds nothing is progress until
  the library has been seen once (`looks_left`). Drawing the deck ends when the library is empty or the rest of the line needs no more cards.
* **Other decks.** `win_search.deck_can(cards, catalogue)` decides whether a deck has a line the search knows; at present only Kinnan does. A
  Sisay, RogThras or Blue Farm line needs its engine and finisher as roles in `modules.py` and moves in `win_search._moves_live` / `finish`;
  the executor, the reserve and the retry are already theirs (`csi_reserve`, `specialist.retry_payment`, `_rollback_guard`).
* **Switches:** `COMMANDER_LAB_PARAMS="csi_win_exec=0,csi_reserve=0,csi_clear_plan=0"`.
* **Boards:** `scenarios/kinnan-win/` (13 variants), `tests/fixtures/combo-scenarios-SPOILERS/` (kp must be won, kn must not be claimed),
  `scenarios/kinnan/`. `scripts/line_bench.py --dir FOLDER --interactions 12000 --max-decisions 20000 [--seed N]`. A board may only use cards of
  the seat's own deck: any other card hangs the game at the start (token stand-ins are Persistent Petitioners in a bench-only deck copy).
* **Audit rule corrected:** Hedge Maze enters tapped (`etb_tapped_after_turn: 0`), so tr-r09m4 fresh-04 round 3 is no certain win: the baseline
  is 4 of 14 for Kinnan, not 4 of 15.
* **Heap.** A drawn deck fills a 1 GB server and it then only collects garbage: the pod, Kinnan, Sisay and RogThras configs use 3 GB.
  `goldfish-bluefarm.toml` belongs to the frozen Blue Farm reference and keeps 1 GB (tests/test_reference_freeze.py).
* **Seen on the way, for the Sisay step:** `scenarios/sisay/hg3-g1-t9-cauldron-doom` cannot start (the engine places Starting Town tapped, and
  the scenario then finds none to tap); `hg3-g1-t9-draw-chord` starts since the bench replaces off-colour cards, and is
  won in 2 of 3 runs: once Sisay's conversion ran out of mana mid-kill although it had counted enough (12 of 29 pings were left).
* **Results (replay tr-r09ce2, build 6c887e18, 24/24 finished; docs/cedh/combos/win-audit-tr-r09ce2.md).** Kinnan takes 8 of 8 certain wins (baseline
  4 of 14) and wins 9 of 24 deals (was 4), own turn median 5, mean 4.67 (was 5, 5.5). The other decks' misses are all misses of the baseline too:
  Sisay 4 of 7, Blue Farm 7 of 10, RogThras 3 of 9 (was 6/10, 9/14, 4/11; five of their former wins now go to a faster Kinnan). XMage boards:
  every winnable kp, kw, kb, nb, hg3 Kinnan board won, no kn board claimed. Known gap: a board under Lavinia (kn06) might be winnable by removing
  her first; the search does not look for that.

### Resume here (20 Dec 2026, close-down; owner's order: the F-key skips come first)
Owner's order tonight: engine F-key skips (I-047) first; then the three missed-win fixes. Nothing below was tagged; `tp-b10m4` and `tp-b10fx`
are not set.
* **M4 v1: done** as above, gated (suite, bench, replay identical). Not done: moving handler bodies; registering the intent answers.
* **I-048 (Prophet of Distortion as a draw outlet): not started in code.** Done: the exact positions as fixtures
  (`tests/fixtures/hg3-kinnan.json`: game 1 rows 162 and 469, game 2 row 110) and scenarios (`scenarios/kinnan/hg3-g1-t6-prophet`,
  `hg3-g1-t8-prophet`, `hg3-g2-t5-blockers`, built by `scripts/hg3_scenario.py` from the pilot's own observation, tokens replaced by
  Memnite, no floating mana). Plan: `kinnan.PROPHET`, `kinnan.draw_outlet(bf)`; use it in `kinnan.check_win` (3 sites), `kinnan_dev.plan`
  (outlet test) and `kinnan_dev` veto, `specialist._kinnan_step` (`thr`, the draw step at "Thrasios draw", `_kinnan_draw_engine`,
  `_kinnan_turn_cut`, `DRAW_ACTIVATORS`), `modules.kinnan_offer`, `data/cedh/lines.toml` outlets.
* **I-049 (Sisay, Cauldron): not started in code.** Fixtures `tests/fixtures/hg3-game1-sisay.json` (rows 746, 747, 788) and scenarios
  `hg3-g1-t8-cauldron-doom` (row 744, lands untapped in place of 6 floating mana), `hg3-g1-t9-cauldron-doom` (788), `hg3-g1-t9-draw-chord`
  (777, `draw_first`). Reproduced on 747 and 788: `sisay_convert` says "does not kill ... no mana for the next blink (pool 1 / 0)".
  Finding: at 747 the engine lists neither Emiel nor Mount Doom's ping (it counts only 2 mana: it does not apply the Cauldron to Selvala's
  {G}), so the executor cannot blink even once its model is right; the fix has to keep Emiel offerable (after the search, at least {3}
  visible without Selvala) as well as model the Cauldron: pass `any_colour` for Selvala's {G} and Sisay's WUBRG in `sisay_convert._pay`
  (not for the ping), gate the fetch under the Cauldron on "{3} left that the engine counts" (row 744 spent 5 of 6 floating mana, the
  engine left W, Emiel was no longer listed), count Mount Doom's B/R tap for visibility, and veto casts in our upkeep/draw step when
  `simulate(read_model)` wins (Chord of Calling, row 777).
* **I-050 (Kinnan dig limit): not started in code.** Cause confirmed on tr-r09m3 fresh-11 too: `KINNAN_DIG_INTERACTIONS = 300`
  (specialist ~1714, 1776). Plan: dig budget from `kill_turn_budget` (5990) less the kill's cost, keep a wall-time net; "drawn" from the
  library size; a held finisher sends the loop back to drawing.
* **Hullbreaker Horror board clear and other kills from the drawn deck: not started.** Design notes: a `ModuleOffer`-style board-clear
  requirement; blue must be named (Kinnan doubles a blue nonland source: Birds, Talisman of Curiosity; or two blue lands); each spell cast
  bounces one opposing nonland permanent (blockers first) and one cast per rock re-cast bounces it back. Cheaper first: with the deck
  drawn the existing body step (`_kinnan_body`) may reach 11 attackers (3 opponents + 8 blockers); test that on game 2 row 110 first.
* **Exact-position gate (engine games, deterministic): not run.** Scenarios are written and unrun; no real-engine result exists for any of
  the five positions. Approximations: no floating mana (row 744), tokens as Memnite, opponents' hands empty, own library only
  placed by the engine's shuffle. Run with `scripts/line_bench.py --deck kinnan|sisay --only hg3 --agent-config
  configs/agents/csi-001-basic-goldfish.toml --interactions 6000 --max-decisions 12000 --port-base 46000` (with
  `COMMANDER_LAB_DETERMINISTIC=1`).
* **I-047 (server-side priority skips): done 21 Dec 2026, engine patch 0015 deployed, `csi/skips.py` (tag `tp-b10sk`).**
  - Engine: XMage's own F5, F6, F10 (all seven keys are exposed) through the bridge tool `skip(mode, guard)`. The guard
    (`mage.players.SkipGuard`) is the safety: the server records what the skip rested on while the seat's prompt is still open and
    compares it before every further pass; at the first difference the skip is dropped and the seat is asked. F11's stop at the end step
    was also overridden by the user's step settings (no AI seat was ever offered an opponent's end step); fixed.
  - Policy, from the current state only (no per-deck history): `idle` (goldfish, an opponent's turn, nothing offered that the pilot could
    use: F6, to the end of that turn), `run` (identical objects on top of the stack: F10 until our own state, the top ability or the stack
    changes; not when one of them targets us), `end_step` and `end_step_again` (goldfish, the turn before ours: F5 stops at the end step,
    and it is offered again after an activation in it). A seat offered any tutor, commander ability, draw outlet, mana engine or unknown
    card keeps every window of that turn, apart from `run`.
  - Interactive seats are left unskipped, except a run of identical objects while the engine offers the seat no action at all (guard also
    on every permanent, graveyard, life total and the step).
  - Planning gate (`player._loop_wait`): while the Kinnan, Station or mill loop waits for its own step, no strategic context is built.
  - `COMMANDER_LAB_PARAMS="csi_skips=0,csi_end_step=0,csi_loop_wait=0"` switches the parts off for an A/B run.
  - Evidence: `scripts/skip_bench.py` with `scenarios/skip/` (trigger flood of 255, mana loop, token army, end steps, instant tutor, own
    trigger, interactive counterspells); 24-game exact replay tr-r09sk2 against tr-r09m4: same winner and turn in 24 of 24, the same
    actions in 23 (skips alone, tr-r09sk0: 24 of 24); server prompts 62,199 to 43,969, planning calls 1,372,673 to 1,194,379.
  - Open: ordering prompts ("Pick triggered ability") are not priority and are still asked one by one (249 of the flood's 566 prompts, 2,192
    in the 24 games of tr-r09m4); the client's auto-order actions could answer them. Sisay's pilot passes her end-step window: it has no
    adviser for an activation on an opponent's turn. The end-step rule is off for interactive seats (not gated there).
* Next concrete step: I-048 (smallest, positions ready), I-049, I-050, then run the gate and the 24-game
  replay against tr-r09m4 (same as tr-r09m3).

