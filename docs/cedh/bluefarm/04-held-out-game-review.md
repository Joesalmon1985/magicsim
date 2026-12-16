# Blue Farm CSI-001: where faster wins were missed

Review of 40 games from the CSI-001 held-out batch (`gate-csi-held100`, base seed 86420, commit 42798b2), 16 Dec 2026.

- **Method:** five independent reviewers each read 8 game timelines (`scripts/csi_timeline.py`, built from the pilot's own seat-visible record) as expert cEDH players.
- **Earliest credible win:** for each game, the reviewer found the earliest win a strong player could credibly reach using only what the pilot could see at the time. That means the hand, the known library contents and draws so far.
- **Mistakes:** each reviewer named every mistake, classified it, and estimated the turns lost. Hindsight lines (needing unseen draws) are labelled.
- **The set is spent.** Seed 86420 is now spent for validation.

## Games reviewed

| Group | Games | Actual result |
|---|---|---|
| Losses | g08 g14 g21 g24 g26 g38 g41 g43 g45 g46 g50 g65 | no win by own turn 10 |
| Own turn 8 | g05 g09 g11 g18 g29 g34 g36 | won T8 |
| Own turn 7 | g03 g15 g16 g17 g20 g39 g40 g47 g52 g56 | won T7 |
| Own turn 6 | g01 g02 g12 g19 g25 g27 g28 g31 g66 g70 g76 | won T6 |

The whole batch: 81/100 won by T10, 17 by T5, median own turn 7.

## Headline

- **Most slow games were the pilot, not the cards.** In about 30 of the 40 games, the pilot's planning cost one turn or more. Only about 8 hands could not have won materially faster: g12, g19, g29, g38, g65, g66, and mostly g24 and g17.
- **Turn-3 wins were there.** Six games had a credible T3 win from the cards the pilot could see (one needed a lucky draw):
  - g14: Breach + LED + Wheel;
  - g15: rituals into Ad Nauseam at an opponent's end step;
  - g25: Imperial Seal + Enlightened Tutor into Breach + LED + Brain Freeze;
  - g56: Gamble for mana, then Ad Nauseam;
  - g09: Chrome Mox imprinting Consultation into a T2 Ad Nauseam;
  - g70: Wheel refill on T2 (draw-dependent).
- **Turn-4 wins** were credible in at least 9 more: g02, g08, g11, g20, g27, g31, g45, g50, g76.
- **Several losses were certain wins** that the pilot didn't take: g08 T10, g21 T10, g41 T6, g46 T7, g50 T10.
- **Estimated cost:** roughly 70–100 turns lost across the 40 games, about 2 turns per game on average. That is the gap between median 7 and the owner's target of 5.

## The mistakes, ranked by how often they cost turns

### 1. Tutor target choice (about 25 of 40 games)

The tutor adviser picks "the missing combo piece" without asking which target brings the win soonest given the mana and colours actually available.

- **A lone half of a two-card combo** when two pieces are missing, while a self-contained engine was available:
  - Necropotence: g11, g20, g47, g52;
  - Ad Nauseam: g40, g56, g76;
  - Seen in g05, g11, g20, g28, g40, g45, g56, g76.
- **Underworld Breach with LED, Brain Freeze and Oracle all missing,** or with no red source. Then it's held for turns "for a complete loop". Seen in g08, g19, g20, g47, g52.
- **The mana or colour wasn't the bottleneck it fixed:** it fetched pieces that couldn't be cast for 2+ turns (UUB or BBB with one coloured source). A land, Signet, ritual or Petal would have won sooner. Seen in g45, g46, g50, g56, g65.
- **Gifts and Intuition piles** without the missing piece, or full of cards the current mana can't cast. Seen in g24, g26, g34, g46, g11.
- **Tutor-for-a-tutor** when the direct piece wins a turn sooner (g18). Stacked Imperial Seal escapes, each burying the last (g43).
- **The fix:** score each tutor target by *turns to win* through a bounded plan search, using the current and next turn's mana, colours and the other tutors. A static route value doesn't do it. "One tutor plus one piece in hand" means take the partner. "One tutor and two gaps" means take an engine (Necropotence, Ad Nauseam) or a two-card tutor (Gifts, Intuition), and check the colours.

### 2. Cards that do nothing against these opponents, valued and cast anyway (about 25 games)

- **The cards:** Esper Sentinel, Rhystic Study, Mystic Remora, Opposition Agent, Grand Abolisher, Voice of Victory, Faerie Mastermind, Orcish Bowmasters, Gleaming Splendor, Valley Floodcaller, Mayhem Devil (summoning-sick), Lotho, Exotic Orchard (counted as a land!) and Fellwar Stone (makes nothing when opponents have no lands).
- **Flash Photography copying our own Tymna:** the legend rule kills the copy (g20, g40, g09). Its cost model is simply wrong.
- **Where it hurts:** these get mana ahead of a tutor, engine or commander (g02 Opposition Agent scored 32.4 against Gifts 6.98; g26 spent the Petal on Sentinel). They also inflate mulligan scores (g01, g12, g16, g29, g36, g43) and get kept over needed colour sources in cleanup discards (g36).
- **Important:** don't hard-code "goldfish". These cards matter in the mirror. The fix is to value them from the *observed* opponent state:
  - Sentinel, Rhystic and Remora by opponents' actual spell activity;
  - Fellwar and Orchard by opponents' actual lands;
  - stax and hate creatures by visible opposing threats.

  That also stays honest under the brief (rules unchanged, only valuation).
- **A hard rule:** mana for a permanent that does nothing now never outranks mana a same-turn or next-turn win, engine, tutor or Tymna needs. Seen in g09, g18, g34, g52, g56, g70, g76, g40.

### 3. Missed available wins: wins blocked by veto rules or missing routes (about 15 games)

- **"LED is dead without Breach":**
  - The veto fired with Breach in hand (g02).
  - It stopped LED being used as the last mana for the final spell (g46, g11).
  - Treat LED as mana for the final step of a plan.
- **"Consultation only in response to Oracle's trigger":** with no opposing answers, Consultation first (naming a card not in the library) then Oracle is safe, and was the only affordable order in g46.
- **"Breach only for a complete LED loop":** Breach is also "escape a tutor or the missing piece":
  - g45: escape Gamble for Wheel;
  - g18: escape Demonic Tutor for Consultation;
  - g41: escape Demonic Tutor.
- **Missing route, Breach + Grinding Station + a 0-cost artifact:** Chrome Mox, Petal, LED or a Mox mill the library, then Oracle. A T4 win in g27; Station also sat idle in g19 and g25.
- **Beseech the Mirror's bargain free-cast** isn't in the win search. It gave certain wins in g08 T10, g31 T4 and g50, and a free Oracle in g24.
- **Tutor to top, then Tymna's postcombat draw, is a same-turn win:**
  - g56: Necropotence was activated and exiled the tutored Consultation;
  - g76 and g09: the exact mana went on creatures precombat.
- **Treasure digs** (Professional Face-Breaker) were never used (g43).

### 4. Fast mana and ritual timing (about 12 games)

- **Rituals fired for nothing** on a "+N enables X" heuristic, with X never cast: g15 T1 Dark Ritual, g16, g31 Rain of Filth (score 4.81 against doing nothing 8.31, but an L6 ramp rule won).
- **Rituals held forever** "needed by the plan", but the planner doesn't count ritual mana towards the tutor or engine that would use it: g08, g21, g26, g38.
- **Mana Vault burst wasted** paying 1–2 of a cheap tutor; the Vault then stays tapped all game (g20, g34, g46, g52). Lotus Petal spent on value (g05, g26).
- **City of Traitors sacrificed untapped** by a land drop (g26, g40).
- **The fix:** a ritual, a Vault burst or a Petal is one transaction with the spell it pays for. It's only cast inside a plan step that spends it. And the win and engine search must count ritual and burst mana when costing tutors, Necropotence and Ad Nauseam.

### 5. Draw engines not planned (about 10 games)

- **Necropotence or Ad Nauseam** were reachable through a tutor, Rain of Filth, the Vault or Chrome Mox but never planned: g09, g11, g15, g20, g34, g45, g47, g50, g52, g56.
- **Ad Nauseam timing:** cast in our own main phase or upkeep with nothing floating, then discarding most of the draws at cleanup (g03, g15, g34). The right window is the last opponent's end step, with mana left.
- **Wheel of Fortune held** while the hand was dead or uncastable (g21, g34, g70).
- **This deck's fast pattern:** Seal, Vampiric or Beseech into Necropotence by T3, or Ad Nauseam at an end step by T2–T3. It should be a first-class development plan.

### 6. Tymna (about 12 games)

- **Cast late or never** with idle mana: g03, g05, g08, g16, g19, g25, g40, g52.
- **Fetches went for blue** when W was needed (g21).
- **Attackers not spread across all three opponents**, so Tymna drew 2 cards, not 3 (g03, g15).
- **Kraum cast as a "second attacker"** when four attackers already covered everyone, spending the win's mana (g21).

### 7. Breach/LED loop executor (g14, g41, g45; partly fixed in 27bf7b4)

- **LED cracked before the spell it pays for, or for the wrong colour:** blue when Wheel needed red (g14, g45).
- **Combo pieces exiled as escape fuel:** Oracle and Wheel in g41.
- **The loop checker claimed "kills in 1 cycle"** with no win condition in the line (g14).
- **The discarded Wheel was never escaped** (g45).

### 8. Engine, bridge and model bugs (found in passing)

- **The any-colour mana pick returns "None"**, so Tymna and other casts fail silently, turn after turn (g14, g38, g41; similar failures in g17, g47).
- **Cavern of Souls:** the model counts it as any colour. A legal T1 Tymna via Cavern naming Human failed (g17), and Cavern was named Wizard, not Human (g39).
- **Affordability:** Kraum (5) was chosen with 4 sources (g17, g18, g11).
- **The Gemstone Caverns prompt was read backwards:** "keep Sol Ring" in fact exiled Sol Ring (g76).
- **Dependency notes list illegal tutor targets,** inflating keeps and plans:
  - Enlightened Tutor for Demonic Consultation (a sorcery) (g56);
  - Ranger-Captain of Eos for Thassa's Oracle (mana value 2) (g66).
- **Cleanup discards** kept dead cards over the colour sources the next-turn plan needed (g36).

### 9. Possible simulator quirk to check first

In every Intuition and Gifts cast reviewed (g03, g15, g16), the inert opponent appears to hand over the **first-listed** card(s). If so, these tutors are far easier here than against real opponents, which flatters results.

The inert seat's pile choice should be adversarial: the worst card for us, by our own evaluation. Or at least it should be random. Then the pilot's piles are built against a sensible opponent model. Confirm before tuning anything around Intuition or Gifts.

## What would gain the most turns (suggested order)

1. **Tutor targets by turns-to-win** with the real mana, colours and other tutors; engines when two pieces are missing. (Section 1)
2. **Value cards from the observed opponent state,** plus the hard rule that dead permanents never take mana a win, engine, tutor or Tymna needs. (Section 2)
3. **Remove the veto rules that block wins,** and add the missing routes:
   - LED as last-step mana;
   - Consultation-first in a goldfish;
   - Breach as a general escape engine;
   - Breach + Grinding Station + 0-cost artifact;
   - Beseech bargain free-casts;
   - tutor to top, then Tymna's draw, as a same-turn line.

   (Section 3)
4. **Rituals, Vault and Petal only inside the plan step that spends them;** the search counts their mana. (Section 4)
5. **Necropotence and Ad Nauseam as first-class development plans,** with Ad Nauseam at the last opponent's end step. (Section 5)
6. **Tymna on the first possible turn,** attacks spread to all three opponents, mana held for her postcombat draw. (Section 6)
7. **Fix the bridge and model bugs** in section 8, and **check the Intuition/Gifts opponent choice** (section 9) before tuning around it.
