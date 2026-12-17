# Blue Farm competence evidence (17 Dec 2026)

Joe's bar before moving on (relayed 17 Dec): the AI controlling the deck must (1) spot wins, (2) execute them,
(3) work towards them sensibly through resource accumulation. Each needs evidence. This file records it for each
validation, with the problems found and what was done about them.

## Validation 1: held-out 70711 x100, build `93cbc76`

Numbers (`runs/gate-lel-held8.json`): 81 of 100 won by own turn 10; median winning turn 6 among wins, 7 over all
games; 15 won by turn 4, 32 by turn 5, 44 by turn 6; 18 cut off at turn 10; **1 self-inflicted loss** (g31, decked).
Latency mean 99 ms, median p95 424 ms. Shards 0 and 2 failed deck validation at the concurrent start (the engine
reported basic cards as unknown) and were re-run alone with the same seed and config; all 100 games are present.

### 1. Spots wins

- **Bench b7** (all 47 scenarios, `runs/bench-b7.md`): 45 pass. Levels 1-7 of every catalogued line pass,
  including the Gifts/Intuition Breach packages (pkg-l3-*), Sevinne's Reclamation (reclaim-l1/l2), the Station
  loop (station-l1..l3), the Wheel loop and the Necropotence discard trap. The two failures were the Necropotence
  scenarios under a 10-card cap; at 15 (Joe's range) necro-l5 passes and necro-l1 is draw-dependent: the missed-win
  audit finds no available win in either game.
- **Missed-win audit** (`scripts/csi_missed_wins.py`, deep search of 20000 nodes at the first and last main-phase
  priority of every own turn that did not end the game; `runs/missed-held8-*.md`): 1230 decisions in 100 games.
  24 positions had a deep-search win. 20 of them are Ad Nauseam lines with risks of 0.5-0.85 (a chance, not a
  certainty; the pilot weighs them). The real misses were all execution failures of lines the pilot had found:
  g31 (Station loop, below), g94 turns 7 and 8 (Beseech, below).

### 2. Executes them

- Bench: no bridge or payment failure in 47 scenarios (plans dropped: 0).
- Held-out: **two lines abandoned mid-way**:
  - g31: the Station loop milled the library to 0 with one blue source. The Oracle's escape could not be paid,
    the remaining mana went on Kraum and the pilot decked the next turn. The model's escape fuel excluded the
    spent partners, so the finish (escape Lion's Eye Diamond, crack it for blue, escape the Oracle) was invisible.
  - g94: the plan was "Beseech the Mirror -> Underworld Breach, cast free; Reclamation -> Oracle; escape
    Consultation". The bargain prompt was answered by a separate value comparison ("no bargain"), Breach went to
    hand, and the Oracle's trigger resolved with nothing to escape.
- Fixed in `5263c50` (see below).

### 3. Works towards wins sensibly (10 games with no early win)

The first ten games in seed order that were not won by turn 6: g01, g06, g08, g12, g13, g14, g17, g20, g21,
g24. Each development turn rated **S** (sensible), **?** (debatable) or **X** (not sensible).

| Game | Result | Rating of the development turns | Notes |
|---|---|---|---|
| g01 | cut off | T1 ? T2 S T3 S T4 S T5 S T6 S **T7 X** T8-10 S | T1 Esper Sentinel is idle against inert seats. T7: Rain of Filth for an Ad Nauseam "win" of risk 0.76; when the risk rose the pilot cast Necropotence instead and sacrificed three lands, leaving one. |
| g06 | won T10 | T1-4 S **T5 X** T6-9 S | T5: Vampiric Tutor put the Oracle on top, then Gamble searched and shuffled it away. Later turns developed with nothing better to do. |
| g08 | won T9 | T1 ? T2-8 S | Kept a two-land six whose second land (Exotic Orchard) makes nothing against inert seats; colourless only until T7. Every later turn had no castable coloured spell. |
| g12 | won T7 | T1 ? T2-6 S | Mulligan to five. T1 Vampiric for Breach on one land (mana would have been better). T5 Bowmasters' token fed Diabolic Intent on T6, a good sequence. |
| g13 | cut off | T1 ? T2-11 S | One coloured source for ten turns (Scrubland from the T1 fetch; Tundra would have cast Gifts). Nothing else castable. |
| g14 | won T8 | T1-7 S | Developed mana and Kraum, held Oracle until Imperial Seal found Consultation. |
| g17 | won T8 | T1-7 S | Fetches, Signet, Remora, Tymna, Floodcaller; the win arrived with the Oracle draw. |
| g20 | won T7 | T1-6 S | Lands, Tymna, Esper Sentinel, Ranger-Captain; Imperial Seal for the Oracle on T6. |
| g21 | cut off | T1 S **T2 X** T3-10 S | Two lands for nine turns. T2 Imperial Seal took Breach with two lands instead of mana; Seal's card replaced a land draw. |
| g24 | won T8 | T1-5 S **T6 X** | T6: Vampiric Tutor then Demonic Tutor (a search) shuffled the Vampiric card away. |

Of about 80 development turns, 5 are not sensible (all now addressed) and 5 debatable. The not-sensible ones are
two patterns: a search after a top-of-library tutor (g06, g24) and Rain of Filth spent on a long shot (g01); g21's
Seal is a tutor-target choice under mana screw.

### Fixes (`5263c50`)

- `model.shuffled`: every tutor and fetch shuffles away cards a tutor put on top; the plan protection vetoes such
  a search when it costs the next-turn win (test `test_a_library_search_shuffles_away_the_card_a_tutor_put_on_top`).
- Station loop: the last Lion's Eye Diamond is cracked for blue when the sources cannot pay {U}{U}; with the
  library gone the partners are escape fuel; the exile prompt never takes the Oracle; the model counts the finish
  (test `test_the_station_loop_finishes_with_lions_eye_diamond_blue_and_spent_partners_as_fuel`; g31's position
  now shows the verified win "escape LED, crack LED, escape Oracle").
- The turn plan answers Beseech's bargain and free-cast prompts (g94).
- Rain of Filth is vetoed for a win riskier than `csi_rain_risk` (0.35) (g01's position now passes).

## Validation 2: held-out 41421 x100, build `5263c50`

Numbers (`runs/gate-lel-held9.json`): 86 of 99 played games won by own turn 10 (87%); median winning turn 6 over
all games and over wins; 15 by turn 4, 32 by turn 5, 50 by turn 6; 13 cut off at turn 10; **0 self-inflicted
losses**. Latency mean 102 ms, median p95 424 ms, worst p95 2.3 s. Game 86 never started (the engine answered HTTP
408 before the first decision); all four shards started cleanly this time. Against held-out 8: +5 wins, median 7 to
6, losses 1 to 0. **Stop condition not met** (median 6 > 5; 87% < 90%).

### 1. Spots wins

Missed-win audit (`runs/missed-held9-*.md`, 20000 nodes, risk at most 0.3 counts): 1177 decisions in 99 games;
10 positions with a sure deep-search win on a turn the game did not end, 17 more with only a risky (Ad Nauseam,
Gamble) win. **In all 10 the pilot had found the same win** (its rationale names the verified line): none is a
recognition failure. All 10 are execution failures (below).

### 2. Executes them: 10 lines abandoned in 9 games

| Game, turn | Line | What broke | Fix |
|---|---|---|---|
| g10 T8 | Breach, crack LED, escape Diabolic -> Oracle, Oracle, escape Consultation | the Wheel loop's colour rule took red from LED; the Consultation's {B} was missing with the trigger on the stack | the turn plan answers its own LED colour: the colour all remaining steps pay with in the model |
| g15 T10 | DT -> LED, Breach, then the LED/Brain Freeze loop | with the second Brain Freeze on the stack the planner valued an LED escape as progress, and the activated adviser escaped four tutors with the loop's fuel | while our Brain Freeze is on the stack with Breach out, every cast and escape is held (the loop executor's steps rank above the hold) |
| g74 T7 | Cabal Ritual, Beseech -> Consultation, Oracle, Consultation | Cabal Ritual made BBB: threshold counted Cabal itself | threshold counts the graveyard without the resolving Ritual |
| g18 T5 | crack LED, escape Oracle, escape Consultation | the Consultation's {B} came from Mox Opal, which lost metalcraft when LED left | LED's crack and a spent Petal/Treasure lower the artifact count; Mox Opal goes below three |
| g73 T8 | Breach, Culling the Weak, escape Diabolic Intent -> Consultation, ... | Culling sacrificed Tymna, the only creature; Diabolic's escape needs one too and was not offered | the escape branch checks (and spends) the creature as the cast branch does |
| g82 T5 | Cabal, LED, crack, flashback Reclamation -> Breach, escape Oracle, escape Consultation | Reclamation's copy (accepted by the generic 'beneficial' rule) returned the Oracle early; its trigger resolved alone | the turn plan declines the copy it did not plan |
| g34 T6 | Dark Ritual, Beseech -> Consultation [free], Oracle | the bargain was valued afresh and declined (Ad Nauseam to hand looked better) | the bargain follows the bargain the cast was chosen with (as the turn plan already did, g94) |
| g14 T9 | escape DT -> Consultation, escape DT -> Oracle, escape Petal, Oracle, Consultation | the first escape's fuel exiled Lotus Petal, the plan's next escape; won a turn later | escape fuel, discards and sacrifices never take a card the turn plan's remaining steps use (`TurnPlan.reserved`, written earlier and never wired) |
| g18 T7, g74 T10 | Reclamation/Breach, then the mill-opponents loop | the Oracle was on the battlefield (its trigger spent): the model proved breach_mill_opponents, but the mill step and Brain Freeze's targeting waited for an exiled Oracle, so the staple's LED loop ran (white mana, no Brain Freeze) | the mill step and the targets run with the Oracle exiled or in play, as the model (`8451b6c`) |

Fixes in `0770793` and `8451b6c`, each with a replay test; bench b9 45/47, b10 below.

### 3. Works towards wins sensibly (the first 10 games not won by turn 6)

g02, g05, g06, g07, g08, g09, g10, g12, g14, g15. Ratings per development turn: S sensible, ? debatable, X not.

| Game | Result | Ratings | Notes |
|---|---|---|---|
| g02 | won T9 | T1-8 S, T3 ? | A hand with no tutor and Flash Photography as its only piece; mana, Tymna, Kraum, Tithe, Rhystic; Gamble found the Oracle on T7. T3 held Dark Ritual with nothing to cast. |
| g05 | won T8 | T1-7 S | Two lands for four turns; Culling the Weak on Faerie Mastermind for Gifts' {B}s, Gifts for the Oracle package, Demonic Tutor for Reclamation, won with LED and Reclamation. |
| g06 | won T8 | **T1 ?** T2-7 S | T1 Gamble for the Oracle on one land with Consultation in hand: discard chance 1/7, and it was discarded. T2 Imperial Seal for Reclamation (returns the Oracle) was the right repair; two lands until T7. |
| g07 | won T8 | T1-7 S, T3-5 ? | Tymna T1 off Lotus Petal. The staple tried Grand Abolisher three turns running with no white source (the cast failed each time; harmless, but it is a reference-adviser bug). |
| g08 | won T8 | T1-7 S | One black source for Beseech's BBB until Culling the Weak on T7; Fellwar Stone stays in hand because inert opponents' lands make nothing. |
| g09 | won T7 | T1-6 S | Esper Sentinel, Tymna, Gleaming Splendor, Kraum; Beseech for the Oracle free on T7. |
| g10 | won T8 | T1-7 S | Esper Sentinel, Signet, Tymna, Floodcaller, Grand Abolisher; the T8 win is g10 above. |
| g12 | won T7 | T1-6 S | Mulligan to five. Chrome Mox, Tymna, Sentinel, Sol Ring, Seal for Ad Nauseam, then Ad Nauseam for the Oracle win next turn. |
| g14 | won T10 | T1-8 S | Two lands; Grinding Station on T3 set up the Station loop that won. Kraum was tried on three turns with no red source (cast failed; reference adviser). |
| g15 | cut off | **Mulligan X** | Kept Otawara alone with Arcane Signet, Dark Ritual and Beseech: no second land until T6. Fixed: on a free mulligan, one land with no mana it can cast goes back. |

About 75 development turns: 1 not sensible (g15's keep, fixed), 5 debatable (g06's T1 Gamble; idle turns with
nothing castable; two reference advisers retrying uncastable creatures).

## Validation 3: held-out 91138 x100, build `3680578`

Numbers (`runs/gate-held10.json`): **80 of 100** won by own turn 10, median winning turn 6.0 among wins; 16 cut off
at turn 10 or 11; **4 self-inflicted losses**. Lower than held-outs 8 and 9 (81, 86): this build carries the
execution fixes above, and the four losses are new execution failures, all in lines the pilot had found.

### 2. Executes them: the four losses

| Game | Line | What broke | Fix |
|---|---|---|---|
| g02 T5 | Breach + Grinding Station loop on Lion's Eye Diamond, Lotus Petal also in the graveyard | the escape step took the first loop artifact listed (Lotus Petal); with only two spells, the Diamond and the Oracle beside it, Petal's exile cost took the Diamond, the Oracle's only blue; milled to 0, decked | an escape is chosen whose 3-card exile cost leaves the Oracle and, while the Oracle's {U}{U} needs it, the Diamond |
| g85 T6, g15 T6 | the Station loop running, with a verified `oracle_consultation` plan under way | the loop's exile prompt took the first non-Oracle card: the Demonic Consultation the plan escaped next. The Oracle resolved with 59 (g85) / 19 (g15) cards left, its trigger spent; g85's loop then milled on with the Oracle in play and decked | exile picks rank the cards: the turn plan's cards, the Breach lines' pieces, the loop artifacts and the Diamond last, the rest by role; the loop runs only with the Oracle still to cast and its blue reachable |
| g71 T6 | Final Fortune's extra turn for `oracle_pact`: Beseech -> Underworld Breach [free], Wheel, ... | the plan monitor and the pick cleared the Beseech step, so its free-cast question went to the value comparison, which kept Breach in hand; Wheel of Fortune discarded it and Final Fortune's end step lost the game | the plan keeps its Beseech step through the pick and answers the free cast |

Replay tests: `test_station_loop_keeps_its_finish`, `test_plan_beseech_free_cast_follows_the_plan_after_its_pick`
(`tests/fixtures/held10-station-loop.json`). One regression found on the bench and fixed: the first guard counted
only the lands' blue, and stopped station-l1's loop, whose Oracle is paid by the last land and Lotus Petal.

### The 16 games not won by turn 10

Read turn by turn: colour or land shortage (two lands for five or more turns in g53, g72, g77, g97), Mox Diamond
held without a land to spare, Lotus Petal held as a one-shot. Fellwar Stone stays in hand on purpose: against inert
opponents with no lands it makes nothing (the model knows this). The model's next-turn horizon assumes the turn's
mana rocks are cast before it ends (`Valuer._end_of_turn`), so a rock never shows a gain over passing; CSI now
casts a rock that adds mana when no play is worth more (in these 16 games only g22's Mox Opal on turn 10).

## Validation 4: held-out 52817 x100, build `d2151be`

Numbers (`runs/gate-held11.json`): **94 of 100** won by own turn 10 (the best held-out set so far); median winning
turn 6.0; won by turn 4: 19, by 5: 37, by 6: 53, by 8: 81; 6 cut off at turn 10 or 11 (one, g95, won on turn 11);
**0 self-inflicted losses**.

### 1. Spots wins

Missed-win audit (`runs/missed-held11-*.md`, 20000 nodes at the first and last main-phase priority of every own
turn the game did not end): 1090 decisions. Three positions had a deep-search win of risk at most 0.3:

- g66 T11 (rows 182, 183): CSI found the same win and began its plan; the turn cap ended the game first.
- g29 T4: CSI found `breach_led_brainfreeze` and its plan ran (Cavern, Reclamation -> Breach). The reference's
  executors then took over. An execution failure, below.

The other 10 positions were Ad Nauseam long shots (risk 0.76-0.99) the pilot rightly declined.

### 2. Executes them

| Game | What broke | Fix |
|---|---|---|
| g29 T4 | After Lion's Eye Diamond's {U}{U}{U}, the Oracle's escape was auto-paid with Underground Sea (the bridge taps sources before using floating mana), leaving no {B}. Then, with the Oracle's trigger on the stack, CSI's mill step passed ('let our step resolve'), so Demonic Consultation was never escaped in response. | A cast or escape the pool covers is paid from the pool (`_pool_plan`). The mill step never runs with the Oracle or its trigger on the stack. |

### 3. Works towards wins sensibly (the first 10 games not won by turn 6)

g01, g05, g06, g07, g08, g09, g11, g12, g14, g17. S sensible, ? debatable, X not.

| Game | Result | Ratings | Notes |
|---|---|---|---|
| g01 | won T8 | T1-4 S, **T5-6 X** | The reference paid Mystic Remora's cumulative upkeep (2, then 3 lands) with opponents casting nothing. On T6 Beseech -> Tainted Pact (free) -> Oracle was one land short. Fixed: Remora's upkeep is paid only for observed opponent noncreature spells. |
| g05 | won T8 | T1-3 S, **T4-6 X**, T7 S | Tymna from the command zone was chosen three turns running, and each cast was undone (below). |
| g06 | cut off | T1 S, **T2-9 X** | Tymna chosen eight turns running and undone each time: its {W} needed Starting Town's pay-1-life ability, auto-pay took Starting Town's {C}. Fixed: commander casts are paid the model's way. Otherwise a hand of Mnemonic Betrayal and An Offer You Can't Refuse with no route. |
| g07 | won T7 | T1-6 S | Tataru, Tymna, Diabolic Intent and Gamble for the pieces, Sol Ring, then the Breach win. |
| g08 | won T8 | T1-7 S | Sol Ring, Splendor, Gamble, Tithe, Wheel of Fortune on T5 for a new hand; Oracle with no partner until T8. |
| g09 | won T7 | T1-6 S | Vault, Tymna, rituals and counters held; Vampiric Tutor and Intuition found the line. |
| g11 | won T9 | T1-8 S | No red source for Gamble, Exotic Orchard dead against opponents with no lands, Mox Opal without metalcraft; Tainted Pact waiting for the Oracle. |
| g12 | won T10 | T1-2 S, **T3-5 X**, T6-9 S | The same refused Tymna cast (Starting Town). |
| g14 | won T7 | T1-6 S | Chrome Mox, Vault, Tymna, Lotho, Tithe; Rain of Filth and Final Fortune for the T7 win. |
| g17 | won T8 | T1-6 S, T7 ? | Necropotence for nine cards on T7 took the pilot to 8 life (with pain lands). The T8 win came from it; below the 12-life floor is debatable. |

About 80 development turns: 17 not sensible, from two causes, both fixed (Tymna's refused cast, Remora's upkeep);
1 debatable.

Replay tests: `test_commander_cast_names_a_pay_life_colour`,
`test_floating_mana_pays_the_oracle_and_the_mill_step_waits_for_its_trigger`,
`test_mystic_remora_upkeep_is_declined_when_opponents_cast_nothing` (`tests/fixtures/held11-payments.json`).
Bench b14 (after the first two fixes): 47/47.

## Validation 5: held-out 60913 x100, build `de81ab9` (the freeze candidate)

Numbers (`runs/gate-held12.json`): **92 of 100** won by own turn 10; median winning turn 6.0; won by turn 4: 12,
by 5: 40, by 6: 55, by 8: 84; 7 cut off at turn 10 or 11; **1 self-inflicted loss** (g94, decked on turn 10).
Latency mean 109 ms, median p95 457 ms.

### 2. Executes them: the one loss

| Game | What broke | Fix |
|---|---|---|
| g94 T10 | The Wheel loop's Wheel of Fortune made each opponent draw seven, so Faerie Mastermind's 'you draw a card' trigger waited on our stack. The reference then aimed the next Brain Freeze at ourselves ('the Breach loop ends in Thassa's Oracle'). The copies milled our last 18 cards, and Mastermind's draw lost the game. Two opponents were already at 0 cards and RogThras had 68. The model does not count a pending draw trigger. | Brain Freeze never targets us while one of our triggers that draws a card is on the stack; it goes to the opponent with the most cards left (`_freeze_draw_guard`, `2e15bdc`). |

## Mirror, seed 5 x48, build `2e15bdc`

CSI-001 (two seats) 27, BlueFarm-Reference-v1 (two seats) 21; 48 of 48 games finished; 0 LLM requests
(`runs/sim-mirror-bf-seed5`). The build is frozen as `BlueFarm-Best-v2` (`best-v2.md`).
