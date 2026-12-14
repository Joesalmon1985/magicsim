# Iteration 01 - Sisay goldfish game: Sisay paid for her own tutor with life until she died

Game: `runs/iter-01-goldfish-sisay/20261214-231306-g01-daf6/` (goldfish: Sisay against three inert seats).
Sources read: `decisions/seat2.jsonl` (597 rows), `privileged/game_events.jsonl`, `scripts/game_timeline.py` output.
Line numbers below are from the working tree as it stood when this was written (specialists.py has uncommitted edits).

## 1. Result and cause of death

- Winner: Kinnan, an inert seat, by default. Sisay was eliminated last, in round 15, before Kinnan did anything.
- Elimination order: BlueFarm (round 13, Sisay's attack), RogThras (round 14, Sisay's attack), Sisay (round 15).
- Sisay killed two of three opponents with 6-7 attackers. Kinnan was at 29 (last hit in round 9) and was still alive
  when she died at the start of her round-15 turn.
- **Cause of death: self-inflicted life loss from the mana she used to pay for her own tutor ability.** Not decking,
  not Deadpool, not Ad Nauseam (Deadpool and Ad Nauseam never appeared on the board or in the log).
- Life at the start of each of Sisay's turns: R3 37, R7 36, R8 32, R9 29, R10 25, R11 20, R12 16,
  R13 12, R14 8, R15 4, then 0. From round 7 she lost 4 life net every round and it was never regained.
- Final blow (decisions 587-595, round 15, her own UPKEEP, life 4): she activated Sisay's `{W}{U}{B}{R}{G}` tutor
  ability and paid with Tarnished Citadel (its any-colour mode deals 3 to you, 4 -> 1) then Mana Confluence
  (pay 1, 1 -> 0). The log shows "Sisay loses 3 life from Tarnished Citadel", "loses 1 life from Mana Confluence",
  "Sisay has lost the game". She had no untapped need to do this: the board had ~25 permanents and plan mana of 46.
- Where the life went on resolved activations: Tarnished Citadel 3 + Mana Confluence 1 every time, plus Mount Doom
  (`{T}, pay 1 life: add {B}`) 1-2 per turn from round 9. Mana Confluence/Citadel were tapped for the colours of the
  five-colour cost, and Mount Doom as filler. Other small losses: Citadel 3 for the commander cast (round 3), Misty
  Rainforest 1 (round 5).
- Rolled-back payments: the timeline also shows "loses 3 life from Tarnished Citadel" on opponents' turns, but those
  are attempted activations the engine cancelled and rolled back (life in the observation goes e.g. 37 -> 33 -> 37 at
  decisions 93-96, and each of rounds 4-6 starts and ends at the same life despite the log lines). They cost
  decisions, not life. Only resolved activations cost life.

## 2. What Sisay did

- Mulligan: kept (score 7.0 vs 5.0). R1: Chrome Mox (imprinting Tataru Taru), Gemstone Caverns, Esper Sentinel.
  R2: Taiga, Cryptolith Rite, Demonic Tutor for Marvin. R3: Marvin, Tarnished Citadel, commander (Citadel 3 life).
  R4: Mana Confluence. R5: Misty Rainforest (fetched Bayou). R6: Relic of Legends. R7: Gaea's Cradle. R8: Eladamri's Call
  for Ioreth, cast Ioreth. R9: Mount Doom. R10: Elvish Spirit Guide. R11: nothing new cast. R12: City of Brass.
  R13: Chord of Calling (X=4) for Bloom Tender. R14: Mystic Remora.
- Sisay's tutor ability: 30 attempts started (decisions with rationale "Sisay: tutor the next legendary of the chain"),
  **7 resolved**, all on her own turn, one per turn from round 7 to 14:

  | Round | Fetched (put onto battlefield) | MV limit (her power - 1) | Life after |
  |---|---|---|---|
  | 7 | Boseiju, Who Endures | <2 | 32 |
  | 9 | Lotho, Corrupt Shirriff | <3 (decision 271) | 25 |
  | 10 | Derevi, Empyrial Tactician | <5 | 21 |
  | 11 | Emiel the Blessed | <6 | 16 |
  | 12 | Selvala, Heart of the Wilds | <6 | 12 |
  | 13 | Tyvar, Jubilant Brawler (Bloom Tender came from Chord of Calling) | <6 | 8 |
  | 14 | Ertai Resurrected | <6 | 4 |

  Her power was 2 in rounds 3-7 (no other legendary permanent had colour: Boseiju is a land and colourless), 3 in
  round 9, then 6 from round 10 on. Attempts in rounds 4-6 and 8 and all opponent-turn attempts never resolved (see 4).
