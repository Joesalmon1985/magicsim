# From a decision to what the engine does: who answers the follow-up prompts

Map of 24 Dec 2026, read from the code and from 60 recorded games (rounds 16 and 17 whole, 11 games of round 18). Round 17's seen deals repeat round 16's fresh ones, so some moments count twice. Brief section 4, "strategic decisions
must bind execution". `csi/intent.py` and `csi/validate.py` build on this page.

A cast or an activation is one priority decision. What it does is settled by the prompts after it: mode, X, target, price, colour, search, order. Three
owners answer them:

1. **A committed line** (`coordinator.win_step`, `win_exec.answer`, `enters_exec`; the older `turnplan` through `coordinator.plan_prompt`). It answers before
   every adviser, so nothing overrides it. It can fall silent: a prompt it does not know goes to the advisers, who do not know the step.
2. **The specialist** (`specialist._evaluate`): the deck executors' own memory of their step (`sisay_dev`, `rog_lines`, `kinnan_dev`, `turbo`), then the
   notes the interaction part left at the cast.
3. **The general advisers** of the frozen layers (level 6). They read the prompt and the card, never why it was cast.

Prompts of the interactive games by who answered (a "yes" to a trigger of ours is in there too, so level 6 is not wrong by itself):

| prompt | committed line | specialist | general | who knows the purpose today | what can go wrong |
|---|---|---|---|---|---|
| target | 1828 | 617 | 182 | `csi_answer_intent` (a stack object), `csi_moment`, `csi_removal_for`, `csi_engine_target`, `csi_combat_target`, `csi_shield_target`, `csi_hush`: seven notes, each with its own card and turn | the judge who aims (`aim`, by the clock) is not the one who asked for the cast: 17 of 35 targets that could be compared were not the one announced; in my reading the aim was mostly the better one, so it is the announcement that is wrong |
| search, card from a zone | 798 | 870 | 232 | the plan's pick; `csi_pending` (the target the cast was valued with), used only to break a tie | the search is valued again from the changed board and takes another card: Wishclaw Talisman for Culling the Weak took Thassa's Oracle (r16-ia-seen-05 s0:248 to 252) |
| mode | 0 | 17 | 27 | `answers.answer_mode` reads `csi_answer_intent` (since round 18) | before it, a Red Elemental Blast cast at a spell took "destroy" (r16-ia-fresh-03 s2:72, r16-ia-fresh-02 s2:202); a mode for a removal is still the general rule's |
| X | 12 | 41 | 14 | the deck executors | the general rule announces what the mana gives, 0 included: Finale of Devastation for X = 0 (r16-ia-fresh-01 s2:122) |
| extra or alternative cost | 11 | 221 | 165 | `extra_cost` (`csi_kicker`), `payment.alternative_cost`, `pact.unmana`, `own_pieces.guard` | the reason says "free" or "pitch" and the general rule decides again from the mana: twice an answer announced as free was paid for in full (r16-ia-seen-04 s2:178, r17-ia-fresh-01 s1:1360) |
| payment, colour | 491 | 53 | 51 | the mana plan sent with the action (`csi_cast_try`, `csi_payment`) | a payment that fails: `unpayable`, `_rollback_guard`. A card cast from exile or a graveyard is an activation, and neither guard sees it |
| yes or no | 444 | 371 | 385 | the plan; `optional_pay`, `offered_pay`, `cushion`, `pact` | "accept an optional beneficial effect" whatever the step needs |
| trigger order | 569 | 3 | 352 | `trigger_order` where a win check depends on it | none seen |
| which ability | 0 | 12 | 35 | `ability_named` (`csi_meant`) | nothing when two abilities could be meant |

**Overriding.** By level only (`arbiter.py`). A specialist's answer at levels 1 to 5 beats every general adviser, and vetoes come from four places at once
(`goldfish`, `card_use`, `own_pieces`, `interact.hold_back`). No record says that a prompt was answered against the reason of its cast.

**Dropping.** A plan ends with a reason (`coordinator.abandon`). The notes of the interaction part end with the turn, and nothing says when their target left.

**Not done at all.** Four actions had no purpose that could fail, because the reason is only a kind of action:

| reason given | times | what happened |
|---|---|---|
| `activated`: cast from an alternative zone | 53 (28 when a repeated deal counts once) | 28 of the 53 were counterspells or redirections; 24 of the 53 were given up at the target prompt; two countered our own spell (r16-ia-fresh-01 s3:163, 169) |
| `activated`: equip a creature | 21 | at least 10 onto the creature that had been equipped with it in the same turn (r16-ia-fresh-01 s3:341 to 460) |
| `activated`: grow a creature | 9 | an opponent's Tymna was the creature (r16-ia-seen-01 s2:271) |
| `ramp` or `creature`: develop X, where X is a bounce spell | 5 | This Town Ain't Big Enough "early", Into the Flood Maw "developed" |

## What follows from it

* One record of the intention, `csi_intent`, made where the action is chosen, from the reason that decided it; the notes above stay where they are and feed it. It
  answers a prompt only where a general adviser would, or where the answer would contradict it.
* The purpose is the one of the judge who will aim. An announcement for another target than the aim's is corrected before the cast, not at the prompt.
* An action is checked before it is sent (`validate.py`): the same place for all six decks, after the arbiter, with the next best action after a refusal.
