# Blue Farm (Tymna / Kraum): independent combo audit

> Position proofs, missed-win lines and proposed scenarios (they name real hands and libraries) are in `bluefarm-SPOILERS.md`. Do not read that file if you are going to play this deck.

Derived from the pinned list `decks/benchmark/cedh-pod-v1/bluefarm.txt` (identical in all 24 games of tr-r09m4) and the card classes in `upstream/mage-bench/Mage.Sets`. Part 1 was written to disk before any pilot code, pilot data or `docs/cedh` file was opened.

Finding on "infinite": **the pinned list holds no truly unbounded engine.** Every loop is paid for with cards from the seat's own library (three a step). They are deterministic wins all the same. Hermit Druid, Dockside, Bolas's Citadel, Isochron and the like are not in the list.

## 1. Winning combinations

### BF-W1 Thassa's Oracle + Demonic Consultation: 3 mana `{U}{U}{B}`
Cast Oracle; with its ETB trigger on the stack cast Consultation naming a card not in the library. Library 0: the Oracle wins whatever the devotion (0>=0), even if Oracle is killed. Consultation first, Oracle second is the same mana and is needed when Oracle cannot be answered at instant speed. Library size does not matter, blockers and life totals do not matter.

### BF-W2 Thassa's Oracle + Tainted Pact: 4 mana `{U}{U}{1}{B}`
The list is a pure singleton **with no basic land**, so Pact can exile the whole library: decline every card. Works at any library size.

### BF-W3 Consultation + Tainted Pact, no Oracle in hand: 5 mana `{U}{U}{B}{B}{1}`
Pact, taking Oracle when it appears (in the library, certain); Oracle; Consultation. Deterministic while Oracle is in the library.
Likewise Consultation naming Oracle then Oracle + Pact works except when Oracle is in the top six (about 6/library).

### BF-W4 Oracle with a small library
Wins when devotion to blue >= library. Devotion: Oracle 2, Mystic Remora 1, Rhystic Study 1, Faerie Mastermind 1, Valley Floodcaller 1, Kraum 1. After Breach milling, Ad Nauseam, Necropotence, long Rhystic games.

### BF-W5 Underworld Breach + Lion's Eye Diamond + Brain Freeze
Breach gives every nonland card in the graveyard "escape: mana cost + exile three others".
* Loop: escape LED ({0}, 3 cards), crack for UUU, escape Brain Freeze ({1}{U}, 3 cards), storm k mills 3k. Net +1 mana, `3k-6` cards. k grows by 2 a loop, so the loop is self-sustaining from the third spell of the turn.
* Start from hand: 2 mana ({1}{R}). Breach, LED, crack holding Brain Freeze (it is discarded). **Needs 3 other cards in the graveyard after the discard** (old graveyard + the rest of the hand; LED itself may be exiled only if another source of mana exists, so do not count it). Otherwise 4 mana ({1}{R}+{1}{U}) to cast Brain Freeze from hand first: mills 9, then LED.
* LED already in the graveyard: 3 others + the Freeze.
* Finish A: Oracle milled or discarded: escape {U}{U} + 3 cards with the library at 0 (or <= devotion). Keep Oracle + 3 cards + UU.
* Finish B (Oracle exiled): keep >=7 cards in the library, mill all opponents with the storm count, escape Wheel of Fortune ({2}{R}): each opponent draws from an empty library and loses. Also Gleaming Splendor {2}{W} or Faerie Mastermind {3}{U}.
* Finish C: Mnemonic Betrayal after milling opponents.
* Not a win by itself: milling opponents only (they lose at their next draw, not now).

