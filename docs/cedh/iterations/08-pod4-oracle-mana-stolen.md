# Iteration 08 - Pod 4: BlueFarm casts Oracle on round 6 and spends the Demonic Consultation mana on a Snapback, then wins by combat on round 13

Game: `runs/iter-08-pod-4/20261215-081339-g01-0b99/` (seat 0 BlueFarm Kraum+Tymna Oracle, 1 Kinnan, 2 Sisay, 3 RogThras). BlueFarm WON, 43 player-turns.
Row numbers are 0-based indexes in `decisions/seatN.jsonl`; "round" = the decision `turn` field. Line numbers are under
`commander_lab/agents/`. "Engine rolled back" below is inferred from hand size/stack in `observation` vs `next_observation`.

## 1. How and when it won

Combat. Round 13 (player-turn 43, `game_events` seq 2740-2762): BlueFarm attacked Sisay with 8 creatures (Oracle 1, Orcish Bowmasters 1, Simian
Spirit Guide 2, Delney 2, two Orc Army tokens 8 and 2, two Spirit tokens) for 18 against Sisay at 6. The 8/8 Orc Army exists because
Orcish Bowmasters amassed on every opposing extra draw (Sisay and RogThras kept drawing, see 4). The round-6 oracle_consultation attempt did NOT win
(mistake 1). Necropotence was cast the same turn but irrelevant. Kinnan died R9, RogThras R11, Sisay R13.

## 2. Seat arcs

- BlueFarm (700 decisions): Mana Vault R2, Kraum R3 (hits Kinnan/RogThras for 4), Chain of Vapor on Sisay R5, Oracle R6 (failed), Mayhem Devil R7
  (pings sacrifice triggers at RogThras/Kinnan), Bowmasters R8, Tymna R10, Delney R11. Targets chosen sensibly (weakest player first). Paid
  Mana Vault's 1 life every upkeep for 10 rounds and never untapped it (correct to decline, the rock just sat tapped). Won.
- Kinnan (436): effectively stalled from R5 (see mistake 2): hand full of Subtlety, Thrasios, Kinnan, Invasion of Ikoria, never cast Kinnan,
  Thrasios resolved once (R4). Died R9 at 5 life to BlueFarm's Orc Army.
- Sisay (836): normal Sisay engine (tutor legend into play each turn, 5 colour prompts per activation = the high decision counts, R11 122,
  R12 131, not a loop: each activation put Teferi/Tataru Taru/Derevi into play). Attacked Kinnan R9 for the kill, hit BlueFarm for 7 R11.
  Killed itself by drawing into Bowmasters (R12: 6 pings, 13 -> 6).
- RogThras (798): two Rhystic Studies, Spirit/Insect tokens, Gaea's Cradle R9, a Kinnan copy R10. R10 is 254 decisions: 37 repeats of Kinnan's
  {5}{G}{U} dig (rows 562-760), each putting a creature in play. The loop guard `cedh_ask` ("same optional question N times") only fires
  after 8-21 repeats (`specialists.py:899-900`). Not a stall (it progressed), but it ended R10 at 10 life with Bowmasters on board.

## 3. Combo attempts and interaction

- Only one Oracle cast: R6, event 759 / row 207. Plan `oracle_consultation` stage `risky` (risk 0.71), mana `{U}{U}{B}`. The planner cast Oracle at
  score 150 using Otawara + a Treasure, leaving Badlands (B) + one Treasure.
  Row 208, Oracle spell on the stack: choices were Cabal Ritual, Demonic Consultation (p11), Snapback. The `plan` now reads `stage: develop,
  mana: 2` and `win_planner` contributes nothing. `removal` won at 1.86: `removal Snapback on Magda, Brazen Outlaw (value 5.2)`, `threat: false`
  (a 3-mana dork, not a threat). Snapback tapped Badlands and the Treasure (row 210: Badlands, Mana Vault, Otawara all tapped, "no playable").
  The Oracle trigger then resolved (row 213 picks Simian Spirit Guide) with the library intact. Consultation (B) was castable one decision earlier
  and was the winning play: name Kraum/Tymna (not in library), exile the library, win on round 6 instead of 13.
  Afterwards Consultation stayed in hand with B available every turn but Oracle's trigger was gone; no second Oracle was ever found.
