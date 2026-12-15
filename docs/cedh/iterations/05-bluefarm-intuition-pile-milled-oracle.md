# Iteration 05, Blue Farm goldfish g01-b136: Intuition milled Thassa's Oracle, and nothing recovered it

Game: `runs/iter-05-goldfish-bluefarm/20261215-074627-g01-b136/`. Seat 0 BlueFarm (Kraum + Tymna) against three inert seats.
Row numbers are 0-based row indexes in `decisions/seat0.jsonl`. The "turn" field in decision rows is the round minus 1
(row 282 says turn 6 and is round 7). I use the round numbers from `scripts/game_timeline.py` below.

## 1. How it won, and when

- Won by creature combat damage only. No combo attempt, no Ad Nauseam, no Breach line, no Brain Freeze.
- Kill order: Kinnan (round 13), RogThras and Sisay by round 14, 55 player-turns in total.
- Attackers over time: Lotho + Simian Spirit Guide (round 5), Orcish Bowmasters and an Orc Army (round 7), Tymna (round 8),
  Kraum (round 10), Ranger-Captain and Esper Sentinel (rounds 12-13). One opponent was attacked at a time.
- Damage on the way: Necropotence took BlueFarm from 37 to 14 life in round 6 (see mistake 3).

## 2. Plan by round (plan JSON `plan.line`, `plan.stage`, `plan.lines`)

| Round | Rows | Plan stage / lines | What was true |
|---|---|---|---|
| 1-6 (own turns 2-6) | 11-95 | `oracle_consultation` dormant, only `breach_grinding_station: tutor` | Hand: Intuition, Mana Vault, Necropotence, Breach, SSG, fetches. No Oracle or payoff in hand. Round 6 (row 98) cast Necropotence. |
| 6 end step | 219 | (cleanup) | Necropotence draws land in hand. Consultation and Diabolic Intent arrive here (first seen in hand at rows 218-219). |
| 7 | 282 | `oracle_consultation: tutor`, `breach_grinding_station: ready` | Missing 1 piece (Oracle). Row 282 casts Intuition. |
| 7 | 318 | `oracle_consultation: develop` | Oracle and Tainted Pact are in the graveyard. The line is stuck for the rest of the game. |
| 8-15 | 344-733 | `oracle_consultation: develop`, `breach_grinding_station: develop`, `tithe_breach_wheel: develop` (from round 11) | Plan mana climbs 5, 7, 10, 15, 18. Consultation, Breach, Mnemonic Betrayal sit in hand to the end. |

The oracle line was never READY. It was `dormant` while the pieces were not seen, `tutor` for one decision, then `develop` for 8 rounds.
`develop` here means the planner is waiting for a card it can no longer fetch.

Combo piece locations:
- Thassa's Oracle: library for rounds 1-7. It was not among the 24 Necropotence cards. Revealed by Intuition at row 285 and put in the graveyard. Graveyard to the end.
- Demonic Consultation: in hand from the round 6 end step (row 219) and never cast.
- Tainted Pact: library, then graveyard with Oracle in round 7.
- Demonic Tutor, Vampiric Tutor, Imperial Seal, Enlightened Tutor, Mystical Tutor, Gamble, Gifts: never seen in hand. All 24 Necropotence cards were discarded or kept
  and none was one of these. Whether they were in the deck's bottom half I cannot tell.
- Diabolic Intent: in hand from round 6. Cast in round 9 (row 351) after Oracle was already in the graveyard. It fetched Lotus Petal ("combination piece" for Breach + Grinding Station).
- Mana was not the limit. At row 282 the plan counted 5 mana (Badlands, Scrubland, Tundra, Underground Sea, Exotic Orchard), growing to 18 by round 14.

## 3. First round it could plausibly have won with the combo

Round 7, the turn Intuition was cast. Diabolic Intent (2 mana, sacrifice Lotho or SSG) finds Oracle directly. Then Oracle (UU) and Consultation (B)
make 5 mana in total, which is exactly what the plan counted. Blue from Tundra and Underground Sea; black from Badlands and Scrubland. I did not run
the engine's payment check, so the colour split is my reading of the board, not verified.

## 4. Mistakes, ranked

### Mistake 1 (biggest): Intuition was chosen over a direct tutor and its pile had one winner plus two non-winners

- Row 282, round 7 upkeep, `Play instants and activated abilities`, decision `p40` (Intuition). Rationale: `assembly: tutor for Thassa's Oracle (oracle_consultation missing 1)`.
- Target prompts at rows 285-287 (`Select card (selected 0 of 3)`): Oracle ("completes oracle_consultation", 40), Tainted Pact ("combination piece", 25),
  Lion's Eye Diamond ("combination piece", 25). Sisay (inert) handed over LED. Oracle and Pact went to the graveyard.
