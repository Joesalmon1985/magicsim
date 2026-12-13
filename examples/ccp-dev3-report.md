# core-combat-pod-v1, development game 3 (after fixes and the bridge patch)

- Games attempted: **1**, completed with a winner: **1**
- LLM requests: **0** (decision rows carrying token usage: 0)
- Invalid decisions (engine-rejected attempts): 2; engine errors on decisions: 0
- Game length: rounds (each player's turn counted once) mean 10, median 10, range 10–10; player-turns mean 36 (range 36–36); mean wall time 167.5 s

## Results

| Player | Wins | First out |
|---|---|---|
| Eowyn | 1 | 0 |
| Lathril | 0 | 0 |
| Pantlaza | 0 | 1 |
| Wilhelt | 0 | 0 |

Wins by position in the actual turn order (0 = took the first turn): position 2: 1

## Per-game outcomes

| Game | Turn order (actual) | Winner | Rounds (player-turns) | Eliminations (round: player — cause) |
|---|---|---|---|---|
| -g01-1044 | Wilhelt, Pantlaza, Eowyn, Lathril | Eowyn | 10 (36) | R8: Pantlaza — combat damage from Verge Rangers (Eowyn); R9: Lathril — combat damage from Flamerush Rider (Eowyn); R10: Wilhelt — combat damage from Verge Rangers (Eowyn) |

## Play statistics (totals over all games)

| Player | Combat dmg to opps | Other life loss to opps | Spells cast | Creatures cast | Commander casts | Tokens | Attack decls | Attackers | Unblocked | Blocks made | Removal spells | Library decrease | Mana efficiency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Eowyn | 57 | 0 | 12 | 8 | 0 | 9 | 7 | 27 | 22 | 0 | 1 | 14 | 0.872 |
| Lathril | 47 | 0 | 6 | 6 | 1 | 4 | 5 | 21 | 20 | 1 | 0 | 9 | 0.694 |
| Pantlaza | 19 | 0 | 9 | 6 | 2 | 0 | 4 | 6 | 6 | 1 | 0 | 14 | 0.872 |
| Wilhelt | 22 | 0 | 10 | 8 | 1 | 2 | 5 | 8 | 8 | 4 | 1 | 10 | 0.771 |

Notes: *Library decrease* counts every card leaving the library (draws, searches, mills) and is the available proxy for cards drawn — per-turn draws are not logged by the engine. *Mana efficiency* is 1 − (untapped lands ÷ lands) sampled at the player's last pass in their own second main phase each turn. Damage is attributed through the engine's object ids; anything that could not be attributed is listed as 'unattributed' in the JSON.

## Commander damage (per game, victim ← commander's player)


## Decisions

| Player | Decisions | Generalist | Deterministic | Fallback | Mean latency ms |
|---|---|---|---|---|---|
| Eowyn | 452 | 180 | 272 | 0 | 1.12 |
| Lathril | 323 | 40 | 283 | 0 | 1.03 |
| Pantlaza | 337 | 130 | 207 | 0 | 0.96 |
| Wilhelt | 372 | 89 | 282 | 1 | 1.0 |

Decisions by lead specialist (the specialist contributing most to the chosen action):

- Eowyn: targeting 66, priority 47, attack 15, sequencing 12, creature 10, land 9, activated 7, sacrifice 5, block 3, ramp 2, tribal 2, mulligan 1, removal 1
- Lathril: sequencing 10, attack 10, land 8, creature 5, block 4, mulligan 2, commander 1
- Pantlaza: priority 34, sequencing 28, creature 13, land 11, sacrifice 10, attack 8, mana 8, targeting 7, commander 4, ramp 3, mulligan 2, tribal 1, block 1
- Wilhelt: priority 34, sacrifice 11, attack 11, land 8, sequencing 8, creature 7, targeting 3, block 2, mulligan 1, ramp 1, removal 1, commander 1, activated 1

## Unsupported decision types and unknown cards

- engine_rejected:blockers: 2
- unknown_card:Unknown (7fc54b98): 1

## Engine / harness errors

- none
