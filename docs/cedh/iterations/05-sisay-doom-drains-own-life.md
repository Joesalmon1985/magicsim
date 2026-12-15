# Iteration 05 - Sisay goldfish: the Derevi/Emiel loop untapped Mount Doom, the engine auto-paid with it, and she drained herself from 31 to 4 in one turn

Game: `runs/iter-05-goldfish-sisay/20261215-074842-g01-8d21/` (seat 2 Sisay vs three inert seats). Read only analysis.
Sources: `decisions/seat2.jsonl` (748 rows, indices below are 0-based line numbers), `privileged/game_events.jsonl`, `scripts/game_timeline.py`.
"Round" = the timeline's round (the `turn` field of her rows equals the round; she acts once per round). Kinnan won at game turn 285 only because the other two inert seats decked.

## 1. How she died

Sisay killed herself. Nothing ever damaged her. All 40 life went to her own mana and fetch payments (game_events "Sisay loses 1 life from X"):

| source | life lost |
|---|---|
| Mount Doom's mana ability ({T}, pay 1 life) | 33 |
| City of Brass | 5 |
| Wooded Foothills | 1 |
| Marsh Flats | 1 |

No Mana Confluence, no Vampiric Tutor, no Mana Vault, no Ancient Tomb, no Deadpool in this game, and zero real Mount Doom pings (no row has rationale "Mount Doom ping"). Opponents never took ping damage.

Life at the end of each of her turns: R1-R2 40, R3 38, R4 36, R5 33, R6 31, **R7 4**, R8 4, **R9 0** (event seq 1530 "lost the game due life is 0 or less", during round 9, during her own main phase).

- R3-R6: about 2 life a turn, 9 in total. Ordinary: Doom as her only black source, Foothills, Marsh Flats, City of Brass.
- **R7: 31 -> 4 (27 life)**. 3 of it was paying for her activations (rows 127-143). The other ~24 came from the Derevi/Emiel loop (rows 153-621), one life per untap-Mount-Doom cycle. Section 2 explains the mechanism.
- R8: no loss. Attacked BlueFarm with five creatures for 14 (rows 639-649, 40 -> 26). She stayed at 4.
- R9: Teferi cast with Doom (row 682, 4 -> 3), then City of Brass (row 687, 3 -> 2). The engine restarted at 3 life and ran Emiel blinks (rows 684, 695, 705, 715, 725, 735, 745), each Doom untap again auto-paid with Doom. Rows 744-747: 1 life, Doom untapped, Emiel activated, dead.

## 2. Plan by round, activations, fetches, engine

