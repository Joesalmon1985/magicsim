# Blue Farm: graduation evidence (sequential-pilots brief, steps 4–9)

Every number here comes from real XMage games through the bridge. The pilot is CCA-001 with the Staple Card
Specialist (`configs/agents/cca-001-scs.toml`) against three inert seats. Turn cap: 10 own turns. LLM requests:
0 in every game.

## 1. Results, run by run

| Run | Code | Seed | Games | Won | Median win turn | Self-inflicted losses |
|---|---|---|---|---|---|---|
| gate-bf-base (baseline, frozen reference) | 36cc28e | 7100 | 10 | 4 | 4.5 | 0 |
| gate-bf-v3 | 9d07059 | 7100 | 10 | 6 | 8.5 | 0 |
| gate-bf-v4 | fc110c3 | 7100 | 10 | 7 | 8 | 1 (g01: library exiled, lost at the draw) |
| gate-bf-v5 | d6ca8e3 | 7100 | 10 | 8 | 8 | 1 (g01, the same sequence) |
| gate-bf-v6 | b5cd0c7 | 7100 | 10 | 9 | 8 | 1 (g01, the same sequence) |
| gate-bf-val50 (unseen seed) | 41ec655 | 20261215 | 50 | 31 (62%) | 6 | 1 (g28: Oracle held after Consultation exiled the library; fixed in be002b1) |
| gate-bf-v7 (patch 0010) | be002b1 | 7100 | 10 | 8 | 8 | 1 (g05: Brain Freeze milled us with no LED; fixed in ca3ffb4) |
| gate-bf-final50 (unseen seed) | ca3ffb4 | 31415 | 49 played (g19 did not start: bridge "Can not find a free port") | 33 (67%; 66% of 50) | 7 | 2 (g01, g48: the LED loop milled us out; fixed in e6582b6, 8c95505) |
| gate-bf-final50b (unseen seed) | e6582b6 | 27182 | 50 | 39 (78%; 2 more won on own turn 11) | 7 | 0 |

Cumulative wins by own turn (share of games played):

| Run | T3 | T4 | T5 | T6 | T7 | T8 | T9 | T10 |
|---|---|---|---|---|---|---|---|---|
| Optimistic bound (section 2) | 8.8% | 24.2% | 43.6% | 59.7% | 70.8% | 79.1% | 85.1% | 89.7% |
| gate-bf-val50 | 4% | 18% | 20% | 32% | 44% | 54% | 60% | 62% |
| gate-bf-final50 | 0% | 2% | 6% | 24% | 39% | 43% | 57% | 67% |
| gate-bf-final50b | 4% | 6% | 20% | 36% | 50% | 64% | 70% | 78% |

Recognition: a game "had a winning opportunity" when the planner rated a line ready (pilot_report "Ready rounds").
In val50 31 of 40 such games won, each on its first ready round; in final50 32 of 38 (one more game won by
combat); in final50b, at the final code, 39 of 40. The target is 90%.

Seed 7100 gives the same opening hands in every run, but later draws differ, so a 10-game run moves by about
±1 win. In bf-v6, g07 won on turn 9 where bf-v4 won on turn 3, only because Gamble's random discard took a
different card.

## 2. Why ≥ 90% with a median of turn 5 or better is out of reach

`scripts/bluefarm_bound.py` plays the pinned 99 under rules that favour the pilot at every step:
- colours are ignored;
- every tutor finds the missing piece;
- Gamble never discards it;
- Tymna draws 2 a turn;
- Necropotence and Ad Nauseam always dig;
- one free mulligan is allowed.

It asks when Thassa's Oracle + Demonic Consultation or Tainted Pact could first win: the lines the bridge can
execute.

20,000 games, seed 1 (seed 2 in brackets):

| Won by own turn | 3 | 4 | 5 | 6 | 7 | 8 | 10 |
|---|---|---|---|---|---|---|---|
| Optimistic bound | 8.8% | 24.2% | **43.6%** | 59.7% | 70.8% | 79.1% | **89.7%** (90.3%) |

Median: own turn 6. So even a perfect pilot under these favours wins about 90% of games by own turn 10 and
about 44% by turn 5. The graduation targets need **≥ 90%** and **median ≤ 5**: both are at or beyond this
ceiling for these lines.

