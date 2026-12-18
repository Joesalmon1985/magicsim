# Findings register: known mistakes of the four cEDH pilots

Seeded on 18 Dec 2026 from the pod round 4 loss reviews (build `fcf679c`), the fixes up to `7bfa974`, Joe's human
games and the hand-over's open bugs. Standing instructions: `PROGRAMME.md`.

## How to use this file

- One row per ROOT CAUSE, never per game. A new loss with a known cause adds evidence to that row. Open a new row
  only when no existing cause fits. Search by card name and by part before writing.
- Evidence uses the source's own ids and rows. Game ids are as the review wrote them (`g47`, or the full id where the
  review gave one). Rows are 0-based lines of `decisions/seatN.jsonl`. "R" is the pilot's own round.
- Label: proven / plausible / speculative, as the reviewer gave it. "unlabelled" means the source gave none.
- Status: `fixed in <commit>` (with the test name where the commit shows one), `open`, `watch list` (not enough
  evidence for a rule), `rejected` (with reason). Round 4 findings come from reviews that traced only some games;
  most digest-level rows are weak.

## 1. Card specialist

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-001 | Necropotence is activated past the hand cap and its veto floor (life 10, "never suicidal") is too low, so cleanup discards key cards after large life payments | BlueFarm | g10 R5 (8 cards discarded); g14 R3 (11 activations, life 25 to 8); g29 R2-3 (life 40 to 15 by R4); g21; g38 R5 | proven (g10, g14, g29); plausible (g21, g38) | open | Stop near 7 cards in hand, or keep life above about 20 against three opponents |
| F-002 | The sacrifice valuer scores the pilot's own engine lands (Gaea's Cradle, Mount Doom) as lowest value, and the sacrifice is optional | Sisay | g13 (`20261217-223101-g13-9467`) seat 3, rows 780 and 816, copying a Chain of Vapor | proven | open | Decline the optional sacrifice, or never sacrifice a line piece |
| F-003 | The Sisay fetch branch does not check that Mount Doom is still in the library, so it activates "find nothing" 13+ times a turn and burns the 3000-decision cap | Sisay | g13 rows 1113-1141 onward, R10-13 | unlabelled (follows the proven F-002) | open | Check the target zone before the fetch |
| F-004 | The card-name chooser ignores the active verified plan (Demonic Consultation named a card still in the library) | BlueFarm | g19 R3 seat 2 row 83 (library 82 to 53, win lost) | proven | fixed in b6368cf (`test_a_planned_consultation_names_a_card_out_of_the_library`) | |
| F-005 | A stolen or alternative-zone Demonic Consultation is cast with no Oracle line, and names a card not in the library, exiling the whole library | RogThras | g22 seat 1 row 136 (named Thrasios from the command zone; lost at game turn 33) | proven | fixed in b6368cf (`test_a_consultation_with_no_oracle_trigger_names_a_card_in_the_library`). The review's own fix (never cast it outside an Oracle line, Tainted Pact by extension) was not adopted | Consider the review's stricter guard |

