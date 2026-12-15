# Breach + Lion's Eye Diamond + Brain Freeze through the bridge

**Resolved (15 Dec 2026) by engine patch 0010** (`patches/mage-bench/0010-bridge-priority-only-mana-abilities.patch`):
the bridge now lists a mana ability that refuses activation during a payment, such as LED's, as an `activate`
choice at priority. The pilot cracks LED there (`led_activation` defaults to 1; commit 2ade8a3). The finding below
describes the bridge before the patch.

**Finding:** the loop cannot be executed through the current XMage bridge, however the pilot plays. Lion's Eye
Diamond's mana is unreachable.

## Evidence

- **The engine.** `LionsEyeDiamondAbility.canActivate` refuses while the player is paying mana
  (`player.isInPayManaMode()`). This is the rules' "activate only as an instant" restriction (CR 605.3a): LED is
  cracked at priority and its mana floats, before the spell is cast. A payment cannot use it.
- **The bridge.** Mana-only permanents never appear among the priority choices: `BridgePublishedQueryBuilder`
  (about line 373) and `BridgePassPriorityFlow.hasPlayableCards` skip any object whose playable abilities are
  all mana abilities. During a payment the bridge can tap only objects the engine lists as playable, and LED is
  not among them.
- **Recorded decisions.** Every gate run to date has 4,640 priority decisions with our untapped LED on the
  battlefield. LED's activation was offered in 0 of them.
- **A real game.** In gate run bf-v2 (BlueFarm g01-0c84, round 7) the pilot:
  1. escaped LED;
  2. cast Brain Freeze with `mana_plan` naming LED, targeting itself;
  3. had the bridge cancel the spell: `Mana plan: tap target p104 not available, cancelling spell`.

Joe's demonstration (01) cracked LED at priority through the human client, which the bridge does not offer.

## What the pilot does now

- **Harness capability.** The parameter `led_activation` defaults to 0.
  - The staple `breach_eval` reports status `unsupported`, so neither Breach nor LED is played for the loop.
  - The BreachLoopSpecialist keeps only its escape guard.
- **The loop logic stays, and its tests run with `led_activation = 1`.** It covers:
  - the start condition;
  - LED paid through a `mana_plan`;
  - the blue colour answer;
  - Brain Freeze targeting ourselves, with its copies keeping that target;
  - the Oracle finish once the library is gone.
  A bridge that lists a timing-restricted mana ability as an `activate` choice would need the LED step changed
  from "mana_plan on Brain Freeze" to "activate LED, then cast Brain Freeze from the floating mana".
- **Breach is still used where it works:**
  - escaping a binned tutor for a missing piece (d1f2284);
  - escaping Thassa's Oracle or Demonic Consultation inside the Oracle lines.
- **Escape guard.** With Breach out, a non-line escape is held when its exile could take a line piece (9d07059).

## Recommendation

A small bridge change would make the combo executable: list a mana-only permanent as an `activate` choice when its
mana ability cannot be used during a payment. That change is in `upstream/mage-bench` and needs the owner's
approval. Until then, Breach + LED + Brain Freeze should be graded "not executable in this harness" rather than
counted against the pilot.