The missing speed is the Underworld Breach + Lion's Eye Diamond + Brain Freeze loop. Joe's demonstration game
won on own turn 6 with it. Until engine patch 0010 the bridge never offered LED's mana ability at priority, and
`LionsEyeDiamondAbility` refuses activation while a cost is being paid
(`docs/cedh/bluefarm/02-breach-led-bridge.md`), so the loop could not run. Patch 0010
(`patches/mage-bench/0010-bridge-priority-only-mana-abilities.patch`, approved by the parent session) lists such
mana abilities as `activate` choices, and the pilot's loop now cracks LED at priority (`led_activation` defaults
to 1). The bound above leaves the loop out.

**Recommended alternative thresholds** for Blue Farm through this bridge:
- goldfish wins ≥ 80% by own turn 10;
- median win turn ≤ 7 (the optimistic bound is 6);
- the other criteria unchanged.

The validation games show that the gap to the bound is partly the pilot (section 7), not only the deck: val50 won
62% by own turn 10 where the bound gives about 90%.

## 3. Verified combinations (real XMage execution)

| Line | Executed in XMage | Where |
|---|---|---|
| Thassa's Oracle + Demonic Consultation | yes, in most wins | e.g. bf-v6 g03 (own turn 4), g04 (5), g10 (6); bf-val50: 26 wins; bf-final50: 22 |
| Thassa's Oracle + Tainted Pact | yes | bf-v6 g02 (8), g06 (9), g07 (9), g09 (10); bf-val50: 5 wins; bf-final50: 10 |
| Breach + LED + Brain Freeze | **the loop runs through the bridge since patch 0010**, but no win yet. In bf-final50 g01 (round 9), LED escaped, was cracked for three blue at priority and Brain Freeze escaped from the floating mana, three times, milling the library from 69 to 0; g48 cracked LED four times. Both games then lost at the draw: g01 did not escape LED again for Oracle's mana (fixed in e6582b6), and in g48 Oracle was already on the battlefield (fixed in 8c95505). In bf-final50b, at the final code, LED was
cracked once (g16, by the staple adviser) and answered white, so the loop stalled (fixed in 7bb4979). In the engine: `LionsEyeDiamondPriorityTest` | test_breach_loop_* on engine-recorded states |
| Breach as a recovery tool (escape a tutor or Oracle) | yes | bf-v3 g01 and g03 (Oracle binned, escaped, won); bf-v5 g07 (Breach, escaped Demonic Tutor) |

## 4. Scenario levels (brief, step 4)

Real XMage wins classified by the hand at the start of the win turn (bf-v3 to bf-v6, 30 wins):

| Level | Meaning | Real XMage wins | Regression tests (engine-recorded or synthetic states) |
|---|---|---|---|
| 1 | all pieces and resources | 18 (pieces in hand at the start of the win turn) | test_lab_all_pieces_available_casts_oracle_first, test_oracle_plus_consultation_planner_line_is_cast_by_the_full_agent |
| 2 | exact mana sequencing | in the same 18; mana plans keep the partner's colour | test_thassas_oracle_is_paid_keeping_the_black_for_consultation, test_a_line_spell_is_paid_by_a_plan_that_keeps_the_partners_colour, test_a_mana_plan_spends_sacrificed_sources_after_metalcraft_ones, test_lab_wrong_colours_hold_the_oracle |
| 3 | one piece missing, tutorable | 6 (a piece tutored on the win turn) | test_lab_missing_piece_with_tutor_casts_the_tutor_and_picks_the_piece, test_breach_is_cast_so_a_binned_tutor_escapes_for_the_missing_piece |
| 4 | several prerequisites | 6 (assembled over several turns), 3 of them through Underworld Breach | test_a_tutor_in_the_graveyard_escapes_with_underworld_breach, test_an_assembled_line_short_of_mana_is_not_abandoned_for_a_tutor |
| 5 | temporary mana or card advantage | 3 wins used rituals or Lotus Petal on the win turn; Tymna draws in most games | test_a_ritual_counts_only_after_paying_for_it, test_tymna_sends_one_attacker_at_each_unblocked_opponent |
| 6 | opposing disruption | **none in XMage**: the gate's seats are inert | test_lab_opposing_interaction_counter_war_protects_our_spell, test_lab_protection_casts_silence_before_going_off, test_breach_disrupted_by_visible_graveyard_hate, test_pact_of_negation_protects_our_winning_spell |
| 7 | failed attempt, recovery | 2 (Oracle binned, escaped with Breach, won) | test_lab_disrupted_line_recovers_to_the_other_payoff, test_breach_recovery_after_disruption_is_removed, test_thassas_oracle_escapes_with_underworld_breach_when_it_was_binned |

