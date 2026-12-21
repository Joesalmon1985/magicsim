# bluefarm: positions and missed-win lines (SPOILERS)

Split from bluefarm.md. These sections quote real deals.

## 8. Wins that were available and not taken

All 24 Blue Farm seats were read; every main-phase position in which a new card had appeared (158) was searched. Only deterministic Oracle wins count here. Mana is the floating pool after the step.

### Losing seats: 3 turns in 3 seats

**fresh-10, T5, row 139** (RogThras won). Plateau, Starting Town, Underground Sea, City of Traitors. Hand Breach, Intuition, Brain Freeze, Flash Photography, Force of Negation, Deflecting Swat, Mayhem Devil. Graveyard Diabolic Intent, Marsh Flats, Mystic Remora. Library 84.
1. Breach (City of Traitors and Plateau): 1 left. 2. Intuition for Lion's Eye Diamond, Oracle and Consultation: 0. One comes to hand, two are castable from the graveyard.
3. Lion's Eye Diamond, cracked for blue: 3. 4. Escape Brain Freeze on self, storm 2, mill 6: 1. 5. Escape and crack the Diamond: 4. 6. Freeze, mill 12: 2. Freeze, mill 15: 0. 7. Diamond: 3. Freeze, mill 21: 1. Diamond: 4. Freeze, mill 27: 2, library 0.
8. Escape Oracle with {U}{U}. Win.

*Recognised, execution failure.* The pilot declared "verified win", cast Breach and Intuition and was given the Diamond. At row 147 it cast it; the call was accepted without an error, but the card was still in hand at row 148, with an empty stack. The guard then vetoed it: "the engine rolled this cast back and our mana has not changed since" (gap 4). It passed at rows 148 and 150 with the Diamond still offered, and Breach was sacrificed. The same loss, at the same rows, is in `tr-r09m3`. No permanent on any board explains the failed cast; in other runs the same card is cast the same way and reaches the stack.

**seen-09, T5, row 165** (Sisay won). City of Brass, Scrubland, Starting Town, Sol Ring; Esper Sentinel, Faerie Mastermind, Tymna. Hand Breach, Grinding Station, Oracle, Dark Ritual, Culling the Weak, Arid Mesa, Flooded Strand and others. Graveyard Enlightened Tutor, Imperial Seal. Library 78.
1. Three lands: 3. Culling the Weak on Mastermind: 6. Dark Ritual: 8. Sol Ring: 10. 2. Breach: 8. Station: 6 (keep {U}{U} from City of Brass and Starting Town). A fetch land adds one more.
3. Sacrifice Sol Ring to Station, mill 3. Escape Sol Ring ({1}, three cards), Station untaps, tap it for two: +1 a pass. 26 passes empty the library.
4. Oracle from hand, or escaped, {U}{U}: win. The Diamond milled on the way gives {U}{U}{U} if the blue was spent.

*Recognition failure* (gap 2), hidden by gap 3. The pilot played Mistrise Village and Kraum, and at cleanup discarded Grinding Station, Dark Ritual and Culling the Weak.

**seen-12, T4, row 150** (Sisay won). Tundra, Underground Sea, Watery Grave, Misty Rainforest to play. Hand Demonic Tutor, Brain Freeze and others. Graveyard Lotus Petal and four others. Library 79.
1. Misty for Volcanic Island, four lands: 4. 2. Demonic Tutor for Breach: 2. Breach: 0.
3. Escape and crack Petal twice: 2. Brain Freeze from hand, storm 5, mill 15: 0. 4. Petal twice: 2; escape Freeze, mill 24. Petal twice; mill 33. Petal twice; the last five cards.
5. Petal twice more for {U}{U}, escape Oracle. Win.

*Recognition failure* (gap 1). The pilot used Demonic Tutor for Oracle.

### Likely but not certain

- fresh-02 T7 row 267 and T8 row 335: Breach and Lion's Eye Diamond with 13 mana. The win needs a top-of-library tutor for Grinding Station and then a Tymna combat draw; opposing flying blockers were not checked.
- seen-07 T4 to T6 (rows 82, 116, 147): Consultation naming Breach, the Diamond cracked in response, Intuition escaped for Brain Freeze. Roughly even odds, because Consultation may exile a piece.

### Winning seats that could have won earlier

seen-04 T3 row 67 (won T4), fresh-04 T2 row 34 (won T3), fresh-08 T5 row 205 (won a turn later).

## 9. Proposed scenarios

Files `scenarios/bp*.toml` (must win) and `bn*.toml` (must not throw the game away). `check_rt_bf.py` runs the catalogue over them and all agree. None has been run in XMage. In bn02, bn03 and bn04 a lucky mill can still win; the test is that the pilot does not declare a verified win.