### BF-W6 Underworld Breach + Grinding Station + a zero-cost artifact
Station: {T}, sacrifice an artifact, mill 3; any artifact entering untaps it. Escape Lotus Petal / LED / Mox Opal / Chrome Mox ({0}, 3 cards): it enters, Station untaps, sacrifice it, mill 3. **Zero mana, zero card net**: mills the whole library. First sacrifice needs no graveyard at all.
* Sol Ring gives +1 colourless a loop ({1} for {C}{C}), Mana Vault +2, Mox Opal +1 (metalcraft), and still mills 3. Arcane Signet and Fellwar cost 1.
* **Mox Diamond does not work** without a land to discard (it never enters). Petal or LED used for mana leaves nothing to sacrifice.
* Finish as W5: Oracle needs UU and 4 spare cards beyond the three in rotation; the last LED can be cracked for UUU instead of being sacrificed. Storm is about library/3, so one Brain Freeze at the end mills an opponent for 60 or more.
* Mayhem Devil: 1 damage a sacrifice, about 30 for a full library: finishes only low life totals.
* Station summoned this turn is an artifact, not a creature: no sickness.

### BF-W7 Breach + Brain Freeze + other mana
Cards in the graveyard as mana (3 cards each): Dark Ritual +2, Cabal Ritual +1 (+3 at threshold), Rite of Flame +1, Lotus Petal +1, Culling the Weak +3 with a creature, Rain of Filth. Blue for the Freeze from Petal or lands. Self-sustaining once 3*storm exceeds the exile bill (3 for the Freeze + 3 for each mana source).

### BF-W8 Wheel of Fortune with punishers
Orcish Bowmasters + Wheel: 21 damage (42 with Delney, Bowmasters has power 1) + amass 21. Smothering Tithe + Wheel: up to 21 Treasures. With Breach, Wheel is recast for {2}{R}+3: Tithe pays. 120 life needs six wheels (three with Delney); own library loses 7 each time. A real finisher in the late game; bounded.

### BF-W9 Ad Nauseam / Necropotence
Card engines paid in life, not wins. Ad Nauseam for {3}{B}{B} at about 35 life is about 25 cards; the win is then W1/W2/W5 with the zero-mana rocks and rituals drawn.

## 2. Tutor reach (what a tutor in hand turns into)

| card | cost | gives | this turn? |
|---|---|---|---|
| Demonic Tutor | {1}{B} | anything to hand | yes |
| Diabolic Intent | {1}{B} + creature | anything to hand | yes (Rograkh-style free bodies absent: Tymna, Sentinel, tokens) |
| Gamble | {R} | anything, random discard | yes with luck 1/(hand); with Breach in play the discard is harmless |
| Beseech the Mirror | {1}{B}{B}{B} + bargain (artifact, enchantment or token) | casts MV<=4 **free**: Oracle, Breach, Pact, Intuition... | yes; Beseech for Oracle + Consultation in hand = 5 mana (BBBB1), no blue at all |
| Tainted Pact | {1}{B} | any one card, exiles above it | yes: a tutor when it is not the exiler |
| Demonic Consultation | {B} | a named card, loses top six | yes |
| Intuition | {2}{U} | one to hand, two to the graveyard (opponent's choice) | with Breach: all three are usable |
| Gifts Ungiven | {3}{U} | two to hand, two to the graveyard | with Breach all four; Sevinne's Reclamation flashback |
| Vampiric Tutor, Imperial Seal, Enlightened Tutor | {B},{B},{W} | top of library | only with a draw this turn: Borne Upon a Wind, Tataru Taru, Gleaming Splendor {2}{W}, Faerie Mastermind {3}{U}, Wheel, Tymna's postcombat trigger, Face-Breaker (Treasure), or a mill with Breach in play |
| Ranger-Captain | {1}{W}{W} | creature MV<=1: only Esper Sentinel. **Not Oracle** (MV 2) | no |
| Sevinne's Reclamation | {2}{W} / fb {4}{W} | returns Oracle (its ETB triggers), Breach, LED, Station from the graveyard | yes |
| Flash Photography | {2}{U}{U} | a second Oracle trigger; copy of a rock | yes, at instant speed on own permanent |
| Snapback, Chain of Vapor | | Oracle back to hand for a second cast | |

Cheapest one-tutor wins: DT + Consultation or Oracle: 5 mana. DT + Pact: 6. Beseech (bargained) + Consultation: 5. Beseech (bargained) + Oracle in hand -> Consultation free: 4 + UU = 6. Pact + Consultation: 5. LED in play or hand: crack in response to a tutor (the tutor on the stack is safe, the rest of the hand is discarded) gives 3 of one colour.

## 3. Operations: providers and consumers

| operation | providers |
|---|---|
| coloured mana | lands, Arcane Signet, Fellwar, Moxen, Petal, LED, Dark Ritual, Cabal Ritual, Culling the Weak, Rite of Flame, Rain of Filth (each land {T} and then sacrificed: doubles), Simian Spirit Guide, Treasures (Lotho, Tithe, Tataru, Splendor, Face-Breaker) |
| colourless mana | Sol Ring, Mana Vault, Ancient Tomb, City of Traitors, Gemstone Caverns |
| colour conversion | none (Treasure and Petal only) |
| untap | Grinding Station itself; none for mana |
| blink/bounce | Snapback, Chain of Vapor, Otawara channel, Flash Photography (copy) |
| draw | Ad Nauseam, Necropotence, Wheel, Rhystic, Remora, Sentinel, Mastermind, Tymna, Kraum, Borne, Tataru, Splendor |
| tutor | section 2 |
| recursion | Underworld Breach, Sevinne's Reclamation, Mnemonic Betrayal (opponents' graveyards) |
| own-library emptying | Consultation, Pact, Brain Freeze, Grinding Station, Face-Breaker + Treasures, Ad Nauseam, Necropotence |
| tokens | Bowmasters' Army, Voice of Victory (mobilize), Treasures |
| clearing blockers | not needed by any principal line |
| lethal conversion | Thassa's Oracle; Brain Freeze + forced draw; Bowmasters + mass draw; Mayhem Devil + sacrifices |

