# Round 21: what is still to do

Written 25 December 2026, when work changed from many agents at once to one at a time.
Verdicts and findings: `CommanderAILab-perfbase/runs/tr-r20/verdicts`. Row = seat:row.

## Do before round 21 (in this order)

1. **Birgi read as a tap source** (`source_for_permanent`, `csi/model.py`): tr-r20-ia-fresh-06 s2:67-70. Certain missed win. A trigger is not a tap source.
2. **Fetch land held for a card already drawn**: tr-r20-ia-fresh-03 s2:39, tr-r20-gf-seen-01 s3:23-26. The frozen staple code takes last turn's top tutor for a new one. New `csi/top_card.py`, one call in `player.py`; the hold stays while the card is on top.
3. **Lavinia vetoed in goldfish mode** (a step of the own plan is never interaction): tr-r20-gf-fresh-01 s1:29-42. Started, uncommitted: `csi/goldfish.py`, `csi/sis_ahead.py`, `tests/test_plan_step.py`, `tests/fixtures/sis-plan-step-rows.json`.
4. **Bargained Beseech the Mirror** takes a card for the hand, not the one cast free: tr-r20-ia-fresh-05 s3:67-71.
5. **What pays for or goes with an answer**: Mindbreak Trap exiled to Force of Negation (ia-fresh-07 s2:40), Force of Will put back by Brainstorm (ia-fresh-08 s1:105-113), Lotus Petal kept beside An Offer You Can't Refuse (ia-fresh-06 s1:158, 173). One shared ranking; `spare.py` in the scratchpad is a start.
6. **Pact of Negation for a win found by the development search**: ia-fresh-05 s0:137-140.
7. **The reserve for a held answer blocks the whole own turn** (F-175): tr-r20-ia-fresh-04 s1:163-173 (The One Ring and eight mana unused at 2 life), s3:212-214. A play that other mana pays, or that saves us, goes. Do this one early: it is the round's most harmful rule.
8. **Payment spares the answer's colour**, and what the strategy holds is what the payment leaves: ia-seen-09 s1:27-34.
9. **One graveyard land counted twice** for Deathrite Shaman (F-172): ia-fresh-04 s2:116-126, a certain missed win.
10. **RogThras**, started, uncommitted: `csi/rogthras.py`, `tests/test_rog_round20.py`, `tests/fixtures/rog-round20.json` (Veil of Summer released by a Treasure trigger, ia-seen-07 s0:125).

## Later rounds

- Value of draw engines (`csi_engine_draws`, 1.5 cards per cycle); Necropotence with an extra turn or flash win at the end step (ia-seen-07 s3:174-245).
- Attackers whose mana the plan needs (ia-fresh-09 s1:158-168); attackers spread for Tymna (gf-fresh-03 s0:63-66); mana and land drop kept for Tymna's draw (gf-fresh-03 s0:53-57, ia-fresh-02 s2:67).
- The One Ring unused (ia-seen-08 s2:246-305); Mana Vault paid in the upkeep and cast before Sol Ring (ia-fresh-06 s2:6-8, 115-119); rituals burned for nothing (ia-seen-03 s1:14-16, ia-fresh-03 s2:40-42).
- Redirect at a mana untap in a win (ia-seen-01 s1:87); Copy Enchantment with nothing to copy (ia-fresh-08 s1:60); routes a deck does not hold (F-137, 4 lines in `context.py`).
- Opponents' clock: attempts follow 30% of looks at 1.0 to 1.25 turns and 17% at 1.25 to 1.75, so the cut at 1.0 is wrong; no price tried for holding beat today's rule. 138 of 1,175 turns tapped out with an answer in hand, 510 had no counter at all.
- Primers, measured without opponents: P-18 and P-19 no change.
- `csi/turbo_far.py` with `tests/fixtures/rogsi-round16-rows.json` (ritual into Necropotence, F-035): draft, unreviewed, not called.

## From the engine replays of 25 December (runs/branch-v9-*, commit 60f977d)

- Every fix replayed did what it promised at its moment. `p239:1,GREEN` pays Training Grounds through Talon Gates; `mana:p239:1` floated first is refused.
- **Hullbreaker Horror's trigger got no mode** when Mental Misstep stood against Kinnan's Sol Ring (branch-v9-kinnan, row 105, "no further mode"): its first mode returns a spell we do not control. RogSi then turned Kinnan's Force of Negation onto the Sol Ring. Before or with round 21 if small.
- Open: whether RogThras still wins tr-r17-gf-fresh-03 on its turn 4 (a better RogSi wins first).
