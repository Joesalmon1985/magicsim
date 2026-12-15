# Iteration 08 - Pod 3: BlueFarm burns Cabal Ritual, Rain of Filth and Grinding Station on a line that was never payable, then starts Oracle with Tainted Pact uncastable

Game: `runs/iter-08-pod-3/20261215-081220-g01-0856/` (seat 0 BlueFarm Kraum+Tymna Oracle, 1 Kinnan, 2 Sisay, 3 RogThras). Sisay WON, 38 player-turns.
Row numbers are 0-based indexes in `decisions/seatN.jsonl`; "round" = the decision `turn` field (= timeline round). Line numbers are under
`commander_lab/agents/` as read. Where I could not explain something from the logs I say so.

## 1. How and when it won

Combat, no combo. Sisay (Selvala, Emiel, Deathrite, Gran-Gran, Derevi, Spider-Woman, Sisay itself) swung 5-7 creatures from round 8.
BlueFarm died round 8 to RogThras's 8-creature swing (life 3 -> -9). Kinnan died round 10 to Sisay (7 attackers, 13 damage, after
RogThras's 9-creature swing). Round 9 Sisay hit RogThras for 16 (27 -> 11). RogThras was at 1 life after Sisay's round 11 swing and
then killed itself (see mistake 2): the "winner" event fires on RogThras's own turn, round 11, player-turn 38.

## 2. Seat arcs

- BlueFarm (282 decisions): mull to 5 (rows 0-3), Arcane Signet R2, Tymna R3, Demonic Tutor -> Oracle R4 (row 85/87), then three rounds of
  doing nothing useful with Oracle + Tainted Pact in hand (see 3). Oracle cast R7, no payoff. Fell to RogThras's squirrels. Non-stalling but slow.
- Kinnan (372, 228 forced passes): rocks only (Drum, Treasure Vault, Grim Monolith, One Ring R4 and R7), Kinnan itself cast round 7, never
  assembled a line (`kinnan_basalt` stayed dormant/develop). Lost ~1 life per round to The One Ring. Sensible but very slow.
- Sisay (552): fine. Early Deathrite/Gran-Gran beats, Dismember on Thrasios R3, Decay on Rograkh R5, attacks spread Kinnan/BlueFarm then RogThras
  when RogThras became the board. The `plan` field flips between `selvala_tyvar_emiel` and `derevi_emiel_selvala` nearly every decision
  (rows 264-283, 331-351...). That is cosmetic: both lines have outcome "engine" (`data/cedh/lines.toml` 235-268), no step is recommended, and
  stage drops to `develop` only because the mana figure changes as lands tap. It did not change a play.
- RogThras (467): Squirrel Girl line stuck at `tutor` for 7 rounds (Earthcraft never found), but the squirrel tokens alone killed BlueFarm
  and nearly Kinnan. Row 434 (R10) chose "no attack: attack Sisay with 14 for ~13 (score -0.15)" at 5 life, a defensible hold.

## 3. Combo attempts and interaction

Only ONE real Oracle attempt (R7, cast p16 at row 206, event 831). I find no second cast and no Tainted Pact cast in the game; the
"2 attempts" in the plan state most likely counts the planner's `attempts` counter or the R5 Ritual line, not a second Oracle.
- R5 (rows 125-131): plan said `oracle_pact ready` (mana 3). The planner cast Cabal Ritual "for the line's mana", the very next
  decision (row 127) spent the Ritual mana on Grinding Station, row 131 cast Rain of Filth the same way. Oracle (UU) and Pact stayed in hand.
  Three cards gone, no progress.
- R7 (rows 206-212): `ready` with 4 sources (Signet, Mox Opal, Starting Town, Underground Sea). Oracle was paid with Sea + Starting Town
  (1 life). With the Oracle spell on the stack and then its trigger on the stack (rows 208-210) the engine offered ONLY Grinding Station: Tainted
  Pact ({1}{B}) was not in `legal.choices`, although Signet and Mox Opal were untapped and Mox Opal's metalcraft read 3. At row 212/214 (trigger
  gone) Pact reappeared. I could not determine why from the logs (bridge/engine playability with a non-empty stack, or Mox Opal). The bot never
  had a chance to respond. Oracle's trigger put Dark Ritual on top (row 211) and the attempt just ended; Oracle then chump-blocked and died (row 234).
