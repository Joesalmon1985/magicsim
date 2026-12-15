# Goldfish gate g1, Blue Farm: why 0 of 5 games won within 10 turns

Run: `runs/gate-g1-bluefarm/` (5 games, pilot seat shown below). Row numbers are 0-based lines in the pilot's
`decisions/seat<N>.jsonl`; "round" is the value of the row's `turn` field (the pilot's own turn count).

## Timeline per game

| Game | Seat | Opening | What actually happened | Plan stage over time |
|---|---|---|---|---|
| g01 | 0 | free mull of 4 lands + Signet + Silence (row 1), then a 0-lander, kept 5 cards (row 4) | One tutor all game (Beseech the Mirror, in hand from round 1). Castable with 7 mana in rounds 10 and 11 (rows 224, 262), never cast. Oracle and Consultation never seen. Board of 18 permanents, no plan. | dormant all game |
| g02 | 3 | mulled a keepable 7 (3 lands, Cabal Ritual, SSG, Enlightened Tutor; row 1), kept 5 | Gamble found Oracle (round 2), Consultation drawn round 3. Round 3 (row 44) the line started with 3 lands: Oracle resolved, Consultation could not be paid (row 45 shows no playable spell), trigger fizzled (look 2, no win). Oracle then sat on the battlefield, Consultation and Tainted Pact in hand for rounds 4-10. Round 9 (row 185) Diabolic Intent sacrificed the Oracle. | ready (round 3) then develop for 7 rounds |
| g03 | 2 | kept 7: Exotic Orchard, Scrubland, Mox Diamond, LED, Gamble, Vampiric, Diabolic Intent (row 1) | One real mana source from round 1 to 10. Mox Diamond binned unpaid (row 5). Vampiric (round 3) took Oracle; Diabolic Intent, Gamble, Tymna, Fellwar Stone, Intuition selected 3-5 times a round and none could be paid. Hand clogged, discarding from round 7. | dormant, then tutor from round 4 to the end |
| g04 | 1 | mull to 5 (rows 0, 1) | Intuition selected every round 5-7 and never payable. Demonic Tutor got Consultation round 8. Round 9 (row 158) the planner said ready with 2 real mana sources; Oracle cast, Consultation unpayable (row 160), trigger fizzled. Rounds 10-11 nothing left. | tutor rounds 5-8, ready round 9, develop after |
| g05 | 0 | mull to 4 cards (row 6) | Gifts Ungiven in hand from round 1, castable with 4 mana in round 4 and 6 mana in round 5; never cast, then exiled to Chrome Mox (row 102). Oracle only arrived round 10 (Vampiric), Consultation never. | dormant all game |

Reading: g02 and g04 had both combo cards in hand (g02 as early as round 3) and threw the win away. g01 and g05
held an uncast tutor for the whole game. g03 never had mana. Four of five games also began on 4-5 cards.

## Ranked mistakes

### 1. The line is started when the payoff cannot actually be paid (g02 row 44, g04 row 158) - 2 games, both had the win in hand

- g02 round 3, row 44. Hand: Demonic Consultation, Thassa's Oracle. Lands: Command Tower, Mana Confluence,
  Volcanic Island. Plan said `ready`, mana 3. The engine auto-paid Oracle's {U}{U} with Command Tower and Mana
  Confluence (snapshot seq 162: both tapped, Volcanic Island untapped), so the only land left made U/R and Consultation
  ({B}) was unpayable (row 45 has an empty choice list). The planner's mana matching was right that a payment
  existed (Volcanic U, Confluence U, Tower B); the pilot cannot choose which lands the engine taps.
  Oracle's trigger resolved with no response, the only Oracle was now stranded. Round-3 win lost.
- g04 round 9, row 158. Plan said `ready`, mana 4. Real sources were City of Brass and Underground Sea (2).
  The other two counted were Exotic Orchard and Mox Opal, which produced nothing (see item 2). Oracle took both
  real sources, Consultation unpayable (row 160 lists only Force of Will and Grinding Station).
- Responsible: `WinPlannerSpecialist.evaluate` specialists.py:360-398 (starts the line when stage is READY), stage
  computed in `evaluate_line` plans.py (mana_ok via `ManaPlan.can_pay`).
