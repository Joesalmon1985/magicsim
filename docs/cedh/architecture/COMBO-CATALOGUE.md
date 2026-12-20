# Combo catalogue: principal winning routes and resource engines (four cEDH decks)

Status: draft inventory for the goldfish architecture programme (brief v5 section 6). No games were run and no code or decklist was changed. Built on `cedh-agent-v1` d87704f (branch `wip/inventory`).

Sources: the pinned decklists (`decks/benchmark/cedh-pod-v1/*.txt`), `docs/cedh/research/PRIMER-GAP-ANALYSIS.md`, `data/cedh/lines.toml` (frozen), `data/csi/rogthras-lines.toml`, `docs/cedh/bluefarm/{lines,line-coverage}.md`, `docs/cedh/training/{ROGTHRAS-LINES,KINNAN-DEVELOPMENT,SISAY-DEVELOPMENT,ISSUES,REGRESSION-REGISTER,ARCHITECTURE}.md`, the code (`commander_lab/agents/csi/*`, `competitive/*`), `tests/`, `scenarios/`. Card text is from the lab catalogue (`data/catalogue/lab-decks-v1.json`). Card-by-card tags are in `CARD-CAPABILITIES.md`; the reusable operations the routes rely on are in `MODULE-CATALOGUE.md`.

## Coverage bucket definitions

A route is **not** counted as implemented because the AI knows its cards. Each route is checked for: *recognised* (a model, route table or win check that names it), *planned in development* (a development planner works towards it), *executed* (an executor takes its steps through the engine), *unit-tested*, *XMage scenario* (a real-engine scenario file in `scenarios/`).

| Bucket | Meaning |
|---|---|
| **FULL** | recognised + executor + unit tests + an XMage scenario of the route exists (pass recorded in a repo doc or commit message where cited) |
| **PARTIAL** | an executor exists, but the route lacks an XMage scenario, or lacks unit tests, or is executed only as a step towards another route, or only some of its variants are covered |
| **RECOGNISED** | named / modelled / documented (e.g. `lines.toml` "documented"), but no executor takes its steps |
| **MISSING** | no code beyond a role/adviser entry for the cards |

Scenario pass/fail status is quoted from `docs/cedh/bluefarm/line-coverage.md` (Blue Farm bench b5, 17 Dec), `docs/cedh/training/ROGTHRAS-LINES.md` (line bench 19 Dec), `docs/cedh/training/SISAY-DEVELOPMENT.md`, `REGRESSION-REGISTER.md` and commit messages. **Nothing was re-run for this inventory**; a scenario "exists" does not mean it passes on the current tip (RESUME.md notes one Sisay scenario that passes on an older commit and fails on the tip).

## Counts

| Deck | Routes catalogued | FULL | PARTIAL | RECOGNISED | MISSING |
|---|---|---|---|---|---|
| Blue Farm | 15 | 9 | 2 | 2 | 2 |
| Kinnan | 13 | 4 | 4 | 1 | 4 |
| RogThras | 13 | 6 | 2 | 2 | 3 |
| Sisay | 14 | 3 | 4 | 2 | 5 |
| **Total** | **55** | **22** | **12** | **7** | **14** |

(Resource engines that are not win routes are listed separately per deck and not counted.)

Cross-deck structure observed (inventory only; the architecture audit is a separate task):
* Blue Farm routes live in one place (`planner.ROUTES`, `model.py`, `breach.py`, turn plans). Kinnan, RogThras and Sisay each carry their own line table and executor (`kinnan.py`+`specialist._kinnan_step`; `rogthras.py` + `data/csi/rogthras-lines.toml`; `sisay_convert.py`/`sisay_loops.py`), with **three different representations of a line** (ARCHITECTURE.md): `planner.Route`, `kinnan.py` role constants, `lines.toml`/`rogthras-lines.toml` entries.
* "Draw the deck + Finale/kill" exists twice (`specialist._kinnan_step` and `rogthras.draw_deck`), "repeat an untap" exists three times (`sisay_convert` Derevi blink, `sisay_loops` Ioreth/Marvin/Tyvar, `rogthras.untap_step` Candelabra/Magus).

---

## 1. Blue Farm (Kraum, Ludevic's Opus + Tymna the Weaver)

Pilot: CSI card model (`csi/model.py`), planner (`csi/planner.py`: `ROUTES`, `route_status`, `search_win`), committed turn plans (`csi/turnplan.py`), advisers (`csi/advisers.py`), Breach loop executor (`competitive/breach.py`), cushion/tax helpers.

Routes in the planner (`planner.ROUTES`): `oracle_consultation`, `oracle_pact`, `breach_led_brainfreeze`, `breach_oracle_recursion`, `photo_oracle`. Model-only win labels: `ad_nauseam`, `breach_grinding_station`, `breach_mill_opponents`, `flash_photography_oracle`.

| ID | Route | Bucket | One-line gap |
|---|---|---|---|
| BF1 | Thassa's Oracle + Demonic Consultation | FULL | Esper Sentinel/Kraum empty-library draw hazard unverified (I-044) |
| BF2 | Thassa's Oracle + Tainted Pact | FULL | same hazard |
| BF3 | Flash Photography token Oracle | FULL | Photography only as a verified win |
| BF4 | Breach + LED + Brain Freeze (mill self) -> Oracle | FULL | Teferi (opposing) excluded; needs enough fuel |
| BF5 | Breach loop milling opponents (Oracle exiled) | FULL | long loop; library >= 30 required |
| BF6 | Breach + Grinding Station + 0-cost artifact | FULL | none recorded |
| BF7 | Breach + Lotus Petal + Brain Freeze (no LED) | RECOGNISED | `lines.toml` "documented"; `_breach_loop` demands LED |
| BF8 | Breach + LED + Wheel of Fortune / Tithe + Breach + Wheel (draw the deck) | RECOGNISED | documented; Wheel only valued as a refill/dig |
| BF9 | Ad Nauseam into a win piece | FULL | probabilistic; stop rule above 10 life |
| BF10 | Necropotence + extra-turn enabler (Borne / Floodcaller / Final Fortune) | PARTIAL | no setup plan (necro-l5 ~36%) |
| BF11 | Beseech the Mirror bargained (free cast of MV<=4 piece) | FULL | none recorded |
| BF12 | Gifts Ungiven / Intuition Breach packages (worst-case split) | FULL | pile valuation I-002 open for goldfish seats |
| BF13 | Final Fortune extra turn (lose the game) as a win line | PARTIAL | only with proved win; self-elimination seen I-004 |
| BF14 | Combat/trigger finishers: Kraum + Tymna, Orcish Bowmasters, Mayhem Devil | MISSING | no plan reads them |
| BF15 | Mnemonic Betrayal as a route | MISSING | "not a line here" (lines.md B6) |

