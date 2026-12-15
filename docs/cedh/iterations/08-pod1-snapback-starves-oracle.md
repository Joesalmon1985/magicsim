# Iteration 08, pod 1 - Blue Farm's one Oracle attempt: a 2-mana Snapback at upkeep (declined ward) left no black for Consultation

Game: `runs/iter-08-pod-1/20261215-080948-g01-e2d0/` (seat 0 BlueFarm, 1 Kinnan, 2 Sisay, 3 RogThras). Kinnan WON, 33 player-turns,
88 s. Row numbers are 0-based indexes in `decisions/seatN.jsonl`. "turn" = the decision rows' `turn` field; it can differ by one
from the `game_timeline.py` "Round" label for the same event (the timeline counts RogThras as the start of each round). Line
numbers are as read under `commander_lab/agents/`. Things I could not confirm from the logs are marked "unsure".

## 1. How and when Kinnan won
Combat, not a combo. Colossal Skyturtle (6 flying, ward 2), Faerie Mastermind and a Thrasios copy (Phyrexian Metamorph) did it.
Kills: RogThras died turn 7 on BlueFarm's swing (Kraum 4 flying at 4 life, row 304 seat0), Sisay turn 8 to Kinnan's 6-creature
swing (9 life to -3), and BlueFarm hit turn 9 to 2 life, then killed itself on turn 10 (section 4, item 3). Elimination order
RogThras > Sisay > BlueFarm. Kinnan held Finale of Devastation from turn 7 to the end with Kinnan + Basalt on the table (see 4.4).

## 2. Seat arcs
- BlueFarm (0): played as a beatdown deck, not a combo deck. Mana Vault t2, Remora/Face-Breaker t3, Kraum t5, Rhystic Study t6;
  hit someone for 4-10 every turn. It paid for it: 40 -> 12 by turn 9 (City of Brass, Ancient Tomb, Mana Vault upkeep,
  Vampiric Tutor). Held Oracle from turn 7 and Consultation from turn 8, kept 11 cards in hand, discarded Pact of Negation,
  Offer and Misstep to hand size on turn 7. Sensible except as below.
- Kinnan (1): ramp, then Basalt + Kinnan on turn 4, Skyturtle + Metamorph turn 6. Never cast Force of Will, Force of Negation,
  Pact or Swan Song (all held; 8 aborted pitch-cast attempts, see 4.2). Won through attrition, not through its engine.
- Sisay (2): turn 1 Dismember on Rograkh (4 life, a 0/1 commander; the card adviser itself said "no dangerous opposing
  permanent", row 12). Marvin + Ioreth were both on the table by turn 7 ("marvin_ioreth: ready", row 237) with no outlet to use
  them. Attacked every turn; attacked BlueFarm with all four creatures on turn 8 at 9 life (row 285) and died to Kinnan next.
- RogThras (3): Rograkh t1, Thrasios t4, Nature's Rhythm X=4 for The Unbeatable Squirrel Girl turn 6 (rows 199-211), 14 squirrels
  turn 7. But it paid 6 life of its own on turn 6 (Breeding Pool 2 at 19 life row 186, Strand, City, Foothills) and sat at 13
  with Mayhem Devil on the other side; BlueFarm's flyer finished it. Stalled? No, but fragile.

## 3. Combo attempts and interaction
- BlueFarm `oracle_consultation`, one attempt, turn 9, rows 360-372. Plan was "ready, mana 9" at the upkeep (row 360). Then:
  1. Row 360-364 (upkeep): Snapback on Colossal Skyturtle. Row 361 picked "pay the normal cost" ({1}{U}) over exiling a blue
     card, which tapped City of Brass + Volcanic Island (row 364 shows both tapped).
  2. Row 364: engine asked "Pay {2}?" (ward). Answered no ("decline costs that hurt us"). Snapback was countered by ward (events
     seq 1333). Two mana spent and a card lost for nothing, with 4 lands untapped. Same thing happened to BlueFarm's two
     Mayhem Devil triggers aimed at the turtle (seq 911-915, 1436-1440).
  3. Row 369 (main): win_planner scored "start the line, cast Thassa's Oracle" at 150. Untapped: Ancient Tomb, Gemstone Caverns
     (colourless, no luck counter), Tundra, Underground Sea, Sol Ring. Oracle (UU) took Tundra + Underground Sea. No black source
     was left, so Demonic Consultation (B) never appeared in the legal list when Oracle's trigger was on the stack (rows 370-371
     list only Deflecting Swat / Force of Will). The trigger resolved harmlessly: it put Tainted Pact on top (row 372).
  4. Row 377-378: Chrome Mox imprinted Force of Will (targeting "fetch Force of Will for needed colours"). The free counter was
     exiled on the turn it was meant to protect.
  Not countered by anyone; self-inflicted. Pact of Negation was never cast (correct: it was discarded unused).