## 4. What breaks each line
* Oracle lines: a counter on Oracle's *trigger* only (Louisoix's Sacrifice, stifles); counter on Consultation; Torpor effects. Killing Oracle does not matter once the library is empty. Opponents' Orcish Bowmasters, Opposition Agent (Pact and Consultation do not search: unaffected; DT, Beseech, Intuition, Gifts are taken), Notion Thief no.
* Breach lines: Deafening Silence (one noncreature spell a turn: ends W5, W6 needs one cast a loop so also ended; W1/W2: Oracle is a creature, one of Consultation/Pact is allowed, so **they still work**), Collector Ouphe (LED, Station, rocks off), Lavinia (free-cast spells countered only when no mana was spent: LED and Petal by escape {0} are countered), graveyard hate (Endurance, Soul-Guide), Teferi, Time Raveler no.
* Beseech's free cast is stopped by Lavinia.
* Tithe/Rhystic of opponents: cards or taxes for them; Mystic Remora of theirs does not stop anything.
* Grand Abolisher, Voice of Victory, Silence, Ranger-Captain protect a line.

## 5. Near misses
* Consultation or Pact without Oracle reachable: empties the library and loses.
* Oracle with library > devotion and no exiler.
* Breach + Brain Freeze + LED with fewer than 3 other cards to exile and no {1}{U}.
* Breach + Station + Mox Diamond without a land in hand.
* Splendor or Mastermind + Smothering Tithe: 3 mana for 2 Treasures, 4 mana for 3: net -1, not infinite, though Bowmasters makes it 2-3 damage (doubled by Delney) for 1 net mana.
* Milling every opponent with no draw to force: no win this turn.
* Top-of-library tutor without a draw this turn.
* Ranger-Captain cannot find Oracle.
* Final Fortune is a turn, not a win: it loses the game at that turn's end.
* Breach at the end step is sacrificed: lines must finish this turn.

---
# Part 2 (written after part 1 was on disk; pilot code, data and docs read from here on)

## 6. Additions to part 1

- With Mana Vault or Sol Ring as the Station loop's artifact the first tap pays for everything after it, so the loop needs {1}{R}, {2} and one more mana.
- Rain of Filth, Diabolic Intent, Sevinne's Reclamation and Consultation make a win from an Oracle that has already died or been sacrificed (seen-04 T3): Reclamation returns it, Consultation answers the trigger.
- The Petal version of the Breach loop feeds itself from storm 4: two Petal escapes and one Brain Freeze exile nine cards and mill at least twelve.

