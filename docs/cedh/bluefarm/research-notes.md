# Blue Farm human-strategy research notes (17 Dec 2026)

## What was read
| Source | Result |
|---|---|
| learncedh.com: heuristics for goldfishing | Read. A generic method essay; its only worked example is from another deck |
| learncedh.com: Tymna/Kraum decklist page | Read. A short strategy overview, with Necropotence guidance |
| topdeck.gg: how to mulligan in cEDH (Jan 2023) | Read. General principles |
| edhrec.com: building Blue Farm with Kraum and Tymna (Jan 2026) | Read. Covers the Oracle and Breach combos. Its list differs from ours: no Grinding Station or Rain of Filth |
| edhrec.com: card advantage in cEDH (Nov 2025) | Read. General principles |
| edhrec.com: mana efficiency vs sequencing (Oct 2022) | Read. General Commander, not cEDH |
| moxfield.com: Blue Farm primer | **Not read**: the site refused automated access (HTTP 403) |

None of the sources covers the following:
- tutor priorities;
- Ad Nauseam life thresholds;
- Grinding Station or Rain of Filth;
- London mulligan bottoming;
- turn-by-turn Blue Farm lines.

Our own review and Joe's guidance go further than the sources on these.

## Heuristics worth taking (paraphrased)
1. **Mulligan on an executable plan for turns 1–3** (topdeck, edhrec):
   - Picture the first three turns. With no real plan for them, mulligan, even if the hand holds a strong late card.
   - Reasons to keep, in order: a broken start (an early engine or a turn-2 win set-up), then development (fast mana plus a key permanent).
   - Interaction, card draw alone and "functional" hands aren't reasons to keep on their own.
   - Mana beats tutors in a keep: land + Petal + Signet is better than land + Petal + a tutor.
   - Cards that only win when everything goes right don't count.
2. **Necropotence sizing depends on an end-step window** (learncedh decklist page):
   - Without mana for an instant-speed enabler, pay for only about 7–15 cards. The cleanup step bins everything over 7.
   - With an enabler held open, pay much more: Borne Upon a Wind (1U) or Valley Floodcaller (2U), cast at our end step after the cards arrive.
   - Two-turn version: Necro small on turn 1, then on turn 2 deploy rituals and pay big with an end-step enabler.
   - topdeck: a Necro keep without a broken start should Necro for about 10, not 25–30.
3. **Look two or three turns ahead before an off-curve or mana-inefficient play** (edhrec sequencing):
   - Hold a spell if next turn has a good use for it.
   - Cast it now if next turn would otherwise be wasted.
   - A one-mana loss early compounds over the following turns.
4. **A baseline line per combo, then adjust for what's missing** (learncedh goldfishing):
   - Record each combo's baseline requirements.
   - Work out the extra cost of each missing piece, then choose by realism, resources and security.
5. **Engines that feed on opponents' spells are idle against passive tables** (edhrec card advantage): Rhystic Study, Mystic Remora, Esper Sentinel. (Not Smothering Tithe in our goldfish: see point 4 below.)
6. **Wheel of Fortune:** use it when far ahead, to keep momentum, or far behind, to reroll (edhrec, learncedh).
7. **Oracle with Tainted Pact:** with Kraum or Esper Sentinel on the battlefield, an opponent can force a draw from an empty library. In real games, leave cards in the library or deal with those first (learncedh decklist page).

## From Joe's combo-family notes (ChatGPT write-up, checked against the pinned list, lines.md and XMage)
1. **Intuition and Gifts as Breach packages, with Sevinne's Reclamation.**
   - The packages:
     - Intuition: Breach, LED and Reclamation.
     - Gifts: Breach, LED, Brain Freeze and Reclamation.
     - Gifts for only LED and Brain Freeze when Breach is already in play, so both are binned.
   - Each choice the opponent can make still leaves a route. Today the catalogue (C3) treats piles generically.
   - The planner must prove a win against every possible opponent choice. The inert seat is now adversarial.
   - Watch the mana: the "opponent hands us LED" branch needs Reclamation flashback at 4W, which is 5 mana including W.
2. **Sevinne's Reclamation returning Oracle to the battlefield,** then Consultation or Pact in response to the trigger. That makes Reclamation a real Oracle route, not "a small enabler". Oracle reaches the graveyard via Gifts or Intuition binning, LED discards or Gamble.
3. **Necropotence exiles every discarded card.** With Necro in play, LED's discard and Wheel's discard exile the hand. That breaks the Breach fuel and any piece in hand. Milling is not discarding.
   - Check that the planner and executor model this before chaining Necro into LED or Wheel Breach lines.
4. **Smothering Tithe is not idle in goldfish.**
   - The inert seat answers every yes/no prompt with "no" (`commander_lab/players/inert.py`), so it never pays the Tithe tax. Every opponent draw is a Treasure: 3 a round from draw steps, 21 per Wheel.
   - So catalogue D5 is wrong for Tithe. Breach + Wheel + Tithe becomes a real goldfish line.
   - Caveat: real opponents often pay, so in pods value Tithe from observed play, as now.
5. **Wins without Oracle,** for games where Oracle is exiled (Necro, Consultation, cleanup):
   - **Orcish Bowmasters with Wheels:** 21 damage per Wheel to three opponents, doubled by Delney, since Bowmasters' power is 1. A Wheel makes opponents draw outside their draw step.
   - **Mayhem Devil:** 1 damage for each sacrifice in the Grinding Station, LED or Petal loops, and for Treasures.
   - **Brain Freeze milling opponents:** inert opponents lose at their own next draw step.
   - Each of these must count the exact damage or mill. Lower priority than the main lines.
6. **Final Fortune (RR) as Necropotence's end-step partner.** Pay big for Necro, then take an extra turn with all the cards.
   - The catalogue (D4) calls it "not a goldfish line", but learncedh lists it next to Borne Upon a Wind and Valley Floodcaller.
   - Only when the planner can prove a win in the extra turn, because we lose at its end.
7. **Flash Photography copies any permanent** (XMage text: "token copy of target permanent").
   - Faerie Mastermind with two Tithes (one copied) gives +2 mana per {3}{U} activation, and each player draws. Draw through the deck, then Oracle.
   - Four cards, so low priority.
8. Small corrections to the write-up:
   - Breach and LED count towards storm, so Brain Freeze mills more than its table says.
   - Opponents with empty libraries don't need forced draws in a goldfish; they lose at their next draw step.
