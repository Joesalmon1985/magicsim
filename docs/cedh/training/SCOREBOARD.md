# Training scoreboard

Cumulative. One section per measure; later rounds append rows to (a) and add their own sections after (b) to (e). Standing instructions: `PROGRAMME.md`. Findings: `FINDINGS.md`. Numbers are copied from `runs/<round>/report.md`, `report.json` and `verdicts/all.json`; nothing is estimated. A figure marked "(summed)" is a total of figures the report gives.

## (a) Rounds

| Round | Date | Build tag and commit | Seed (number) | Games with a winner | Games without a winner | Wall time | Games per hour | Notes |
|---|---|---|---|---|---|---|---|---|
| tr-r01 | 18 Dec 2026 | tp-b1, `2b42c295` (clean tree) | 1718 (1) | 46 | 2 | 2749.7 s | 62.84 | The goldfish half is not valid as a pure goldfish baseline: goldfish mode still lets the reference interaction advisers act (151 interaction casts in the 24 goldfish games against 134 in the 24 interactive games; overseer-verified, F-050 in `FINDINGS.md`). The goldfish half will be replayed. The interactive half stands as a round. The two games without a winner are in (d). |

Wall time is first game start to last game end, as the report gives it; it includes idle gaps if the round was run in several sittings.

## (b) tr-r01 results by deck and mode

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

## (d) Games without a winner

Not counted as losses. From `runs/tr-r01/report.json`.

| Round | Cell | Game | Status | Termination reason | Game turns |
|---|---|---|---|---|---|
| tr-r01 | gf-seen-dup-Kinnan+RogThras | 20261218-075329-g01-edfe | failed | engine_stall | 34 |
| tr-r01 | ia-seen-dup-Kinnan+Sisay | 20261218-080107-g01-0940 | timeout | max_decisions | 35 |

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

## (f) LLM usage

not measured per round yet