## 2. Win planner

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-006 | A "verified win" label is accepted at low success (Ad Nauseam at p=0.15, model risk 0.85), costing life and the hand | BlueFarm | g44 R5 rows 217-229 (life 32 to about 10, then cleanup discarded Force of Will, Pact and others) | plausible | open | A success threshold for the label; wait for a finisher in hand |
| F-007 | The Derevi + Emiel + Selvala line reads "ready" but nothing executes it: `engine_sources` in `sisay.py` knows only Bloom Tender and Gaea's Cradle | Sisay | g03 R8, g14 R6-7, g26 R7-9, g36 R5-6 row 345; also seen in g04, g15, g18, g46; g35, g37, g38 engine ran briefly and stopped (not traced) | plausible | open | Simulate first: net Selvala mana is X-4 a loop, so it needs big creatures or Joe's haste version. Do not trust a fix before that |
| F-008 | The RogThras combo lines are assembly-only: no loop executor (Witness + Snap + Cradle, Oboro + Talon + Cradle, Squirrel Girl + Earthcraft). Squirrel Girl activations are also throttled | RogThras | g21-4599 seat 2 rows 612-673 (plan `oboro_talon_cradle` at `ready`, row 673); g47 R11 rows 958-996 | plausible | open | Loop executor for assembled lines, or confirm they cannot finish |
| F-009 | Loop verification ignores incidental life loss, and the dig continues (Thrasios draws under Orcish Bowmasters) | Kinnan | g13 R5-6 (about 30 draws, life 29 to 3, Finale found at 3 life) | proven | open | Count per-draw life loss and stop the dig; kill the Bowmasters first |
| F-010 | The mana plan counts artifact mana locked by an opposing Collector Ouphe, so payments fail and a wrong sequence follows | BlueFarm | g18 R6 rows 177-215; Kinnan g01 and g18 show the same Ouphe lock (digest-level) | proven (BlueFarm g18) | open | Exclude locked sources from the plan |
| F-011 | The attack planner takes one lethal opponent as the win, and does not compare attacker count with opponent count and life | Kinnan | g03 R8 rows 390-398 (6 attackers all sent at BlueFarm, RogThras at 8 and Sisay at 23 survived); g48 R6 rows 564-575 (Finale X=37 killed 2 of 3) | plausible | open | Require the attack to kill every opponent still alive. The g48 build already has a `split_attack` mode, so check it covers g03 |