- Why: `AssemblySpecialist.evaluate` (`commander_lab/agents/competitive/specialists.py:417-422`) gives every tutor that can find a missing piece the same score
  (12 when one piece is missing). It does not tell a single-pick tutor from a pile tutor where the opponent chooses. Diabolic Intent in the same hand
  scored the same and lost the tie to engine order. `_tutor_target` (`specialists.py:754-807`) has no pile logic. It fills the pile with other
  "pieces" (`want_pieces`, lines 758-787), which are not wins, so the opponent gets the worst card. Known and listed as P2 in `docs/cedh/cards/bluefarm.md:55`.
- Fix:
  1. In `assembly.evaluate`, when `role.get("dest")` is `pile3` or `pile4`, score it well below any castable single-pick tutor that can find the same piece
     (for example 12 to 4), and cast it only when no direct tutor is castable.
  2. In `_tutor_target`, when the search is a pile (message `selected N of 3`), fill the other slots with cards that cost the winner nothing:
     if the missing piece is a single card, the other two should be whatever we would be glad to have in the graveyard (Breach fodder, escape targets), not line pieces.
- Evidence this mattered: Oracle and Pact both sat in the graveyard from round 7. Compare iterations 02-04, where a single-pick tutor found Oracle by round 5-9.

### Mistake 2: no recovery once Oracle was in the graveyard (line stuck in `develop` for 8 rounds)

- Rows 318-733: `plan.line = oracle_consultation`, `stage = develop` every round, with Consultation, Underworld Breach and Mnemonic Betrayal in hand.
  Graveyard held 5-8 cards and the plan mana was 7-18 from round 9. Underworld Breach (2 mana) plus escaping Oracle (UU and three other graveyard cards)
  then Consultation in response to the trigger is a Breach-escape version of `oracle_consultation`. The deck has no such line, so it is never READY.
- Where: `data/cedh/lines.toml:28-45` (`oracle_consultation` and `oracle_pact` need both pieces in `hand`, no graveyard or escape zone).
  The five Breach lines (`lines.toml:62-123`) are `implemented = "documented"`, so the planner cannot execute them. The agent holds the Breach lines at `tutor`/`develop` forever.
- Fix: add an executable line `breach_oracle_consultation` (pieces Breach, Oracle in graveyard, Consultation in hand; steps: cast Breach, escape Oracle,
  respond with Consultation). Check the Breach end-step sacrifice is not a problem (it is not; the win happens on the stack). I did not test whether the executor can do an escape cast, so treat the step list as a design sketch.
- Also consider treating `develop` with the key piece in the graveyard as a reason to look for a recursion line instead of attacking for 8 rounds.

### Mistake 3: Necropotence activated 24 times in one turn, the per-turn cap never counted

- Rows 102-~190 (round 6 main phase). Rationale on every row: `Necropotence at N life, 0 this turn`, N from 36 down to 14. Life 37 to 14 (timeline: 23 losses to Necropotence).
  Cleanup then discarded 17 cards (rows 219-236) including Chrome Mox, Mox Diamond, Pact of Negation, Arcane Signet, and 7 lands.
- Why: `specialists.py:565` counts `ctx.memory.activations` by `"necro" in tx`, where `tx` is the first 60 characters of the ability text
  (`commander_lab/agents/generalist/player.py:138`). The ability text is "Pay 1 life: Exile the top card...", which does not contain "necro". The counter stays at 0, so
  the `necro_per_turn` cap of 6 never fires and only the life floor of 14 stops it. (The `"0 this turn"` in every rationale is the evidence; I did not run a test of the key.)
- Fix: key the count on the source card name (the activation tuple has `_cid`, and `ctx.memory` can map it to the card) or match `"exile the top card"` as the Thrasios code does with `"scry 1"` (line 602). Also stop when hand size would exceed 7 plus what mana can cast this turn.
- Impact here: the draw did not cause the missing combo (Oracle was never drawn), but it threw away 17 cards and 23 life for no benefit, and the same overdraw in a pod with attackers would lose the game.

### Not found: KeepSpecialist and the hand-cost protection

I found no evidence that `KeepSpecialist`, `hand_cost_prompt` or the `counter_castable`/`hand_fast_mana_units` change (ffe2645) hurt this game. Chrome Mox and Mox Diamond
were discarded at cleanup as "least useful (1.0)" (rows 226-227), but only after Necropotence had left 18 cards in hand, and neither was needed for the 5-mana line above.
The oracle line was `dormant` because no piece was visible, not because the mana plan under-counted.
The opening free mulligan (row 0, `cedh_mulligan: ... too few mana sources`) was reasonable; the 7-card keep (row 1) had 3 lands and 2 mana sources.

## 5. Decision counts and latency

- 743 decisions for seat 0: 683 competitive, 60 deterministic (forced or engine-listed passes). No invalid attempts.
- Latency over the 683 rows that record it: mean 1.90 ms, p95 3.3 ms, max 20.9 ms (row 285, the Oracle pile pick). Latency is not a concern.
- Game wall time 96.8 s for 55 player-turns.
