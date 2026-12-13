# core-combat-pod-v1, development game 1 (agent before the post-game fixes)

- Games attempted: **1**, completed with a winner: **1**
- LLM requests: **0** (decision rows carrying token usage: 0)
- Invalid decisions (engine-rejected attempts): 3; engine errors on decisions: 0
- Game length: rounds (each player's turn counted once) mean 13, median 13, range 13–13; player-turns mean 42 (range 42–42); mean wall time 269.0 s

## Results

| Player | Wins | First out |
|---|---|---|
| Eowyn | 0 | 1 |
| Lathril | 1 | 0 |
| Pantlaza | 0 | 0 |
| Wilhelt | 0 | 0 |

Wins by position in the actual turn order (0 = took the first turn): position 1: 1

## Per-game outcomes

| Game | Turn order (actual) | Winner | Rounds (player-turns) | Eliminations (round: player — cause) |
|---|---|---|---|---|
| -g01-c2ae | Wilhelt, Lathril, Pantlaza, Eowyn | Lathril | 13 (42) | R8: Eowyn — combat damage from Elf Warrior Token (Lathril); R10: Wilhelt — combat damage from Majestic Heliopterus (Pantlaza); R13: Pantlaza — combat damage from Elf Warrior Token (Lathril) |

## Play statistics (totals over all games)

| Player | Combat dmg to opps | Other life loss to opps | Spells cast | Creatures cast | Commander casts | Tokens | Attack decls | Attackers | Unblocked | Blocks made | Removal spells | Library decrease | Mana efficiency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Eowyn | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | 0.5 |
| Lathril | 100 | 60 | 13 | 10 | 2 | 20 | 8 | 60 | 46 | 2 | 1 | 21 | 0.638 |
| Pantlaza | 54 | 9 | 12 | 9 | 1 | 0 | 2 | 4 | 7 | 8 | 1 | 21 | 0.732 |
| Wilhelt | 2 | 0 | 10 | 7 | 1 | 10 | 1 | 2 | 2 | 7 | 0 | 10 | 0.75 |

Notes: *Library decrease* counts every card leaving the library (draws, searches, mills) and is the available proxy for cards drawn — per-turn draws are not logged by the engine. *Mana efficiency* is 1 − (untapped lands ÷ lands) sampled at the player's last pass in their own second main phase each turn. Damage is attributed through the engine's object ids; anything that could not be attributed is listed as 'unattributed' in the JSON.

## Commander damage (per game, victim ← commander's player)


## Decisions

| Player | Decisions | Generalist | Deterministic | Fallback | Mean latency ms |
|---|---|---|---|---|---|
| Eowyn | 182 | 146 | 36 | 0 | 1.78 |
| Lathril | 600 | 415 | 180 | 0 | 2.26 |
| Pantlaza | 344 | 321 | 21 | 2 | 2.05 |
| Wilhelt | 272 | 47 | 224 | 1 | 2.19 |

Decisions by lead specialist (the specialist contributing most to the chosen action):

- Eowyn: priority 115, sequencing 9, land 7, mulligan 3, tribal 3, creature 3, card_advantage 2, board_wipe 2, sacrifice 1, ramp 1
- Lathril: sequencing 126, targeting 114, priority 88, removal 36, attack 16, land 9, creature 9, commander 4, activated 4, block 3, sacrifice 2, mana 2, mulligan 1, ramp 1
- Pantlaza: priority 244, attack 23, land 15, targeting 10, sequencing 10, creature 7, mulligan 3, ramp 3, sacrifice 2, commander 2, removal 1, board_wipe 1
- Wilhelt: targeting 15, land 8, creature 8, attack 5, sequencing 5, block 2, mulligan 1, ramp 1, commander 1, sacrifice 1

## Unsupported decision types and unknown cards

- engine_rejected:blockers: 3
- GAME_CHOOSE_CHOICE:choose_choice:You may choose an alternative cost: 2
- unknown_card:Green: 1
- unknown_card:Colorless: 1
- GAME_GET_MULTI_AMOUNT:multi_amount:Assign combat damage among creatures blocking Topiary Stompe: 1

## Engine / harness errors

- none