- Fix: (a) For a two-spell line, cast the colour-constrained payoff first when nothing can interfere (no untapped
  opposing mana, which is always true in the goldfish): Consultation naming a commander, then Oracle (Oracle's
  trigger then sees an empty library). Even in a real pod, check that the engine's likely payment leaves the payoff
  payable: require one spare source per payoff colour pip beyond what Oracle's pips can take, or only start with the
  Oracle-first ordering when every land that can make the payoff colour is not needed for UU. (b) After Oracle resolves with the
  trigger on the stack and the payoff not castable, nothing more can be done, so the check has to be before the cast.

### 2. "Phantom" mana counted as real, so the pilot tries unpayable spells forever and calls lines ready too early (g03, g04; also g05 Fellwar) - cost: whole games

- `source_options` mana.py:144 counts "{T}: Add one mana of any color that a land an opponent controls could
  produce" (Exotic Orchard, Fellwar Stone) as any colour. The inert seats have no lands, so these tap for nothing.
- Mox Opal on the battlefield is counted as one coloured mana regardless of metalcraft (the hand check at mana.py:353
  exists, the battlefield check does not). The card's own rules text carries "(current: 2)".
- Lion's Eye Diamond is in the engine's playable list too, but the pilot never uses it for mana, so any spell the
  engine lists only because of LED is unpayable.
- g03 effect: from round 4 to round 11 about 30 selections (Diabolic Intent, Gamble, Tymna, Fellwar, Intuition, Voice
  of Victory, SSG; rows 72-250) were chosen and silently failed (no cast in `game_events.jsonl`). In g04 Intuition was
  chosen 5 times (rows 80, 101, 106, 111, 116) and never paid; the pilot never found the cheaper real plays.
- Also inflates the mulligan keep count (g03 kept "2 lands, 2 fast mana": Exotic Orchard was a dead land and Mox
  Diamond costs a land, so one real land).
- Fix: in `source_options`/`build_plan` require at least one opposing untapped land whose rules produce mana for the
  Orchard/Fellwar clause (else no units); require three artifacts for Metalcraft text (parse "current: N" or count
  artifacts); drop LED from playable-mana estimates. Also: when a chosen spell fails to resolve to a cast (state
  unchanged), add it to a per-turn ban list so the loop cannot repeat it.

### 3. Tutors are not cast unless they are "hand/top/battlefield" tutors or the line has exactly one missing piece (g01 rows 225, 262; g05 rows 63, 78, 97) - 2 games

- `AssemblySpecialist.evaluate` specialists.py:439-449. A tutor gets a real score only when the best line is
  TUTOR/develop (exactly one missing piece), or when `role.dest in ("hand","top","battlefield")`. Beseech the Mirror
  (`exile_cast`), Intuition (`pile3`), Gifts Ungiven (`pile4`) fall through both branches when the line is
  `dormant` (both Oracle and Consultation missing), so they get no recommendation at all. Contributions for g01 row 262
  show only `priority` (pass, 1.0); for g05 row 63 only creature/card-advantage.
- g01: Beseech castable rounds 10-11 (7 mana, {1}{B}{B}{B}); it could fetch Oracle or Consultation, and Oracle could
  be cast free with a bargain sacrifice. Never cast. Black sources came late: BBB first possible round 10; the pilot
  did not prioritise them.
- g05: Gifts Ungiven castable round 4 (Sol Ring 2 + Underground Sea + Tundra) and round 5; it fetches Oracle,
  Consultation, Tainted Pact and a mana card in one spell. The pilot cast Gleaming Splendor (round 4) and Kraum
  (round 5) instead.
- Fix: in the `elif` branch accept `dest` in ("hand","top","battlefield","exile_cast","pile3","pile4"), and treat a
  DORMANT line with two missing pieces and a tutor that can find at least one of them as tutor-eligible (score ~6-12, above
  creature development at 5-8). Gifts and Beseech should score higher than a single-piece tutor because they find both.

### 4. Imprint / "may exile a card" choice picks the best card (g05 row 102)

- Chrome Mox's imprint choice ("Select a nonartifact, nonland card") was answered by the generic land/fetch scoring
  ("fetch Gifts Ungiven for needed colours", 2.0 + 1.8). Gifts Ungiven, the only tutor in hand, was exiled, and the
  pilot had no other way to find Oracle for the rest of the game. g01 row 10 did the same with Simian Spirit Guide
  (acceptable there, but by accident).