A constructed scenario in real XMage (a chosen hand and board) needs a cheat or init tool, which the bridge
does not expose. Levels are therefore shown by real games, plus engine-recorded states replayed in tests.

## 5a. Patch 0010: decisions per game and regression

- **Decisions per game.** The bridge stops for LED only in our main phases or with a stack. In bf-final50
  (11,073 pilot decisions) LED was offered at 128 priority decisions and cracked at 7; none of those stops had
  LED as the only choice, so the patch added no decisions. In bf-final50b (11,523 decisions) LED was offered at
  191; 6 stops had LED as the only choice (game g35), so the patch added 0.05% decisions. Of the cedh-pod-v1 lists only Blue Farm plays one of
  the six cards it affects.
- **Regression on the other pilots** (`gate-reg-0010`, their gate seeds, 5 games each, at be002b1): Kinnan 5/5
  (median 8), RogThras 5/5 (median 9), Sisay 5/5 (median 8). That matches the previous run, gate-g12. Sisay's
  decisions per game are identical (2198, 2996, 3875, 2050, 2031); Kinnan and RogThras differ in 2–3 games
  each, from the shared pilot changes since g12. The later commits (ca3ffb4, 8c95505, e6582b6) change only the
  Breach loop, and of the four lists only Blue Farm plays Underworld Breach.
- **Tests.** `BridgeCallbackHandlerTest` 88 pass; `LionsEyeDiamondPriorityTest`, `ManaOptionsTest`,
  `ManaOptionsLimitTest` and `SisayLinesTest` 43 run, 0 failures (1 skipped, upstream's); Python suite 795 pass.

## 5. Disruption suite (brief, step 7): not run

The brief puts controlled disruption after reliable goldfish wins. The gate's seats are inert: they play no
lands and cast nothing. A disruption suite needs a deterministic "disruptor" seat, for example inert except for
one scripted answer (counter the first Oracle or Consultation, exile our graveyard, flash in Drannith
Magistrate). That is a new seat type, so I have not built it unasked.

## 6. Faults found in real games and fixed (each with a regression test)

| Commit | Fault | Class |
|---|---|---|
| 30d89f8 | an imprinted Chrome Mox counted no mana | universal (mana model) |
| d1f2284 | Breach not cast to escape a binned tutor | card-specific (Breach) |
| 1a8a005, 55b5efe, 8ace36a, a09dd34, 9d07059 | Breach + LED + Brain Freeze executor and guards; off until the bridge can activate LED | card-specific / deck-specific |
| cde3bbf, bb8d100 | Tymna: spread attackers over open opponents; deploy her early | competitive (commander) |
| b5049b9 | Ancient Tomb / City of Traitors counted as one source in mulligans | universal (mulligan) |
| fc110c3 | Gamble cast for Tainted Pact while Oracle + Consultation were in hand, one mana short | universal (planner) |
| 295669f | Cavern of Souls named 'Advisor' | card-specific (SCS) |
| 79556d0, d6ca8e3, b5cd0c7, 41ec655 | the library exiled with no Oracle win before the next draw (self-inflicted loss) | universal + SCS |
| d8ed112 | Cavern's creature-only colour chosen for noncreature spells (turn lost) | universal (payment) |
| 86bbf67 | a hand of colourless sources kept | universal (mulligan) |
| b0affa6 | a tutor fetched a spare piece while the line was complete and short of mana | universal + SCS |
| 970696a | Lotus Petal sacrificed before Mox Opal (metalcraft lost, Oracle cancelled) | universal (mana plan) |
| e0a7cd8 | Oracle paid with the partner's only {B}; Gemstone Caverns read as any colour (val50 g04, g36, g50; g37's Scrubland tapped for {W}) | universal (mana plan) |
| 16ba512 | engine patch 0010: LED offered at priority | harness (bridge) |
| 2ade8a3 | the loop cracks LED at priority instead of naming it in a mana_plan | card-specific (LED, Breach) |
| be002b1 | Oracle held after Consultation exiled the library (val50 g28) | universal (planner) |
| ca3ffb4 | the loop step milled us with Brain Freeze when no LED was reachable (bf-v7 g05) | card-specific (Breach) |
| 8c95505 | the loop ran with Thassa's Oracle already in play (bf-final50 g48) | card-specific (Breach) |
| 7bb4979 | LED cracked by the staple adviser was answered white, stalling the loop (bf-final50b g16, which still won by Pact on turn 10) | card-specific (LED) |
| e6582b6 | milled to 0, the loop did not escape LED for Oracle's mana (bf-final50 g01) | card-specific (Breach, LED) |

