# core-combat-pod-v1, development game 2 (failed: bridge mana loop, server out of memory)

- Games attempted: **1**, completed with a winner: **0**
- Failed / no winner: 20261213-220118-g01-e756 (failed, server_crashed)
- LLM requests: **0** (decision rows carrying token usage: 0)
- Invalid decisions (engine-rejected attempts): 0; engine errors on decisions: 0
- Game length: rounds (each player's turn counted once) mean None, median None, range None–None; player-turns mean None (range None–None); mean wall time None s

## Results

| Player | Wins | First out |
|---|---|---|
| Eowyn | 0 | 0 |
| Lathril | 0 | 0 |
| Pantlaza | 0 | 0 |
| Wilhelt | 0 | 0 |

Wins by position in the actual turn order (0 = took the first turn): 

## Per-game outcomes

| Game | Turn order (actual) | Winner | Rounds (player-turns) | Eliminations (round: player — cause) |
|---|---|---|---|---|
| -g01-e756 | Lathril, Wilhelt, Pantlaza, Eowyn | — | 5 (16) |  |

## Play statistics (totals over all games)

| Player | Combat dmg to opps | Other life loss to opps | Spells cast | Creatures cast | Commander casts | Tokens | Attack decls | Attackers | Unblocked | Blocks made | Removal spells | Library decrease | Mana efficiency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Eowyn | 0 | 6 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 5 | 0.8 |
| Lathril | 0 | 0 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0.571 |
| Pantlaza | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0.5 |
| Wilhelt | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0.4 |

Notes: *Library decrease* counts every card leaving the library (draws, searches, mills) and is the available proxy for cards drawn — per-turn draws are not logged by the engine. *Mana efficiency* is 1 − (untapped lands ÷ lands) sampled at the player's last pass in their own second main phase each turn. Damage is attributed through the engine's object ids; anything that could not be attributed is listed as 'unattributed' in the JSON.

## Commander damage (per game, victim ← commander's player)


## Decisions

| Player | Decisions | Generalist | Deterministic | Fallback | Mean latency ms |
|---|---|---|---|---|---|
| Eowyn | 72 | 16 | 56 | 0 | 0.64 |
| Lathril | 71 | 11 | 60 | 0 | 0.65 |
| Pantlaza | 73 | 12 | 61 | 0 | 0.62 |
| Wilhelt | 67 | 9 | 58 | 0 | 0.58 |

Decisions by lead specialist (the specialist contributing most to the chosen action):

- Eowyn: land 4, priority 4, sequencing 2, mana 2, mulligan 1, board_wipe 1, creature 1, targeting 1
- Lathril: targeting 3, land 2, ramp 2, mulligan 1, creature 1, sequencing 1, removal 1
- Pantlaza: land 5, ramp 2, sequencing 2, mulligan 1, tribal 1, activated 1
- Wilhelt: land 4, priority 2, mulligan 1, commander 1, sequencing 1

## Unsupported decision types and unknown cards

- none recorded

## Engine / harness errors

- 20261213-220118-g01-e756: server: XMage server exited (see server.log)