- Combo pieces and when they were on the battlefield:
  - Marvin R3 (Demonic Tutor R2). Ioreth R8 (natural draw of Eladamri's Call). Combination B pieces: R8.
  - Gaea's Cradle R7, Derevi R10, Emiel R11, Selvala R12, Bloom Tender R13, Tyvar R13, Mount Doom R9.
  - Plan stages (`plan` field): marvin_ioreth "develop" R4-R7, "tutor" R8, "ready" from R9. derevi_emiel_cradle and
    derevi_emiel_selvala "ready" by R12, derevi_emiel_bloomtender "ready" R14. Nothing ever ran the loops (expected:
    no loop code in this version).
- Mount Doom was only used as a pain-mana source, never for `{1}{B}{R}, {T}: 1 damage`.

## 3. Earliest plausible assembly

- Combination B (Marvin + Ioreth + a legendary creature with a mana ability): Marvin untapped since R3, Ioreth cast
  R8 so it can tap from **R9 (her turn)**. Sisay herself is a legendary creature that taps for any colour through
  Cryptolith Rite (observation lists "{T}: Add one mana of any color" on her). The agent's own plan marked the line
  "ready" at decision 255 (R9 precombat main). Not tested in this game; per the design check it needs the creatures
  to be able to tap, which they could on R9.
- Combination A, Cradle variant (Derevi + Emiel + Gaea's Cradle, needs 4+ creatures): Cradle R7, Derevi R10, Emiel
  R11 (8 creatures then). So **R11** right after the Emiel tutor resolved; Selvala variant R12; Bloom Tender variant R13.
  The design check says Bloom Tender nets mana only with four or more colours; she had that by R12.
- Could it have been earlier? Demonic Tutor on R2 fetched Marvin (reasonable). Ioreth (MV 3) was out of Sisay's reach
  until power 4. The limiting factor was the draw of Eladamri's Call on R8, not mana. With the two-tutor start
  (R2 Demonic Tutor + one more tutor) an R5-R6 Combination B is imaginable, but I did not find evidence of one in
  this hand (hand each turn: Abrupt Decay, Mindbreak Trap and one new card; hand was otherwise empty).

## 4. Biggest mistakes, ranked

**1. Paying life for every tutor activation, and ignoring life entirely when choosing to activate or how to pay.**
- Evidence: decisions 587-595 (R15 upkeep, life 4) rationale "card_adviser: Sisay: tutor the next legendary of the
  chain" then mana choices "mana: produce the colour our hand needs" picking Tarnished Citadel `choice 1`
  (any colour, 3 damage) and Mana Confluence. Same pattern R7-R14 at 4-5 life per resolved tutor.
- Responsible: `commander_lab/agents/competitive/specialists.py:530-532` scores the ability +7.0 if
  `st.mana.can_pay({W}{U}{B}{R}{G})` and never looks at life or at what the payment will cost in life. Colour/source
  choice during payment is the generalist `ManaSpecialist` (`commander_lab/agents/generalist/specialists.py:328-368`),
  which scores sources by colour only; it has no concept of "pain" sources (Citadel, Mana Confluence, City of Brass,
  Mount Doom, Misty) versus free ones (Cryptolith Rite creatures, Relic of Legends, Bayou, Taiga).
- Fix: (a) before activating, compute the life cost of the cheapest payment and refuse if life - cost < a floor
  (say 10); (b) in the mana specialist rank sources: free first, then life-cost 1, then Citadel's 3; (c) hard stop:
  never activate when the cost can reach life <= 0. At R15 there were more than five free coloured sources
  (all creatures via Cryptolith Rite, Relic of Legends) so paying free was possible all game from R10 on.
  Also: once a line is "ready" (marvin_ioreth from R9) and has no loop code, stop paying life for more value
  tutors; she tutored five more times after R9 and died while "ready".

**2. Starting activations that cannot complete, on every priority pass (opponents' turns, her own upkeep).**
- Evidence: 30 attempts for 7 resolved. Example R5-R6: decisions 108-112, 116-120, 124-128, 150-155, 159-164,
  168-173, each paying through Taiga, Marvin, Citadel then rolled back (life 36 -> 32 -> 36). About 9 decisions per
  failed attempt; a large share of the 597 decisions is this churn (not counted exactly). Why the engine cancels: unclear. The same
  colour index (`choice '1'`, later `'4'`) is picked for every mana choice, which suggests the payment never gets all
  five colours, but I did not confirm that.
- Responsible: the same `can_pay` gate (`specialists.py:530-531`) believes the five colours are payable when the engine
  disagrees, and nothing remembers "this ability failed this turn". The R15 death was exactly one of these started at
  upkeep, with nothing to gain at that moment.
- Fix: after a rolled-back payment (life restored, ability not on the stack), blacklist the activation for the rest of
  the turn; only activate on her own main phase (or at the end of an opponent's turn if the loop is real); pass colour
  choices as a set covering W, U, B, R, G rather than one preferred colour.

**3. Weak value picks from the tutor and wasted combat triggers while at low life.**
- R7 Boseiju (colourless land, adds no power) at power 2; R14 Ertai Resurrected "protection" at 4 life with nothing
  to protect from (goldfish); R9 Lotho (adds a lose-1-life trigger on second spells). Mox Amber/Shang-Chi/Samut
  would have raised power or supported Combination B (Samut gives haste, per the design check).
  Rationale for Lotho: "cedh_target: card advantage". Responsible: `cedh_target` scoring (not read in depth; I did
  not open the file).
- R13/R14 Derevi triggers (decisions 481-501, 557-577): seven targets each of "Gaea's Cradle (ours) value 0.8",
  tapping and untapping our own Cradle in a loop of "Untap that permanent? yes / Tap that permanent? yes". Harmless
  but pointless; it should untap Mount Doom/Selvala or a mana creature, or skip.

## 5. Decisions and latency

- Seat 2 decisions: 597 total (515 competitive, 82 deterministic forced/pass). Types: SELECT 309, CHOOSE_ABILITY 100,
  CHOOSE_CHOICE 97, TARGET 55, ASK 33, GET_MULTI_AMOUNT 2, GET_AMOUNT 1.
- `latency_ms`: mean 1.99 ms, p95 3.0 ms, max 51.9 ms (rules-based, no model calls).
- Game: 54 player-turns (15 rounds), 68.4 s wall time, 0 invalid decision attempts.

## Suggested next steps (smallest first)

1. Life-aware payment for Sisay's ability (see mistake 1). This alone keeps her alive: Kinnan was at 29 with her
   7 attackers still on board, so she would likely have won within a round or two.
2. Per-turn blacklist for rolled-back activations (mistake 2).
3. Add the Combination B loop (R9) and Cradle loop (R11) as the real fix; those would have ended the game before
   life mattered.
