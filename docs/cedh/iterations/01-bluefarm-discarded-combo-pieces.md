# Iteration 01: Blue Farm goldfish, game g01-3259

Run: `runs/iter-01-goldfish-bluefarm/20261214-231000-g01-3259/`. "T" below is the `turn` field in `decisions/seat0.jsonl`.
The timeline script's round number is one higher (decision T16 is "Round 17" in the timeline). Row numbers are 0-based
indexes into seat0.jsonl.

## 1. Winner and how
BlueFarm (seat 0) won in timeline Round 35 (its 35th turn; 127 player-turns in total) by combat damage, with no combo.
Kraum, Ranger-Captain of Eos, Opposition Agent, Orcish Bowmasters, Esper Sentinel and an Orc Army token attacked every turn.
Kinnan died in Round 29, Sisay in Round 32 and RogThras in Round 35. The inert seats never blocked or cast anything.
The pilot never reached a combo stage (see 2) and never attempted either line.

## 2. The pilot's plan over the game
- Plan lines seen in the `plan` field: `oracle_consultation` and `oracle_pact`. Across 688 plan-bearing decisions the stage was
  never `ready`. It was develop 528 times, tutor 97, dormant 63.
- Pieces in hand: Demonic Consultation from T5 (row 81) and Tainted Pact from T7 (row 105). Thassa's Oracle was missing until the
  Vampiric Tutor at T16 (row 225) fetched it, and it was drawn at T17 (row 243). Pact was in hand T7 to T20, Oracle T17 to T31.
- Tutors in hand: Vampiric Tutor from T12 (row 170), Beseech the Mirror from T10 (row 145), Enlightened Tutor and Gifts Ungiven
  (Gifts in hand T20 to T34, never cast). Only one tutor was cast in 34 turns: Vampiric Tutor at T16 for Thassa's Oracle,
  paid with a Lotus Petal. Demonic Tutor was cast at T34, in the winning turn.
- Mana development: land drops stalled at 3 lands plus Sol Ring until about T26. Rhystic Study, Grinding Station, Mystic Remora,
  Lion's Eye Diamond and Smothering Tithe were cast instead. The commander cast attempts at T19 to T21 (rows 278-294) did not resolve.
  Kraum was only on the battlefield much later.

## 3. First turn it could have won
Honest answer: no turn in this game, because the colours were missing.
- Best candidate, T17 (row 243): Oracle + Tainted Pact in hand, untapped: Exotic Orchard, Mistrise Village, Plateau, Sol Ring
  (observation `untapped_lands` = 3). Plan: `oracle_pact`, stage `develop`, mana 5. The win needs {U}{U} (Oracle) + {1}{B}
  (Pact), and the lands give U (Mistrise), R/W (Plateau), CC (Sol Ring), and Exotic Orchard makes nothing because the
  inert seats control no lands. So `evaluate_line` correctly returned DEVELOP, with `mana_ok` false
  (plans.py:255-259), not READY. WinPlanner could not fire. That part of the logic is right.
- Real cause: the pilot never had U+U+B at once. Even so it never tried to fix that (see mistakes 1 and 2).
- The pieces were there earlier in another form: T7 to T11 Consultation + Pact in hand (rows 105-157), stage `develop`
  then `tutor`. A black source plus Vampiric Tutor (in hand T12) or Beseech would have found Oracle. Vampiric
  was not even a legal play at T12-T15 (rows 170, 183, 196, 209: legal plays were only Grinding Station and Mistrise
  Village), again because no {B}.
- First turn it genuinely could have been winning: not determinable from this data, but with a Scrubland or Tundra fetch at
  T2 and the pieces kept, a win around T14-T17 looks plausible. Treat this as a hypothesis, not a fact.

## 4. Biggest mistakes, ranked
1. Combo pieces discarded at cleanup (permanent loss of the line). The cleanup discard picks "lowest value" with no knowledge of the plan.
   - T12 row 173: hand of 8, discarded Demonic Consultation ("least useful (1.4)"). `oracle_consultation` goes `dormant` after this.
   - T20 row 298: discarded Tainted Pact (1.8), keeping Beseech the Mirror, Fierce Guardianship, Mindbreak Trap, Mnemonic Betrayal,
     Ranger-Captain. That killed `oracle_pact`.
   - T31 row 712: discarded Thassa's Oracle (1.8). Pieces remain in graveyard; no line was ever possible again (`dormant`).
   - Responsible: `SacrificeSpecialist` in the shared generalist code, commander_lab/agents/generalist/specialists.py:996-1030,
     especially line 1025 (`v = 1.0 + mv*0.4 + value_bonus`: cheap cards are the least useful). The competitive agent has no
     cEDH specialist for `discard`/`bottom` choices, and `ReservationSpecialist` (specialists.py:919-950) only vetoes casts.
   - Fix: add a cEDH discard/bottom specialist: pieces of the best or any live line, and tutors that find them, get a huge
     value; counters like Mental Misstep, Redirect Lightning and Into the Flood Maw go first. Better still, spend cards
     before cleanup instead of sitting on 8.
