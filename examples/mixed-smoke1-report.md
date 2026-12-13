# Mixed smoke: Blue Farm + Kinnan (GCA-001 pilots) vs Pantlaza + Lathril

- Games attempted: **1**, completed with a winner: **1**
- LLM requests: **0** (decision rows carrying token usage: 0)
- Invalid decisions (engine-rejected attempts): 2; engine errors on decisions: 0
- Game length: rounds (each player's turn counted once) mean 10, median 10, range 10–10; player-turns mean 33 (range 33–33); mean wall time 186.4 s

## Results

| Player | Wins | First out |
|---|---|---|
| Bluefarm | 0 | 0 |
| Kinnan | 0 | 0 |
| Lathril | 1 | 0 |
| Pantlaza | 0 | 1 |

Wins by position in the actual turn order (0 = took the first turn): position 1: 1

## Per-game outcomes

| Game | Turn order (actual) | Winner | Rounds (player-turns) | Eliminations (round: player — cause) |
|---|---|---|---|---|
| -g01-3d50 | Bluefarm, Lathril, Pantlaza, Kinnan | Lathril | 10 (33) | R7: Pantlaza — combat damage from Jagged-Scar Archers (Lathril); R8: Kinnan — combat damage from Elf Warrior Token (Lathril); R10: Bluefarm — life loss from Lathril, Blade of the Elves (Lathril) |

## Play statistics (totals over all games)

| Player | Combat dmg to opps | Other life loss to opps | Spells cast | Creatures cast | Commander casts | Tokens | Attack decls | Attackers | Unblocked | Blocks made | Removal spells | Library decrease | Mana efficiency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bluefarm | 24 | 0 | 19 | 0 | 4 | 6 | 5 | 13 | 13 | 0 | 0 | 31 | 0.5 |
| Kinnan | 26 | 0 | 14 | 1 | 1 | 0 | 4 | 13 | 13 | 2 | 0 | 22 | -1.0 |
| Lathril | 75 | 20 | 12 | 9 | 1 | 6 | 6 | 16 | 12 | 0 | 0 | 17 | 0.818 |
| Pantlaza | 2 | 0 | 3 | 2 | 0 | 0 | 1 | 1 | 1 | 2 | 0 | 13 | 0.611 |

Notes: *Library decrease* counts every card leaving the library (draws, searches, mills) and is the available proxy for cards drawn — per-turn draws are not logged by the engine. *Mana efficiency* is 1 − (untapped lands ÷ lands) sampled at the player's last pass in their own second main phase each turn. Damage is attributed through the engine's object ids; anything that could not be attributed is listed as 'unattributed' in the JSON.

## Commander damage (per game, victim ← commander's player)

- -g01-3d50: Bluefarm ← Kinnan 4; Pantlaza ← Kinnan 2; Lathril ← Kinnan 2

## Decisions

| Player | Decisions | Generalist | Deterministic | Fallback | Mean latency ms |
|---|---|---|---|---|---|
| Bluefarm | 361 | 178 | 182 | 0 | 2.2 |
| Kinnan | 279 | 198 | 80 | 1 | 2.11 |
| Lathril | 326 | 107 | 219 | 0 | 1.99 |
| Pantlaza | 202 | 22 | 180 | 0 | 1.49 |

Decisions by lead specialist (the specialist contributing most to the chosen action):

- Bluefarm: priority 67, targeting 22, land 17, attack 16, creature 13, activated 10, sequencing 9, commander 6, mana 5, ramp 4, card_advantage 3, sacrifice 3, mulligan 1, removal 1, block 1
- Kinnan: priority 140, sequencing 13, attack 11, land 9, ramp 6, creature 5, targeting 5, activated 3, block 2, mulligan 1, commander 1, removal 1, card_advantage 1
- Lathril: priority 27, targeting 25, attack 14, sequencing 13, land 8, creature 7, activated 5, ramp 3, mulligan 1, block 1, sacrifice 1, removal 1, commander 1
- Pantlaza: land 5, sequencing 5, mulligan 3, attack 3, creature 2, block 2, sacrifice 1, ramp 1

## Unsupported decision types and unknown cards

- unknown_card:Bird Token: 2
- unknown_card:Unknown (44991663): 2
- engine_rejected:blockers: 2
- unknown_card:Unknown (08276362): 1
- unknown_card:Unknown (0bb49a2d): 1
- unknown_card:Unknown (485cc698): 1
- unknown_card:Unknown (54f382a5): 1
- unknown_card:Unknown (5ce73222): 1
- unknown_card:Unknown (73d93658): 1
- unknown_card:Unknown (91504802): 1
- unknown_card:Unknown (9c1717ba): 1
- unknown_card:Unknown (bfe98f72): 1
- unknown_card:Unknown (e1d5afb9): 1
- unknown_card:Unknown (ee3c15a5): 1
- unknown_card:Unknown (f22089ce): 1
- GAME_CHOOSE_CHOICE:choose_choice:Choose replacement effect to resolve first: 1
- unknown_card:Treasure Token: 1
- unknown_card:Soporific Springs: 1
- unknown_card:Unknown (35e70027): 1
- unknown_card:Unknown (1893c00c): 1
- unknown_card:Unknown (293bffc6): 1
- unknown_card:Unknown (3fb0b785): 1
- unknown_card:Unknown (5fb20742): 1
- unknown_card:Unknown (75d918ce): 1
- unknown_card:Unknown (a5292dd0): 1
- unknown_card:Unknown (d72099e9): 1

## Engine / harness errors

- none
