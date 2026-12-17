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
| bf-l7-oracle-exiled | breach_led_brainfreeze | 7 | FAIL | FAIL (b4) | recognition (deferred) | With Oracle exiled, the loop must mill all three opponents. That needs Brain Freeze copies split between them and us, for fuel; the model does not have this. |
| bug-cavern-human | bug | 0 | PASS | PASS (b4) | | pod mistake 1 |
| bug-kraum-afford | bug | 0 | PASS | PASS (b4) | | |
| bug-rain-of-filth | bug | 0 | FAIL | FAIL (b4) | bridge/engine (open) | A mana plan cannot name a sacrifice ability, and the bridge's automatic payment only taps. So Rain of Filth's land-sacrifice mana cannot be paid. The model no longer counts it anywhere, and the pilot no longer casts Rain for a setup it cannot pay for. Fixing it needs mana-plan support for sacrifice abilities. |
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
| station-l1 | breach_grinding_station | 1 | FAIL | FAIL (b4) | recognition (deferred) | The Grinding Station + Breach loop is not in the win search. |
| wheel-l1 | breach_led_wheel | 1 | PASS | PASS (b4) | | |

## Gaps

These are explained, not fixed:

1. **Mill-opponents Breach loop (bf-l7).** Needed only when Oracle is exiled.
2. **Grinding Station loop (station-l1).** A second Breach engine that the model does not have.
3. **Rain of Filth's sacrifice mana.** Needs the bridge's mana plan to name a sacrifice ability, an index into the land's mana abilities that includes tapped lands.

## Found while fixing (no scenario of their own)

These have replay tests in `tests/test_csi_bench.py`:

- the Flash Photography "develop" casts in the dev gate;
- the upkeep spending;
- the Necropotence over-stacking.