### Blue Farm detail

**BF1 oracle_consultation.** Pieces: Thassa's Oracle ({U}{U}), Demonic Consultation ({B}). Prerequisites: {U}{U}{B} (route mana) with the blue devotion of Oracle alone >= library size after Consultation; Consultation names a card not in the library (a commander) so the whole library is exiled, then Oracle's ETB trigger wins. Produces: win (no resource). Recognised: `planner.ROUTES`; `model.py fx=oracle/oracle_partner`. Planned: planner value, tutors for missing piece (`planner._tutor_relevance`, `model._tutor`), mulligan via `opening_hand_plan`. Executed: `turnplan` victory plan scripts cast Oracle, then Consultation in response to its trigger (test `test_turn_plan_scripts_and_executes_an_oracle_consultation_win`). Unit tests: `tests/test_csi.py` (e.g. `test_planner_verifies_the_protected_turn_two_oracle_win_the_reference_passed_on`, `test_csi_sees_our_oracle_trigger_on_the_stack`, `test_nothing_at_sorcery_speed_while_the_oracle_trigger_waits`), `tests/test_competitive.py` (`test_lab_all_pieces_available_casts_oracle_first`, `test_lab_execution_responds_to_own_oracle_trigger_with_consultation`, `test_lab_consultation_names_a_card_not_in_the_library`). XMage scenarios: `oc-l1`, `oc-l2`, `oc-l2-fetch`, `oc-l3-dt`, `oc-l3-dt-oracle`, `oc-l3-gamble`, `oc-l3-seal`, `oc-l3-vamp-borne`, `oc-l4`, `oc-l5-chrome|petal|ritual`, `oc-l7-consult-exiled`, bug scenarios (b5: 40/42 pass; `oc-l3-gamble` passes about 60% because Gamble's random discard). Gaps: Esper Sentinel / Kraum forced draw from an emptied library unverified (I-044); Deafening Silence not in the win search (I-018); Cavern of Souls naming (I-022).

**BF2 oracle_pact.** Oracle + Tainted Pact ({1}{B}); Blue Farm has no duplicate card names so every Pact pick is declined and the library is exiled. Same recognition/execution as BF1; tests `test_tainted_pact_declines_every_card`, `test_tainted_pact_takes_the_oracle_known_on_top_and_the_ask_takes_it`, `test_b1_oracle_pact_beats_a_longer_pile_line`; scenarios `op-l1`, `op-l2`, `oc-l5-ssg`, `oc-l5-vault`.

**BF3 photo_oracle.** After the library is exiled/milled, Flash Photography (token copy of Oracle; flashback {4}{U}{U}) gives a second trigger. `planner.ROUTES photo_oracle`, `model fx=photo`; tests `test_flash_photography_is_cast_only_in_a_verified_win`; scenario `photo-l1` (pass b4/b5), `hb-h06-photo-distractions`.

**BF4 breach_led_brainfreeze.** Breach + Lion's Eye Diamond + Brain Freeze: escape LED (cost {0} + exile 3), crack it for UUU, escape Freeze ({1}{U} + exile 3) targeting self: mill 3 x (storm+1); loop nets +1 mana and +2 storm per cycle until the library is 0; then Oracle (cast or escaped). Needs Oracle reachable and fuel (3 cards with LED in hand, 6 otherwise: `model._breach_loop`). Executed by `competitive/breach.py` (loop executor, "breach_loop" memory) handed over from the turn plan (`test_turn_plan_hands_the_breach_loop_to_the_loop_executor`). Tests: `test_csi_bench.py::test_enlightened_tutor_for_breach_counts_the_loop_fuel_lion_s_eye_diamond_makes`, `test_breach_escapes_a_tutor_for_the_missing_partner`, `test_the_station_loop_escape_may_exile_the_other_loop_artifacts`. Scenarios: `bf-l1`, `bf-l2`, `bf-l3-et`, `bf-l6`, `escape-dt-l6`, `oc-l6-breach`, `pkg-l3-*` (b5 pass).

**BF5 breach_mill_opponents.** Oracle exiled/in play: Brain Freeze copies split across opponents (smallest library first) and our own library for fuel (`_mill_step`, `_freeze_target`; needed engine patch 0012). Model: `model._breach_loop` returns `won="breach_mill_opponents"`. Tests: `test_breach_loop_with_the_oracle_exiled_mills_the_opponents`, `test_mill_loop_runs_with_the_oracle_already_in_play`. Scenarios: `bf-l7-oracle-exiled` (b5 pass), `reclaim-l1-oracle`.

**BF6 breach_grinding_station.** Breach + Grinding Station + a 0-cost artifact (Lotus Petal, LED, Mox Opal, Chrome Mox): the artifact entering untaps Station, Station sacrifices it to mill us 3, Breach escapes it again; library empties; Oracle. `model._station_loop` / `station_loop_ready`; csi `_station_step`/`_station_prompt`. Tests: `test_breach_grinding_station_and_a_free_artifact_is_a_verified_win`, `test_the_station_loop_finishes_with_lions_eye_diamond_blue_and_spent_partners_as_fuel`, `test_station_loop_keeps_its_finish`, `tests/test_bluefarm_r5.py::test_b3_station_loop_lets_its_step_resolve_under_our_own_trigger`. Scenarios: `station-l1`, `station-l2-oracle-milled`, `station-l3-cast` (b5 pass). `data/cedh/lines.toml` still says "documented" for this line (stale; file is hash-frozen).

**BF7 breach_petal_brainfreeze.** Breach + Lotus Petal + Brain Freeze (Spellbook 1368-1414-4856). Petal escape ({0}) gives one mana; Freeze escape costs {1}{U}. `lines.toml` marks it "documented"; `bluefarm/lines.md` B2 says "partly: the Petal escape is in the model but not in the reference loop executor's scripts". `_breach_loop` requires LED+Freeze reachable, so a no-LED Petal loop is not recognised as a win. Gap: model + executor for the Petal variant (needs another mana source to pay {1}).

**BF8 Wheel loops (breach_led_wheel, tithe_breach_wheel).** Breach + LED + Wheel of Fortune refills the hand each loop (draw outcome, not a win); with Smothering Tithe each opponent draw makes a Treasure. Model: `fx=wheel` is a refill/dig and a Tithe treasure estimate. Scenario `wheel-l1` passes (single Wheel). The loop as a route (draw the deck, then win) is "documented" only.

**BF9 ad_nauseam.** Ad Nauseam draws until win pieces appear, life budget per Joe's rule (reveal while life > 10, down to 3 only while a win is likely); `model fx=ad_nauseam`, `specialist._ad_nauseam`. Tests `test_ad_nauseam_reveals_on_while_the_pieces_in_hand_cannot_win_this_turn`, `test_ad_nauseam_and_mox_opal_are_valued_as_they_play`, `test_b7_speculative_ad_nauseam_is_not_cast`. Scenarios `adn-l1`, `adn-l5` (pass b4). Probabilistic by nature (I-004: cast at p=0.14 in a goldfish game).

**BF10 necropotence.** Necropotence + enabler (Borne Upon a Wind, Valley Floodcaller, Final Fortune) at end step; `model fx=necro` as a dig, `planner` necro_hand/necro_life_floor. Tests `test_necropotence_is_sized_by_the_end_step_window`, `test_necropotence_counts_the_tutors_among_its_cards`, `test_necropotence_after_rain_of_filth_names_the_land_sacrifices_in_its_mana_plan`. Scenarios `necro-l1` pass, `necro-l5` fails about 64% (b5). Gap: no setup plan (I-044).

**BF11 beseech_bargain.** Beseech the Mirror bargained (sacrifice artifact/enchantment/token) -> free cast of an MV<=4 target (Oracle, Consultation, Pact). Tests `test_beseech_bargains_an_expendable_permanent_when_the_free_cast_wins`, `test_a_bargained_beseech_is_paid_with_the_rock_it_sacrifices`, `test_plan_beseech_free_cast_follows_the_plan_after_its_pick`. Scenarios `beseech-l1`, `beseech-l1-oracle` (pass b4).

**BF12 gifts / intuition packages.** Gifts Ungiven and Intuition choose piles proved against every opponent split (`model.pile_splits`); Breach packages. Tests `test_gifts_and_intuition_breach_packages_are_proved_against_every_split`, `test_an_opponent_bins_the_pile_cards_that_end_the_line`. Scenarios `oc-l3-gifts`, `oc-l3-intuition`, `pkg-l3-gifts2-breach`, `pkg-l3-gifts4`, `pkg-l3-intuition`. Gap: I-002 (Vampiric took Gifts while the plan named Oracle + Pact).

**BF13 final_fortune.** Extra turn then lose: allowed only with a proved win next turn (`model`/`planner` gating, `test_final_fortune_is_never_cast` in the legacy suite). Self-elimination seen (I-004). No dedicated scenario.

**BF14 combat / trigger finishers.** Kraum + Tymna combat, Orcish Bowmasters, Mayhem Devil (with Station/Culling/Rain of Filth sacrifices), Professional Face-Breaker. Only registry value in `csi/knowledge.py`. MISSING as routes.

**BF15 Mnemonic Betrayal.** `bluefarm/lines.md` B6 "not a line here"; held in goldfish (`csi/goldfish.py` list).

### Blue Farm resource engines (not counted)

| Engine | Where | Coverage |
|---|---|---|
| Rituals (Dark, Cabal, Rite of Flame, Culling the Weak), Rain of Filth land sacrifice | `model fx=ritual*`, `rain_of_filth` | unit tests in test_csi_bench; scenarios `oc-l5-ritual`, `bug-rain-of-filth`, `rain-l2-necro-one-sac` |
| Moxen / rocks (Chrome Mox imprint, Mox Diamond discard, Mox Opal metalcraft, Petal, Vault, Sol Ring, Signet, Fellwar Stone) | `model fx=mox_*`, `rock`, `petal` | scenarios `oc-l5-chrome|petal|vault`; Mana Vault untap rule `_vault_untap` |
| Tutors (Demonic, Vampiric, Imperial Seal, Diabolic Intent, Enlightened, Gamble, Intuition, Gifts, Beseech) | `model._tutor`, `planner._tutor_relevance` | many tests; I-002 / I-019 / I-021 open |
| Draw engines (Rhystic Study, Mystic Remora, Esper Sentinel, Faerie Mastermind, Kraum, Tymna) | registry only | idle in goldfish; valued in interactive |
| Treasure engines (Smothering Tithe, Gleaming Splendor, Lotho, Tataru) | `model` treasure estimate | `wheel-l1`; test `test_wheel_under_necropotence_exiles_the_hand_and_tithe_makes_treasures` |
| Sevinne's Reclamation (return Breach/Oracle partner) | `model fx=reclamation` | `reclaim-l1-oracle`, `reclaim-l2-flashback`, test `test_reclamation_returns_the_oracle_and_a_partner_answers_its_trigger` |

---

## 2. Kinnan, Bonder Prodigy

Pilot: CSI card model with the Kinnan engine helpers (`csi/kinnan.py`: `engine`, `check_win`, `amount`, `green_rock`), development planner (`csi/kinnan_dev.py`), loop executor `specialist._kinnan_step` (+ `_kinnan_dig`, `_kinnan_cushion`, `_kinnan_body`, `_kinnan_attacker_step`), cushion/tax (`csi/cushion.py`). The engine loop is run with an exact count to its outlet (never open-ended).

| ID | Route | Bucket | One-line gap |
|---|---|---|---|
| K1 | Kinnan + Basalt Monolith -> Thrasios draws the deck -> Finale | FULL | colourless only: needs {G}{G} source |
| K2 | Kinnan + Basalt Monolith -> Finale of Devastation (X >= 10) in hand | FULL | attackers/blockers arithmetic still produces losses (I-028 class) |
| K3 | Nyxbloom Ancient + Basalt Monolith | FULL | needs Nyxbloom (single copy) |
| K4 | Nyxbloom Ancient + Grim Monolith | FULL | same |
| K5 | Monolith assembly through artifact tutors (Fabricate, Trophy Mage, Reshape, Transmute Artifact, Tezzeret -X) | PARTIAL | Reshape/Transmute/Tezzeret have unit tests, no scenario |
| K6 | Thrasios assembly through creature tutors (GSZ, Chord, Nature's Rhythm, Invasion of Ikoria, Finale) | PARTIAL | GSZ scenario only (`fin-l4-gsz-thrasios`) |
| K7 | Colour conversion of the engine's colourless: Stonework Packbeast, Simic Signet, Springleaf Drum | PARTIAL | unit tests only; scenarios use lands for {G}{G} |
| K8 | Kinnan's own dig ({5}{G}{U}) as outlet | PARTIAL | needs colour; unit tests only |
| K9 | Hullbreaker Horror + Kinnan + two mana-positive rocks (backup engine) | RECOGNISED | `lines.toml` "documented"; implemented only on unmerged `wip/kinnan-routes` |
| K10 | Treasure Vault colour conversion | MISSING | unmerged branch only |
| K11 | Mirage Mirror (copy land/Basalt/Nyxbloom) | MISSING | rock token only |
| K12 | Clones of Nyxbloom Ancient / Basalt (Phyrexian Metamorph, Clever Impersonator, Mirrormade, Copy Enchantment) | MISSING | unmerged branch only |
| K13 | Extra untaps: Tezzeret +1, Dramatic Reversal, Seedborn Muse | MISSING | accelerators, not loops |

### Kinnan detail

**K1 Kinnan + Basalt -> Thrasios.** Pieces: Kinnan (add one extra mana of a type a nonland permanent produced), Basalt Monolith (`{T}: CCC`, `{3}: untap`), Thrasios ({4}: scry, land to battlefield or draw). Cycle: tap Basalt = 3 + 1 (Kinnan) = 4, untap costs 3: +1 colourless per cycle, unbounded but bounded in practice by the bridge interaction cap (500 per turn; `cushion.py`: 250 colourless target, X cap 500). Converts: Thrasios `{4}` draws until Finale of Devastation (needs `{G}{G}` from coloured sources, X >= 10) is cast with +X/+X and haste for the attack; the executor stops two cards above an empty library (`_kinnan_step` docstring) and keeps the kill's interaction budget. Recognised: `kinnan.engine` (`kinnan_basalt`), `kinnan.check_win` (`won="{lid}_thrasios"`). Planned: `kinnan_dev` rules 1-8. Executed: `specialist._kinnan_step` / `_kinnan_dig`. Tests: `tests/test_kinnan_drawall.py` (9), `tests/test_kinnan_exec2.py`, `tests/test_kinnan_finale_exec.py`, `tests/test_kinnan_r5.py`, `tests/test_gate_fixes_r07acc.py`, `tests/test_mana_cushion.py::test_cushion_target_budget_and_finale_x`, legacy `test_competitive.py::test_lab_kinnan_basalt_loops_for_thrasios`, `test_lab_kinnan_without_outlet_does_not_loop`, `test_lab_kinnan_basalt_blocked_by_collector_ouphe`, `test_loop_is_bounded`. Scenarios: `kb-l1-thrasios`, `drawall-tithe` (opposing Smothering Tithes), `fin-l4-gsz-thrasios`, negative `kb-l1-no-outlet` (win not forced). Gaps: engine yields colourless only (needs converters, K7); taxes (Tithe/Remora) answered via `cushion.tax_*`; Collector Ouphe blocks (`artifact_lock`).

**K2 Kinnan + Basalt -> Finale in hand.** X taken from the pool (min 10, up to 500), `{G}{G}` kept from lands so the dorks can attack, one hasty attacker per opponent (Finale's tutored creature counts). Executed `_kinnan_step`; tests `test_k1_finale_win_with_packbeast_is_run_by_csi_not_abandoned`, `test_k7_*`, `test_k10_bodies_before_finale`, `test_kinnan_finale_is_not_cast_into_blockers_it_cannot_pass`, `test_kinnan_cushion_stops_once_x_is_lethal_and_attackers_suffice`; scenarios `kb-l1-finale`, `kb-l2-cast-basalt`, `cushion-finale`.

**K3 / K4 Nyxbloom Ancient + Basalt / Grim.** Nyxbloom triples mana from any permanent tapped for mana; Basalt tap = 9 (+1 Kinnan untripled), untap {3}; Grim untap {4}. Recognised in `kinnan.engine` (`nyxbloom_basalt`, `nyxbloom_grim`); tests `test_csi_bench.py::test_kinnan_engines_are_proved_with_their_outlet`; scenarios `nb-l1-basalt`, `nb-l1-grim`. Note: Kinnan + Grim alone nets 0 ({4} untap for 3+1) and is deliberately not an engine.

**K5 Monolith assembly via tutors.** `kinnan_dev` rule 2/5: cast the monolith from hand, else Tezzeret -X, else the first offered artifact tutor; each search picks the nearest missing piece. Scenarios `kb-l3-fabricate`, `kb-l3-trophy`; unit tests `test_k5_tezzeret_minus_x_for_basalt_bf73`, `..._4db9`, `test_k6_reshape_finds_the_missing_monolith`. Gap: Transmute Artifact difference payment (I-009), refused Basalt cast not retried (I-011), tutor target not in library (I-010), Tezzeret ability prompt formats "not proven without a live game" (KINNAN-DEVELOPMENT).

**K6 Thrasios via creature tutors.** GSZ ({X}{G}), Chord ({X}{G}{G}{G}), Nature's Rhythm, Invasion of Ikoria (non-Human), Finale; `kinnan.CREATURE_TUTORS`, `kinnan_dev` rule 3. Scenario `fin-l4-gsz-thrasios`; other tutors have unit tests only (I-007: Chord retried when unpayable).

**K7 Colour conversion.** `kinnan.GREEN_ROCKS`: Packbeast ({2}: any colour, repeatable, no tap, no Kinnan trigger), Simic Signet ({1},{T}: GU +1), Springleaf Drum (tap an untapped creature). Tests `test_pool_filter_cost_reads_packbeast_and_signet`, `test_k1_finale_is_paid_through_packbeast_from_the_pool`, `test_k2_tapped_basalt_untap_is_paid_with_the_signet_filter`, `test_k9_packbeast_is_no_free_source`. No scenario.

**K8 Kinnan dig.** `{5}{G}{U}`: top five, non-Human creature onto battlefield; with Packbeast colour it can repeat and find Thrasios. `kinnan_dev` rule 4, `_kinnan_dig`; test `test_k8_kinnan_digs_for_the_outlet`. No scenario.

**K9 Hullbreaker backup engine.** Hullbreaker Horror (flash, uncounterable; whenever you cast a spell, bounce a spell or nonland permanent) with two mana-positive rocks (Mox Amber, Sol Ring, Mana Vault; Spellbook ids 513-5034--46, 513-2364--47, 513-3682): cast a rock, bounce another, recast. On this branch: only `lines.toml` entries ("documented"), `roles.py` `combo_piece lines=[hullbreaker_*]`, and a prompt-spam guard (`specialists.py` ~1458). Unmerged `wip/kinnan-routes` adds `csi/kinnan_routes.py` (`hull_plan`) with `tests/test_kinnan_routes.py` and `scenarios/kinnan/routes-hullbreaker.toml`; those are **not counted** here and their scenario results are not recorded in the repo docs.

**K10 Treasure Vault.** `{X}{X},{T}, sacrifice`: X Treasures (each two mana of one colour with Kinnan): one-shot unbounded-X colour converter. Role only on this branch.

**K11 Mirage Mirror.** `{2}`: becomes a copy of an artifact/creature/enchantment/land until end of turn. Only counted as a dork/rock token in `kinnan.py`.

**K12 Clones.** Phyrexian Metamorph, Clever Impersonator, Mirrormade, Copy Enchantment copying Nyxbloom Ancient lift Basalt's cycle (per the unmerged branch: net 7 -> 25 with Kinnan). Only `copy` role entries here.

**K13 Extra untaps.** Tezzeret +1 (untap two artifacts), Dramatic Reversal (untap all nonland), Seedborn Muse: finite accelerants; no code.

### Kinnan resource engines (not counted)

* Mana rocks/dorks/moxen modelled for payments (`kinnan.GREEN_ROCKS`, `green_rock`), Kinnan bonus mana `kinnan.amount`; Mox Amber needs a legendary creature.
* Draw engines Rhystic Study, Mystic Remora, Consecrated Sphinx, The One Ring, Faerie Mastermind, Wan Shi Tong: roles only; Prophet of Distortion / Mastermind vetoed as speculative digs while a step exists.
* Tax answers (Tithe/Remora/Rhystic) while a loop runs: `cushion.tax_answer`, tests `test_c145_*`, scenario `drawall-tithe`.

---

## 3. RogThras (Rograkh, Son of Rohgahh + Thrasios, Triton Hero)

Pilot: reference pilot + `csi/rogthras.py` (line table `data/csi/rogthras-lines.toml`, `simulate`, `next_step`, `develop`, `target_line`, `distances`), no CSI card model (`csi_model = 0`). Executor answers its own prompts (Snap, Witness, Oboro, Talon Gates, Squirrel Girl, Finale X, Thrasios scry).

| ID | Route | Bucket | One-line gap |
|---|---|---|---|
| R1 | Eternal Witness + Snap + Gaea's Cradle (+ blue land) | FULL | needs N >= 5 creatures to net mana |
| R2 | Oboro Breezecaller + Talon Gates of Madara + Gaea's Cradle | PARTIAL | no XMage scenario |
| R3 | Squirrel Girl + Enduring Vitality / Cryptolith Rite + Shang-Chi / Samut (doubling Squirrels) | PARTIAL | the doubling loop itself has no scenario |
| R4 | Squirrel Girl + Earthcraft + basic Forest | RECOGNISED | `steps = []`; needs bridge change (I-043) |
| R5 | Finale of Devastation X >= 10 haste alpha | FULL | I-028 payment class fixed on branch |
| R6 | Samut, Hazoret's Champion + Squirrel Girl army | FULL | Squirrels tapped for mana cannot attack |
| R7 | Thrasios draw-the-deck (with an unbounded engine) | FULL | honest "not a verified win" without a finisher in library |
| R8 | Chatterstorm storm finisher (Witness/Snap storm) | FULL | needs storm from the loop |
| R9 | Candelabra of Tawnos / Magus of the Candelabra untap Cradle | FULL | once per turn each (X = 1) |
| R10 | Other Cradle untappers: Formidable Speaker, Deserted Temple, Minamo, Cloud of Faeries | MISSING | Speaker used as a tutor only |
| R11 | Cost reducers on abilities (Training Grounds, Biomancer's Familiar) for Thrasios / Squirrel Girl / Oboro | RECOGNISED | counted for Oboro's cost only |
| R12 | Copy routes (Mockingbird, Phantasmal Image, Flesh Duplicate onto Eternal Witness etc.) | MISSING | role only |
| R13 | Marwyn land recursion (re-buy Talon Gates / sacrificed lands) | MISSING | no code reference |

### RogThras detail

**R1 witness_snap_cradle.** Pieces: Eternal Witness (ETB: return a card from graveyard to hand), Snap ({1}{U}: bounce a creature, untap two lands), Gaea's Cradle, a blue-producing land. Iteration: tap Cradle (N green), U from the blue land, cast Snap on Witness untapping Cradle + the blue land, recast Witness ({1}{G}{G}) to return Snap. Net N - 4 green per iteration (N >= 5 for net positive), storm +2. Converts: with the mana, Finale (R5) / Squirrel army (R6) / Thrasios dig (R7) / Chatterstorm (R8). Recognised: `rogthras-lines.toml`, `rogthras.engines`. Planned: `target_line`, `distances`, `develop`. Executed: `rogthras.engine_step` / `next_step` (Snap payment `snap_payment`, taps Cradle first). Tests: `tests/test_rogthras_lines.py` (`test_0706_witness_snap_cradle_takes_the_first_loop_step...`, `test_snap_and_witness_prompts_follow_the_plan_not_the_reference`, `test_simulation_counts_witness_net_mana_as_creatures_minus_four`), `tests/test_rogthras_routes.py` (`test_snap_taps_gaeas_cradle_first`, ...). Scenarios: `cushion-finale-witness` (won in line bench rog-routes-3 per ROGTHRAS-LINES.md), `drawall-witness-magus`, `chatterstorm-finale-blockers`. Gaps: planner flips lines (I-001); Snap vetoed in goldfish as an interaction card except as a line step.

**R2 oboro_talon_cradle.** Oboro `{2}`, return a land to hand: untap target land; Talon Gates `{T}: C`, replay from hand via land drop or `{4}`. Net N - 5 (N - 4 with a cost reducer). Recognised/planned/executed in `rogthras.py` (`engine_step`, `untap_step`); tests `test_7ee3_oboro_returns_talon_gates_and_untaps_cradle`, `test_r1_oboro_taps_talon_gates_for_its_colourless_before_returning_it`, `test_r1_oboro_taps_an_untapped_cradle_rather_than_wasting_the_untap`, `test_talon_gates_does_not_phase_out_our_dig_outlet`. **No dedicated XMage scenario** (`commit-squirrel-dff9` has Oboro as set dressing only).

**R3 Squirrel doubling.** `{1}{G}{G}{G}`: create X Squirrels (X = Squirrels you control). With Enduring Vitality / Cryptolith Rite every Squirrel taps for any colour and Shang-Chi (or Samut) gives haste, so S Squirrels pay S mana: net S - 4, S doubles. Executed: `rogthras.squirrel_step`, `squirrel_runs`, `army_unpayable`, `doublings_for`; tests `tests/test_rogthras_squirrel.py` (7), `test_a8d6_squirrel_girl_doubles_for_the_hasty_army_instead_of_rhystic_study`, `test_t2_green_suns_zenith_is_paid_and_announced_at_squirrel_girls_mana_value`. Scenarios: `untap-candelabra-army` (Samut + Candelabra army, mana from Cradle and Birds; not the Vitality/Rite doubling loop), `commit-squirrel-dff9` (setup/commitment only; passes on old and new planner). Gap: the pure mana-doubling loop is only exercised by unit tests; F-120 replay pending (R-004).

**R4 squirrel_earthcraft.** Earthcraft (tap an untapped creature: untap a basic land) with a basic Forest: each Squirrel untaps the Forest. In the table but `steps = []`: "not executable through the bridge" (basic land taps are not offered at priority; one Forest tap per payment). `tests/test_rogthras_routes.py::test_squirrel_earthcraft_stays_out_of_the_planner` pins the exclusion. Needs a bridge change (I-043).

**R5 finale_haste / R6 samut_squirrel_army / R7 thrasios_dig / R8 chatterstorm.** Finishers fed by R1-R3. Executed in `rogthras._kill_plan`, `draw_deck`, `finale_payment`, `chatter_step`; tests `tests/test_rogthras_routes.py` (28: `test_13f8_*`, `test_the_dig_*`, `test_chatterstorm_*`, `test_finale_with_zero_iterations_runs_the_engine_when_unpayable`, ...), `test_mana_cushion.py::test_rog_finale_x_from_a_large_pool_and_the_cushion_with_a_running_loop`. Scenarios: `cushion-finale-witness`, `drawall-witness-magus`, `chatterstorm-finale-blockers`, `untap-candelabra-army` (all four won on own turn 1 in the rog-routes-3 bench; two digs ended "no progress" and the kill fallback won).

**R9 Candelabra / Magus.** `{X},{T}: untap X lands`: untaps Gaea's Cradle once per turn each (N - 1 net). `rogthras.untappers`, `untap_step`, `untap_bonus`; tests `test_magus_untaps_cradle_in_the_mana_count_and_the_oboro_estimate`, `test_candelabra_under_collector_ouphe_is_not_counted`, `test_candelabra_pays_the_second_squirrel_girl_activation_for_the_army`; scenarios `untap-candelabra-army`, `drawall-witness-magus`.

**R10 / R11 / R12 / R13.** See table. Formidable Speaker (`{1},{T}: untap another permanent`), Deserted Temple (`{1},{T}: untap target land`), Minamo (`{U},{T}: untap target legendary permanent`), Cloud of Faeries (ETB untap two lands) are one-shot Cradle accelerants with no plan (`roles.py` / tutor use only). Training Grounds / Biomancer's Familiar make Thrasios `{2}`, Squirrel Girl `{1}{G}`..., Oboro `{1}`: only Oboro's cost reads them (`rogthras.REDUCERS`). Copy creatures and Marwyn: no code.

### RogThras resource engines (not counted)

* Tutors for line pieces (`rogthras-lines.toml [tutors]`: GSZ, Chord, Finale, Nature's Rhythm, Invasion, Formidable Speaker, Pia, Spellseeker, Gamble, Crop Rotation, Sylvan Scrying) with X announced at the piece's mana value; tests `test_x_tutor_casts_carry_an_explicit_payment_and_a_payable_x`, `tests/test_rogthras_lines_4.py` (line commitment).
* Mana: Springleaf Drum, Mox Amber, Elvish Spirit Guide, Birds, Delighted Halfling, Badgermole Cub, Rograkh free body; draw engines Rhystic Study / Mystic Remora (idle).

---

## 4. Sisay, Weatherlight Captain

Pilot: reference pilot + `competitive/sisay.py` (fetch order, original engine) + `csi/sisay_dev.py` (fetch-plan search), `csi/sisay_convert.py` (Derevi + Emiel blink loop -> Mount Doom kill), `csi/sisay_loops.py` (Ioreth / Marvin / Tyvar / Relic / Emiel steps that build a Derevi + Emiel board this turn); no CSI card model (`csi_model = 0`). **The goal state of both planners is "Derevi and Emiel on the battlefield with a source on which `sisay_convert.simulate` kills"** (`sisay_loops.plan`: `s.d == "bf" and s.e == "bf"`). A loop that kills without Derevi + Emiel is not a goal.

| ID | Route | Bucket | One-line gap |
|---|---|---|---|
| S1 | Derevi + Emiel + Gaea's Cradle (N >= 4 creatures) -> Mount Doom | PARTIAL | no XMage scenario |
| S2 | Derevi + Emiel + Bloom Tender (>= 4 colours) -> Mount Doom | PARTIAL | no XMage scenario |
| S3 | Derevi + Emiel + Selvala (X mana) -> Mount Doom | FULL | none recorded |
| S4 | Marvin + Ioreth untaps (+ Selvala / dorks / Relic) building the Derevi + Emiel board -> Mount Doom | FULL (narrow) | requires Derevi + Emiel reachable this turn |
| S5 | Selvala + Emiel (+ haste source: Tyvar / Samut / Shang-Chi) without Derevi | PARTIAL | only a path to fetching Derevi, not a standalone loop |
| S6 | Relic of Legends + legend untappers (Ioreth / Marvin / Tyvar) | PARTIAL | unit-tested only |
| S7 | Direct Marvin + Ioreth infinite untap pinging Mount Doom without Derevi / Emiel | RECOGNISED | `lines.toml` "documented"; planner goal excludes it |
| S8 | Kinnan (+1 per nonland tap) and Treasure doubling as a mana source | MISSING | Kinnan = generic unit in `sisay_dev` only |
| S9 | Mount Doom finisher (`{1}{B}{R},{T}`: 1 damage to each opponent per untap) | FULL | single finisher; no fallback if Doom is gone |
| S10 | Derevi + Emiel + Mana Vault (blinks only, no mana) | RECOGNISED | documented, not a win |
| S11 | Emiel's +1/+1 counters (pay {G/W}) as a combat finisher (huge flying Derevi / Selvala X growth) | MISSING | executor declines the counter |
| S12 | Alternate finishers if Doom is exiled/milled (Deathrite Shaman drain, combat) | MISSING | `doom_gone` abandons |
| S13 | Copy routes: Mockingbird as a second Derevi, Marvin copying Sisay's search | MISSING | role only |
| S14 | Teferi, Who Slows the Sunset +1 / Gran-Gran loot loops / other untap sources | MISSING | no code |

### Sisay detail

**S1 Derevi + Emiel + Gaea's Cradle.** Derevi (flying; ETB / combat damage: tap or untap target permanent), Emiel (`{3}`: exile another target creature you control, return it), Cradle (`{T}`: G per creature). Cycle: tap Cradle for N, pay `{3}` to blink Derevi, Derevi's ETB untaps Cradle: net N - 3 per blink (N >= 4); pings with Mount Doom `{1}{B}{R}` need colours (`_untap_target` re-aims Derevi's untap at Doom or a colour source; blink cost paid in the engine's order colourless/black/blue/green/red). Recognised: Spellbook 2404-2608-4499, `lines.toml derevi_emiel_cradle` ("assembly"). Planned: `sisay_dev` (fetch Cradle first when next turn's colours demand it; `test_plan_on_6265_fetches_cradle_before_emiel_because_of_next_turns_colours`). Executed: `sisay_convert.simulate` (kind `cradle`; budget COST blink 11, ping 5, fetch 8 decisions). Tests: `tests/test_sisay_loop_convert.py` (`test_29ce_running_loop_fetches_mount_doom_and_keeps_answering_the_untap`, `test_c617_last_cycle_untaps_mount_doom_instead_of_a_land`, `test_r2_a8d6_sisay_finds_gaeas_cradle_when_no_source_nets_mana`, `test_kill_count_pings_until_every_opponent_is_dead_or_abandons_with_a_reason`), legacy `test_competitive.py::test_sisay_engine_*`. **XMage scenario: none** for Cradle; seen only in training games (tr-r01 game 29ce; recorded in the sisay_convert docstring). Gaps: Cradle at N < 4 handled by creature-first fetch; Cradle's N counted on the planned board (sisay_dev).

**S2 Derevi + Emiel + Bloom Tender.** Bloom Tender (`Vivid: {T}`: one mana per colour among permanents you control) makes up to five; needs >= 4 colours to net positive after `{3}` (Spellbook 2608-4499-5168). Black never survives its own blink (the engine pays in colourless, black, blue, green, red order), so the plan tops up from the pool. Recognised/executed in `sisay_convert` (kind `bloom`, `_bloom_colours`); tests `test_r2_0706_bloom_tender_makes_the_colours_of_permanents_not_their_identity`, `test_r2_0706_fresh_bloom_tender_under_shang_chi_is_usable`, `test_r2_a8f1_search_payment_answers_the_colour_prompts_from_the_plan`, legacy `test_sisay_engine_taps_bloom_then_blinks_derevi_to_untap_it`, `test_sisay_engine_untaps_bloom_tender_when_the_pool_lacks_red`. Not Sisay-fetchable (not legendary): found by Chord / Eladamri's Call / Demonic Tutor / GSZ. **No XMage scenario.**

**S3 Derevi + Emiel + Selvala.** Selvala (`{G},{T}`: X mana in any combination, X = greatest power among your creatures): blink nets X - 4 per cycle (the `{G}` to activate plus `{3}`); the executor answers the "Distribute mana among colors" split (`selvala_amounts`: first the colours the next steps need, G for her next activation, B/R for pings, three black eaten by the blink). Spellbook 527-2608-4499. Executed: `sisay_convert` kind `selvala`. Tests: `tests/test_sisay_selvala.py` (10), `tests/test_mana_cushion.py::test_sisay_builds_the_cushion_before_the_first_ping_then_kills`, `tests/test_lethal_hold_split.py::test_a_running_sisay_loop_that_kills_is_not_held`. Scenarios: `selvala-l1` (won: 36 blinks, 14 pings, REGRESSION-REGISTER R-001), `selvala-l1-five` (won own turn 1, R-003), `cushion-doom` (exists; result not recorded in repo docs).

**S4 Marvin + Ioreth (+ Selvala / Relic / dorks).** Ioreth: `{T}`: untap another target permanent / `{T}`: untap two other legendary creatures; Marvin (artifact creature) has all activated abilities of your creatures with other names (Ioreth's untaps, Selvala's X, dork mana). `sisay_loops.plan` searches the untaps (Ioreth/Marvin singles and doubles, Tyvar +1, Marvin's priority mana, Sisay's search paid from pool and one-mana sources, Emiel cast, Emiel blinking a tapped creature) to reach a Derevi + Emiel board on which `sisay_convert.simulate` kills within the interaction budget. Origin: owner's human game 5 (seq 1037-1041). Spellbook 1432-5963. Tests: `tests/test_sisay_untap_loops.py` (10: `test_g5_1041_finds_the_marvin_ioreth_selvala_loop_and_starts_it`, `test_g5_marvin_prompts_are_answered_for_the_planned_ability_and_colour`, `test_g5_ioreth_untaps_selvala_and_our_marvin_by_id`, `test_g5_search_finds_derevi_and_derevi_untaps_the_planned_permanent`, `test_g5_1037_search_fetches_the_legend_that_completes_a_loop_this_turn`, ...). Scenario `marvin-ioreth-selvala` (b683321: "line bench sisloop1-4: marvin-ioreth-selvala passes"). Bucket FULL but narrow: the plan stops at "Derevi + Emiel out"; Marvin copying Selvala's X is "unproven in the engine" beyond that scenario (sisay_loops docstring).

**S5 Selvala + Emiel (+ haste), no Derevi.** Emiel blinking tapped Selvala returns her untapped (Selvala + Emiel + Tyvar/Samut/Shang-Chi is a mana loop without Derevi when X >= 5; Spellbook 527-4499-4927). `sisay_loops.moves` includes "Emiel blinking a tapped creature" but only as a step toward the Derevi + Emiel goal (`test_selvala_emiel_tyvar_without_derevi_blinks_selvala_then_finds_derevi`). A standalone Selvala + Emiel loop that pings Mount Doom directly is not planned. No scenario.

**S6 Relic of Legends.** `Tap an untapped legendary creature you control: add one mana of any colour` (and `{T}`: any colour): with Ioreth/Marvin untapping two legends per activation it is any-colour mana per untap. `sisay_loops.Producer` models it as a mana source inside the search (`test_relic_of_legends_pays_the_producers_green_by_tapping_an_idle_legend`, `test_relic_of_legends_counts_in_development_units`). No scenario; no standalone infinite-mana plan.

**S7 Direct Marvin + Ioreth untap loop.** `lines.toml marvin_ioreth` ("documented"): infinite untaps of legendary creatures (Ioreth untaps Marvin, Marvin's copy untaps Ioreth) give infinite mana from a legendary mana creature or Relic, and could untap Mount Doom for pings or Sisay for searches without ever fetching Derevi/Emiel. The planner's goal requires Derevi + Emiel (above), so this shortcut is not executed.

**S8 Kinnan in Sisay's list.** Kinnan (MV2 legend) is a Sisay fetch, adds one extra mana per nonland tap; `sisay_dev._kinnan` counts a generic unit per nonland tap; `sisay_convert`/`sisay_loops` ignore it; no Treasure doubling logic (Lotho, Magda, Ragavan, Smothering Tithe make Treasures). Not an infinite engine by itself; a speed lever (Kinnan + Selvala X + 1, Treasures worth 2). MISSING.

**S9 Mount Doom.** Legendary land (catalogue): `{T}`, pay 1 life: B or R; `{1}{B}{R}`, `{T}`: 1 damage to each opponent; `{5}{B}{R}` sacrifice wrath. Fetched by Sisay (MV0). Executed in `sisay_convert` (`simulate`: ping when `{1}{B}{R}` payable and the loop can continue; damage counted against every living opponent; life floor 12 for our own pain mana). Scenarios `cushion-doom`, `selvala-l1`, `selvala-l1-five`. Tests include `test_kill_count_pings_until_every_opponent_is_dead_or_abandons_with_a_reason`, `test_ping_payment_never_taps_selvala_and_keeps_her_green`, `test_mount_doom_is_the_land_drop`. Gap: auto_tap payment of a ping (I-027 in progress on `wip/mana-cushion`).

**S10 Derevi + Emiel + Mana Vault.** Infinite blinks (enter/leave triggers) but no net mana: documented, not a win.

**S11 Emiel's counter trigger.** "Whenever another creature enters, you may pay {G/W}: put a +1/+1 counter" fires on every blink; the executor answers "no" (`TRIGGER_ANSWERS`). With unbounded mana this makes Derevi (flying) or Selvala (X = greatest power) arbitrarily large for a combat win or larger Selvala mana. MISSING as a route.

**S12 Alternate finishers.** If Mount Doom is exiled/in graveyard (`doom_gone`), `sisay_convert` abandons. Deathrite Shaman's drain (needs instants/sorceries in graveyards) and combat are unplanned.

**S13 / S14.** See table.

### Sisay resource engines (not counted)

* Sisay's search ladder (`sisay_dev`): power = 2 + colours among other legendary permanents; MV < power; planner finds the shortest fetch plan (horizon four turns, 6000 nodes); one search planned per turn (I-017); Agatha's Soul Cauldron pays any colour for creature abilities (payment rule modelled, not a development step). Tests `tests/test_sisay_development.py` (17), `test_sisay_development_r4.py` (14), `test_sisay_search_payment.py` (5). Scenario `search-cauldron-pay` (position check, not a route).
* Tutors for loop pieces: Demonic / Worldly Tutor / Eladamri's Call planned in `sisay_dev` (behaviour 3); Chord of Calling / GSZ not planned as X tutors.
* Mana: dorks (Birds, Hierarchs, Pilgrim, Deathrite), Cryptolith Rite / Enduring Vitality granted mana (read by `sisay_convert`), Lotho/Magda/Tithe Treasures (generic units), Mox Amber.

---

## Cross-deck gaps relevant to routes (inventory)

1. Scenario evidence is uneven: Blue Farm has 52 scenario files with a recorded bench table (b5: 40 of 42 run); Kinnan 11, RogThras 5 and Sisay 5 with results only in prose. No XMage scenario exists for Derevi + Emiel + Cradle, Derevi + Emiel + Bloom Tender, Oboro + Talon Gates, the Squirrel Vitality/Rite doubling loop, Kinnan colour conversion, Reshape/Transmute/Tezzeret.
2. Each deck's executor assumes its own sub-set of "converters" (Kinnan: Packbeast/Signet/Drum; RogThras: Cradle/blue land; Sisay: Cauldron). There is no shared "flexible mana of N" operation (see MODULE-CATALOGUE).
3. Every route ends in one of three finishers (Finale alpha, Mount Doom pings, Oracle); no alternate finisher exists if that one card is gone.
