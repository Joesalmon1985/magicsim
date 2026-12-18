# Training scoreboard

Cumulative. One section per measure; later rounds append rows to (a) and add their own sections after (b) to (e). Valid data only: goldfish speed uses tr-r01g and later rounds (tr-r01's goldfish half is invalid as a speed baseline, interaction was not off); interactive results use tr-r01 and later rounds. Standing instructions: `PROGRAMME.md`. Findings: `FINDINGS.md`. Numbers are copied from `runs/<round>/report.md`, `report.json` and `verdicts/all.json`; nothing is estimated. A figure marked "(summed)" is a total of figures the report gives.

## (a) Rounds

| Round | Date | Build tag and commit | Seed (number) | Games with a winner | Games without a winner | Wall time | Games per hour | Notes |
|---|---|---|---|---|---|---|---|---|
| tr-r01 | 18 Dec 2026 | tp-b1, `2b42c295` (clean tree) | 1718 (1) | 46 | 2 | 2749.7 s | 62.84 | The goldfish half is invalid as a speed baseline (interaction was not off): goldfish mode still lets the reference interaction advisers act (151 interaction casts in the 24 goldfish games against 134 in the 24 interactive games; overseer-verified, F-050 in `FINDINGS.md`). The goldfish half was replayed as tr-r01g, the valid round-1 goldfish baseline (b2). The interactive half stands as a round. The two games without a winner are in (d). |
| tr-r01g | 18 Dec 2026 | tp-b1g, `a304c9ed` (clean tree) | 1718 (1) | 24 | 0 | 1451.6 s | 59.52 | Goldfish replay of tr-r01's goldfish half: the same seeds, 24 goldfish games, all finished with a winner. The 24 interactive games were not replayed (the report counts them as missing, not as games without a winner). tp-b1g adds the goldfish guard. Valid round-1 goldfish baseline. 12 interaction casts still leaked through the guard in these 24 games (Endurance 7, Subtlety 4, Ertai Resurrected 1; F-050 in `FINDINGS.md`). |
| tr-r02 | 18 Dec 2026 | tp-b2, `0019fc3f` (clean tree) | 1719 (2) | 48 | 0 | 2630.4 s | 65.69 | 48 of 48 games finished. RIG CHANGE in tp-b2: the bridge decision cap was raised from 500 to 3000 decisions per turn and from 3000 to 9000 per seat, because the old cap was cutting Sisay's loop off mid-turn (tr-r01 g04-29ce, F-020). Sisay results before and after this change are not like for like. tp-b2 = tp-b1g + the channel-land label fix + the Kinnan Finale execution and cleanup discard order fix + the Sisay loop-to-Mount-Doom executor. |

Wall time is first game start to last game end, as the report gives it; it includes idle gaps if the round was run in several sittings.

## (b) tr-r01 results by deck and mode

The mode gf tables in this section are invalid as a speed baseline (interaction was not off, F-050); the valid round-1 goldfish baseline is (b2). The mode ia tables stand.

Copied from `runs/tr-r01/report.md`. Win rate = wins / seats played in games that had a winner. "Winner's own turn" counts the turns the winner itself had taken (not game turns / 4). Columns 1 to 10 and 11+ are wins by the winner's own turn.

### Totals over all four decks (summed)

| Mode | Seats (summed) | Wins (summed) |
|---|---|---|
| gf | 92 | 23 |
| ia | 92 | 23 |
| both | 184 | 46 |

### Overall

#### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 10 | 42% | 0 | 0 | 0 | 1 | 1 | 1 | 3 | 2 | 2 | 0 | 0 | 7.0 | 4 | 9 |
| Kinnan | 22 | 3 | 14% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 22 | 6 | 27% | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 3 | 0 | 1 | 9.0 | 7 | 11 |
| Sisay | 24 | 4 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 1 | 10.0 | 8 | 12 |

#### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 8 | 33% | 0 | 0 | 1 | 0 | 1 | 2 | 1 | 2 | 1 | 0 | 0 | 6.5 | 3 | 9 |
| Kinnan | 22 | 5 | 23% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 3 | 11 | 6 | 13 |
| RogThras | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 2 | 0 | 1 | 9 | 5 | 11 |
| Sisay | 22 | 5 | 23% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 2 | 0 | 9 | 8 | 10 |

### By table class

#### mode gf, dup

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 2 | 0 | 0 | 8 | 5 | 9 |
| Kinnan | 10 | 2 | 20% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 8.0 | 8 | 8 |
| RogThras | 10 | 2 | 20% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 8.0 | 7 | 9 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 10.0 | 8 | 12 |

#### mode ia, dup

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 0 | 0 | 8 | 6 | 9 |
| Kinnan | 10 | 3 | 30% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 11 | 9 | 13 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 9 | 8 | 11 |
| Sisay | 10 | 2 | 20% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 9.5 | 9 | 10 |

#### mode gf, single

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 1 | 0 | 0 | 3 | 1 | 0 | 0 | 0 | 7 | 4 | 8 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 1 | 9.0 | 7 | 11 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 10.0 | 10 | 10 |

#### mode ia, single

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 1 | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 6 | 3 | 8 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 9.0 | 6 | 12 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Sisay | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 9 | 8 | 10 |

### By seeds class

#### mode gf, fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 6 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 2 | 1 | 0 | 0 | 7.5 | 6 | 9 |
| Kinnan | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 8.0 | 7 | 9 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode ia, fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 8 | 3 | 9 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 10.0 | 9 | 11 |
| Sisay | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 2 | 0 | 9.5 | 8 | 10 |

#### mode gf, seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 4 | 33% | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 1 | 0 | 0 | 6.0 | 4 | 9 |
| Kinnan | 10 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 10 | 4 | 40% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 1 | 9.0 | 7 | 11 |
| Sisay | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 10 | 8 | 12 |

#### mode ia, seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 6 | 5 | 6 |
| Kinnan | 10 | 4 | 40% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 3 | 11.5 | 6 | 13 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 8 | 5 | 9 |
| Sisay | 10 | 1 | 10% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

### By table class and seeds class

#### mode gf, dup/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 0 | 0 | 8 | 6 | 9 |
| Kinnan | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 8.0 | 8 | 8 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, dup/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 8.5 | 8 | 9 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| RogThras | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 10.0 | 9 | 11 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode gf, dup/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Kinnan | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| Sisay | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 10.0 | 8 | 12 |

#### mode ia, dup/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Kinnan | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 12.0 | 11 | 13 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, single/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 7 | 7 | 8 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode ia, single/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7 | 3 | 8 |
| Kinnan | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 9 | 8 | 10 |

#### mode gf, single/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 5.5 | 4 | 7 |
| Kinnan | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 9 | 9 | 11 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode ia, single/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 5.5 | 5 | 6 |
| Kinnan | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 9.0 | 6 | 12 |
| RogThras | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

### By pairing

#### mode gf, BlueFarm+Kinnan

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 7.5 | 6 | 9 |
| Kinnan | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, BlueFarm+Kinnan

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 10.0 | 9 | 11 |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, BlueFarm+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |

#### mode ia, BlueFarm+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 7.5 | 6 | 9 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, Kinnan+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 2 | 1 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 2 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, Kinnan+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 13 | 13 | 13 |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 11 | 11 | 11 |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, Kinnan+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 12 | 12 | 12 |

#### mode ia, Kinnan+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 2 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 2 | 1 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode gf, RogThras+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 8.0 | 7 | 9 |
| Sisay | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, RogThras+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, single (all four decks)

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 1 | 0 | 0 | 3 | 1 | 0 | 0 | 0 | 7 | 4 | 8 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 1 | 9.0 | 7 | 11 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 10.0 | 10 | 10 |

#### mode ia, single (all four decks)

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 1 | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 6 | 3 | 8 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 9.0 | 6 | 12 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Sisay | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 9 | 8 | 10 |

## (b2) tr-r01g results: goldfish replay, the valid round-1 goldfish baseline

Copied by script from `runs/tr-r01g/report.md` (build tp-b1g `a304c9ed`, seed 1718, same seeds as the goldfish half of tr-r01). Goldfish games only: the report has no interactive games, so its mode ia tables (all zeros) are left out. Win rate = wins / seats played in games that had a winner. "Winner's own turn" counts the turns the winner itself had taken.

### Totals over all four decks (summed)

| Mode | Seats (summed) | Wins (summed) |
|---|---|---|
| gf | 96 | 24 |

### Overall

#### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 14 | 58% | 0 | 0 | 1 | 3 | 2 | 6 | 2 | 0 | 0 | 0 | 0 | 6.0 | 3 | 7 |
| Kinnan | 24 | 2 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 |
| RogThras | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 2 | 0 | 0 | 0 | 7 | 6 | 8 |
| Sisay | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 10 | 9 | 11 |

### By table class

#### mode gf, dup

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 6 | 50% | 0 | 0 | 0 | 2 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 5.5 | 4 | 6 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 6.5 | 6 | 7 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 10.5 | 10 | 11 |

#### mode gf, single

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 8 | 67% | 0 | 0 | 1 | 1 | 1 | 3 | 2 | 0 | 0 | 0 | 0 | 6.0 | 3 | 7 |
| Kinnan | 12 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 8 | 7 | 8 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

### By seeds class

#### mode gf, fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 1 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 5 | 4 | 7 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 | 7.5 | 7 | 8 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 10.0 | 9 | 11 |

#### mode gf, seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 9 | 75% | 0 | 0 | 1 | 2 | 0 | 5 | 1 | 0 | 0 | 0 | 0 | 6 | 3 | 7 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| RogThras | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

### By table class and seeds class

#### mode gf, dup/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 5 | 4 | 6 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 11 | 11 | 11 |

#### mode gf, dup/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 6 | 4 | 6 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |

#### mode gf, single/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 6.0 | 5 | 7 |
| Kinnan | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 8 | 7 | 8 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, single/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 6 | 100% | 0 | 0 | 1 | 1 | 0 | 3 | 1 | 0 | 0 | 0 | 0 | 6.0 | 3 | 7 |
| Kinnan | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

### By pairing

#### mode gf, BlueFarm+Kinnan

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 5.0 | 4 | 6 |
| Kinnan | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 5.0 | 4 | 6 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 5.5 | 5 | 6 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, Kinnan+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 |
| RogThras | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, Kinnan+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 10.5 | 10 | 11 |

#### mode gf, RogThras+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 6.5 | 6 | 7 |
| Sisay | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, single (all four decks)

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 8 | 67% | 0 | 0 | 1 | 1 | 1 | 3 | 2 | 0 | 0 | 0 | 0 | 6.0 | 3 | 7 |
| Kinnan | 12 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 8 | 7 | 8 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

## (b3) tr-r02 results by deck, mode, table type, seeds and pairing

Copied by script from `runs/tr-r02/report.md` (build tp-b2 `0019fc3f`, seed 1719). 48 of 48 games finished with a winner. Win rate = wins / seats played in games that had a winner. Columns 1 to 10 and 11+ are wins by the winner's own turn; a win on an opponent's turn counts at the winner's own turn number.

### Totals over all four decks (summed)

| Mode | Seats (summed) | Wins (summed) |
|---|---|---|
| gf | 96 | 24 |
| ia | 96 | 24 |
| both | 192 | 48 |

### Overall

#### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 13 | 54% | 0 | 0 | 1 | 3 | 3 | 4 | 1 | 0 | 0 | 0 | 1 | 5 | 3 | 11 |
| Kinnan | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 6 | 6 | 7 |
| RogThras | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 2 | 0 | 8 | 6 | 10 |
| Sisay | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 7 | 6 | 9 |

#### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 7 | 29% | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 1 | 1 | 1 | 0 | 5 | 4 | 10 |
| Kinnan | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 2 | 10 | 9 | 15 |
| RogThras | 24 | 7 | 29% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 2 | 1 | 2 | 0 | 8 | 5 | 10 |
| Sisay | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 3 | 0 | 0 | 9 | 6 | 9 |

### By table class

#### mode gf, dup

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 5 | 4 | 11 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 6.0 | 6 | 6 |
| RogThras | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 8.0 | 6 | 10 |
| Sisay | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 7 | 6 | 9 |

#### mode ia, dup

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 3 | 25% | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 5 | 4 | 10 |
| Kinnan | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 12 | 10 | 15 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 9 | 8 | 10 |
| Sisay | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 7 | 6 | 9 |

#### mode gf, single

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 8 | 67% | 0 | 0 | 1 | 1 | 2 | 3 | 1 | 0 | 0 | 0 | 0 | 5.5 | 3 | 7 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 8 | 8 | 10 |
| Sisay | 12 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, single

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 4 | 33% | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 6.5 | 4 | 9 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 9.0 | 9 | 9 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 0 | 1 | 0 | 7.5 | 5 | 10 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 9.0 | 9 | 9 |

### By seeds class

#### mode gf, fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | 0 | 1 | 5 | 4 | 11 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 2 | 0 | 9.0 | 8 | 10 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 7.5 | 6 | 9 |

#### mode ia, fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 5 | 42% | 0 | 0 | 0 | 2 | 1 | 0 | 0 | 1 | 0 | 1 | 0 | 5 | 4 | 10 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 10.5 | 9 | 12 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 1 | 0 | 8.0 | 7 | 10 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 8 | 67% | 0 | 0 | 1 | 2 | 1 | 3 | 1 | 0 | 0 | 0 | 0 | 5.5 | 3 | 7 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 6.5 | 6 | 7 |
| RogThras | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Sisay | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |

#### mode ia, seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Kinnan | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 10 | 9 | 15 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 1 | 0 | 9 | 5 | 10 |
| Sisay | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 2 | 0 | 0 | 8.0 | 6 | 9 |

### By table class and seeds class

#### mode gf, dup/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 7.5 | 4 | 11 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |
| Sisay | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 7.5 | 6 | 9 |

#### mode ia, dup/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 5 | 4 | 10 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 12 | 12 | 12 |
| RogThras | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 9.0 | 8 | 10 |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, dup/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 5 | 4 | 6 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |

#### mode ia, dup/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 12.5 | 10 | 15 |
| RogThras | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| Sisay | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 0 | 7 | 6 | 9 |

#### mode gf, single/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 5 | 5 | 6 |
| Kinnan | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 6 | 3 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 8 | 8 | 10 |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, single/fresh

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 6.0 | 4 | 8 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| RogThras | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, single/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 5 | 83% | 0 | 0 | 1 | 1 | 0 | 2 | 1 | 0 | 0 | 0 | 0 | 6 | 3 | 7 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| RogThras | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 6 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, single/seen

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 7.0 | 5 | 9 |
| Kinnan | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| RogThras | 6 | 2 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 7.5 | 5 | 10 |
| Sisay | 6 | 1 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

### By pairing

#### mode gf, BlueFarm+Kinnan

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, BlueFarm+Kinnan

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4.0 | 4 | 4 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, BlueFarm+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 5 | 5 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, BlueFarm+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 8.0 | 5 | 11 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, BlueFarm+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 4 | 1 | 25% | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 4 | 4 |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |

#### mode gf, Kinnan+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, Kinnan+RogThras

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 15 | 15 | 15 |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 8 | 8 | 8 |
| Sisay | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode gf, Kinnan+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 2 | 50% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 8.0 | 7 | 9 |

#### mode ia, Kinnan+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 12 | 12 | 12 |
| RogThras | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 9 | 9 | 9 |

#### mode gf, RogThras+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 6 |

#### mode ia, RogThras+Sisay

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| Kinnan | 0 | 0 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |
| RogThras | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 10 | 10 |
| Sisay | 4 | 1 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |

#### mode gf, single (all four decks)

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 8 | 67% | 0 | 0 | 1 | 1 | 2 | 3 | 1 | 0 | 0 | 0 | 0 | 5.5 | 3 | 7 |
| Kinnan | 12 | 1 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 |
| RogThras | 12 | 3 | 25% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 8 | 8 | 10 |
| Sisay | 12 | 0 | 0% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | - | - |

#### mode ia, single (all four decks)

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 12 | 4 | 33% | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 6.5 | 4 | 9 |
| Kinnan | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 9.0 | 9 | 9 |
| RogThras | 12 | 4 | 33% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 0 | 1 | 0 | 7.5 | 5 | 10 |
| Sisay | 12 | 2 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 9.0 | 9 | 9 |

## (b4) Cumulative results across valid data

Goldfish (gf): tr-r01g + tr-r02. Interactive (ia): tr-r01 + tr-r02. tr-r01's goldfish half is left out (interaction was not off). Computed by script from the `own_turns` lists in each round's `report.json`; the per-round medians below reproduce the reports. Medians are over few wins (the per-deck win counts are in the Wins column), so treat them as indicative, not as a measured speed. "Share of the mode's wins" is the deck's wins divided by all wins in that mode. Sisay results span the tp-b1 to tp-b2 rig change (decision cap 500 to 3000 a turn), see (a) and (g).

### Goldfish (gf): tr-r01g + tr-r02

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 48 | 27 | 56% | 0 | 0 | 2 | 6 | 5 | 10 | 3 | 0 | 0 | 0 | 1 | 6 | 3 | 11 | 56% (27 of 48) | 26 of 27 (96%) |
| Kinnan | 48 | 5 | 10% | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 1 | 0 | 0 | 0 | 7 | 6 | 8 | 10% (5 of 48) | 5 of 5 (100%) |
| RogThras | 48 | 10 | 21% | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 4 | 0 | 2 | 0 | 8 | 6 | 10 | 21% (10 of 48) | 10 of 10 (100%) |
| Sisay | 48 | 6 | 12% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 2 | 1 | 1 | 9 | 6 | 11 | 12% (6 of 48) | 5 of 6 (83%) |

### Interactive (ia): tr-r01 + tr-r02

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 48 | 15 | 31% | 0 | 0 | 1 | 2 | 3 | 2 | 1 | 3 | 2 | 1 | 0 | 6 | 3 | 10 | 32% (15 of 47) | 15 of 15 (100%) |
| Kinnan | 46 | 10 | 22% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 3 | 1 | 5 | 10.5 | 6 | 15 | 21% (10 of 47) | 5 of 10 (50%) |
| RogThras | 48 | 12 | 25% | 0 | 0 | 0 | 0 | 2 | 0 | 1 | 3 | 3 | 2 | 1 | 8.5 | 5 | 11 | 26% (12 of 47) | 11 of 12 (92%) |
| Sisay | 46 | 10 | 22% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 5 | 2 | 0 | 9 | 6 | 10 | 21% (10 of 47) | 10 of 10 (100%) |

### Wins / seats (median winning turn) by round

#### gf

| Deck | tr-r01g wins / seats (median) | tr-r02 wins / seats (median) |
|---|---|---|
| BlueFarm | 14 / 24 (6) | 13 / 24 (5) |
| Kinnan | 2 / 24 (7.5) | 3 / 24 (6) |
| RogThras | 5 / 24 (7) | 5 / 24 (8) |
| Sisay | 3 / 24 (10) | 3 / 24 (7) |

#### ia

| Deck | tr-r01 wins / seats (median) | tr-r02 wins / seats (median) |
|---|---|---|
| BlueFarm | 8 / 24 (6.5) | 7 / 24 (5) |
| Kinnan | 5 / 22 (11) | 5 / 24 (10) |
| RogThras | 5 / 24 (9) | 7 / 24 (8) |
| Sisay | 5 / 22 (9) | 5 / 24 (9) |


## (c) tr-r01 loss review by deck and mode

These are first-pass reviewer verdicts (Sonnet agents) on the 138 losing seats, one per seat. Only 4 verdicts are marked "demonstrated" under question 2. Only the four findings V1 to V4 (goldfish interaction, the single-step Finale plan, the Sisay loop that does not convert, the channel land label; see `FINDINGS.md`) have been verified by the overseer so far. Treat every other count here as unverified. Batch = deck and mode (gf = active goldfish, ia = interactive). Because of V1, the gf batches were not interaction-free.

### Category (what the reviewer says the loss came from)

| Batch | missed_win | failed_execution | development | mana_sequencing | mulligan | tutor_target | missed_disruption | protection | selection | self_inflicted | none | unresolved | total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm-gf | 0 | 1 | 3 | 1 | 0 | 1 | 0 | 3 | 0 | 1 | 4 | 0 | 14 |
| BlueFarm-ia | 0 | 4 | 3 | 0 | 1 | 1 | 1 | 1 | 0 | 2 | 2 | 1 | 16 |
| Kinnan-gf | 0 | 1 | 8 | 3 | 0 | 0 | 0 | 0 | 0 | 2 | 3 | 2 | 19 |
| Kinnan-ia | 0 | 1 | 2 | 0 | 2 | 0 | 5 | 3 | 2 | 0 | 1 | 1 | 17 |
| RogThras-gf | 1 | 1 | 6 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 16 |
| RogThras-ia | 0 | 0 | 4 | 0 | 1 | 0 | 7 | 0 | 1 | 2 | 4 | 0 | 19 |
| Sisay-gf | 1 | 5 | 5 | 4 | 2 | 2 | 0 | 0 | 0 | 0 | 1 | 0 | 20 |
| Sisay-ia | 0 | 5 | 3 | 0 | 0 | 1 | 2 | 0 | 4 | 0 | 1 | 1 | 17 |
| All batches (summed) | 2 | 18 | 34 | 9 | 7 | 5 | 15 | 7 | 7 | 7 | 22 | 5 | 138 |

### Question 1: could the player have attempted a win sooner?

| Batch | yes | no | uncertain | total |
|---|---|---|---|---|
| BlueFarm-gf | 6 | 8 | 0 | 14 |
| BlueFarm-ia | 4 | 9 | 3 | 16 |
| Kinnan-gf | 1 | 5 | 13 | 19 |
| Kinnan-ia | 4 | 12 | 1 | 17 |
| RogThras-gf | 1 | 13 | 2 | 16 |
| RogThras-ia | 0 | 14 | 5 | 19 |
| Sisay-gf | 7 | 12 | 1 | 20 |
| Sisay-ia | 5 | 7 | 5 | 17 |
| All batches (summed) | 28 | 80 | 30 | 138 |

### Question 2: would that attempt have succeeded? (n/a where question 1 is no)

| Batch | demonstrated | plausible | unsupported | n/a | total |
|---|---|---|---|---|---|
| BlueFarm-gf | 2 | 4 | 5 | 3 | 14 |
| BlueFarm-ia | 1 | 3 | 2 | 10 | 16 |
| Kinnan-gf | 0 | 7 | 2 | 10 | 19 |
| Kinnan-ia | 0 | 5 | 0 | 12 | 17 |
| RogThras-gf | 0 | 2 | 0 | 14 | 16 |
| RogThras-ia | 0 | 0 | 6 | 13 | 19 |
| Sisay-gf | 1 | 6 | 1 | 12 | 20 |
| Sisay-ia | 0 | 5 | 5 | 7 | 17 |
| All batches (summed) | 4 | 32 | 21 | 81 | 138 |

### Reviewer confidence

| Batch | high | medium | low | total |
|---|---|---|---|---|
| BlueFarm-gf | 2 | 7 | 5 | 14 |
| BlueFarm-ia | 4 | 6 | 6 | 16 |
| Kinnan-gf | 4 | 9 | 6 | 19 |
| Kinnan-ia | 4 | 5 | 8 | 17 |
| RogThras-gf | 0 | 6 | 10 | 16 |
| RogThras-ia | 2 | 8 | 9 | 19 |
| Sisay-gf | 3 | 11 | 6 | 20 |
| Sisay-ia | 0 | 9 | 8 | 17 |
| All batches (summed) | 19 | 61 | 58 | 138 |

## (c2) tr-r02 loss review by deck and mode

First-pass reviewer verdicts (Sonnet agents) on the 144 losing seats of tr-r02, one per seat, from `runs/tr-r02/verdicts/*.jsonl` (counted by script). Only the findings V5 to V9, the Sisay 500-decision rig cap, the goldfish leak after the guard, the channel-land scan and the Kinnan "plan done, no win" scan have been verified by the overseer (see `FINDINGS.md`). Treat every other count here as unverified. Batch = deck and mode (gf = active goldfish, ia = interactive). The tp-b1g guard is in this build, so the gf batches should be nearly interaction-free; 12 casts leaked through the guard in tr-r01g (F-050).

### Category (what the reviewer says the loss came from)

| Batch | missed_win | failed_execution | development | mana_sequencing | mulligan | tutor_target | missed_disruption | protection | selection | self_inflicted | none | unresolved | total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm-gf | 0 | 1 | 0 | 0 | 4 | 0 | 0 | 0 | 1 | 2 | 3 | 0 | 11 |
| BlueFarm-ia | 0 | 4 | 0 | 0 | 2 | 2 | 0 | 4 | 1 | 3 | 1 | 0 | 17 |
| Kinnan-gf | 1 | 7 | 5 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 21 |
| Kinnan-ia | 1 | 2 | 5 | 0 | 3 | 0 | 1 | 1 | 2 | 1 | 3 | 0 | 19 |
| RogThras-gf | 4 | 0 | 9 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 19 |
| RogThras-ia | 1 | 2 | 4 | 0 | 3 | 2 | 2 | 0 | 1 | 0 | 2 | 0 | 17 |
| Sisay-gf | 2 | 4 | 9 | 1 | 1 | 1 | 0 | 0 | 0 | 1 | 2 | 0 | 21 |
| Sisay-ia | 0 | 2 | 9 | 2 | 0 | 4 | 0 | 0 | 0 | 1 | 1 | 0 | 19 |
| All batches (summed) | 9 | 22 | 41 | 4 | 16 | 9 | 3 | 5 | 5 | 8 | 22 | 0 | 144 |

### Question 1: could the player have attempted a win sooner?

| Batch | yes | no | uncertain | total |
|---|---|---|---|---|
| BlueFarm-gf | 0 | 10 | 1 | 11 |
| BlueFarm-ia | 8 | 7 | 2 | 17 |
| Kinnan-gf | 9 | 10 | 2 | 21 |
| Kinnan-ia | 4 | 9 | 6 | 19 |
| RogThras-gf | 4 | 11 | 4 | 19 |
| RogThras-ia | 5 | 5 | 7 | 17 |
| Sisay-gf | 12 | 9 | 0 | 21 |
| Sisay-ia | 4 | 6 | 9 | 19 |
| All batches (summed) | 46 | 67 | 31 | 144 |

### Question 2: would that attempt have succeeded? (n/a where question 1 is no)

| Batch | demonstrated | plausible | unsupported | n/a | total |
|---|---|---|---|---|---|
| BlueFarm-gf | 0 | 1 | 10 | 0 | 11 |
| BlueFarm-ia | 0 | 8 | 2 | 7 | 17 |
| Kinnan-gf | 0 | 11 | 5 | 5 | 21 |
| Kinnan-ia | 0 | 6 | 4 | 9 | 19 |
| RogThras-gf | 0 | 6 | 4 | 9 | 19 |
| RogThras-ia | 0 | 6 | 6 | 5 | 17 |
| Sisay-gf | 0 | 12 | 0 | 9 | 21 |
| Sisay-ia | 0 | 9 | 4 | 6 | 19 |
| All batches (summed) | 0 | 59 | 35 | 50 | 144 |

### Reviewer confidence

| Batch | high | medium | low | total |
|---|---|---|---|---|
| BlueFarm-gf | 3 | 4 | 4 | 11 |
| BlueFarm-ia | 5 | 7 | 5 | 17 |
| Kinnan-gf | 0 | 15 | 6 | 21 |
| Kinnan-ia | 3 | 9 | 7 | 19 |
| RogThras-gf | 2 | 9 | 8 | 19 |
| RogThras-ia | 0 | 11 | 6 | 17 |
| Sisay-gf | 2 | 12 | 7 | 21 |
| Sisay-ia | 0 | 10 | 9 | 19 |
| All batches (summed) | 15 | 77 | 52 | 144 |

Seats rated "none": 22 of 144.

## (d) Games without a winner

Not counted as losses. From `runs/tr-r01/report.json`.

| Round | Cell | Game | Status | Termination reason | Game turns |
|---|---|---|---|---|---|
| tr-r01 | gf-seen-dup-Kinnan+RogThras | 20261218-075329-g01-edfe | failed | engine_stall | 34 |
| tr-r01 | ia-seen-dup-Kinnan+Sisay | 20261218-080107-g01-0940 | timeout | max_decisions | 35 |

tr-r01g: all 24 goldfish games had a winner; its 24 interactive games were not played (the report lists them as missing, not as games without a winner). tr-r02: none (48 of 48 games with a winner).

## (e) By specialist

tr-r01 reviewer verdicts by the "responsible" field (first-pass, unverified). The reviewer names the part it holds responsible, including for seats it rated "none".

| Responsible | gf | ia | total (summed) |
|---|---|---|---|
| card specialist | 5 | 2 | 7 |
| win planner | 13 | 0 | 13 |
| win | 8 | 12 | 20 |
| protect | 3 | 4 | 7 |
| disrupt | 0 | 8 | 8 |
| conserve | 0 | 11 | 11 |
| develop_mana | 18 | 2 | 20 |
| develop_cards | 7 | 12 | 19 |
| selector | 0 | 3 | 3 |
| mulligan | 4 | 5 | 9 |
| combat | 0 | 3 | 3 |
| general rules | 11 | 7 | 18 |
| All (summed) | 69 | 69 | 138 |

## (e2) tr-r02 by specialist

tr-r02 reviewer verdicts by the "responsible" field (first-pass, unverified). The reviewer names the part it holds responsible, including for seats it rated "none".

| Responsible | gf | ia | total (summed) |
|---|---|---|---|
| card specialist | 0 | 7 | 7 |
| win planner | 24 | 6 | 30 |
| win | 8 | 7 | 15 |
| protect | 0 | 7 | 7 |
| disrupt | 0 | 6 | 6 |
| conserve | 0 | 3 | 3 |
| develop_mana | 11 | 2 | 13 |
| develop_cards | 8 | 14 | 22 |
| selector | 1 | 3 | 4 |
| mulligan | 8 | 12 | 20 |
| combat | 4 | 1 | 5 |
| general rules | 8 | 4 | 12 |
| All (summed) | 72 | 72 | 144 |

## (g) Builds

| Tag | Commit | What it is | Played in |
|---|---|---|---|
| tp-b1 | `2b42c295` | Round-1 build. | tr-r01 |
| tp-b1g | `a304c9ed` | tp-b1 plus the goldfish guard (the reference counterspell and removal advisers must not act in goldfish mode). | tr-r01g |
| tp-b2 | `0019fc3f` | tp-b1g + the channel-land label fix + the Kinnan Finale execution and cleanup discard order fix + the Sisay loop-to-Mount-Doom executor + a rig change: bridge decisions per turn 500 to 3000 and per seat 3000 to 9000 (Sisay's loop was being cut off by the rig). | tr-r02 |
| tp-b3 | `9a657bb1` | tp-b2 + the lethal split attack (Kinnan sends attackers so that every killable opponent dies) + the Blue Farm Oracle and Consultation order under an opposing Teferi, Time Raveler. | not yet played |

The tag commits were read from the repository (`git rev-parse`); the tr-r01g and tr-r02 reports record `a304c9ed` and `0019fc3f` as their build heads.

## (h) Targets

Proposed by the overseer and approved by Joe on 18 Dec 2026: goldfish median winning turn — Blue Farm ≤5 (standing), Kinnan ≤5, RogThras ≤6, Sisay ≤6; 90% of wins by turn 10 for all four; share of goldfish wins — Blue Farm and Kinnan 20-35%, RogThras and Sisay 15-30%; share of interactive wins 20-30% each; measured cumulatively over at least four rounds.

Not approved yet, so none of this is a pass or fail mark. Blue Farm's goldfish target (median winning turn 5 or better, 90% of wins by turn 10) already stood from Joe's decisions of 18 Dec 2026 (`PROGRAMME.md`). For orientation only, the valid data so far (two rounds of each mode, medians over few wins, see (b4)):

| Deck | Goldfish median winning turn: proposed | now | Goldfish wins by turn 10: proposed 90% | now | Goldfish share of wins: proposed | now | Interactive share of wins: proposed 20-30% | now |
|---|---|---|---|---|---|---|---|---|
| BlueFarm | 5 or better (standing) | 6 | 90% | 96% | 20-35% | 56% | 20-30% | 32% |
| Kinnan | 5 or better | 7 | 90% | 100% | 20-35% | 10% | 20-30% | 21% |
| RogThras | 6 or better | 8 | 90% | 100% | 15-30% | 21% | 20-30% | 26% |
| Sisay | 6 or better | 9 | 90% | 83% | 15-30% | 12% | 20-30% | 21% |

Measured cumulatively over at least four rounds; two valid rounds exist for each mode so far (goldfish: tr-r01g, tr-r02; interactive: tr-r01, tr-r02).

## (f) LLM usage

not measured per round yet
