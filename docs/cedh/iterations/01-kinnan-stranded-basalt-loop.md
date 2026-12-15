# Iteration 01 - Kinnan goldfish: the Basalt engine was built in round 5 and then stranded

Game: `runs/iter-01-goldfish-kinnan/20261214-231203-g01-2dc4/` (seat 1 Kinnan vs three inert seats).
Decision row numbers below are 0-based row indexes in `decisions/seat1.jsonl`. Line numbers are from the working
tree as read (it was being edited while I read it, so line numbers may drift a few lines).

## 1. Winner and how

Kinnan won by plain combat damage, in round 17 (58 player-turns; the 4 seats lose turns as they die, so 17 rounds, not 15).
No decking, no combo, no inert-seat accident. The inert seats never touched Kinnan (life 40 -> 35 from Phyrexian mana and pain lands only).

- Round 7: first attack, Elvish Spirit Guide for 2.
- Round 12: BlueFarm dead (lethal swing, 6 attackers, about 20 damage).
- Round 15: RogThras dead (8 attackers, about 25).
- Round 17: Sisay dead (Hullbreaker 7, two Nyxbloom Ancient at 5 each, Endurance 3, Kinnan 2, ESG 2).
Nothing in the game log shows an engine or combo win; `attempts {}` is accurate.

## 2. Kinnan's plan over the game

Mulligan: free mulligan on a 1-land seven, kept a 2-land hand with Fabricate, Finale of Devastation, Green Sun's Zenith, Rhystic Study, Springleaf Drum, Force of Negation (rows 1-2).

| Round | What it did |
|---|---|
| 1-4 | Scalding Tarn (Breeding Pool), Springleaf Drum, Llanowar, Otawara, Rhystic Study, Kinnan cast from the command zone in round 4. Rows 40-41 (R3) and 56-57 (R4): chose Finale, announced X=3, and the cast never happened (Finale was still in hand afterwards; only one green source, Finale needs GG). Two wasted passes at the same idea. |
| 5 | Fabricate for Basalt Monolith (row 73-76, rationale "completes kinnan_basalt"), cast Basalt. Kinnan + Basalt now on board. The loop specialist ran tap/untap 8 times (rows 79-93), Basalt untapped 3 times in the game log (lines 259, 266, 273; I could not account for the 4th untap the seat chose in row 93, no log line, no error). It then stopped at "8/12" with about 5-8 colourless floating and cast Phyrexian Metamorph (row 94, rationale "creature: develop Phyrexian Metamorph", score 6.6) copying Kinnan, then lost the copy to the legend rule (row 99). 2 life paid. Basalt was left TAPPED. |
| 6 | Cast Finale of Devastation X=5 (7 mana) and fetched Elvish Spirit Guide (rows 112-117, rationale "mana development"). Finale is one of the two outlets named in `lines.toml` for kinnan_basalt. |
| 7 | Grim Monolith; Green Sun's Zenith X=4 for Birds of Paradise (rationale led by "tutor for Nyxbloom Ancient (nyxbloom_grim missing 1)", but Nyxbloom is MV 7, unreachable with X=4). |
| 8 | Hullbreaker Horror, Mystic Remora. |
| 9-17 | Nyxbloom Ancient (R9), Endurance, Mana Vault + Wan Shi Tong + Crop Rotation (-> Ancient Tomb) + Clever Impersonator (copied Wan Shi Tong, legend rule) in R13, Mirrormade copying Nyxbloom (R14), Drift of Phantasms (R16), Tezzeret the Seeker (R17), then attacked every turn. |

Plans selected: kinnan_basalt in nearly every row (stage "develop" from R6 on), nyxbloom_grim once (R7 tutor choice). From R9 the plan also lists
nyxbloom_basalt, nyxbloom_grim, hullbreaker_sol_ring / mana_vault / mox_amber, all "develop". None ever reached "ready".

Did the loop run? Yes, once, in round 5 (above). After that it never ran again, even though from R10 the board had Kinnan, Nyxbloom Ancient, Basalt AND Grim Monolith.
What it did with the loop mana: about +1 colourless per cycle, then spent the floating mana on Metamorph, which was worthless.

## 3. First round it could have won (or assembled engine + outlet)

Engine + outlet assembled in round 5: Kinnan, Basalt Monolith on board, Finale of Devastation in hand, 7 mana available (plan JSON, row 73: stage "tutor", mana 7).
The loop code's own target for "Finale in hand" is 12 iterations (about 6 net mana), which on top of 7 base mana makes X of about 11-13. That is the "X >= 10" the line note asks for
(Finale then gives all creatures +X/+X and haste). I am not certain GG was available at that moment (Breeding Pool and Llanowar were the only green sources and may have been used for Fabricate/Basalt), but with
reservation of those two it was reachable in round 5-6. With Kinnan + Llanowar + a fetched Elvish Spirit Guide/another body and a pump of 10+, one swing can kill three players only if enough
attackers exist; the goldfish table has no blockers, so 3 hasty +X/+X bodies are lethal on all three seats. On the real board in R6 there were Kinnan, Llanowar and ESG.
Even if I am wrong on the exact first round, round 6-7 clearly had the pieces: Basalt on the table, Finale in hand until the pilot cast it for X=5 (row 112-113).

## Win conversions that exist in this decklist (checked against `decks/benchmark/cedh-pod-v1/kinnan.txt`)

