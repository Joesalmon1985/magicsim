# CCA-001 watch-and-fix rounds

One row per pilot per round: four fully recorded games (each pilot in a goldfish against three inert seats, or
four-pilot pods). "Round" is the game round the pilot won in (player-turns / 4, rounded up). Games are under
`runs/iter-NN-*`. Each round's code is the branch at the time it was run; the fixes it led to are listed under it.
Latency is per decision, mean / p95 in milliseconds.

| Round | Seed | Blue Farm | Kinnan | Sisay | RogThras |
|---|---|---|---|---|---|
| 01 | 3000 | won, round 32 (combat) | won, round 15 | lost (pain lands) | engine error |
| 02 | 3100 | won, round 9 (Oracle) | won, round 15 | lost, 206 player-turns | lost (decked by Thrasios) |
| 03 | 3200 | won, round 5 (Oracle) | lost (pain mana) | won, round 14 (combat) | lost (decked) |
| 04 | 3300 | won, round 5 (Oracle) | lost (Thrasios paid from pain lands) | won, round 10 (combat) | won, round 11 (combat) |
| 05 | 3400 | won, round 14 (combat; Oracle milled by Intuition) | lost (decked by its own Sphinx) | lost (Mount Doom's own mana) | won, round 9 (Squirrels) |
| 06 | 3500 | won, round 12 | won, round 14 (Finale) | won, round 10 (combat, after Doom) | won, round 10 (Squirrels) |
| 07 | 3600 | won, round 10 (Oracle) | won, round 20 (combat) | won, round 12 (combat) | won, round 9 (Squirrels) |

Pods (all four pilots at one table; seat order BlueFarm, Kinnan, Sisay, RogThras). Round = player-turns / 4:

| Round | Seed | Pod 1 | Pod 2 | Pod 3 | Pod 4 | Failures |
|---|---|---|---|---|---|---|
| 08 | 3700 | Kinnan, round 9 | RogThras, round 8 | Sisay, round 10 | BlueFarm, round 11 | 0 |
| 09 | 3800 | Sisay, round 9 | RogThras, round 9 | Kinnan, round 15 | BlueFarm, round 7 (Oracle + Tainted Pact) | 0 |

Latency stayed in the low milliseconds throughout:
- mean 1.1-3.2 ms per pilot;
- p95 2.3-8.1 ms;
- one outlier mean of 7.0 ms, Blue Farm in round 04: a 496 ms card-name prompt, fixed in e421eb9 (now about 30 ms).

## Fixes by round
- **Round 04** (notes `04-*`):
  - Kinnan loop for Finale first, in our main phase, to a pool goal (fde6432);
  - commander-cast colour prompts (e0049b9);
  - Derevi's triggers untap our mana (e3ab1ec);
  - X tutors pay their pick's mana value (d57060f);
  - lethal attacks split across opponents (d5c2ab0);
  - Mana Vault untap (9cdc76b);
  - Pact of Negation follows its upkeep rule (ce7f274).
- **Round 05** (notes `05-*`):
  - haste for a lethal summoning-sick army (815689f);
  - Necropotence per-turn cap (fb1fdb0);
  - Intuition last for a missing piece (72d2ec6);
  - Finale cast when the board is lethal (0c60935);
  - optional draws stop near the end of the library (ac39032);
  - Transmute Artifact pays (7819fcb);
  - Sisay engine holds its pool, stops at 8 life, untaps Doom only to ping (1d5929c, also from round 06).
- **Round 07** (notes `07-*`):
  - Sisay engine's hold no longer answers Emiel's own payment (afd7885);
  - Kinnan digs with spare mana (6bbdcd6);
  - no painful mana ability for nothing (22b3f40);
  - transmute for a missing piece (49b454a).
- **Rounds 08-09** (notes `08-pod*`):
  - with Thassa's Oracle on the stack, hold the mana for Consultation (5731ba9);
  - optional draws stop against Bowmasters at low life (a31363c);
  - fast mana in hand counts only after paying for it (09d7fc5);
  - pitch and free spells take their alternative cost (2fec95d);
  - a pitch counter needs danger 7 (452dab5);
  - **CCA reads the engine's stack top first (e1d35a7)**: the stack specialist had been looking at the bottom item;
  - ward is paid (fd9bc3e);
  - Kinnan's dig is capped at three a turn (0ad1c3a);
  - no ability that costs our last life (9f5ba42);
  - Necropotence draws only what the hand can keep (991cb30).