2. Colour-blind land selection: Windswept Heath fetched Plateau (R/W) when Tundra and Scrubland were offered.
   - T2 row 37: legal choices `['Plateau','Scrubland','Tundra']`, chosen Plateau, rationale "tutor target Plateau: mana
     development; [land] fetch Plateau for needed colours" (the "needed colours" text is not backed by a real check).
   - Responsible: `_tutor_target` in CedhTargetSpecialist, specialists.py:707-709: every land scores a flat 12.0 ("mana
     development") and ties go to engine order (`1.0 - i*0.001`), so the alphabetically first land wins. No colour
     check against the line's cost ({U}{U}, {B}).
   - Fix: when a land is a candidate, score each by how many missing colours of the best line (or of the hand) it adds
     (use `mana.can_pay` / `_colored_only` helpers in plans.py:270). Also bias towards dual lands with the commander colours (U/B first).
3. The plan never reacts to "mana short" (colour shortage). `evaluate_line` records `reasons.append("mana short for ...")`
   (plans.py:259) but nothing in specialists.py reads `reasons` or `mana_ok` to change play. For about 15 turns with
   Consultation/Pact and Vampiric Tutor in hand the stage was `develop` while the pilot cast Rhystic Study, Grinding
   Station, Mystic Remora, Lion's Eye Diamond and Lotus Petal and never prioritised a coloured source. Lotus Petal was
   also bottomed during mulligans (rows 2, 4) and used up at T16.
   - Fix: add a "colour fix" recommendation for the best line when `not mana_ok`: prefer lands, Mox Diamond, Chrome Mox, signet
     and so on that supply the missing colour, and hold coloured fast mana for the line.

## 5. Mulligans
Four mulligans (one free, then 6, 5, 4), final keep of 4 cards: Exotic Orchard, Rhystic Study, Sol Ring, Windswept Heath.
- Row 0, 7 cards: Command Tower, Enlightened Tutor, Mayhem Devil, Mox Diamond, Silence, Tainted Pact, Windswept Heath.
  The agent said "mulligan: 2 lands, 1 fast mana/dorks, 1 tutors, 1 interaction". A human cEDH player would likely keep this: it has two
  lands, Mox Diamond, a tutor, Pact and Silence. Questionable (free mulligan threshold +1, specialists.py:286-290).
- Row 1, 7: Bloodstained Mire, Consultation, Fellwar Stone, Force of Will, Mindbreak Trap, Redirect Lightning, Underworld
  Breach: one land and a Stone: fair mulligan.
- Row 3, 6 cards after bottoming Lotus Petal: Culling the Weak, Final Fortune, Gemstone Caverns, Mnemonic Betrayal, Tainted Pact,
  Verdant Catacombs: mulliganed ("2 lands, 1 fast mana"). Borderline; a 6-card with 2 lands, Gemstone Caverns and Pact is
  playable in cEDH.
- Row 6: the 7 drawn were Ad Nauseam, Ancient Tomb, Flash Photography, Grinding Station, Lotus Petal, Professional
  Face-Breaker, Thassa's Oracle; it bottomed Lotus Petal and Flash Photography first, leaving only Ancient Tomb as a source, then mulliganed
  to 4 for "too few mana sources". The bottoming step (SacrificeSpecialist again, "bottom: Lotus Petal is the least useful
  (1.0)", rows 2 and 4) throws out cheap mana first, which then makes the keep decision fail.
  Hands after those picks may have been keepable if Petal had been kept; unclear without re-running the draws.
- Verdict: the 4-card keep is forced by the earlier choices. Biggest problem is the bottom choice, not the thresholds.

## 6. Decisions and latency
- 763 decisions in seat0.jsonl: 611 GAME_SELECT, 78 GAME_TARGET, 47 GAME_ASK, 15 GAME_CHOOSE_CHOICE, 12 GAME_CHOOSE_ABILITY.
  The summary counts 688 competitive and 75 deterministic (forced) decisions.
- Latency (688 rows with a `latency_ms`; the 75 forced rows have none): mean 2.0 ms, p95 3.6 ms, max 16.5 ms. Agent
  thinking time is not an issue; the 103.6 s game time is the engine.
- No invalid attempts (summary.md).
- Dead time: most T1-T20 rows are "pass: engine lists no playable spells" or "pass priority" (only about 190 rows are a real
  play), because the pilot was colour-starved and kept 7-8 cards.