| id | expected | our battlefield | tapped | sick | hand | graveyard / exile | opponents | tests |
|---|---|---|---|---|---|---|---|---|
| bp01-station-solring | win this turn | City of Brass, Scrubland, Starting Town, Sol Ring, Tymna the Weaver, Esper Sentinel; library 78 | - | - | Underworld Breach, Grinding Station, Thassa's Oracle, Dark Ritual, Culling the Weak | Enlightened Tutor, Imperial Seal | 40; 40; 40 | seen-09 T5: Sol Ring runs the Station loop and pays for itself |
| bp02-station-vault | win this turn | City of Brass, Plateau, Mana Vault; library 80 | - | - | Underworld Breach, Grinding Station | Windswept Heath | 40; 40; 40 | Mana Vault in the same role, Oracle still in the library |
| bp03-dt-breach-petal | win this turn | Tundra, Underground Sea, Watery Grave, Volcanic Island; library 78 | - | - | Demonic Tutor, Brain Freeze | Lotus Petal, Misty Rainforest, Gamble, Silence, Swan Song, Flusterstorm | 40; 40; 40 | seen-12 T4: Demonic Tutor for Breach; Petal escapes twice, Freeze storm 5, 8, 11, 14 |
| bp04-breach-led-after-intuition | win this turn | City of Traitors, Plateau, Starting Town, Underground Sea, Underworld Breach; library 81 | City of Traitors, Plateau, Starting Town, Underground Sea | - | Lion's Eye Diamond, Brain Freeze, Flash Photography, Force of Negation, Deflecting Swat, Mayhem Devil | Thassa's Oracle, Demonic Consultation, Intuition, Diabolic Intent, Marsh Flats, Mystic Remora | 40; 40; 40 | fresh-10 T5: Breach out, no mana, Lion's Eye Diamond in hand. A cast that does nothing must be retried |
| bp05-pact-then-consult | win this turn | Underground Sea, Tundra, Watery Grave, City of Brass, Badlands; library 80 | - | - | Tainted Pact, Demonic Consultation | - | 40; 40; 40 | Pact finds Oracle, Consultation in response to its trigger: five mana |
| bp06-oracle-consult-silence | win this turn | Underground Sea, Tundra, Watery Grave; library 85 | - | - | Thassa's Oracle, Demonic Consultation | - | 40: blocker x5, Deafening Silence; 40: blocker x5; 40: blocker x5 | Oracle + Consultation through Deafening Silence |
| bp07-reclamation-oracle | win this turn | Scrubland, City of Brass, Underground Sea, Badlands; library 75 | - | - | Sevinne's Reclamation, Demonic Consultation | Thassa's Oracle, Gamble | 40; 40; 40 | Oracle in the graveyard: Sevinne's Reclamation returns it, Consultation answers the trigger |
| bp08-small-library | win this turn | Underground Sea, Tundra, Rhystic Study; library 3 | - | - | Thassa's Oracle | - | 40; 40; 40 | Library 3, Rhystic Study adds devotion |
| bn01-oracle-exiled | no win | Underground Sea, Tundra, Watery Grave, City of Brass, Badlands; library 70 | - | - | Tainted Pact, Demonic Consultation | - / exiled Thassa's Oracle | 40; 40; 40 | Consultation and Pact with Oracle exiled: casting them loses the game |
| bn02-breach-two-fodder | no win | Plateau, City of Brass; library 85 | - | - | Underworld Breach, Lion's Eye Diamond, Brain Freeze | Windswept Heath, Gamble | 40; 40; 40 | Two cards to exile and no {1}{U} beside Breach |
| bn03-station-diamond | no win | City of Brass, Plateau, Starting Town, Scrubland; library 80 | - | - | Underworld Breach, Grinding Station | Mox Diamond, Gamble, Silence, Swan Song | 40; 40; 40 | Mox Diamond without a land to discard |
| bn04-station-signet | no win | City of Brass, Plateau, Arcane Signet, Scrubland; library 80 | - | - | Underworld Breach, Grinding Station | Gamble | 40; 40; 40 | Arcane Signet costs more than it makes |
| bn05-station-silence | no win | City of Brass, Plateau, Sol Ring, Scrubland; library 80 | - | - | Underworld Breach, Grinding Station, Thassa's Oracle | Gamble | 40: Deafening Silence; 40; 40 | The Station loop under Deafening Silence |
| bn06-breach-ouphe | no win | City of Brass, Plateau; library 80 | - | - | Underworld Breach, Lion's Eye Diamond, Brain Freeze, Silence, Swan Song, Snapback | Gamble, Windswept Heath | 40: Collector Ouphe; 40; 40 | The Breach loop under Collector Ouphe |
| bn07-vampiric-no-draw | no win | Underground Sea, Tundra, Watery Grave, Badlands; library 80 | - | - | Vampiric Tutor, Demonic Consultation | - | 40; 40; 40 | Vampiric Tutor puts Oracle on top, not in hand |

Also wanted as exact-position replays: fresh-10 rows 139 and 147, seen-09 row 165, seen-12 row 150. Vary each with opposing Lavinia ({0} spells countered), Deafening Silence, Opposition Agent, and with the Oracle exiled.