- Finale of Devastation: the only real "win now" with infinite or near-infinite mana (X >= 10 gives +X/+X and haste to the team). One shot only.
- Thrasios, Triton Hero: IS in the list (library). Draws with infinite mana, but the list has no payoff (no Thassa's Oracle, Laboratory Maniac, Walking Ballista, Freed from the Real, Aetherflux). Drawing the deck is not a win here. Note the loop's Thrasios branch needs Thrasios already on the battlefield; it never was.
- Hullbreaker Horror (cast R8): hullbreaker_sol_ring / mana_vault / mox_amber are marked "documented", not "executable", with no outlets. R13 had Hullbreaker + Mana Vault on board (row 308) and the Horror trigger was set to "no mode" every time (e.g. row 309). So that engine was available and was not even attempted, and has no win conversion defined anyway.
- Walking Ballista, Freed from the Real: NOT in the list. Wan Shi Tong with big X (draw X/2) and Tezzeret (-X artifacts, -5 artifact creatures) are engines/threats, not wins.
- Kinnan's own {5}{G}{U} dig is not a win line either.
Every Kinnan line in `data/cedh/lines.toml` has outcome = "engine". There is no line with outcome "win" for this deck, so even a perfect loop needs Finale (or an attack) to close.

## 4. Biggest mistakes, ranked

### 1. Basalt was left tapped and the loop can never restart (decisive)
Evidence: from round 6 to round 17, every plan JSON shows Basalt Monolith tapped and `kinnan_basalt` stuck at "develop". The game log repeats "Basalt Monolith doesn't untap during your untap step" every turn.
Causes in code:
- `LoopExecutionSpecialist.evaluate` (specialists.py ~line 883): `if pool_total(ctx) < 3: continue` refuses to untap a tapped rock unless 3+ mana is already floating. At the start of a main phase nothing floats (mana is only tapped when a spell is paid), so the loop can only start when Basalt arrives untapped. Nothing ever floats mana on purpose to bootstrap it.
- `evaluate_line` in plans.py (~lines 221-258): Basalt is in `untapped` for kinnan_basalt, so a tapped Basalt counts as "missing" and the stage drops to DEVELOP, which means WinPlanner / Reservation treat the line as not near-ready.
Fix: when the line's rock is tapped, pieces are on board, and spare mana >= {3} (or {4} for Grim) exists beyond the outlet reservation, add a "float mana then untap" step (tap a mana rock/dork/land, keep GG for Finale, then run the loop). Do not require the rock untapped for the line to be READY; require "untapped, or untappable with available mana". Also end every loop turn with the rock UNTAPPED (finish on an untap, or keep 3 spare) so it is usable next turn.

### 2. Burned the outlet and abandoned the loop for filler
Evidence: row 94 (R5) chose Phyrexian Metamorph (creature score 6.6) in the middle of an 8/12 loop with Finale in hand; Metamorph copied Kinnan and died to the legend rule (rows 97-99), costing 4 mana and 2 life. Row 112-117 (R6) cast Finale for X=5, fetching Elvish Spirit Guide, with the rationale "creature: develop Finale; anthem with a board; haste before combat".
Causes: `ReservationSpecialist.evaluate` (specialists.py ~lines 927-957) only acts when the best line is READY / RISKY / TUTOR; a DEVELOP line (Basalt tapped, see #1) reserves nothing, so the outlet card and its GG are free to spend. Nothing marks an outlet in hand (Finale) as a line piece that must not be cast outside the loop. The `CedhAskSpecialist._amount` Finale branch (~line 824) picks "X = all available mana minus 2", with no minimum X for the combo and no check that GG is available (cf. R3/R4 failed casts).
Fix: treat `lines.toml` outlets that are in hand as reserved while an engine line is on the board or one piece away; penalise casting Finale unless X >= 10 (or the loop is running); never pick a non-loop cast while `loop done < target` and the loop option is legal; skip Metamorph when its only copy target is a legendary we already control.

### 3. No executable win conversion beyond one Finale, and the tutor/assembly logic is shallow
Evidence: Hullbreaker lines have no steps and no outlets; with Hullbreaker + Mana Vault on board (R13) the pilot did nothing combo-ish. Rationale at row 133 ("tutor for Nyxbloom Ancient (nyxbloom_grim missing 1)") then GSZ X=4 which cannot reach MV 7 and fetched Birds. Crop Rotation (row 310-315) fetched Ancient Tomb while holding nothing that needed it. The Wan Shi Tong / Thrasios draw branches only help if the deck has a payoff, which this list does not.
Fix: (a) define what "win" means per deck line (`outcome = "win"`, with Finale X>=lethal pump as the Kinnan finisher, or "attack with +X/+X team"); (b) implement hullbreaker lines or drop them from planning so they do not inflate "develop"; (c) have assembly check that the tutor's X can reach the target MV before naming it.

Minor: rows 40-41 and 56-57 show the pilot announcing Finale X=3 twice with only one green source, so the cast aborted.

## 5. Decision count and latency

- Rows in `seat1.jsonl`: 432. Competitive decisions (with latency): 335. Deterministic rows (passes/forced, no latency): 97. Types: 327 GAME_SELECT, 58 GAME_TARGET, 20 GAME_CHOOSE_ABILITY, 13 GAME_ASK, 9 GAME_CHOOSE_CHOICE, 5 GAME_GET_AMOUNT (these counts sum to the 432 rows).
- Latency over the 335 competitive rows: mean 1.56 ms, p95 2.3 ms (nearest-rank), max 12.3 ms. Whole game wall-clock 50.8 s. No invalid or rejected decisions.
- Caveat: the `observation` attached to each row appears to lag the engine by about one action (e.g. the pool and Basalt state in row 93-94), so "what the pilot saw" and the game log can disagree; I trusted `privileged/game_events.jsonl` where they differ.