- Other seats: no counterspell or removal resolved against a real threat. Sisay's Dismember killed Rograkh (non-threat, row 12).
  BlueFarm's Snapback hit the right target (the turtle) but see above. Attacks were sensibly spread early (rows 135, 190, 241).

## 4. Biggest mistakes, ranked
1. Oracle line broken by its own upkeep Snapback (seat0 rows 360-372). Three faults stacked.
   - Colours: the planner said "ready" with only two coloured sources able to make U, U, B. Likely cause: `mana.py:123` reads
     Gemstone Caverns' "...instead add one mana of any color" as an any-colour source although no luck counter is on it (unsure; I did
     not run the parse). `plans.py:262-266` then marks READY. Fix: treat conditional-colour text as colourless unless the counter
     is on the permanent, and re-check colour payability for the whole step list (Oracle UU, then B) after reserving land taps.
   - Reservation (`ReservationSpecialist`, competitive/specialists.py:1192-1225) checks only totals; it let Snapback through at
     upkeep. Fix: do not fire any unrelated instant while a line is READY unless it takes the alt cost or uses off-colour
     mana; or hold the whole line until a main phase with the stack empty.
   - Ward: no handler for "Pay {2}?" in `cedh_ask` (competitive/specialists.py:860-925), so generic `AskSpecialist` rejects it
     via `no_words` containing "pay " (generalist/specialists.py:1188,1213-1214). Fix: if our own spell or ability is the
     pending stack item and spare mana can pay, answer yes.
2. Pitch / free counters never get cast: the alt-cost chooser always picks "no alternative cost"
   (generalist/specialists.py:1176-1180, score 2.0 vs 1.0). Pod 1: BlueFarm rows 270, 284, 330 (Fierce Guardianship), 332 (Force
   of Will) and Kinnan rows 28, 44, 134, 186, 188, 265, 324, 326 (Force of Negation / Force of Will). In each case the spell
   appears on the stack for one row, then disappears without a cast event; the opponent's spell resolved (Ioreth, Kinnan copy,
   Demonic Tutor). I could not see the payment error, but BlueFarm had every land tapped on those rows (plan mana 0, row 358).
   Fix: when the normal cost is not affordable now (`ManaPlan.can_pay`), choose the free/pitch option; prefer pitch for
   counters aimed at a real threat only. Also stop treating Demonic Tutor (danger 5.5) as worth a Force of Will.
3. Blue Farm kills itself at 1 life (seat0 rows 411, 416-418, turn 10). Life 2: cast Faerie Mastermind in upkeep using
   City of Brass (-1 -> 1), then played Marsh Flats and cracked it ("use spare mana to fetch lands", score 2.5, row 417) = 0.
   The fetch-activation score in generalist/specialists.py:963-966 and the land play (land specialist) ignore life.
   Fix: never crack a fetch / tap a pain source when life <= cost + 1; never "use spare mana" for it below life 6.
4. (Winner) Kinnan idle with Finale + Basalt + Kinnan in play. Rows 285-299 (turn 7) and 349-373 (turn 8): the loop reached pool
   5-9 of 19 (turn 7) and 7 of 10 (turn 8), then stopped; Basalt left tapped, no Basalt option on row 299; on turn 9 every row
   is "engine lists no playable spells". Rows 349-360 also spent mana on Thrasios-copy draws mid-loop. Cause unsure (a second untap
   seems to have been dropped after only two payment prompts, rows 297-298). `LoopExecutionSpecialist`
   (competitive/specialists.py:1044+) and `_hold_mid_loop` need a trace; Finale at X >= the highest life wants 19+ mana at +1 per
   cycle, which is far; consider Basalt + Kinnan + Thrasios draws first.

## 5. Decisions and latency (latency_ms from decision rows; deterministic rows carry none)
| seat | deck | rows | competitive / deterministic | mean ms | p95 ms | max ms |
|---|---|---|---|---|---|---|
| 0 | BlueFarm | 419 | 348 / 71 | 3.0 | 4.3 | 33.3 |
| 1 | Kinnan | 429 | 273 / 156 | 2.9 | 4.6 | 7.7 |
| 2 | Sisay | 296 | 135 / 161 | 3.1 | 4.4 | 23.5 |
| 3 | RogThras | 298 | 131 / 167 | 2.6 | 4.0 | 18.0 |
Invalid decision attempts: 0. No latency problem; every seat answers in about 3 ms.