- Interaction: Kinnan's free Mental Misstep on Mystic Remora R1 (good). R8 Sisay's Green Sun's Zenith was answered twice: Kinnan's free Fierce
  Guardianship and RogThras's Flusterstorm (Flusterstorm resolved first, events 1271-1293), so one counter was spent on a tutor that was already
  dying. R9 RogThras's Mindbreak Trap on Derevi (fine). R11 RogThras Snap on an Orc Army token (fine). No Force of Will or Pact of Negation cast.
  Sisay's R12 Abrupt Decay hit Tymna (event 2600-2612) while Bowmasters (the source of 17 life lost by RogThras and 6 by Sisay) stayed legal and
  untouched; row 804 listed Orc Army Token (id p775) and Bowmasters (p318) as legal targets. I did not fully reconcile why the cast ended on Tymna.
- Life payments: RogThras accepted optional Rhystic draws at 9, 8 and 6 life with Bowmasters out (rows 760, 767, 779, `accept optional
  beneficial effect`) and died on round 11. Sisay kept casting draw triggers (Selvala, Tataru Taru) at 13.

## 4. Biggest mistakes

1. BlueFarm: mana for the payoff stolen mid-line. Rows 207-210 above. Cause: `ReservationSpecialist` (`specialists.py:1192-1222`) is gated on stage
   READY/RISKY/TUTOR (line 1203). Once Oracle leaves hand the status recomputes to `develop` (`plans.py:266-277`, piece no longer "in hand"), so the
   reserve is dropped. `WinPlannerSpecialist.respond` (`specialists.py:313-331`) only fires when Oracle's TRIGGER is on the stack, but there is a
   decision in between (Oracle as a spell on the stack) where nothing protects the mana and any other specialist can spend it.
   Fix: when `st.plan.status == "executing"` (set at `specialists.py:376`) treat the line's remaining steps as reserved: keep READY semantics for the
   reservation gate, add a -50 for any cast/activation that would make `payoff cost` unpayable, and make win_planner recommend `pass` with a
   positive score while the Oracle spell is on the stack so `priority` does not hand mana to removal.
2. Kinnan never got its spells to resolve and kept re-trying them. Rows 243-295 (R7) and similar R5-R9: Subtlety (hard cast {2}{U}{U}) chosen 17
   times over R3-R9 (`stack: counter Enduring Vitality (danger 7.0) with Subtlety via mana`, "loop guard: Subtlety chosen 2 times"), and
   commander/Thrasios/Invasion casts at rows 191-192, 284, 286, 290: the cast goes on the stack, "Select a color of mana" is answered, then
   the stack empties and the card is back in hand (hand 7 -> 8, rows 284-285), board unchanged: the XMage auto-payer fails with
   Ancient Tomb + City of Brass + Simic Signet. The bot's model (`mana.py:96`, `158-161`, Signet "net +1") says affordable, so it retries. Row 79
   shows the same thing for Subtlety at upkeep. Fix: after a cast that returns to the same state, mark that card unaffordable for the
   turn (`counter_castable` at `specialists.py:216-243` and the generic cast scoring), and for Subtlety offer the evoke/"no mana" route
   (`roles.py:55` has `free="none"`). Mana payment itself should pay the Signet's {1} explicitly before asking colours (`combo.py:341-403`).
3. RogThras and Sisay fed Orcish Bowmasters. Optional draw prompts such as "Draw a card (Rhystic Study)" miss `specialists.py:882` (it matches
   "you may draw"/"draw a card?") and fall to the generic default yes at `generalist/specialists.py:1217`. Fix: in that branch, if an opponent
   controls Orcish Bowmasters (or Sheoldred, Dauthi Voidwalker style punishers) and `life <= 12`, answer no; and give `removal`
   (`generalist/specialists.py:777-811`) a threat bonus for Bowmasters on board while an opponent has drawn extra this turn.

## 5. Decisions and latency (`latency_ms`)

| seat | decisions | competitive/deterministic | mean ms | p95 ms | notes |
|---|---|---|---|---|---|
| 0 BlueFarm | 700 | 422 / 277 (+1 fallback) | 2.5 | 5.1 | peak R10 105 |
| 1 Kinnan | 436 | 424 / 12 | 1.8 | 2.8 | no invalid |
| 2 Sisay | 836 | 687 / 148 (+1 generalist) | 2.7 | 5.0 | 1 invalid blocker pick; R12 131 |
| 3 RogThras | 798 | 562 / 235 (+1 fallback) | 3.9 | 6.4 | 2 invalid (not a valid blocker, bad GAME_SELECT); R10 254 |
Stalls: none that blocked the game. Repetition: RogThras R10 Kinnan dig x37, Kinnan's Subtlety/commander retries, 14 Food-selection prompts for Sisay R9.
