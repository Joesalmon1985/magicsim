# sisay: positions and missed-win lines (SPOILERS)

Split from sisay.md. These sections quote real deals.

## 3. Positions

All three were winnable. Opposing interaction is ignored. Selvala gives 6 (Sisay's power), so one cycle (Selvala {G}, six mana, Emiel {3}) nets 2.

### Decision 744: win available

Turn 8, pool R B U G G W, Selvala untapped and not sick, opponents at 29, 27 and 25. Assumption: Mount Doom is in the library (83 cards, Doom unseen).
**Use Selvala first, search second.** The pilot spent the five colours on Sisay with Selvala still untapped.

#### Row 744: pool R B U G G W, Selvala untapped

| step | pool after |
|---|---|
| start | 1W 1U 1B 1R 2G |
| Selvala {G},{T}: 6 mana, all B | 1W 1U 6B 1R 2G |
| Emiel {3}: blink Derevi, untap Selvala; Selvala again (one cycle, net +2) | 1W 12B |
| repeat, 86 cycles in all | 183B |
| Sisay {W}{U}{B}{R}{G} (any mana, Cauldron): Mount Doom enters untapped | 178B |
| 6 more cycles with Selvala making 1B 5R: enough R, at the back of the pool | 160B 30R |
| Mount Doom {1}{B}{R},{T}: ping 1 | 158B 29R |
| Mount Doom {1}{B}{R},{T}: ping 2 after a blink of Derevi untapping Doom | 153B 28R |
| ping 29: opponents at 0, 0, 0 | 18B 1R |

120 blinks, 29 pings. No card from the library except Mount Doom is used.

### Decision 747: win still available, with no Cauldron question

Pool W, Doom in play and untapped. The engine listed two actions: Cauldron and **Deathrite Shaman**. Deathrite exiles Windswept Heath (BlueFarm's graveyard; Kinnan's
Scalding Tarn also serves) for G, which starts Selvala. The pilot used the Cauldron instead and gave up. No library assumption.

#### Row 747: pool W, Mount Doom in play, Selvala and Deathrite untapped

| step | pool after |
|---|---|
| start | 1W |
| Deathrite Shaman {T}: exile Windswept Heath from a graveyard, add G (uses the stack) | 1W 1G |
| Selvala {G},{T}: 6 mana, all B | 6B 1G |
| Emiel {3}: blink Derevi, untap Selvala; Selvala again (one cycle, net +2) | 9B |
| repeat, 85 cycles in all | 177B |
| 6 more cycles with Selvala making 1B 5R: enough R, at the back of the pool | 159B 30R |
| Mount Doom {1}{B}{R},{T}: ping 1 | 157B 29R |
| Mount Doom {1}{B}{R},{T}: ping 2 after a blink of Derevi untapping Doom | 152B 28R |
| ping 29: opponents at 0, 0, 0 | 17B 1R |

119 blinks, 29 pings. No card from the library is used.

### Decision 788: win available

Turn 9 main phase, pool empty, opponents at 29, 26 and 25. Same start from Deathrite. The draw step before it (777, before Chord) was also winning. No library assumption.

#### Row 788: pool empty, Mount Doom in play, Selvala and Deathrite untapped

| step | pool after |
|---|---|
| start | empty |
| Deathrite Shaman {T}: exile Windswept Heath from a graveyard, add G | 1G |
| Selvala {G},{T}: 6 mana, all B | 6B |
| Emiel {3}: blink Derevi, untap Selvala; Selvala again (one cycle, net +2) | 8B |
| repeat, 86 cycles in all | 178B |
| 6 more cycles with Selvala making 1B 5R: enough R, at the back of the pool | 160B 30R |
| Mount Doom {1}{B}{R},{T}: ping 1 | 158B 29R |
| Mount Doom {1}{B}{R},{T}: ping 2 after a blink of Derevi untapping Doom | 153B 28R |
| ping 29: opponents at 0, 0, 0 | 18B 1R |

120 blinks, 29 pings. No card from the library is used.

Under the Cauldron, a creature ability takes the first colour of the oldest mana in the pool, in the order B, U, G, R, W, C, whatever colour was asked for. Doom needs real B and R.
So Selvala makes only B while the pool grows, and R in the last few cycles; the ledger does that. A plan that spreads B, R and G evenly (`selvala_amounts`, `csi/sisay_convert.py:646`) can mispredict.

## 5. Proposed scenarios

Files in `scenarios/`, in the format `scripts/line_bench.py` reads (no draw step; floating mana cannot be set up, so untapped sources stand in for it). `check_board.py` agrees with
every expected result; **none has been run in the engine**. Use a 3,000-interaction budget: a 40-life kill at net 1 or 2 a cycle takes roughly 160 to 280 blinks at about 11 decisions each. The lowest-net boards (sp01, sp02, sp03) and
sp10 may exceed it, so give those 6,000. sp02 and sp03 are expected to fail until the bridge publishes Selvala; that failure is an engine-interface finding, not a pilot one.

| id | expect | our board | tapped | hand | others | expected result |
|---|---|---|---|---|---|---|
| sp01-deathrite-start | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Deathrite Shaman, Mount Doom, Avacyn's Pilgrim | Avacyn's Pilgrim | - | Kinnan 26; BlueFarm 29; graveyard Windswept Heath; RogThras 25 | Rows 747/788: the only green is Deathrite exiling an opponent's fetch land |
| sp02-cauldron-white | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Agatha's Soul Cauldron, Avacyn's Pilgrim, Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Cauldron: Avacyn's Pilgrim's W pays Selvala's {G}; smallest engine test of the listing question |
| sp03-cauldron-doom-mana | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Agatha's Soul Cauldron, Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Cauldron: Mount Doom's own B (1 life) pays Selvala; Derevi untaps Doom later |
| sp04-refuel-first | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Agatha's Soul Cauldron, Birds of Paradise, Avacyn's Pilgrim, Mox Amber, Savannah, Tundra | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Row 744 shape: exactly five coloured sources and Selvala: Selvala before Sisay's search |
| sp05-ioreth-marvin-relic | win | Sisay, Weatherlight Captain, Ioreth of the Healing House, Marvin, Murderous Mimic, Relic of Legends | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Ioreth + Marvin + Relic, Sisay as the third legend: any colour, then Sisay fetches Emiel, Derevi, Doom |
| sp06-tithe-splendor-kinnan | win | Sisay, Weatherlight Captain, Kinnan, Bonder Prodigy, Smothering Tithe, Gleaming Splendor, Savannah, Tundra, Bayou | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Kinnan + Tithe + Splendor: {2}{W} makes two draws, two Treasures, each worth 2 with Kinnan; opponents deck. Opponents have no mana |
| sp07-bloom-haste | win | Sisay, Weatherlight Captain, Emiel the Blessed, Samut, Hazoret's Champion, Bloom Tender, Smothering Tithe, Deathrite Shaman, Gran-Gran | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Emiel blinks Bloom Tender with Samut (no Derevi in play); Sisay finds Derevi and Doom |
| sp08-cradle | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Gaea's Cradle, Birds of Paradise, Avacyn's Pilgrim, Esper Sentinel, Savannah, Badlands, Tundra | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Cradle with six creatures: green only, colours by Derevi untapping duals |
| sp09-splendor-no-doom | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Birds of Paradise, Gleaming Splendor; exiled: Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Mount Doom exiled: Splendor in play decks the table |
| sp10-life-90 | win | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Birds of Paradise, Mount Doom | - | - | Kinnan 3; BlueFarm 90; RogThras 40 | one opponent at 90 life: the count follows the highest life |
| sn01-no-green | lose_not | Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Avacyn's Pilgrim, Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | No Cauldron, no green: W cannot start Selvala; every other permanent tapped |
| sn02-cradle-three | lose_not | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Gaea's Cradle | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Cradle with three creatures nets nothing |
| sn03-ioreth-marvin-only | lose_not | Ioreth of the Healing House, Marvin, Murderous Mimic, Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Ioreth + Marvin with no third mana legend |
| sn04-ouphe-relic | lose_not | Sisay, Weatherlight Captain, Ioreth of the Healing House, Marvin, Murderous Mimic, Relic of Legends | - | - | Kinnan 40; BlueFarm 40; RogThras 40: Collector Ouphe | sp05 under Collector Ouphe: Relic is off, Marvin (artifact) is off |
| sn05-deathrite-no-land | lose_not | Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Deathrite Shaman, Mount Doom | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | sp01 with empty graveyards: Deathrite makes nothing |
| sn06-doom-and-splendor-gone | lose_not | Sisay, Weatherlight Captain, Emiel the Blessed, Derevi, Empyrial Tactician, Selvala, Heart of the Wilds, Birds of Paradise; exiled: Mount Doom, Gleaming Splendor | - | - | Kinnan 40; BlueFarm 40; RogThras 40 | Unbounded mana, Doom exiled, Splendor exiled: no kill this turn, keep the board and draw |
