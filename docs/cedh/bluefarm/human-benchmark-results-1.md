# Human-versus-CSI-001 benchmark: interim results (games H01–H07, 17 Dec 2026)

Joe played 7 of the 29 benchmark games blind (`human-benchmark.md`). Each game had the same engine seed, seating
and opening deal as a recorded CSI-001 game, against three inert seats. This report reveals the category and AI
result of **those 7 games only**; the other 22 stay blind in `runs/human-bench/key.json`. The comparisons were made
from both games' action timelines and decision records (Joe's prompts with hand and life; the AI's own reasoning).

**The AI has not been changed on the strength of this benchmark.** The proposals below wait for Joe's review.

## Results

| Game | Category (AI game) | AI build | AI result | Joe's result | Better side | AI turns lost (+) or gained (−) |
|---|---|---|---|---|---|---|
| H01 | fastest win | 5263c50 | won own turn 3 | won own turn 4 | AI | −1 |
| H02 | self-inflicted loss | 93cbc76 | decked, own turn 6 | conceded own turn 4 | neither (both misplayed) | ≥1 (missed a turn-5 win) |
| H03 | self-inflicted loss | 5332afc (16 Dec) | decked, own turn 8 | **won own turn 3** | Joe | ~2 to first win, then lost |
| H04 | slowest win | 5263c50 | won own turn 10 | **won own turn 4** | Joe | ~6 |
| H05 | fastest win | 5263c50 | won own turn 4 | conceded own turn 3 | AI | −; AI could have won turn 3 |
| H06 | self-inflicted loss | 7185b5a (16 Dec) | decked, own turn 8 | **won own turn 9** | Joe (AI had wins on 6 and 8) | ~2–3, then lost |
| H07 | self-inflicted loss | 076bcd3 (16 Dec) | decked, own turn 10 | **won own turn 5** | Joe | ~4, then lost |

- **Joe won 5 of 7** (turns 3, 4, 4, 5, 9) and conceded 2. **The AI's games won 3 of 7**: these were the AI's best
  and worst games by design, so the AI's rate here isn't its normal rate (86% in held-out 9).
- **Where the AI won (H01, H05), it was faster than Joe** or Joe made the bigger mistake. Where it lost or was
  slow, Joe won 4 times out of 5, usually much faster.
- **Caveat on builds:** 4 of the AI games (H03, H06, H07, and H02 partly) come from older builds. Some of their
  errors have since been fixed (the shuffle after a tutor to the top, the Station loop's finish, the protected-set
  rule), so every proposal below has to be checked against the current build with a scenario before it counts.
- **Caveat on seating:** in some games the turn order differed. The starting-player choice is a decision too (and
  the old games ran before the adversarial inert seat). Opening hands matched in every game checked.

## Game by game