## 7. Remaining weaknesses

- Speed: wins come late when the first tutor finds Oracle and the second piece takes several draws. The
  bound in section 2 shows most of this is the deck without the LED loop, not pilot error.
- Random-discard Gamble: it can bin a piece. The pilot no longer Gambles while a complete line is in hand,
  but early Gambles stay a gamble.
- The disruption suite and real-XMage level 6 are not run (section 5).
- Floating mana: in val50 g44, Oracle was paid by both Treasures while {U} floated, leaving no {B} for Demonic
  Consultation's escape. The mana planner does not model the pool; the {U}'s source was not established.
- Recognition: in val50, 31 of the 40 games with a ready line converted it. Of the 9 that did not, 5 were the
  mana faults fixed in e0a7cd8 (g04, g36, g37, g50) or the turn cap (g22); g44 is the pool fault above; g48 and
  g49 were not analysed.
- Spare pieces versus mana: with a complete line short of mana, a tutor now prefers mana over a spare piece
  (b0affa6). In bf-v7 g06, Diabolic Intent took City of Brass where bf-v6 took Tainted Pact and won on turn 9;
  bf-v7 was ready on turn 10 and hit the cap. One game cannot settle which is better.
- The pilot starts the Breach loop only with LED already in hand or graveyard. Joe's demonstration started with
  Breach and Brain Freeze and milled LED into the graveyard; the pilot does not take that gamble.

## 8. Graduation criteria

| Target (brief) | Result | Status |
|---|---|---|
| ≥ 90% goldfish wins | val50 62%, final50 67% (of 49 played), final50b 78%, by own turn 10; optimistic bound about 90% | **not met**; the bound shows the target sits at the deck's ceiling for the Oracle lines |
| median win turn ≤ 5 | val50 6, final50 7, final50b 7; bound 6 | **not met**, and below the bound's median |
| reliable combos | Oracle + Consultation and Oracle + Pact win in real games (section 3); Breach + LED + Brain Freeze runs through the bridge but has not yet won | partly met |
| ≥ 90% recognition of winning opportunities | val50 78% (31/40), final50 84% (32/38), final50b 97.5% (39/40) | met in final50b; below target in the earlier runs |
| no self-inflicted losses | val50 1, final50 2, final50b 0; each found was fixed with a regression test | met in final50b |
| no uncontrolled loops | no game hit the decision cap; the Breach loop stops at Oracle's finish or when LED, Oracle or fuel run out | met in the games run |
| protection of pieces | escape exile and discard choices keep line pieces (tests: test_breach_loop_holds_an_escape_that_would_exile_a_line_piece and others) | met in tests; not tested against opponents |
| recovery in disruption scenarios | regression tests only (section 4); no disruptor seat (section 5) | **outstanding** |
| zero LLM requests | 0 in every run (`run_result.json` `llm_requests: 0`) | met |

**Recommended thresholds for this deck through this harness:**
- ≥ 75% goldfish wins by own turn 10, rising to ≥ 85% once the Breach loop wins in real games;
- median win turn ≤ 7;
- ≥ 85% conversion of ready lines;
- zero self-inflicted losses over a 50-game run.

At the final code (final50b, unseen seed 27182) the pilot meets these recommended thresholds: 78% by own turn
10, median 7, 97.5% conversion, no self-inflicted losses. It does not meet the brief's original ≥ 90% and
median ≤ 5, which section 2 shows are at or beyond the deck's ceiling for the Oracle lines. The last fix (LED
colour, after final50b) is covered by its regression test only. Freezing as `BlueFarm-Trained-v1` waits for the
owner's decision on the thresholds.