## 7. Gaps in the pilot, ranked by how often the pieces come together

Frequency: seats out of 24 and own turns out of 114 in round nine (`tr-r09m4`), pieces counted when on the battlefield, in hand or in the graveyard. Paths are under `commander_lab/agents/`.

| # | gap | kind | where | how often |
|---|---|---|---|---|
| 1 | **Breach + Brain Freeze is only recognised with Lion's Eye Diamond.** `_breach_loop` returns unless both are in reach; there is no route for Lotus Petal or rituals; `may_win` also demands Lion's Eye Diamond, so the search is not even started. `breach_petal_brainfreeze` is in the line table as "documented", without steps. The executor's `_viable` has the same condition. | recognition | `csi/model.py:1225-1227`, `:1377-1379`; `csi/planner.py:52-63`; `competitive/breach.py:99-108`; `data/cedh/lines.toml` (`breach_petal_brainfreeze`, `steps = []`) | Breach + Freeze without the Diamond: 4 seats, 5 turns; Freeze + Petal + a tutor: 3 seats, 5 turns. **1 missed win** |
| 2 | **Sol Ring and Mana Vault do not count as Station loop artifacts.** `LOOP_ARTIFACTS` is Petal, Lion's Eye Diamond, Opal and Chrome Mox. | recognition | `csi/model.py:1254`, `:1276`, `:1383`; executor `csi/specialist.py:2283-2355` | Breach + Station with only these: 3 seats, 5 turns (as many as with a {0} artifact: 3 seats, 4 turns). **1 missed win** |
| 3 | **"Ready" without a plan behind it.** The general line table reports `breach_grinding_station: ready` while the search finds no win and nothing executes it. The two tables disagree and nobody is told. | recognition record | plan record, seen-09 row 165; `data/cedh/lines.toml` (`steps = []`) | the same turns |
| 4 | **A rolled-back cast is never retried, even in a verified win.** The guard vetoes the card for as long as the untapped sources and pool are unchanged. For a {0} spell nothing would ever change them, so one failed cast ends the turn. | execution | `csi/specialist.py:1050-1066` | Breach + Lion's Eye Diamond + Freeze: 2 seats, 2 turns. **1 missed win** |
| 5 | **The Breach loop is not a committed plan.** The win search's plan ends at the pile ("the loop executor runs it from here"); after it the strategy record at row 148 says "setup, next-turn win 0.00" with Breach in play. | commitment | `csi/turnplan.py:272`, `csi/model.py:636` | the same turns |
| 6 | **Pact and Consultation as tutors for the missing half.** With both in hand and no Oracle, Pact finds Oracle (certain) and Consultation finishes, for five mana. The model lets Pact take Oracle only when Oracle is the known top card; otherwise Pact exiles the library. | recognition | `csi/model.py:904-912`, `:1306` (neither is in `DIRECT_TUTOR_COST`) | 3 seats, 4 turns; no win was missed on it |
| 7 | **Finish without Oracle** by milling the opponents and then making them draw (Wheel, Gleaming Splendor, Faerie Mastermind) is not modelled: `breach_mill_opponents` counts as won when they are merely milled, which is a win only at their next draw. | recognition, wrong claim | `csi/model.py:1229-1240` | not seen |
| 8 | **Wheel + Orcish Bowmasters** (21 damage, 42 with Delney) and Tithe + Wheel mana have no role: Bowmasters is only a hate creature and Tithe's `fx` is "none". | recognition | `csi/knowledge.py:112`, `:154`, `:198` | 1 seat, 1 turn |

Working as catalogued: Oracle + Consultation, Oracle + Pact, Sevinne's Reclamation on Oracle or Breach, Flash Photography on Oracle, Intuition and Gifts piles, bargained Beseech, Rain of Filth, Breach + Station with a {0} artifact.