**H01 (AI fastest win).** Same 8 cards on own turn 1. The AI played a fetch land and Sol Ring, cast Gifts Ungiven
on own turn 2 (pile: Consultation, Tainted Pact, Oracle, Sevinne's Reclamation) and won on own turn 3 with
Reclamation returning the Oracle. Joe led Scrubland and Esper Sentinel, so had too little mana for Gifts on own turn
2, then won on own turn 4 with Reclamation on Breach into the LED and Brain Freeze loop.
*Joe's error:* Esper Sentinel and Rhystic Study do nothing against inert seats; Sol Ring first was right. *AI note:*
its pile wasn't proof against the worst split (Consultation and Pact both binned would have left no win).

**H02 (AI self-inflicted loss).** Both reached Breach plus Grinding Station by own turn 4. Joe started the
Lotus Petal and Station loop but had exiled his tutors (Diabolic Intent, Imperial Seal, Vampiric Tutor) as escape
fodder, and conceded. Nothing in the record shows the loop itself failing: it needed about 25 more cycles, and
milling into LED would have given the blue for an Oracle escape. *The AI* (own turn 5) fetched Consultation and
then cracked LED, discarding it; it insisted on Consultation even though **an escaped Oracle with library ≤ 2 wins
on its own** (Breach out, LED and Oracle in the graveyard, enough fuel); it milled itself to 0–1 cards and decked.

**H03 (AI self-inflicted loss).** Same seven. The AI's own turn 1: Lotus Petal into Demonic Tutor for Oracle, with
no partner. Joe kept Demonic Tutor and Petal. On own turn 3, Tymna's draw, Lotho and Culling the Weak paid for
Demonic Tutor into **Ad Nauseam**, which found the rest: won own turn 3. The AI later had a "verified" win on own
turn 5 but its plan cracked a fetch land after Vampiric Tutor (shuffling the card away) and ran out of black mana
for Consultation. On own turn 6 it missed rebuying the Oracle (Snapback/Otawara with Consultation in hand). On own
turn 7 it cast Consultation *before* the Oracle line was payable, exiled its library and decked.

**H04 (AI slowest win).** Same one-land seven with Mana Vault. The AI spent Vampiric Tutor on the Oracle in its
upkeep, and its Gifts pile was Consultation, Pact, Breach and Demonic Tutor. Then it waited six turns for
{U}{U}{B} from lands it never drew. Joe cast Gifts at the end step before his own turn 3 for **a mana-making pile**
(Sevinne's Reclamation, LED, Brain Freeze and Breach), pointed Vampiric at Chrome Mox, and on own turn 4 ran
Reclamation into Breach and the LED and Brain Freeze loop. The binding problem was mana, not pieces; Joe's route
made mana.

**H05 (AI fastest win).** Same seven and same start: fetch land, Dark Ritual, Necropotence. The AI paid 10 life,
kept Gamble and won on own turn 4. *Joe's errors:*
- paid 14 and exiled his tutors at cleanup;
- cast Mox Opal without metalcraft and LED with no use;
- on own turn 3, paid 14 more in the main phase with no win possible that turn. The cards only arrive at the end
  step, and he conceded at 2 life.

*AI note:* at its own-turn-2 cleanup it discarded LED, which would have let it win a turn earlier.

**H06 (AI self-inflicted loss).** The AI kept a seven with three dead interaction cards; Joe went to six (Ad
Nauseam, Demonic Tutor, Mox Diamond, Misty Rainforest, Mystic Remora, Swan Song). The AI still reached wins:
- **On own turn 6**, Imperial Seal put Consultation on top, then Gamble shuffled it away undrawn.
- **On own turn 8**, with Oracle on the battlefield and about 11 mana, it cast Consultation (to be followed by
  Flash Photography copying the Oracle). It then spent the mana on Gifts and Demonic Tutor, couldn't pay for Flash
  Photography, and Consultation exiled the library.

*Joe:* Ad Nauseam to about 20 cards, then Wheel of Fortune discarded that hand on own turn 4. Tutoring first was
probably faster. He won on own turn 9 with Reclamation, Breach and a Station loop.

**H07 (AI self-inflicted loss).** Same seven. Own turn 2:
- **Joe** cast Fellwar Stone and kept Enlightened Tutor, then Professional Face-Breaker on turn 3, so Tymna drew
  from own turn 4.
- **The AI** cast Enlightened Tutor for Breach, never cast Fellwar Stone, and was a turn behind on Tymna draws.
  Then it spent turns 7–8 on Flash Photography copying Tymna (lost to the legend rule), Smothering Tithe, Opposition
  Agent and Mystic Remora.
- **On own turn 9** it had a verified Breach win. It cast Consultation before the Oracle, exiled Oracle and Gifts
  as escape fodder, and decked.

Joe won on own turn 5 with Breach, LED and Brain Freeze, with no clear error.

## Classification of the decisive differences

| | Mulligan | Resource development | Tutor selection | Mana efficiency | Combo recognition | Combo execution | Risk management | Random |
|---|---|---|---|---|---|---|---|---|
| AI worse | H06 | H07 | H03, H04, H07 | H03, H04, H05 | H02, H04 | H02, H03, H06, H07 | H02, H03, H06 | H07 (draws) |
| Joe worse | | H01, H02 | H05 | H05 | | H02 | H05 | |

## Proposed AI improvements, in priority order (for Joe's review; nothing implemented)

1. **The irreversible step locks the line.** (H03, H06, H07, H02)
   - Cast Consultation or Tainted Pact only with Oracle's trigger on the stack (or as the planned last step with
     everything after it paid for).
   - Once it's cast, reserve the mana for the finisher and veto everything else.
   - Never use a card the active win plan needs as escape fodder.
   - If the finisher can't be completed, name a card that *is* in the library.
2. **Oracle alone wins.** (H02) With Breach, an escapable Oracle and a library at or below devotion to blue (2 from
   Oracle itself) when the trigger resolves, it's a verified win without Consultation or Pact. Stop milling at
   library ≤ 2.
3. **Top-of-library tutors before shuffles.** (H03, H06) A plan step that puts a card on top must draw it before
   any shuffle (fetch land, Gamble, Demonic Tutor). Partly fixed since (5263c50); needs a scenario on the current
   build.
4. **Point tutors at the binding obstacle.** (H04, H03)
   - When the plan's obstacle is mana for two or more turns, score routes by net mana: mana-positive Gifts piles
     (Breach, LED, Brain Freeze, Reclamation) and tutors for Chrome Mox, Petal or a land, not for pieces already
     covered.
   - Hold Demonic or Vampiric Tutor when the partner piece is missing and the tutor can soon fetch a
     self-sufficient engine (Ad Nauseam, Breach) in the turn it's cast.
5. **Early development for Tymna.** (H07) On turns 1–3 with no win available, cast mana rocks before a tutor whose
   card arrives only with the next draw, and deploy an attacker so Tymna draws a turn earlier.
6. **Cleanup and Necropotence discards keep the gap-closers.** (H05) With the Oracle line in hand and next turn N
   mana short, never discard zero-cost mana (LED, Petal) or rituals that close the gap; discard surplus lands
   first.
7. **Gifts piles by the worst split.** (H01) Score a pile by the opponent's worst choice for us, not an average.
   (The pile proofs added today do this; check them on H01's position.)
8. **Don't spend turns on goldfish-dead cards.** (H07) Smothering Tithe excepted, the opponent-triggered engines
   and Flash Photography on a legend (legend rule) are wasted mana against inert seats.

## Regression scenarios to build after review

Each comparison identified a position that can be set up with the scenario start (patch 0011):
- H02: AI own turn 5, after the loop (Oracle alone wins).
- H03: own turn 1 (hold Demonic Tutor) and own turn 5 (Vampiric, Borne Upon a Wind, then the fetch land, then the
  win).
- H04: end step before own turn 3 (the mana-positive Gifts pile; every split must still win).
- H05: own-turn-2 cleanup (keep LED).
- H06: own turn 6 (Seal before Gamble) and own turn 8 (Consultation with Flash Photography paid for).
- H07: own turn 9 (Demonic Tutor for Brain Freeze, then the loop; Oracle never exiled).

The detailed positions are in the analysts' notes and can be extracted again from the game records listed in
`runs/human-bench/progress.json` and `key.json`.

## For Joe, as a pilot

- **Goldfish-dead cards:** Esper Sentinel, Rhystic Study and Mystic Remora do nothing here; Sol Ring and fixing
  first.
- **Necropotence:** pay for what you can use before cleanup, and remember everything discarded is exiled (your H05
  concession).
- **Escape fodder:** keep tutors out of it while the loop still needs to find pieces (H02).
- **Wheel of Fortune:** casting it after an Ad Nauseam hand throws the hand away; tutor first (H06).