- R1: Gaea's Cradle (row 4). R2: Mount Doom (row 17). R3: Wooded Foothills for Plateau (row 34), Tataru Taru. R4: City of Brass, Smothering Tithe. R5: Ioreth, Cryptolith Rite, Marsh Flats for Bayou, Rhystic Study. R6: Volcanic Island, cast Sisay (row 100, paid with Doom).
- Sisay activations and fetches (message "Select a legendary permanent card with mana value less than N"):
  - R6, row 103: one activation (5 mana). Row 110, "less than 4": **Marvin, Murderous Mimic**, rationale "completes marvin_ioreth".
  - R7: three activations (rows 127, 133, 139; 15 mana, all her coloured lands plus Marvin's mana). Row 145, "less than 4": **Derevi** ("raises Sisay to 5"). Row 151, "less than 5": **Emiel the Blessed**. I found no target prompt for the third activation; the events show only two searches resolving. I do not know what happened to the third (unsure).
  - No Bloom Tender, no Selvala. Cradle came from hand in R1, Doom from hand in R2, so Sisay never had to fetch them.
- Assembled: Derevi + Emiel + Cradle + Mount Doom, all on board at row 153 in R7 (round 7, her 7th turn). Bloom Tender never. Sisay's `sisay_engine` lead fired: first at row 153, then every cycle through row 621 (about 25 blinks), then R9 rows 684-745. Prompts inside the loop were answered as designed ("Untap that permanent?" yes, "pay {G/W}" no, Derevi trigger targeting Cradle or Doom).
- The loop alternated: blink Derevi to untap Cradle, tap Cradle for +6 green (six creatures) for a net of +3, blink to untap Mount Doom. The pool grew from 3 to 38, all green. No B, no R in the pool in R7. Mount Doom's ping needs {1}{B}{R} floating and Doom itself untapped; the only sources of B and R were Doom itself (which cannot pay for its own ping) and the coloured lands, which she had tapped for the three Sisay activations and which the loop never untapped.
- Loop ended at row 621, life 5, pool 38 G, via the shared guard ("no progress in 12 actions" is the likely stop; I did not see the guard state, so inferred). The 38 floating green mana were then lost at end of phase.
- R8 (life 4): the engine did NOT fire (row 638 passes; plan had mana 23). I did not find why (unsure). That omission is the only reason she lived to R9.

## 3. First round she could plausibly have won

Round 7, the turn she assembled the engine, if she had started it with B and R available. Not a clean win though: the combo as coded needs about 40 pings (highest opposing life), and the design check (`docs/cedh/sisay-design-check.md:53-55`) already says this is long and only nets a few mana per blink. With Cradle at six creatures the loop nets +3 per blink, and each ping also needs two coloured mana that Cradle cannot make. I did not model whether it could actually bank enough; treat "win in R7 or R8" as unproven. A plain-combat win like iteration 04's was also open: round 8's five-creature swing did 14, and a second swing in R9 would have taken BlueFarm to about 12 with no combo at all.

## 4. Biggest mistakes, ranked

### 1. Untapping Mount Doom with no black and red in the pool, so XMage auto-paid Emiel's {3} with Doom's pay-1-life ability (cost 27 life in R7, then 3 more in R9)

- Evidence, row 189 (R7): Derevi untap on Doom (observation: Doom "U"). Rows 190-191: Emiel activated, no payment prompt (the file has zero GAME_PLAY_MANA rows), life 29 -> 28, Doom and Sol Ring now tapped, green pool unchanged at 12. The same on rows 207-209 (Doom tapped, life 28 -> 27, pool 15 -> 13), 612-623 and so on. On Cradle cycles (rows 198-200) the pool paid and life did not move. So every "blink to untap Mount Doom" costs exactly 1 life, and the loop did it about 25 times.
- Why the engine did it: `commander_lab/agents/competitive/sisay.py:126` picks Doom as the untap target whenever Doom is tapped and `total >= BLINK + PING + BLINK` (pool 38 satisfies it), but the ping rule at `sisay.py:104-105` needs `B >= 1 and R >= 1` in the pool, which is never true with a green-only pool. The "wanted colour" logic (`sisay.py:76`, `engine_source`) only reorders sources; with Cradle as the sole engine source it can never create B or R. So Doom gets untapped, never pinged, and is then tapped for mana by the engine's own auto-payment, with the life cost.
- Contributing: there is no life check anywhere in the engine. `sisay_life_floor 8` (`specialists.py:576`) only gates Sisay's own activation, not the engine's blinks (`sisay.py:66-130`). The loop guard (`sisay.py:87`) measures mana plus damage, not life.
- Fix: in `SisayEngineSpecialist.evaluate`: (a) untap Doom (`sisay.py:126`) only when B and R are already floating, or when the pool plus the untapped Plateau/Bayou/City could produce them at no life cost; otherwise untap the coloured source instead of Doom, or the Cradle. (b) Return `[]` when `view.me.life` is at or under a floor (suggest 8, matching the Sisay gate), and count Doom untaps as costing 1 life each. (c) Make the engine pay Emiel's {3} explicitly from the pool (use the GAME_PLAY_MANA path in `combo.py:405`) so Doom is never tapped for a blink. I did not verify why the XMage auto-pay prefers Doom over the pool; this needs a scenario test.

### 2. Spending all coloured sources on three Sisay activations before the loop, leaving only green for a loop that needs B and R

- Evidence: rows 127-143 (R7): three WUBRG activations paid with Doom, Plateau, Bayou, City of Brass, Volcanic and Marvin; by row 150 every coloured land was "T" (rows 150, 153). Only two fetches resolved (Derevi, Emiel), and at row 153 the board had Derevi, Emiel, Cradle, Doom but only G in the pool.
- Rule: `specialists.py:573-590` (Sisay gate) allows the activation whenever the mana can pay WUBRG and life is above 8. It does not check whether the engine will then have B and R left to ping, nor whether a third activation is useful once both pieces are found. `sisay_best_fetch` (`sisay.py:199`) is the ranker for the choice.
- Fix: stop activating once Derevi and Emiel are both on board (or in the same turn's stack). Before the engine starts, require at least one untapped B source and one untapped R source (or B/R floating) so the first ping can happen; if not, do not start the loop that turn, just attack and bank the lands for next turn.

### 3. Restarting the loop in R9 at 4 life, and casting Teferi through Mount Doom and City of Brass at 4 life

- Evidence: row 681 (R9) Teferi, Who Slows the Sunset chosen by `card_advantage` ("draw early to see more options"); row 682 pays with Mount Doom (4 -> 3); row 687 City of Brass (3 -> 2). Rows 684-747 then blinked Emiel again at 3, 2 and 1 life; every Doom untap cost a life.
- Rules: `PaymentSpecialist` (`combo.py:341`) chose the painful sources (rationale "mana_pay: produce the colour our hand needs", row 682), and the Sisay engine has no life floor (see mistake 1). The card_advantage rule had no concept of "I'm at 4 life, don't tap Doom or City".
- Fix: a low-life mode in `PaymentSpecialist`: below about 8 life, rank painless sources first (Sol Ring, Cradle, Treasures, painless duals) and refuse to cast a non-essential spell if only pain sources can pay. That is the same lesson as iteration 01's Mana Confluence death, noted at `specialists.py:578-580`, but only applied to the Sisay activation.

Smaller: Derevi's tap/untap prompts (rows 148, 156-157) were handled correctly. Row 110 fetched Marvin instead of Derevi at R6, which delayed Combination A by a turn; I cannot say it was wrong because the Marvin/Ioreth line was the active plan.

## 5. Decisions and latency

748 decisions in seat2.jsonl: 688 competitive, 60 deterministic. Latency (`latency_ms`, present on the 688 competitive rows only): mean 1.60 ms, median 1.5 ms, p95 2.4 ms, max 16.3 ms. Game time 231.8 s for 285 total turns. Over 500 of her 748 rows (153-621 and 684-747) were spent inside the R7/R9 blink loops.
