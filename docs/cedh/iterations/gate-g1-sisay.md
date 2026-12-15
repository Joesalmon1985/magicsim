# Goldfish gate g1, Sisay: why 4 of 5 games failed

Source: runs/gate-g1-sisay (5 games). Sisay's seat: g01 seat2, g02 seat1, g03 seat0, g04 seat3, g05 seat2.
Row = 0-based line in decisions/seatN.jsonl. "T" = round number in the rows. Bridge log = session-w0-*/bridges/bridges.log.

## Per-game timeline

| Game | Sisay cast | Sisay fetches (round: card) | Engine pieces on board | Pings | Life lost (source) | End |
|---|---|---|---|---|---|---|
| g01 (win) | T5 (row 109) | T6 Tyvar, T6-7 Emiel, T8 Cradle, T8 Doom | Derevi T5, Emiel, Cradle T8, Bloom Tender (hand) T8 | 13 (T8) + 13 (T9) + 10 (T10) = 36 | 16 (Mana Confluence 11, Doom 2) | Won on own turn 10 by pings. Two turns were cut at exactly 507 decisions (bridge 500-interaction cap). |
| g02 | T2 (row 23) | T4 Gran-Gran, T5 Lotho, T6 Ioreth, T7 Marvin, T8 Derevi + Emiel, T9 Doom | Derevi/Emiel/Cradle T8, Doom T9, Bloom Tender T10 (Chord) | about 9 (3 in T9, 1 in T10, 5 in T11) | 5 | Timeout. Opponents ended at 16 / 11 / 7. Loop cancelled by the bridge at T8, T9, T10 and T11. |
| g03 | T5 (row 295) | T6 Cradle, T8 Lotho, T10 Derevi + Doom | Emiel hand-cast T9, Derevi/Doom T10 | 0 | 19 (Mana Confluence 13) | Timeout. First engine turn was T10; loop cancelled at row 477. |
| g04 | T5 (row 111) | T6 Cradle + Kinnan, T7 Ioreth + Derevi + Emiel + Doom (rows 201-217) | Full set on T7 with Birds, Taiga, Savannah, City of Brass out | 1 (T7 row 218), then none | 10 | Timeout. 5 blinks then bridge cancel at row 277; T8 to T10 repeat with 13 to 44 green floating and no red. |
| g05 | T4 (row 64) | T4-5 Emiel (Eladamri's Call), T5 and T7 Derevi, T6 Tyvar, T7 Cradle, T8 Doom (row 307) | Selvala, Tyvar, Emiel T6 ("ready"), Derevi T7, Doom T8 | 1 | 40: Tarnished Citadel 27, City of Brass 10, Doom 2, fetch 1 | Died at row 380 (T9) paying a Kinnan dig with Tarnished Citadel at 2 life. |

Common shape: every failing game had Derevi + Emiel + Gaea's Cradle (+ Doom in g02, g04, g05) by round 7 to 10, which is a working engine, and then converted almost none of it into pings.

## Ranked mistakes

### 1. The bridge cancels Emiel's payment and ends the blink loop every turn (g02, g03, g04, g05)
- What happened: bridges.log shows `Mana: "Pay {1}/{2}/{3} ... Emiel the Blessed" -> pool payment not progressing after 11 attempts, cancelling spell`. It appears 4 times in g02 (T8, T9, T10, T11), 4 in g04 (T7 to T10), once in g03 (T10) and once in g05 (T7). Verified in the rows:
  - g05 rows 286 to 288: pays {3}, then {2}, then the "Pay {1}" prompt never appears, the pool returns to 18 green, and Emiel's {3} is gone from the legal list (only Ioreth and Tyvar remain). The loop ends with 18 mana floating.
  - g02 rows 389 to 391 (T9): same pattern. The pilot then casts Tyvar with the pool.
  - g04 rows 275 to 277 (T7): same pattern, with 37 green floating.
- Why: the bridge counts pool-mana prompts per "paying for" object (BridgeInteractionState.java:111-118, limit MAX_POOL_MANA_ATTEMPTS = 10 at BridgeDecisionFlowService.java:62, cancel at :1701-1710). Emiel pays 3 prompts per blink, and the counter only resets when the bridge taps a source or a different object is paid. Four or five blinks in a row from a floating pool therefore trips it, even though each payment makes progress. The cancel also calls markFailedManaCast(Emiel), which hides Emiel's ability for the rest of the turn.
- g01 never hit it: its Emiel payments were auto-tapped by the bridge ("Mana: ... -> tapping ..."), not paid prompt by prompt from the pool.
- Should have: the loop continues until the opponents are dead.
- Responsible: bridge (upstream/mage-bench/.../BridgeDecisionFlowService.java:62, :1701-1710; BridgeInteractionState.java:111-118). Pilot side: PlayManaSpecialist (combo.py:426-465) answers one pool prompt at a time, and SisayEngineSpecialist (sisay.py:63-150) only blinks with Emiel.
- Fix: in the bridge, reset the attempt counter whenever the pool total changes (that is progress), and do not mark a pool-loop cancel as a failed cast. In the pilot, when Emiel disappears from the legal list mid-loop, fall back to another blinker. In g02 Marvin (copying Emiel) was legal at row 391: `{3}: Exile another target creature you control`. Also consider the pilot reaching the same state by tapping sources instead of paying from the pool.

### 2. The bridge's 500-interactions-per-turn cap throttled the one win (and will throttle every fix of #1)
- What happened: g01 rounds 8 and 9 are exactly 507 decisions each, and 13 pings each. Bridge log: `Loop detected (501 interactions this turn), auto-handling` and `auto-passing GAME_SELECT` (08:59:30, 09:00:22). Rows 807 to 808 show the Emiel blink chosen and then the turn simply ending with 22 mana floating. The win came on own turn 10, the last allowed turn. Without the cap, 36 pings would have fit in round 8.
- A ping cycle costs about 34 decisions (ping 4, Emiel activation with target and 3 pay prompts, two trigger-order prompts, "Pay {G/W}" decline, Derevi untap yes/no, many priority passes). 40 pings need about 1,400 interactions.
- Responsible: config.py:61 `bridge_max_interactions_per_turn = 500`, passed through engine.py:340-373 and runner.py:305; goldfish_gate.py gate_config does not override it.
- Fix: set bridge_max_interactions_per_turn to at least 5000 for gate runs (and the human goldfish config). Optionally cut decisions per cycle (auto-decline Emiel's "Pay {G/W}", answer Derevi's prompts in one place).

### 3. Cradle-only engine has no red or black supply, so Doom never pings (g02 T8/T9, g03 T10, g04 T7 to T10, g05 T7)
- What happened: the pool grows to 20 to 44 green (g04 row 273: B2 U1 G37 W4, no R) while Doom sits ready. Ping needs {1}{B}{R} floating (sisay.py:121) and the only engine source is Gaea's Cradle (G only). g04 had Birds of Paradise, Taiga, Savannah and City of Brass on the battlefield, and Doom untapped, but every blink targeted the Cradle (sisay.py:146-149). Ping 1 in g04 (row 218) used the red left over from the Doom fetch. In g05 T7 the loop built G22 with B1 and no W/U/R, so the Doom fetch (needs all of WUBRG, sisay.py:130) was impossible and Sisay later paid for Doom with pain lands.
- Should have: when the pool lacks R or B, aim the Derevi untap at a tapped permanent that makes that colour (Birds of Paradise, Taiga, Volcanic Island, Plateau, Ignoble Hierarch, Doom's own mana), or spend the surplus green on Chord of Calling / Green Sun's Zenith / Eladamri's Call for Bloom Tender. g02 did exactly this with Chord (X=2, row 446) and then its summoning-sick Bloom Tender could not tap.
- Responsible: sisay.py:93-98 (`want` only picks among engine_sources, Cradle or Bloom Tender), :121 (ping needs both B and R floating), :141-149 (blink target is Doom or the source, never a colour source). Also sisay_pick (sisay.py:192-217): with a Cradle-only engine it should value a red or black legend or fetching Bloom Tender, not Ioreth or Lotho.
- Fix: add a "colour fixer" step: if Doom is out and fp lacks B or R, blink targeting the best tapped B/R producer; count its blink cost in the net-mana check. When no such producer exists and surplus G is above about 15, cast a tutor for Bloom Tender. Do not stack more blinks on a pool that can never ping.

### 4. Paying for mana with pain lands, and activating at low life (g05 death; g03 and g01 Mana Confluence)
- g05 lost 37 of its 40 life to Tarnished Citadel (9 hits of 3) and City of Brass (10 hits). Examples:
  - Sisay activations (WUBRG) at rows 101, 133, 161, 209, 299 each paid red with Citadel (rows 138, 165, 213, 302) while Plateau (R/W), Volcanic Island (U/R) and Tundra stayed untapped (row 165 shows them untapped). A painless assignment existed: Hierarch G, Bayou B, Volcanic R, Tundra U, Plateau W.
  - Rows 51, 71, 100: Citadel tapped for ordinary spells (Gleaming Splendor, Eladamri's Call) at 37, 33 and 29 life.
  - Rows 352 to 361 (T8): Gleaming Splendor's draw ability paid with Citadel at 7 life (to 4 and then 3).
  - Rows 378 to 381 (T9): Kinnan's dig ("Kinnan: dig the top five", specialists.py:614) at 2 life, paid with Citadel (row 380). That was the death.
- g03 spent 13 life on Mana Confluence, g01 11, for no gain.
- Why: PaymentSpecialist (combo.py:362-424) only answers the per-prompt colour or ability question, and the engine picks which source to tap next. Only the Sisay activation has a life floor (specialists.py:638, floor 8), and it ignores that the payment itself costs 4 life (g05 row 299: 12 life, paid 4 and then 1 more for Doom). The generic "activated" scoring (generalist/specialists.py:981, "draw with spare mana") and Kinnan dig have no life or pain check.
- Fix: before an activation or spell, build a painless assignment from the untapped sources (ManaPlan._match, mana.py:180) and tap in that order first; if only pain can pay, require life - pain > floor (say 10) and otherwise skip. Add the same gate to every "spare mana" activation. Prefer ability index 0 ({C}) on Citadel for generic costs.

### 5. "Ready" lines with no executor, and fetches that serve them (g02, g03, g04, g05)
- data/cedh/lines.toml:259-275: `selvala_tyvar_emiel` and `marvin_ioreth` are `implemented = "assembly"` with `steps = []`. The plan reaches stage "ready" (g05 from T6, g02/g03/g04 from T7) but nothing ever runs them. Only Derevi + Emiel + (Cradle | Bloom Tender | Selvala) is executed (sisay.py).
- Effect on tutoring: in g02 the fetches went Gran-Gran (row 72), Lotho (104), Ioreth (140), Marvin (172) before Derevi (210) and Emiel (216), and Doom only on T9. g04 spent one of its four T7 fetches on Ioreth (row 201). g05 T6 fetched Tyvar (row 141).
- Advice and pick disagree: CardAdviser says "tutor Gaea's Cradle" (row 98) or "tutor Derevi" (rows 131, 166) but CedhTargetSpecialist then picks Lotho, Ioreth and Marvin from the actual prompt (rows 104, 140, 172). The pick follows the plan's "best line" (a dead line), not the executable engine.
- g03: Chord of Calling X=3 for Ioreth was cast and cancelled every turn T4 to T7 (rows 76-77, 291-292, 314-315, 339), each time failing for lack of mana; Assembly (specialists.py:411-461) does not check that X + GGG is affordable.
- Responsible: lines.toml, WinPlannerSpecialist (specialists.py:304-410) choosing the "best" line, AssemblySpecialist (:411), CardAdviser Sisay branch (:631-648) + sisay_best_fetch (sisay.py:220), CedhTargetSpecialist (:756).
- Fix: mark the two unexecuted lines `documented` (or exclude them from the plan's best-line choice) until implemented; have the chooser prefer lines that sisay_engine can run; pass the advisor's `sisay_pick` into the target prompt; check affordability before Chord / GSZ.

### 6. Otawara phantom land loop wastes the early turns (g03 T4 and T5, g04 T5)
- g03 rows 78 to 198 and 201 to 290: the pilot "plays" Otawara, Soaring City as a land about 90 times. The land drop was already used (Boseiju, row 75), so the engine treats it as Otawara's Channel ability and asks for a target, which the pilot declines. The seat's loop guard flips the answer after 8 repeats (row 92, 290) and the cycle starts again at the next priority. Sisay was not cast until T5 (row 295) in g03 and T5 (row 111) in g04, about two turns late.
- Responsible: LandSpecialist (generalist/specialists.py:268-282) offers every `action == "land"` choice and never checks `land_drops_used` (view.py:116).
- Fix: skip land choices when land_drops_used >= 1; also stop offering the same choice again after the target prompt was declined.

## Minor
- g02 T10: Bloom Tender was fetched by Chord that same turn and was summoning sick, but the engine kept blinking Derevi to untap it (rows 455 to 503), gaining only +1 to +2 per cycle.
- The Emiel "Pay {G/W}" optional prompt appears on each blink; the pilot declines it each time (30 repeats in g01), which adds decisions toward the interaction cap.
- g05 T7 ran about 18 decisions of Derevi untap triggers in combat on lands (rows 190 to 207), which achieved nothing without an outlet.

## What worked in g01 (for comparison)
Cradle plus Bloom Tender gave every colour each cycle (the pool holds R, B, U, G, W), so pings were fundable (row 786 pool R1 B1 U1 G17 W2). Bloom Tender made the engine self-sufficient and avoided the green-only pool of the other games. g01 never saw the bridge pool-payment cancel. It won with no margin: own turn 10 and two turns cut at the interaction cap.