- Responsible: no competitive specialist handles imprint; falls to the `land`/`targeting` defaults. The staple agent has
  `imprint_candidates` (commander_lab/agents/staple/categories/mana.py:502, "never a plan piece").
- Fix: in `CedhTargetSpecialist.evaluate` (specialists.py:760) detect "imprint"/"exile a ... card from your hand" and
  score the cheapest non-plan, non-tutor card highest; refuse tutors and line pieces.

### 5. No recovery after the Oracle is on the battlefield; the Oracle itself is used as sacrifice fodder (g02 rows 103-245)

- After the fizzled line, g02 held Consultation + Tainted Pact + Snapback (castable free by exiling Mental Misstep) +
  9 mana in round 9. Snapback on its own Oracle, then Oracle + Consultation, wins. Instead the plan stayed `develop`
  ("Oracle missing", not in library, no tutor) for seven rounds, and at row 185 `SacrificeSpecialist` chose the
  Oracle as "lowest value (4.8)" for Diabolic Intent's cost, sending it to the graveyard.
- Responsible: planner has no "rebuy piece" step (bounce: Snapback, Chain of Vapor, Into the Flood Maw, Otawara
  channel, Mistrise Village); `SacrificeSpecialist` generalist/specialists.py:1014 does not protect line pieces.
- Fix: add `rebuy` handling to `evaluate_line` (a line piece on the battlefield + a bounce spell in hand = DEVELOP with
  a concrete step), and give pieces of the best line a large positive value in the sacrifice/discard evaluators.

### 6. Mulligans too aggressive; 4 of 5 games opened on 4-5 cards

- `CedhMulliganSpecialist` specialists.py:259-300. The score only rewards tutors, interaction, engines and line pieces;
  land and ramp count only as a pass/fail gate and +0.5 per fast mana. With the default aggression 4.0 a hand needs
  about two tutors to be kept at 7 cards.
- g02 row 1 (7 cards: Arid Mesa, Watery Grave, Otawara, Cabal Ritual, SSG, Enlightened Tutor, Grand Abolisher,
  score 3.0 vs 4.0) was thrown back; final hand 5 cards. g01 row 1 (4 lands, Arcane Signet, Ancient Tomb, Silence,
  Brain Freeze, free mulligan, 3.5 vs 5.0) thrown back, then a 0-lander. g05 row 0 (2 lands, Demonic Tutor, Fierce
  Guardianship, Redirect Lightning, Opposition Agent) mulled, ended on 4 cards.
- Fix: give credit for 2-4 lands with at least three sources (+2), and lower the 7-card threshold to ~2.5 (6-card to
  ~0.5), or make the threshold depend on the expected value of the next hand at that size.

### 7. Mox Diamond cast and then not paid for (g03 rows 2-5)

- `ramp` and `card_adviser` cast Mox Diamond ("permanent fast mana, deploy"); the next prompt "Discard land?" was
  answered no by the generalist catch-all (generalist/specialists.py:1214, "decline costs that hurt us"). The
  Mox went to the graveyard (events seq 2). The pilot held Exotic Orchard (dead) and Scrubland; discarding Orchard would
  have given two real mana on turn 1 instead of one.
- Fix: in `CedhAskSpecialist` answer yes to Mox Diamond's discard when a spare or dead land (Exotic Orchard here) is in
  hand; do not cast the Mox otherwise (staple agent logic at categories/mana.py:530-578 already does this).

### Smaller items

- The failed-cast loop means 3-5 wasted decisions per round in g03/g04, and the pilot never takes the cheaper real
  plays (e.g. g04 rounds 6-8 with two real mana).
- g03 cast Lion's Eye Diamond turn 1 for nothing (adviser -8 but the `ramp` specialist outbid it).
- g05 round 10 used Gleaming Splendor to give two opponents extra draws and ended with 12 cards, discarding Verdant
  Catacombs, Volcanic Island and others (row 243); harmless in the goldfish but shows hand-size control is missing.
- Underworld Breach lines are recognised, not executed, by design (not reported as a bug).
