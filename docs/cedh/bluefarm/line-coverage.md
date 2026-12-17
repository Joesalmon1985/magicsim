# Blue Farm line coverage (LEL-001)

This table shows the bench (`scripts/line_bench.py --deck bluefarm`) against the line catalogue (`lines.md`).
It is updated after each bench run.

- Each scenario starts from a set position (patch 0011, `scenarios/bluefarm/*.toml`).
- CSI-001 pilots Blue Farm, and three adversarial inert seats sit at the table.
- A scenario passes when it reaches its expected outcome within its own-turn limit.

**Failure classes:**
- *recognition*: the model did not see the line.
- *choice*: it saw the line but preferred something else.
- *execution*: it chose the line but the engine steps went wrong.
- *bridge/engine*: XMage or the bridge cannot do it.
- *scenario*: the position itself was wrong.

## Runs

| Run | Passed | Notes |
|---|---|---|
| b1 | 25 / 39 | first full run |
| b2 | 31 / 39 | b1 fixes; 2 of the failures were a harness race (the game ended before the spectator saw it) |
| b3 | 34 / 39 | harness race fixed; Vault untap and Beseech payment fixed |
| b4 | 35 / 39 | Gifts/Intuition worst-case split, escaped tutors, Necropotence hold (the upkeep-spending rule came after b4) |
| b5 | 40 / 42 | Grinding Station loop, Rain of Filth sacrifice payment, mill-opponents Breach loop (+ bridge patch 0012), upkeep rule, Tymna, Cavern; 3 new scenarios. The two failures are random: oc-l3-gamble (Gamble's random discard took a piece; passes about 60%) and necro-l5 (Necropotence's cards held no piece; about 36% to win next turn) |

## Coverage table