- Interaction: nobody countered anything. Sisay looted away Mental Misstep (R4), Fierce Guardianship (R5) and Pact of Negation (R7, row 291
  "least useful (1.0)") and held Ertai Resurrected R3-R11. BlueFarm never had open mana for Flusterstorm. RogThras cast Veil of Summer on an
  empty stack on R2 as "card advantage" (row 42). No Pact of Negation was cast by anyone. No suicidal life payments except mistake 2;
  BlueFarm declined Phyrexian Dismember payments at 3 life (rows 263-264), correctly.

## 4. Biggest mistakes

1. BlueFarm's Oracle line: the planner thinks it is ready when it is not, then spends the "line mana" on other things.
   Evidence: row 125 `[win_planner] oracle_pact: Cabal Ritual for the line's mana`, plan `stage: ready, mana: 3`; row 127 `[creature] develop
   Grinding Station`, plan drops to `develop, mana 1`; row 131 Rain of Filth. Causes:
   a) `plans.py:262-264`: when the board cannot pay, `mana.total + extra_units >= cost.total` and only the coloured pips are tested against the
      board WITHOUT removing the sources that will be tapped to cast the Ritual (those are the blue ones). Cabal Ritual nets +1 and that unit is B, but
      Oracle needs UU. `mana.py:335-375` (`hand_fast_mana_units`) makes the +1 unit; nothing checks colour after paying for it.
   b) `specialists.py:363-370` casts the hand mana card at score 45 with no check that the line becomes payable afterwards or that the
      mana is spent this turn on the line; the Ritual mana empties into the next best play (rows 127, 131).
   c) `ReservationSpecialist` (`specialists.py:1192-1222`) only runs while stage is READY/RISKY/TUTOR (line 1203). After the Ritual the stage is
      `develop`, so the reserve vanishes exactly when it is needed.
   Fix: make `plans.py` readiness simulate the sequence (tap sources for the ritual first, then test the full cost incl. colours); in
   `WinPlannerSpecialist` only cast a ritual when that simulation says READY and set a one-turn "reserve" flag that keeps `ReservationSpecialist`
   active for the rest of the turn (use `st.plan.status == "executing"` as a second gate at line 1203).
2. RogThras killed itself at 1 life. Row 449 (R11, life 1 after Sisay's swing) casts Sowing Mycospawn kicked, rationale
   `assembly/creature/ramp`; events 1607/1664: City of Brass tapped, trigger resolved, "RogThras lost the game due life is 0 or less", then
   "Sisay has won". Sisay was going to swing again, so it is not a clean throw, but it handed over the finish. Fix: `combo.py:341-403`
   (`PaymentSpecialist`) already has `PAIN_WORDS`; add City of Brass / Mana Confluence style "deals 1 damage to you" lands and forbid
   them when `life <= pain count + 1`, and make `mana.py` units for those lands unavailable below that life (same rule for Breeding Pool shock-ins).
3. Sisay's Ertai Resurrected destroyed its own Selvala. Rows 542-543: mode "Destroy another target creature" chosen (score from
   `generalist/specialists.py:1246-1275` `_modes`, "destroy target" scores up), then target `beneficial_friendly_permanent: Selvala (ours)`
   (`generalist/specialists.py:678-679`: prompt text has no "you don't control", so intent falls through). Ertai is typed `counterspell`
   only (`roles.py:58`), so the stack specialist never considered countering RogThras's Mycospawn trigger either. Fix: for destroy/exile
   modes force target intent to harmful_opposing_permanent and never pick own permanents; add a `removal` role to Ertai.
   Minor: Thrasios recast into the legend rule on R7/R8 (events 857-866; looks like a Mockingbird copy, not verified), Veil of Summer cast to cantrip.

## 5. Decisions and latency (`latency_ms`, bot think time per decision)

| seat | decisions | competitive/deterministic | mean ms | p95 ms |
|---|---|---|---|---|
| 0 BlueFarm | 282 | 227 / 55 | 2.7 | 3.9 |
| 1 Kinnan | 372 | 144 / 228 | 2.4 | 4.0 |
| 2 Sisay | 552 | 286 / 266 | 2.8 | 4.6 |
| 3 RogThras | 467 | 234 / 233 | 2.9 | 4.1 |
No invalid attempts, no fallbacks. Per-round decision counts peak at 99 (Sisay R9), so no stall or loop.