## 3. Win executioner

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-012 | The mana plan pays the verified plan's first spell without reserving the colour for its last step | BlueFarm | g24 R6 rows 163-169 (flashback paid with every black source; Consultation uncastable) | proven | fixed in 9e4e224 for a plan's flashback (`test_a_planned_flashback_is_paid_the_way_the_plan_paid_it`) | Check other multi-step plans |
| F-013 | An irreversible Demonic Consultation is cast when Thassa's Oracle is not castable or protected | BlueFarm | g18 R6 row 202 (Oracle not in the legal list, Sisay's Silence, library exiled, decked at turn 25) | proven | open | Do not commit unless the Oracle is castable and covered |
| F-014 | Gamble is cast before Underworld Breach, so its random discard hits the key card | BlueFarm | g10 R6 rows 265-285 (Breach legal at row 265) | proven legality, outcome uncertain | open | Order: Breach first, or Vampiric Tutor to fetch |
| F-015 | An all-in line starts with opposing mana open and no protection (Final Fortune vetoed at row 61, allowed at row 69) | BlueFarm | g35 R3 rows 61, 69 (Sisay's Silence stopped Tainted Pact, lost at the end step) | plausible | open | Wait a turn or hold a counter |
| F-016 | A Breach / LED / Brain Freeze loop is paused or dropped mid-way, with the library part-emptied and no finish | BlueFarm | g26 R8 rows 480-584 (library 57 to 45, Oracle in hand); g46 R6 rows 212-244 (library 78 to 59, then pass; R7 "step not offered: crack LED") | plausible (not traced to the engine reason in g46) | open | A started loop is committed: finish it or do not begin |
| F-017 | A verified plan is dropped for a stack object that cannot stop it (Selvala, Faerie Mastermind, Rhystic Study, Mystic Remora, Imperial Seal, Mindbreak Trap) | BlueFarm, Kinnan | BlueFarm g26 R8 row 484, g31, g35, g38 R7, g39 R8, g41 R9; Kinnan g11, g13 (abandoned the Nyxbloom line on a Remora trigger), g43 R8 (completed anyway via Tezzeret) | plausible | open | Re-plan after an opposing spell only if it can stop a step. Draw triggers are not interaction |
| F-018 | Mana or paid activations tap the attackers before a lethal attack (about 36 Talon Gates activations with 32 untapped Squirrels against Sisay at 7) | RogThras | g47-9bf7 seat 0 R12 rows 1049-1149; g15-6c75 R11 rows 1444-1604 (63 Squirrels, 29 tapped, plausible) | proven (g47); plausible (g15) | fixed in b1b7c71 (`test_a_lethal_attack_is_not_tapped_for_mana_before_combat`); 72f63b3 made the hold need an attack that kills every opponent still alive. g15 is not shown covered | Check g15's pattern against the hold |
| F-019 | A running Derevi + Emiel loop does not cast Sisay from the command zone though the pool covers her | Sisay | g15 rows 552-1039 (pool 88, "Cast Sisay" offered at row 1039); g18 rounds 7-10 (pool 45 R, offered at R10); g21 R6 rows 259-743 (not offered) | proven | fixed in 72f63b3 (`test_a_running_sisay_engine_casts_sisay_from_the_command_zone`; the commit names g15 and g18) | g21 is not named by the commit |
| F-020 | The Sisay loop floats mana and ends the turn without converting: untap targets stay on the source (Cradle), the colours for the five-colour Mount Doom fetch are not sourced, and `loop_guard` ends the turn with the pool unspent | Sisay | g04 R6 rows 231-687 (pool 111 G, fetch not payable at row 687); g13 earlier; g46 R9 rows 839-1326 (seq 4701: passed with five pings left) | proven (the stop); plausible (full conversion) | open | Aim Derevi's untap at colour sources, keep pinging past 45 blinks when each ping counts, spend the pool past the progress cap |

## 4. Protect

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-021 | Two of our answers take the same opposing counter (both aimed at one Pact of Negation) | Kinnan | g11 R8 rows about 311-318, engine seq 2048-2142 | proven | fixed in b6368cf (`test_a_second_counter_takes_the_counter_the_first_does_not_cover`) | |
| F-022 | The checker flagged "our win countered with a counter castable" and the reviews could not confirm it | Sisay, Kinnan | Sisay g26 (not reproduced); Kinnan g48 (the review found an attacker-count problem instead, see F-011) | unlabelled | watch list | Re-test on a fresh case |
| F-023 | The rationale at row 311 reads "stop a win: Kinnan's Basalt Monolith completes kinnan_basalt", which suggests the disrupt specialist sees our own piece as an opponent win piece | Kinnan | g11 row 311 | speculative (the engine log shows no harm) | watch list | Check the attribution code |

## 5. Disrupt

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-024 | The stack specialist gives no danger to tutor-to-battlefield spells, so free counters are declined on Finale of Devastation | RogThras | g21 row 720 (Commandeer, Fierce Guardianship, Pact all declined); g07 row 309 (Force of Negation declined). Both Finales fetched Nyxbloom Ancient | proven | open | Add a danger entry for tutors that find the final piece |
| F-025 | The same blind spot for Gifts Ungiven (piles held Consultation, Oracle, Tainted Pact, LED) | RogThras | g11 R8 row 371 (Commandeer); g25 R3 row 51 (Force of Negation) | plausible | open | As F-024 |
| F-026 | Mana-engine enablers are not valued as win pieces: Cryptolith Rite resolves with an answer held, and the threat model does not see "Sisay + a five-colour enabler" | Kinnan (and Joe's games) | Kinnan g23 R4 (Force of Will offered, "conserve"); g24 R7 (Pact held all game); g44 R4-6; Joe's game 4 (Kinnan held Pact through Joe's Rite), game 5 repeated it | plausible | watch list (cannot be replayed from a human game) | Value Rite-type enablers by what they enable |
| F-027 | A free counter is spent on a low-value piece (a mana rock or a one-drop tax piece), so none is left for the combo turn | Sisay, Kinnan, RogThras | Sisay g25 R4 (Fierce Guardianship on Basalt Monolith; BlueFarm won next turn); Sisay g01; Joe's game 3 (Mental Misstep on Esper Sentinel, row 30); RogThras g29, g40, g25 | plausible (g25); speculative (rest) | watch list | Reserve for real threats |
| F-028 | An opposing Voice of Victory, Grand Abolisher, Myrel or Dosan leaves no window on their turn | all four | Six of nine AI losses to Joe ended under Voice. Round 4: Sisay g06, g16, g27; RogThras g11 | proven (Joe's games) | fixed by the shield-threat change (REPORT.md; commit not given) | Measure whether it bounces the shield in time |
| F-029 | An opponent's Intuition was answered with the card best for the pilot, not the least dangerous | Sisay | Joe's game 2 (Voice of Victory chosen from three) | proven | fixed (REPORT.md; commit and test name not given) | |
| F-030 | An answer was chosen with no mana plan (auto-pay stranded the last {U}); "Sacrifice a creature or {N}?" declined though {N} could not be paid | Sisay, RogThras | Joe's game 3: Sisay rows 168, 247, 281; RogThras rows 253, 293 | proven | fixed in a9a7f39 (replay tests from the seats' records; names not given) | |

## 6. Conserve

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-031 | Counters are kept for a "better target" that never comes while engine pieces and win pieces resolve | Kinnan, BlueFarm | Kinnan g19, g20, g23, g24, g37, g44, g27 (about nine, mostly digest-level); BlueFarm g02, g08, g03 (Force of Will, Force of Negation, Flusterstorm held to "protect oracle_consultation") | plausible (Kinnan g23, g24, g44); speculative (rest) | open | Spend a held counter when a known engine enabler or tutor resolves |
| F-032 | The pilot taps out on its own turn with a counter in hand, then cannot cast it against a known combo opponent | RogThras, Kinnan, Sisay | RogThras g04 R6 rows 375-393, g06 R6 row 233, g42 R2 rows 44-46 and row 58; Kinnan g04; Sisay g30, g05 | plausible (RogThras); speculative (rest) | open | Keep one blue source up on the turn before BlueFarm's |
| F-033 | The Rhystic / Remora tax rule ("cannot pay the {4} tax; a low-value spell just feeds them") blocks development for many rounds | Kinnan | g47 R4-8 and R10; g46, g18, g12, g14, g26, g28 (digest-level) | plausible (g47, g18); speculative (rest) | open | Cap how long tax logic may idle the pilot |
| F-034 | Optional upkeep payments (Remora, Mana Vault) are answered before our Pact of Negation's lose-the-game upkeep | Sisay | g43-dbd5 seat 1 R8 rows 458, 460, 463; engine events 2644-2675 | proven | fixed in b6368cf (`test_optional_upkeep_payments_wait_for_pact_of_negation`) | |

## 7. develop_mana and 8. develop_cards

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-035 | A land-short pilot tutors for a ritual (Demonic Tutor for Cabal Ritual at p=0.38) instead of a land or Consultation | BlueFarm | g34 R3-5, R5 | plausible | open | Weigh mana development in the tutor target |
| F-036 | Rain of Filth's land-sacrifice mana is offered by XMage but the mana plan cannot name a sacrifice and auto-pay only taps | BlueFarm | HANDOVER "Open bugs" (b544ec2 reverted in 7185b5a; cost 11 plans) | unlabelled | open | Mana-plan support for sacrifice abilities |
| F-037 | Tutors and ramp sit uncast while mana goes to recasting the commander and small creatures | RogThras, Sisay, Kinnan | RogThras g28 R2-8 (Sylvan Scrying, GSZ, Chord of Calling; colours may have limited GSZ and Chord); Sisay g07 (Eladamri's Call, Chord R2-7), g16; Kinnan g18 | plausible weak (RogThras g28); speculative (rest) | open | Tutor priority in develop_cards |
| F-038 | Main-phase spare-mana sinks (Thrasios draws, 20+ spells) use the army's creature mana before combat | RogThras | g15-6c75 rows 1444-1604; g47 rows 1144-1146. The Talon Gates rationale was "[conserve] land" | plausible | partly covered by F-018, which only fires when an attack is lethal | Reserve creature mana for combat |

## 9. Selector and 10. Mulligan

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-039 | The conserve and develop weights are untuned: the round 4 selection losses were a deck spending the mana its counter needed | all | REPORT Round 4: 7 selection losses (4 combat with no instant answer castable, 3 development over conserve). BlueFarm g26 waited for protection at risk 0.90 and was beaten first | unlabelled | open | Search `sw_<deck>_conserve` and the develop weights on registered seeds (HANDOVER "Where to go next" 1) |
| F-040 | The keep rule accepts a one-land seven-card hand with fast mana (limit 7.95) and some 5-card one-landers | BlueFarm, RogThras, Kinnan | BlueFarm g03, g12, g18 (second hand), g22 (6 rounds on one land, life 39 to 2), g47, g48; RogThras g12 (5-card one-lander), g16, g43 (not evaluated); Kinnan g44 (one land after mull to 6) | plausible (BlueFarm); speculative (rest) | open | Check against `cedh_mulligan` / csi L4 |

## 11. Combat

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-041 | The block planner maximises value blocks and does not check for lethal damage before chump blocks | RogThras | g09-d03e seat 2 R11 row 394 (blocked a 0/1 Birds, took 10 from Wan Shi Tong at life 9, 11 legal blockers) | proven | open | Lethal check first, then value |
| F-042 | The block planner includes creatures that cannot block (a commander off the battlefield, stale ids), and recovery drops the whole assignment to "no block" | RogThras | g21-4599 row 735 (55 damage went through); g16-548e R9 row 311 (p8 is Thrasios) | proven (g21); plausible (g16) | open | Retry with the legal subset; filter the ids |
| F-043 | Combat is the largest loss cause: keeping blockers back and Cyclonic Rift's overload are not modelled | all | HANDOVER "Where to go next" 3 (about half of all losses). Many round 4 "no improvement" games ended to alphas of 19-78 attackers | unlabelled | open | Model blockers held back, Rift overload |

## 12. General rules and engine bridge

| ID | Root cause | Decks | Evidence | Label | Status | Proposed general fix |
|---|---|---|---|---|---|---|
| F-044 | A verified step is not offered or refused by the engine ("crack Lion's Eye Diamond", "cast Tezzeret the Seeker", Green Sun's Zenith X=2) | BlueFarm, Kinnan | Round 2 g20 (LED) and g35 (Tezzeret) per HANDOVER; BlueFarm g46 R7; Kinnan g08 R5 (digest only; checker: "misplay") | plausible (Kinnan g08); unlabelled (rest) | open | Look at what the engine offers in those rows |
| F-045 | "Thassa's Oracle's trigger did not arrive" drops 0-6 plans per set | all | HANDOVER "Open bugs" | unlabelled | open | Not examined |
| F-046 | Opponents are not modelled; the Wheel of Fortune Breach loop is not in the win search; Gifts and Intuition pile outcomes are not modelled | BlueFarm | HANDOVER "Open bugs" | unlabelled | open | |
| F-047 | A duplicated deck's seats shared a name, so one seat's death stopped the living one and the game stalled | harness | Round 5 composition C, 4 of 8 games | unlabelled | fixed in 7bfa974 (no test named; `scripts/pod_round.py`) | |
| F-048 | An affordability veto for answer casting was tried | harness | The records showed the casts were payable | n/a | rejected: it would not have fired | |
| F-049 | Countering a pilot's Pact over a repeatable loop (Joe's game 4) | Kinnan, BlueFarm | Joe's game 4: counters would only delay a loop with 5 mana floating and Rite | proven case 5 | watch list (no rule without a demonstrated misplay) | |

## 13. Counts from round 4 by deck

All as the findings files give them; none computed here.

| Measure | BlueFarm (35 losses) | Kinnan (43) | RogThras (28) | Sisay (40) |
|---|---|---|---|---|
| Missed faster wins | 4 (g19, g24 proven; g26, g46 plausible), plus g10 as a failed execution | 0 proven, 3 plausible (g03, g08, g48) | 3 (g47 proven; g15, g21 plausible) | 4 plausible (g03, g14, g26, g36) |
| Failed win executions | 7 (g19, g24, g10, g18, g26, g46, g38) | 6 (g03, g08, g13, g48, g27, g16) | 3 (same three games) | 6 proven (g04, g13, g15, g18, g21, g46) |
| Missed disruption | 0 proven, 2 speculative (g02, g08) | 6 (g23, g24, g44, g27, g19, g20) | 7 (g07, g21 proven; g11, g25, g04, g06, g42 plausible) | 1 plausible (g25), 2 speculative (g01, g30) |
| Protection failures | 3 (g35, g18, g26), plus 3 plausible abandoned lines (g31, g39, g41) | 2 (g11 proven, g43 speculative) | 3 (g09 proven, g21 proven, g16 plausible) | 0 confirmed, 1 uncertain (g26) |
| Development mistakes | 6 (g03, g12, g22, g34, g47, g48) | 7 (g18, g46, g47, g12, g14, g26, g28) | 1 plausible weak (g28), 2 speculative (g12, g16) | 0 proven, 1 speculative (g07) |
| Self-inflicted | 8 (g10, g14, g21, g29, g38, g44, g18, g35) | 1 (g13) | 1 (g22) | 2 proven (g13, g43) |
| No improvement | 7 | 18 | 11 | 25 (the file's list names 23 games plus g01, g30) |
| Unresolved / uncertain | 7 (g08, g09, g13, g20, g23, g28, g36) | 7 (g02, g04, g05, g06, g15, g16, g37) | 3 (g05, g13, g27) | 4 (g26, g35, g37, g38) |

The REPORT's checker first pass (144 losing performances) is separate: misplay / selection / outmatched / stalled was
BlueFarm 3 / 2 / 28 / 2, Kinnan 3 / 1 / 37 / 2, RogThras 1 / 2 / 23 / 2, Sisay 2 / 2 / 34 / 2.

Caveats: categories overlap in every file, and the reviews differ in depth. Kinnan: only g01, g03, g11, g13, g15 and g48
were checked against records. BlueFarm: 11 games traced. Sisay: engine games traced, the rest triaged.

## 14. Open questions and disagreements

1. **Sisay g43, upkeep.** The checker (repeated in REPORT.md) says the Pact was cast with its upkeep unpayable. The
   Sisay review says the upkeep was payable and the loss came from payment order. The fix (F-034) follows the review.
2. **Kinnan g48.** REPORT.md lists it among "our win countered, counter castable". The Kinnan review found a different
   cause (attacker count, F-011) and no counter problem. Kinnan g11 is confirmed. Sisay g26 is unconfirmed.
3. **F-005 versus its fix.** The RogThras review said never cast a stolen Consultation outside an Oracle line. The
   commit only fixes the name chosen. The pilot may still cast a stolen Consultation.
4. **F-007 and Joe's games.** Joe's Sisay games won with an Emiel and Selvala loop (Lotho, Samut, Selvala, Emiel). The
   Sisay review says the same line nets only X-4 per loop at Sisay's power 5. The line may work only with haste or
   counters. A simulation is needed. The sources do not say what the pilot would have needed.
5. **F-018 and g15.** The lethal-attack hold needs a lethal attack on the board. RogThras g15 is plausible, with two
   opponents at 20 and 28, and may not meet that test.
6. **Kinnan F-023.** A rationale suggests our own Basalt Monolith was read as an opponent's win piece. No harm was
   shown. It is unresolved, not disproved.
7. **Under-evidenced.** Kinnan: only six of 43 games were checked against records; the rest are digest-level. BlueFarm g28 and Sisay g35, g37, g38 were not
   traced. BlueFarm group F-017 was "not traced against what the opponent's spell could stop". RogThras g05, g13 and
   g27 were not traced. No review replayed an alternative line, so no "better" line is simulated.
8. **g13 and g15 stalls.** RogThras counts them as losses and as "stalls from Sisay's seat". Sisay's file counts them
   as Sisay's own timeouts (F-002, F-003, F-020). The descriptions agree, but each file counts the games.
9. **Goldfish.** Round 4 was interactive play. No source here gives a goldfish baseline for any deck; round 1 of the
   programme is meant to supply it.