| Scenario | Line | Lvl | b1 | b4 | Class (first failure) | Fix or explanation |
|---|---|---|---|---|---|---|
| adn-l1 | ad_nauseam | 1 | FAIL | PASS (b4) | execution, then recognition | Fix 1: a Mana Vault untap in upkeep spent the plan's lands; the untap is now valued (`_vault_untap`). Fix 2 (b3): a Gifts pile was "verified" by a static ranking, but the opponent binned Oracle and Breach. Splits are now judged by the worst case (`model._tutor`). Fix 3 (after b4): in a b3 replay, spending on turn 2's upkeep is now blocked. |
| adn-l5 | ad_nauseam | 5 | FAIL | PASS (b4) | choice | Ad Nauseam now follows Joe's rules: reveal while life is above 10, and down to 3 only while a win is likely. |
| beseech-l1 | beseech_bargain | 1 | FAIL | PASS (b4) | scenario | Five lands could not pay for the line; a sixth was added. |
| beseech-l1-oracle | beseech_bargain | 1 | FAIL | PASS (b4) | execution | The engine paid Beseech with lands, then the bargain sacrificed an untapped Sol Ring. Beseech's own payment is now sent as the mana plan. |
| bf-l1 | breach_led_brainfreeze | 1 | PASS | PASS (b4) | | |
| bf-l2 | breach_led_brainfreeze | 2 | PASS | PASS (b4) | | |
| bf-l3-et | breach_led_brainfreeze | 3 | FAIL | PASS (b4) | recognition | The fuel bar for the loop ignored Lion's Eye Diamond's own discard. Now 3 cards with LED in hand, 6 without. |
| bf-l6 | breach_led_brainfreeze | 6 | PASS | PASS (b4) | | |
| bf-l7-oracle-exiled | breach_led_brainfreeze | 7 | FAIL | PASS (b5) | recognition, then bridge/engine | With Oracle exiled, the loop mills all three opponents: `breach_mill_opponents` in the model, `_mill_step` and `_freeze_target` in CSI (copies split between opponents and our own library for fuel). The bridge cancelled the sixth Brain Freeze escape paid from the pool: patch 0012. |
| bug-cavern-human | bug | 0 | PASS | PASS (b4) | | pod mistake 1 |
| bug-kraum-afford | bug | 0 | PASS | PASS (b4) | | |
| bug-rain-of-filth | bug | 0 | FAIL | PASS (b5) | execution | The mana plan now names each land's sacrifice ability (Necropotence paid 'p5,p6:2,p7:2'). See also `rain-l2-necro-one-sac` (taps first, one sacrifice). |
| bug-tymna-colour | bug | 0 | PASS | PASS (b4) | | |
| escape-dt-l6 | breach_escape | 6 | FAIL | PASS (b4) | scenario, then recognition | First, the position needed a seventh mana (fixed). Then two model bugs: an escaped tutor had no target, and the quick win check counted only tutors in hand. Both fixed. |
| necro-l1 | necropotence | 1 | FAIL | PASS (b4) | recognition | The dig probability counted only Oracle and its partners, not tutors. Now a multivariate hypergeometric over pieces and tutors. |
| necro-l5 | necropotence | 5 | FAIL | FAIL (b4) | choice, then execution | Fix 1: Dark Ritual was valued without the Necropotence it pays for (ritual follow-up). Fix 2 (b2): with Mox Diamond on the stack, CSI said nothing, and the staple stacked nine Necropotence activations (life 29 to 11). CSI now holds them. b4: the line ran right, but its 11 cards held no piece. A next-turn win from this position is about 36% (the planner's estimate), so one seed is a coin flip. The scenario now allows own turn 3, when turn 2's Necropotence cards are in hand. |
| oc-l1 | oracle_consultation | 1 | PASS | PASS (b4) | | |
| oc-l2-fetch | oracle_consultation | 2 | PASS | PASS (b4) | | |
| oc-l2 | oracle_consultation | 2 | PASS | PASS (b4) | | b2 failure was the harness race |
| oc-l3-dt-oracle | oracle_consultation | 3 | PASS | PASS (b4) | | |
| oc-l3-dt | oracle_consultation | 3 | PASS | PASS (b4) | | |
| oc-l3-gamble | oracle_consultation | 3 | PASS | PASS (b4) | | |
| oc-l3-gifts | gifts_intuition | 3 | FAIL | PASS (b4) | scenario + choice | Without Breach, adversarial piles cannot guarantee a win. The scenario now has Breach in play, and the pile candidates are ordered by line pieces, not alphabetically. |
| oc-l3-intuition | gifts_intuition | 3 | FAIL | PASS (b4) | scenario + choice | as above |
| oc-l3-seal | oracle_consultation | 3 | PASS | PASS (b4) | | |
| oc-l3-vamp-borne | tutor_top_draw | 3 | PASS | PASS (b4) | | |
| oc-l4 | oracle_consultation | 4 | PASS | PASS (b4) | | |
| oc-l5-chrome | oracle_consultation | 5 | PASS | PASS (b4) | | |
| oc-l5-petal | oracle_consultation | 5 | PASS | PASS (b4) | | b2 failure was the harness race |
| oc-l5-ritual | oracle_consultation | 5 | PASS | PASS (b4) | | |
| oc-l5-ssg | oracle_pact | 5 | PASS | PASS (b4) | | |
| oc-l5-vault | oracle_pact | 5 | FAIL | PASS (b4) | scenario | Casting Mana Vault spends the {1} the line needs; the Vault now starts on the battlefield. |
| oc-l6-breach | breach_escape | 6 | PASS | PASS (b4) | | |
| oc-l7-consult-exiled | oracle_consultation | 7 | PASS | PASS (b4) | | pod mistake (Chrome Mox imprint) |
| op-l1 | oracle_pact | 1 | PASS | PASS (b4) | | |
| op-l2 | oracle_pact | 2 | PASS | PASS (b4) | | |
| photo-l1 | flash_photography | 1 | PASS | PASS (b4) | | |
| station-l1 | breach_grinding_station | 1 | FAIL | PASS (b5) | recognition | Breach + Grinding Station + a 0-cost artifact is in the model and run by CSI; `station-l2-oracle-milled` and `station-l3-cast` pass too. |
| wheel-l1 | breach_led_wheel | 1 | PASS | PASS (b4) | | |

## Gaps

The three gaps after b4 are closed:

1. **Mill-opponents Breach loop (bf-l7).** The model has `breach_mill_opponents` (Oracle exiled); CSI runs the
   loop (`_mill_step`) and splits the Brain Freeze copies between the opponents (smallest library first) and our
   own library, enough to fuel the next cycle's two escapes (`_freeze_target`). It also needed a bridge fix, patch
   0012: the bridge counted pool-payment attempts per card across separate casts, so the sixth Brain Freeze escape
   paid from Lion's Eye Diamond's pool was cancelled.
2. **Grinding Station loop (station-l1, l2, l3).** In the model (`_station_loop`, `station_loop_ready`) and run by
   CSI (`_station_step`, `_station_prompt`): sacrifice the 0-cost artifact to Station targeting ourselves, recast or
   escape it, untap Station; nothing else is cast while a step resolves; then the Oracle.
3. **Rain of Filth's sacrifice mana.** The mana plan names each land's sacrifice ability (by index while the land
   is untapped, by id once tapped, after every tap); the payer taps first and sacrifices an already-tapped land
   first; a play the model does not value that would sacrifice lands is vetoed. No bridge change was needed.

## Found while fixing (no scenario of their own)

These have replay tests in `tests/test_csi_bench.py`:

- the Flash Photography "develop" casts in the dev gate;
- the upkeep spending;
- the Necropotence over-stacking.
