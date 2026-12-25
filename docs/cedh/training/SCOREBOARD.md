# Training scoreboard

Cumulative. One section per measure; later rounds append rows to (a) and add their own sections after (b) to (e). Valid data only: goldfish speed uses tr-r01g and later rounds (tr-r01's goldfish half is invalid as a speed baseline, interaction was not off); interactive results use tr-r01 and later rounds. Standing instructions: `PROGRAMME.md`. Findings: `FINDINGS.md`. Numbers are copied from `runs/<round>/report.md`, `report.json` and `verdicts/all.json`; nothing is estimated. A figure marked "(summed)" is a total of figures the report gives.

## (a) Rounds

| Round | Date | Build tag and commit | Seed (number) | Games with a winner | Games without a winner | Wall time | Games per hour | Notes |
|---|---|---|---|---|---|---|---|---|
| tr-r01 | 18 Dec 2026 | tp-b1, `2b42c295` (clean tree) | 1718 (1) | 46 | 2 | 2749.7 s | 62.84 | The goldfish half is invalid as a speed baseline (interaction was not off): goldfish mode still lets the reference interaction advisers act (151 interaction casts in the 24 goldfish games against 134 in the 24 interactive games; overseer-verified, F-050 in `FINDINGS.md`). The goldfish half was replayed as tr-r01g, the valid round-1 goldfish baseline (b2). The interactive half stands as a round. The two games without a winner are in (d). |
| tr-r01g | 18 Dec 2026 | tp-b1g, `a304c9ed` (clean tree) | 1718 (1) | 24 | 0 | 1451.6 s | 59.52 | Goldfish replay of tr-r01's goldfish half: the same seeds, 24 goldfish games, all finished with a winner. The 24 interactive games were not replayed (the report counts them as missing, not as games without a winner). tp-b1g adds the goldfish guard. Valid round-1 goldfish baseline. 12 interaction casts still leaked through the guard in these 24 games (Endurance 7, Subtlety 4, Ertai Resurrected 1; F-050 in `FINDINGS.md`). |
| tr-r02 | 18 Dec 2026 | tp-b2, `0019fc3f` (clean tree) | 1719 (2) | 48 | 0 | 2630.4 s | 65.69 | 48 of 48 games finished. RIG CHANGE in tp-b2: the bridge decision cap was raised from 500 to 3000 decisions per turn and from 3000 to 9000 per seat, because the old cap was cutting Sisay's loop off mid-turn (tr-r01 g04-29ce, F-020). Sisay results before and after this change are not like for like. tp-b2 = tp-b1g + the channel-land label fix + the Kinnan Finale execution and cleanup discard order fix + the Sisay loop-to-Mount-Doom executor. |

| tr-r03 | 18 Dec 2026 | tp-b4, `a60eaff8` (clean tree) | 1720 (3) | 47 | 1 | 3153.8 s | 54.79 | 48 games played, 47 with a winner. The one game without a winner is an engine stall (g04-652e, gf-fresh-single), listed in (d); it was probably the same cause as the tr-r04 stall kills (a long turn cut off by the 5-minute stall watchdog; probable, not proven). tp-b4 = tp-b3 + the card-use bundle, the opening-hand keep rule, the defence of an own verified win, and the Sisay executor round-2 fixes (see (g)). Loss reviews cover BlueFarm and Kinnan only; the RogThras and Sisay losses of tr-r03 were deliberately NOT reviewed (build superseded, usage limit), see (c3). |
| tr-r04 | 18 Dec 2026 | tp-b5, `d932f705` (clean tree); four cells replayed on tp-b5r, `7636dee7` | 1721 (4) | 45 | 3 | 7431.4 s | 23.25 | The first run on tp-b5 finished 44 of 48 games; four cells (gf-fresh-single and three one-game dup cells, 9 games) were replayed on tp-b5r, identical pilot code plus a 20-minute stall watchdog (RIG CHANGE: 5 to 20 minutes without a new turn, after the watchdog killed four legitimate long loop and mass-attack turns). 45 of 48 games have a result. Three winning RogThras token attacks produced no result because declaring hundreds of attackers one at a time made the turn too long (two server exits, one watchdog kill); fixed in tp-b6 (F-113 in `FINDINGS.md`). The earlier 'stalls' in tr-r01 and tr-r03 were probably the same thing (probable, not proven). Wall time includes the replay and idle gaps. Loss reviews cover RogThras and Sisay only; the Blue Farm and Kinnan losses of tr-r04 were not reviewed (policy: review a deck only on a build that changed it). |
| tr-r05 | 18 Dec 2026 | tp-b6, `91adc253` (clean tree) | 1722 (5) | 48 | 0 | 3488.2 s | 49.54 | 48 of 48 finished. tp-b6 = tp-b5r + the lethal split with few prompts, the Kinnan executor round-3 fixes and the loosened keep rule. Loss reviews cover BlueFarm and Kinnan only. |
| tr-r06 | 18-19 Dec 2026 | tp-b7, `01d0f8c7` (clean tree) | 1723 (6) | 48 | 0 | 67282.1 s | 2.57 | 48 of 48 finished. The wall time is not a playing time: the loop stopped once on the account's weekly usage limit (18 Dec, mid round 6) and resumed on 19 Dec, so the idle gap is inside it (the report counts first game start to last game end). tp-b7 = tp-b6 + the RogThras lines round-4 fixes and the Sisay planner and executor round-4 fixes. Loss reviews cover RogThras goldfish only. |
| tr-r07 | 19 Dec 2026 | tp-b8, `f6232f24` (clean tree) | 1724 (7) | 48 | 0 | 2509.5 s | 68.86 | 48 of 48 finished. First play of tp-b8 (Blue Farm r5 bundle, RogThras every-turn planner, Kinnan development planner). Goldfish wins / 24 (median own turn): Blue Farm 11 (5), Kinnan 6 (5.5), RogThras 5 (9), Sisay 2 (7.5); interactive: Blue Farm 10, Kinnan 3, RogThras 6, Sisay 5. Run under brief v2 (Opus overseer). |
Wall time is first game start to last game end, as the report gives it; it includes idle gaps if the round was run in several sittings (tr-r04 and tr-r06 did).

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

## (b5) tr-r03 results by deck and mode

Copied by script from `runs/tr-r03/report.json` (build tp-b4, `a60eaff8`, seed 1720). 47 of 48 games finished with a winner. Win rate = wins / seats played in games that had a winner; "Share of the mode's wins" is the deck's wins over all wins in that mode; wins by turn 10 are by the winner's own turn. The breakdowns by table, seeds and pairing are in `runs/tr-r03/report.md`.

### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 23 | 12 | 52% | 0 | 0 | 1 | 2 | 1 | 5 | 0 | 3 | 0 | 0 | 0 | 6 | 3 | 8 | 52% (12 of 23) | 12 of 12 (100%) |
| Kinnan | 23 | 6 | 26% | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 1 | 1 | 0 | 7.5 | 6 | 10 | 26% (6 of 23) | 6 of 6 (100%) |
| RogThras | 23 | 1 | 4% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 7 | 7 | 7 | 4% (1 of 23) | 1 of 1 (100%) |
| Sisay | 23 | 4 | 17% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 2 | 0 | 0 | 0 | 7.5 | 5 | 8 | 17% (4 of 23) | 4 of 4 (100%) |

### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 10 | 42% | 0 | 0 | 0 | 1 | 3 | 2 | 2 | 0 | 1 | 0 | 1 | 6 | 4 | 11 | 42% (10 of 24) | 9 of 10 (90%) |
| Kinnan | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 7 | 5 | 7 | 12% (3 of 24) | 3 of 3 (100%) |
| RogThras | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 2 | 11 | 7 | 12 | 12% (3 of 24) | 1 of 3 (33%) |
| Sisay | 24 | 8 | 33% | 0 | 0 | 0 | 0 | 0 | 3 | 1 | 1 | 1 | 2 | 0 | 7.5 | 6 | 10 | 33% (8 of 24) | 8 of 8 (100%) |


## (b6) tr-r04 results by deck and mode

Copied by script from `runs/tr-r04/report.json` (build tp-b5 (four cells on tp-b5r), `d932f705`, seed 1721). 45 of 48 games finished with a winner. Win rate = wins / seats played in games that had a winner; "Share of the mode's wins" is the deck's wins over all wins in that mode; wins by turn 10 are by the winner's own turn. The breakdowns by table, seeds and pairing are in `runs/tr-r04/report.md`.

### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 23 | 12 | 52% | 0 | 0 | 0 | 4 | 3 | 4 | 1 | 0 | 0 | 0 | 0 | 5 | 4 | 7 | 52% (12 of 23) | 12 of 12 (100%) |
| Kinnan | 23 | 3 | 13% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 7 | 6 | 8 | 13% (3 of 23) | 3 of 3 (100%) |
| RogThras | 23 | 4 | 17% | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 | 0 | 6.5 | 6 | 7 | 17% (4 of 23) | 4 of 4 (100%) |
| Sisay | 23 | 4 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 1 | 0 | 0 | 7.5 | 6 | 9 | 17% (4 of 23) | 4 of 4 (100%) |

### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 22 | 5 | 23% | 0 | 0 | 0 | 1 | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 6 | 4 | 7 | 23% (5 of 22) | 5 of 5 (100%) |
| Kinnan | 22 | 8 | 36% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 4 | 1 | 10 | 7 | 12 | 36% (8 of 22) | 7 of 8 (88%) |
| RogThras | 20 | 3 | 15% | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 1 | 9 | 6 | 12 | 14% (3 of 22) | 2 of 3 (67%) |
| Sisay | 24 | 6 | 25% | 0 | 0 | 0 | 0 | 0 | 2 | 2 | 1 | 0 | 1 | 0 | 7 | 6 | 10 | 27% (6 of 22) | 6 of 6 (100%) |


## (b7) tr-r05 results by deck and mode

Copied by script from `runs/tr-r05/report.json` (build tp-b6, `91adc253`, seed 1722). 48 of 48 games finished with a winner. Win rate = wins / seats played in games that had a winner; "Share of the mode's wins" is the deck's wins over all wins in that mode; wins by turn 10 are by the winner's own turn. The breakdowns by table, seeds and pairing are in `runs/tr-r05/report.md`.

### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 13 | 54% | 0 | 0 | 0 | 3 | 2 | 7 | 1 | 0 | 0 | 0 | 0 | 6 | 4 | 7 | 54% (13 of 24) | 13 of 13 (100%) |
| Kinnan | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 8 | 7 | 9 | 12% (3 of 24) | 3 of 3 (100%) |
| RogThras | 24 | 2 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 | 8% (2 of 24) | 2 of 2 (100%) |
| Sisay | 24 | 6 | 25% | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 2 | 1 | 0 | 0 | 7.5 | 6 | 9 | 25% (6 of 24) | 6 of 6 (100%) |

### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 6 | 25% | 0 | 0 | 0 | 1 | 3 | 2 | 0 | 0 | 0 | 0 | 0 | 5 | 4 | 6 | 25% (6 of 24) | 6 of 6 (100%) |
| Kinnan | 24 | 4 | 17% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 1 | 0 | 8.5 | 7 | 10 | 17% (4 of 24) | 4 of 4 (100%) |
| RogThras | 24 | 7 | 29% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 1 | 2 | 9 | 7 | 12 | 29% (7 of 24) | 5 of 7 (71%) |
| Sisay | 24 | 7 | 29% | 0 | 0 | 0 | 0 | 0 | 4 | 2 | 0 | 1 | 0 | 0 | 6 | 6 | 9 | 29% (7 of 24) | 7 of 7 (100%) |


## (b8) tr-r06 results by deck and mode

Copied by script from `runs/tr-r06/report.json` (build tp-b7, `01d0f8c7`, seed 1723). 48 of 48 games finished with a winner. Win rate = wins / seats played in games that had a winner; "Share of the mode's wins" is the deck's wins over all wins in that mode; wins by turn 10 are by the winner's own turn. The breakdowns by table, seeds and pairing are in `runs/tr-r06/report.md`.

### mode gf

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 15 | 62% | 0 | 0 | 0 | 2 | 7 | 3 | 3 | 0 | 0 | 0 | 0 | 5 | 4 | 7 | 62% (15 of 24) | 15 of 15 (100%) |
| Kinnan | 24 | 4 | 17% | 0 | 0 | 0 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 | 7 | 6 | 8 | 17% (4 of 24) | 4 of 4 (100%) |
| RogThras | 24 | 2 | 8% | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 7.5 | 7 | 8 | 8% (2 of 24) | 2 of 2 (100%) |
| Sisay | 24 | 3 | 12% | 0 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 7 | 5 | 7 | 12% (3 of 24) | 3 of 3 (100%) |

### mode ia

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 24 | 7 | 29% | 0 | 0 | 0 | 1 | 3 | 1 | 1 | 0 | 0 | 1 | 0 | 5 | 4 | 10 | 29% (7 of 24) | 7 of 7 (100%) |
| Kinnan | 24 | 6 | 25% | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 1 | 0 | 2 | 0 | 7.5 | 5 | 10 | 25% (6 of 24) | 6 of 6 (100%) |
| RogThras | 24 | 6 | 25% | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 3 | 1 | 0 | 0 | 8 | 5 | 9 | 25% (6 of 24) | 6 of 6 (100%) |
| Sisay | 24 | 5 | 21% | 0 | 0 | 0 | 0 | 0 | 1 | 3 | 0 | 1 | 0 | 0 | 7 | 6 | 9 | 21% (5 of 24) | 5 of 5 (100%) |


## (b4) Cumulative results across valid data

Goldfish (gf): tr-r01g, tr-r02, tr-r03, tr-r04, tr-r05, tr-r06. Interactive (ia): tr-r01, tr-r02, tr-r03, tr-r04, tr-r05, tr-r06. tr-r01's goldfish half is left out (interaction was not off). **How the cumulative medians were computed:** the per-win own-turn lists (`own_turns`) of each deck in each round's `report.json` were pooled and the median taken over the pooled list, not by averaging the per-round medians; the per-round medians below reproduce the reports. Medians are over few wins (the Wins column), so treat them as indicative. "Share of the mode's wins" is the deck's wins divided by all wins in that mode. The rounds were played on different builds (tp-b1 to tp-b7), so the cumulative figures blend builds; Sisay results span the tp-b1 to tp-b2 rig change (decision cap 500 to 3000 a turn), see (a) and (g). Six valid rounds exist for each mode, so the approved four-round minimum is met.

### Goldfish (gf): tr-r01g + tr-r02 to tr-r06

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 142 | 79 | 56% | 0 | 0 | 3 | 17 | 18 | 29 | 8 | 3 | 0 | 0 | 1 | 6 | 3 | 11 | 56% (79 of 142) | 78 of 79 (99%) |
| Kinnan | 142 | 21 | 15% | 0 | 0 | 0 | 0 | 0 | 5 | 8 | 5 | 2 | 1 | 0 | 7 | 6 | 10 | 15% (21 of 142) | 21 of 21 (100%) |
| RogThras | 142 | 19 | 13% | 0 | 0 | 0 | 0 | 0 | 4 | 7 | 6 | 0 | 2 | 0 | 7 | 6 | 10 | 13% (19 of 142) | 19 of 19 (100%) |
| Sisay | 142 | 23 | 16% | 0 | 0 | 0 | 0 | 2 | 3 | 7 | 5 | 4 | 1 | 1 | 7 | 5 | 11 | 16% (23 of 142) | 22 of 23 (96%) |

### Interactive (ia): tr-r01 + tr-r02 to tr-r06

| Deck | Seats | Wins | Rate | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11+ | Median | Earliest | Latest | Share of the mode's wins | Wins by turn 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BlueFarm | 142 | 43 | 30% | 0 | 0 | 1 | 6 | 13 | 8 | 6 | 3 | 3 | 2 | 1 | 6 | 3 | 11 | 30% (43 of 141) | 42 of 43 (98%) |
| Kinnan | 140 | 31 | 22% | 0 | 0 | 0 | 0 | 2 | 2 | 5 | 4 | 4 | 8 | 6 | 9 | 5 | 15 | 22% (31 of 141) | 25 of 31 (81%) |
| RogThras | 140 | 31 | 22% | 0 | 0 | 0 | 0 | 3 | 1 | 4 | 8 | 6 | 3 | 6 | 8 | 5 | 12 | 22% (31 of 141) | 25 of 31 (81%) |
| Sisay | 142 | 36 | 25% | 0 | 0 | 0 | 0 | 0 | 11 | 9 | 3 | 8 | 5 | 0 | 7 | 6 | 10 | 26% (36 of 141) | 36 of 36 (100%) |

### Wins / seats (median winning turn) by round

#### gf

| Deck | tr-r01g wins / seats (median) | tr-r02 wins / seats (median) | tr-r03 wins / seats (median) | tr-r04 wins / seats (median) | tr-r05 wins / seats (median) | tr-r06 wins / seats (median) |
|---|---|---|---|---|---|---|
| BlueFarm | 14 / 24 (6) | 13 / 24 (5) | 12 / 23 (6) | 12 / 23 (5) | 13 / 24 (6) | 15 / 24 (5) |
| Kinnan | 2 / 24 (7.5) | 3 / 24 (6) | 6 / 23 (7.5) | 3 / 23 (7) | 3 / 24 (8) | 4 / 24 (7) |
| RogThras | 5 / 24 (7) | 5 / 24 (8) | 1 / 23 (7) | 4 / 23 (6.5) | 2 / 24 (7.5) | 2 / 24 (7.5) |
| Sisay | 3 / 24 (10) | 3 / 24 (7) | 4 / 23 (7.5) | 4 / 23 (7.5) | 6 / 24 (7.5) | 3 / 24 (7) |

#### ia

| Deck | tr-r01 wins / seats (median) | tr-r02 wins / seats (median) | tr-r03 wins / seats (median) | tr-r04 wins / seats (median) | tr-r05 wins / seats (median) | tr-r06 wins / seats (median) |
|---|---|---|---|---|---|---|
| BlueFarm | 8 / 24 (6.5) | 7 / 24 (5) | 10 / 24 (6) | 5 / 22 (6) | 6 / 24 (5) | 7 / 24 (5) |
| Kinnan | 5 / 22 (11) | 5 / 24 (10) | 3 / 24 (7) | 8 / 22 (10) | 4 / 24 (8.5) | 6 / 24 (7.5) |
| RogThras | 5 / 24 (9) | 7 / 24 (8) | 3 / 24 (11) | 3 / 20 (9) | 7 / 24 (9) | 6 / 24 (8) |
| Sisay | 5 / 22 (9) | 5 / 24 (9) | 8 / 24 (7.5) | 6 / 24 (7) | 7 / 24 (6) | 5 / 24 (7) |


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

## (c3) Loss-review coverage, tr-r03 to tr-r06

Counts of reviewed seats come from `runs/<round>/verdicts/*.jsonl`, losing seats from `runs/<round>/losses.json`. Reviews are first-pass Sonnet verdicts; the grouped findings are in `FINDINGS.md`. A deck is reviewed only on a build that changed it, so most rounds cover two decks.

| Round | Deck | Mode | Losing seats | Reviewed | Not reviewed |
|---|---|---|---|---|---|
| tr-r03 | BlueFarm | gf | 11 | 11 | 0 |
| tr-r03 | BlueFarm | ia | 14 | 14 | 0 |
| tr-r03 | Kinnan | gf | 17 | 17 | 0 |
| tr-r03 | Kinnan | ia | 21 | 21 | 0 |
| tr-r03 | RogThras | gf | 22 | 0 | 22 |
| tr-r03 | RogThras | ia | 21 | 0 | 21 |
| tr-r03 | Sisay | gf | 19 | 0 | 19 |
| tr-r03 | Sisay | ia | 16 | 0 | 16 |
| tr-r03 | all (summed) | both | 141 | 63 | 78 |
| tr-r04 | BlueFarm | gf | 11 | 0 | 11 |
| tr-r04 | BlueFarm | ia | 17 | 0 | 17 |
| tr-r04 | Kinnan | gf | 20 | 0 | 20 |
| tr-r04 | Kinnan | ia | 14 | 0 | 14 |
| tr-r04 | RogThras | gf | 19 | 19 | 0 |
| tr-r04 | RogThras | ia | 17 | 17 | 0 |
| tr-r04 | Sisay | gf | 19 | 19 | 0 |
| tr-r04 | Sisay | ia | 18 | 18 | 0 |
| tr-r04 | all (summed) | both | 135 | 73 | 62 |
| tr-r05 | BlueFarm | gf | 11 | 11 | 0 |
| tr-r05 | BlueFarm | ia | 18 | 18 | 0 |
| tr-r05 | Kinnan | gf | 21 | 21 | 0 |
| tr-r05 | Kinnan | ia | 20 | 20 | 0 |
| tr-r05 | RogThras | gf | 22 | 0 | 22 |
| tr-r05 | RogThras | ia | 17 | 0 | 17 |
| tr-r05 | Sisay | gf | 18 | 0 | 18 |
| tr-r05 | Sisay | ia | 17 | 0 | 17 |
| tr-r05 | all (summed) | both | 144 | 70 | 74 |
| tr-r06 | BlueFarm | gf | 9 | 0 | 9 |
| tr-r06 | BlueFarm | ia | 17 | 0 | 17 |
| tr-r06 | Kinnan | gf | 20 | 0 | 20 |
| tr-r06 | Kinnan | ia | 18 | 0 | 18 |
| tr-r06 | RogThras | gf | 22 | 22 | 0 |
| tr-r06 | RogThras | ia | 18 | 0 | 18 |
| tr-r06 | Sisay | gf | 21 | 0 | 21 |
| tr-r06 | Sisay | ia | 19 | 0 | 19 |
| tr-r06 | all (summed) | both | 144 | 22 | 122 |

tr-r03: the RogThras and Sisay losses were deliberately NOT reviewed (superseded build, usage limit). tr-r04: the Blue Farm and Kinnan losses were not reviewed (policy). tr-r05: verdicts exist for Blue Farm and Kinnan only; RogThras and Sisay were not reviewed. tr-r06: verdicts exist for RogThras goldfish only.

Reviewer category counts per round (first-pass, unverified):

| Round | Verdicts | Categories |
|---|---|---|
| tr-r03 | 63 | development 23, none 8, mulligan 7, selection 7, mana_sequencing 5, self_inflicted 4, failed_execution 4, tutor_target 3, protection 1, missed_win 1 |
| tr-r04 | 73 | development 18, mulligan 13, failed_execution 13, none 8, mana_sequencing 7, self_inflicted 5, selection 3, protection 3, missed_disruption 2, tutor_target 1 |
| tr-r05 | 70 | development 21, failed_execution 13, mulligan 11, none 10, tutor_target 6, self_inflicted 3, protection 2, missed_win 2, mana_sequencing 1, missed_disruption 1 |
| tr-r06 | 22 | development 7, tutor_target 6, none 4, mana_sequencing 3, failed_execution 1, mulligan 1 |

## (d) Games without a winner

Not counted as losses. From `runs/tr-r01/report.json`.

| Round | Cell | Game | Status | Termination reason | Game turns |
|---|---|---|---|---|---|
| tr-r01 | gf-seen-dup-Kinnan+RogThras | 20261218-075329-g01-edfe | failed | engine_stall | 34 |
| tr-r01 | ia-seen-dup-Kinnan+Sisay | 20261218-080107-g01-0940 | timeout | max_decisions | 35 |

tr-r01g: all 24 goldfish games had a winner; its 24 interactive games were not played (the report lists them as missing, not as games without a winner). tr-r02: none (48 of 48 games with a winner). tr-r03, tr-r04, tr-r05 and tr-r06 are in the table below (tr-r05 and tr-r06: none).

From `runs/tr-r03/report.json` and `runs/tr-r04/report.json`. The tr-r04 games are the three winning RogThras token attacks whose turn was too long (F-113 in `FINDINGS.md`): two server exits and one watchdog kill. The tr-r03 stall and the tr-r01 stalls were probably the same thing (probable, not proven).

| Round | Cell | Game | Status | Termination reason | Game turns |
|---|---|---|---|---|---|
| tr-r03 | gf-fresh-single | 20261218-105031-g04-652e | failed | engine_stall | 24 |
| tr-r04 | gf-fresh-single | 20261218-123650-g04-81f0 | failed | process_exited | 33 |
| tr-r04 | ia-seen-dup-BlueFarm+RogThras | 20261218-131506-g01-a34d | failed | engine_stall | 24 |
| tr-r04 | ia-fresh-dup-Kinnan+RogThras | 20261218-131512-g01-26f8 | failed | process_exited | 21 |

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
| tp-b3 | `9a657bb1` | tp-b2 + the lethal split attack (Kinnan sends attackers so that every killable opponent dies) + the Blue Farm Oracle and Consultation order under an opposing Teferi, Time Raveler. | not played on its own; inside tp-b4 (tr-r03) |
| tp-b4 | `a60eaff8` | tp-b3 + the card-use bundle (Rain of Filth only in a verified win, goldfish never evokes Endurance or Subtlety, channel lands kept, Pact of Negation needs a payable upkeep) + the opening-hand keep rule (strict version, chained mulligans) + a verified own win is defended with a held counter and counters keep their target + the Sisay executor round-2 fixes (colours, payment prompts, Cradle fetch, Derevi target, stall guard). | tr-r03 |
| tp-b5 | `d932f705` | tp-b4 + the goal-directed RogThras line table, loop executor, development planner and X-tutor payment + the Sisay development planner (power model, searched fetch plan, cast Sisay and use the search when payable). | tr-r04 (first run) |
| tp-b5r | `7636dee7` | tp-b5 + rig change: the stall watchdog 5 to 20 minutes without a new turn (it had killed four legitimate long turns in tr-r04). Pilot code identical to tp-b5. | tr-r04 (four cells replayed: gf-fresh-single and three one-game dup cells) |
| tp-b6 | `91adc253` | tp-b5r + the lethal split with few prompts (minimal declarations, one all-attack sweep, budget 40) + the Kinnan executor round-3 fixes (colour converters for Finale, first untap from other sources, no stolen Consultation, no free casts under Lavinia) + the keep rule loosened (no mulligan chains). | tr-r05 |
| tp-b7 | `01d0f8c7` | tp-b6 + the RogThras lines round-4 fixes (Oboro and Talon payment, Finale not a small tutor, opposing locks read, Gamble and land sequencing, Ragavan hard-cast, Remora upkeep) + the Sisay planner and executor round-4 fixes (one fetch function for activation and prompt, land drop first, Mount Doom's zone read, The One Ring protection, City of Brass life). | tr-r06 |
| tp-b8 | to be tagged (merged on cedh-agent-v1, last merge `ac78ee6`) | tp-b7 + the Blue Farm round-5 bundle (`dbbfba9`), the RogThras third pass (`6617107`: the planner holds a target line and emits a development step every turn; Zenith X, Squirrel engine readiness, Spellseeker targets) and the Kinnan round-5 fixes with a Kinnan development planner (`ac78ee6`: Tezzeret -X, harmless triggers, untap veto, Packbeast not a free source, bodies before Finale, Deafening Silence). | not yet played |

The tag commits were read from the repository (`git rev-parse`, `git log --merges`); the reports of tr-r01g to tr-r06 record the build heads in their manifests.

Rig changes: per-turn bridge decision cap 500 to 3000 and per-seat cap 3000 to 9000 (tp-b2); stall watchdog 5 to 20 minutes (tp-b5r), after it killed four legitimate long turns in tr-r04; the earlier 'stalls' of tr-r01 and tr-r03 were probably the same thing (probable, not proven). The loop also stopped once on the account's weekly usage limit (18 Dec, mid round 6; resumed 19 Dec).

## (h) Targets

Proposed by the overseer and approved by Joe on 18 Dec 2026: goldfish median winning turn — Blue Farm ≤5 (standing), Kinnan ≤5, RogThras ≤6, Sisay ≤6; 90% of wins by turn 10 for all four; share of goldfish wins — Blue Farm and Kinnan 20-35%, RogThras and Sisay 15-30%; share of interactive wins 20-30% each; measured cumulatively over at least four rounds.

The targets above were approved by Joe on 18 Dec 2026 (`PROGRAMME.md`) and are unchanged here. They are measured cumulatively over at least four rounds; six valid rounds now exist for each mode (goldfish: tr-r01g, tr-r02 to tr-r06; interactive: tr-r01, tr-r02 to tr-r06), so the figures below are the cumulative reading against them. Medians are over few wins and the rounds were played on different builds, see (b4).

| Deck | Goldfish median winning turn: target | now | Goldfish wins by turn 10: target 90% | now | Goldfish share of wins: target | now | Interactive share of wins: target 20-30% | now |
|---|---|---|---|---|---|---|---|---|
| BlueFarm | 5 or better (standing) | 6 (not met) | 90% | 99% (met) | 20-35% | 56% (79 of 142; not met) | 20-30% | 30% (43 of 141; not met) |
| Kinnan | 5 or better | 7 (not met) | 90% | 100% (met) | 20-35% | 15% (21 of 142; not met) | 20-30% | 22% (31 of 141; met) |
| RogThras | 6 or better | 7 (not met) | 90% | 100% (met) | 15-30% | 13% (19 of 142; not met) | 20-30% | 22% (31 of 141; met) |
| Sisay | 6 or better | 7 (not met) | 90% | 96% (met) | 15-30% | 16% (23 of 142; met) | 20-30% | 26% (36 of 141; met) |

## (f) LLM usage

not measured per round yet

## (i) Mixed rounds, 12 goldfish and 12 interactive games each

Rounds tr-r07 to tr-r11 are not entered in this file; their reports are under `runs/`. tr-r12 (goldfish only, 24 games, `53b531e`): winning
round median 4 (mean 3.83); wins Kinnan 8, Blue Farm 7, Sisay 5, RogThras 4.

Winning round is median (mean); wins are Blue Farm / Kinnan / RogThras / Sisay. Missed = certain missed wins as reported by the audit
(corrections in brackets). New deals are the fresh six of each mode; the other six repeat earlier deals, and a replay repeats all 24.

### Goldfish

| run | build | kind | wins | all 12 | fresh 6 | seen 6 | missed | broken promises |
|---|---|---|---|---|---|---|---|---|
| r13 | 53b531e | round | 1/7/2/2 | 4 (3.83) | 4 (3.83) | 4 (3.83) | 4 | 4 |
| r13b | ccb0104 | replay of r13 | 0/7/2/3 | 3.5 (3.5) | 3.5 (3.67) | 3.5 (3.33) | 0 | 1 |
| r14 | 77c287a | round | 4/5/0/3 | 3 (3.58) | 4 (4.17) | 3 (3.0) | 2 | 1 |
| r14c | 32b5407 | replay of r14 | 3/6/0/3 | 3 (3.5) | 3.5 (4.0) | 3 (3.0) | 0 | 1 |
| r15 | db002b8 | round | 3/6/1/2 | 3.5 (3.58) | 4 (3.67) | 3 (3.5) | 0 (reviews found 3) | 0 |
| r16 | 850a5c8 | round, six decks | see (i2) | 4 (3.75) | 3.5 (3.17) | 4 (4.33) | 1 (audit) | 0 |

### Interactive

| run | wins | all 12 | fresh 6 | seen 6 | missed | broken / stopped promises | attempts stopped | missed disruption |
|---|---|---|---|---|---|---|---|---|
| r13 | 1/3/0/8 | 5 (5.33) | 5.5 (5.5) | 4.5 (5.17) | 2 | 1 / 2 | 3 | 5 |
| r13b | 1/4/0/7 | 5.5 (5.75) | 5.5 (5.5) | 5.5 (6.0) | 2 | 3 / 2 | 3 | 5 |
| r14 | 3/3/3/3 | 5.5 (5.58) | 5 (5.17) | 6.5 (6.0) | 5 (upper bound) | 3 / 5 | 4 | 6 |
| r14c | 2/2/1/7 | 5 (5.42) | 5 (4.67) | 7 (6.17) | 3 | 1 / 4 | 3 | 4 |
| r15 (11 of 12 won) | 3/3/2/3 | 5 (4.82) | 5 (4.8) | 5 (4.83) | 6 (at most 1) | 4 / 3 | 1 | 4 |
| r16 (762fc89, six decks) | see (i2) | 7 (7.08) | 5 (5.83) | 8 (8.33) | 8 (audit; one checked) | 6 / 7 | 5 | 2 |

Distinct deals: r13, r14 and r15 are 72 games on 48 distinct deals; r13b and r14c add none.

### Winning round by deck, latest round (r15, wins only; small numbers)

| deck | goldfish: wins, median (mean) | interactive: wins, median (mean) |
|---|---|---|
| Blue Farm | 3, 3 (3.33) | 3, 6 (5.0) |
| Kinnan | 6, 3 (3.17) | 3, 5 (5.0) |
| RogThras | 1, 5 (5.0) | 2, 5 (5.0) |
| Sisay | 2, 4.5 (4.5) | 3, 4 (4.33) |

These are medians among the games that deck won in a four-seat pod, so they are not the measure behind the targets of (h). Per-deck
benchmarks on fixed deals: `goldfish_gate.py --benchmark` (not yet run for a baseline). Per-card casts, tutor picks and activations:
`runs/<round>/stats/cards.md`.

### (i2) Round 16, six decks: wins out of 8 seats, winning round median (mean)

Round 16 is the first complete six-deck round, so its win split is not in the four-deck columns above. Goldfish ran on 850a5c8 and interactive
games on 762fc89. Details: `ROUND-16.md`.

| deck | goldfish: wins, median (mean) | interactive: wins, median (mean) |
|---|---|---|
| Blue Farm | 4, 4 (4.25) | 2, 5.5 (5.5) |
| Kinnan | 1, 3 (3.0) | 4, 9.5 (9.75) |
| RogThras | 1, 4 (4.0) | 2, 9 (9.0) |
| Sisay | 2, 4.5 (4.5) | 0 |
| RogSi | 3, 2 (2.67) | 2, 2.5 (2.5) |
| Hashaton | 1, 4 (4.0) | 2, 6 (6.0) |

Interactive undone casts 24; goldfish 0.

Missed wins and promises of this round were counted again on 24 Dec; the tools changed, not the games. Old and new: `ROUND-16.md`.

Round 17 (`tr-r17`, all on f0cea1b), wins out of 8 seats, goldfish / interactive: Blue Farm 3 / 1, Kinnan 2 / 3, RogThras 2 / 0, Sisay 1 / 4,
RogSi 3 / 0, Hashaton 1 / 4. Winning round, median (mean): goldfish 4 (3.42), interactive 4 (4.67). Figures and findings: `ROUND-17.md`.

Round 18 (`tr-r18`, all on 363928f), wins out of 8 seats, goldfish / interactive: Blue Farm 0 / 0, Kinnan 2 / 3, RogThras 2 / 0, Sisay 2 / 2,
RogSi 3 / 2, Hashaton 3 / 5. Winning round, median (mean): goldfish 4 (3.75), interactive 4 (4.58). Figures and findings: `ROUND-18.md`.

Round 19 (`tr-r19`, all on b0806b5), 6 goldfish and 18 interactive games: wins out of 4 goldfish / 12 interactive seats: Blue Farm 0 / 2, Kinnan 2 / 5,
RogThras 0 / 1, Sisay 0 / 4, RogSi 1 / 3, Hashaton 3 / 3. Mean winning round: goldfish 3.83, interactive 4.61. Figures and findings: `ROUND-19.md`.

Round 20 (`tr-r20`, all on 75e7a77), 6 goldfish and 18 interactive games: wins out of 4 goldfish / 12 interactive seats: Blue Farm 0 / 3, Kinnan 1 / 2,
RogThras 0 / 3, Sisay 2 / 4, RogSi 0 / 3, Hashaton 3 / 3. Mean winning round: interactive 4.78. Figures and findings: `ROUND-20.md`.

### (i3) Scorecard by deck, interactive games (from round 16 on)

From `scripts/round_stats.py <round>` (`scripts/scorecard.py`); the rows to go to are in `runs/<round>/stats/summary.md`. These are counts: a deck has
8 or 12 seats a round, so one game moves every line. An answer counts as missed only when it was legal, payable and would have stopped an attempt
that won. What the log does not settle is "cannot tell". A certain missed win in a round with an attempt is counted as the attempt only.

Round 16 (`tr-r16`, pilots of 762fc89):

| | Blue Farm | Kinnan | RogThras | Sisay | RogSi | Hashaton |
|---|---|---|---|---|---|---|
| seats, interactive (goldfish) | 8 (8) | 8 (8) | 8 (8) | 8 (8) | 8 (8) | 8 (8) |
| goldfish win, mean round (wins) | 4.25 (4) | 3.0 (1) | 4.0 (1) | 4.5 (2) | 2.67 (3) | 4.0 (1) |
| first attempt, mean round (seats) | 6.25 (4) | 6.2 (5) | 8.5 (2) | 4.0 (1) | 5.0 (5) | 6.0 (4) |
| win, mean round (wins) | 5.5 (2) | 9.75 (4) | 9.0 (2) | - (0) | 2.5 (2) | 6.0 (2) |
| own attempts: finished / stopped / broken off | 5: 2 / 2 / 1 | 6: 4 / 2 / 0 | 3: 2 / 1 / 0 | 2: 0 / 2 / 0 | 9: 2 / 2 / 5 | 4: 2 / 2 / 0 |
| stopped ones: had a payable answer (used it) | 0 of 2 (0) | 1 of 2 (1) | 0 of 1 (0) | 0 of 2 (0) | 0 of 2 (0) | 0 of 2 (0) |
| attempts with protection in play, cast first or held up | 1 of 5 | 2 of 6 | 1 of 3 | 1 of 2 | 4 of 9 | 0 of 4 |
| protection payable, not cast | 0 | 0 | 0 | 0 | 0 | 1 |
| opponents' attempts met (that won) | 15 (4) | 11 (3) | 11 (5) | 14 (8) | 12 (5) | 14 (3) |
| held an answer that would stop it: used / missed | 2: 1 / 1 | 4: 3 / 1 | 1: 1 / 0 | 5: 4 / 1 | 0: 0 / 0 | 6: 4 / 2 |
| used, did not stop it / cannot tell / held, not payable | 1 / 0 / 0 | 0 / 0 / 0 | 0 / 1 / 2 | 0 / 0 / 1 | 0 / 0 / 1 | 0 / 0 / 1 |
| answers spent earlier (candidates) | 0 | 2 | 0 | 0 | 2 | 1 |
| undone casts | 0 | 6 | 1 | 1 | 10 | 6 |
| lost to its own Pact | 0 | 1 | 0 | 0 | 0 | 1 |
| certain missed wins, rounds without an attempt | 0 | 4 | 0 | 3 | 0 | 1 |

Baseline, round 15b (`tr-r15b`, four decks, 12 seats a deck):

| | Blue Farm | Kinnan | RogThras | Sisay |
|---|---|---|---|---|
| seats, interactive (goldfish) | 12 (12) | 12 (12) | 12 (12) | 12 (12) |
| goldfish win, mean round (wins) | 3.33 (3) | 3.29 (7) | - (0) | 4.5 (2) |
| first attempt, mean round (seats) | 4.67 (6) | 3.75 (4) | 5.6 (5) | 5.33 (3) |
| win, mean round (wins) | 5.0 (3) | 5.33 (3) | 6.0 (4) | 6.0 (2) |
| own attempts: finished / stopped / broken off | 6: 3 / 2 / 1 | 7: 3 / 3 / 1 | 6: 4 / 2 / 0 | 3: 2 / 0 / 1 |
| stopped ones: had a payable answer (used it) | 1 of 2 (0) | 0 of 3 (0) | 2 of 2 (0) | 0 of 0 (0) |
| attempts with protection in play, cast first or held up | 3 of 6 | 3 of 7 | 2 of 6 | 1 of 3 |
| protection payable, not cast | 1 | 0 | 0 | 1 |
| opponents' attempts met (that won) | 16 (9) | 15 (9) | 16 (8) | 19 (10) |
| held an answer that would stop it: used / missed | 2: 2 / 0 | 1: 1 / 0 | 2: 2 / 0 | 2: 2 / 0 |
| used, did not stop it / cannot tell / held, not payable | 0 / 1 / 1 | 1 / 1 / 0 | 0 / 0 / 0 | 2 / 3 / 2 |
| answers spent earlier (candidates) | 0 | 1 | 3 | 0 |
| undone casts | 1 | 0 | 2 | 2 |
| lost to its own Pact | 0 | 0 | 0 | 0 |
| certain missed wins, rounds without an attempt | 0 | 2 | 1 | 1 |

The five missed answers of round 16: Hashaton's Orim's Chant twice (ia-seen-02, ia-fresh-06), Sisay's Silence (ia-fresh-02), Kinnan's Endurance
(ia-seen-06), Blue Farm's Force of Will (ia-seen-01). Round 15b shows none, but the reviewers of that round judged two of its "cannot tell" rows as
missed (both Sisay: Force of Will in ia-fresh-03, Silence in ia-seen-06). The baseline is therefore not cleaner than round 16.

### (i4) What a seat had when it did nothing about an attempt (from round 16 on)

All attempts it met without using or missing an answer, then those that won ("all / won"). The nearest card counts; hands are judged at the rows in which
the seat was asked during the attempt. "Does not fit" includes cards that came too late (a Silence with nothing left to cast) and redirections.
"Removal only" is not judged. "Tapped out" means its untapped permanents would have paid. The cards and seats are listed in `summary.md`.

Round 18 (`tr-r18`), 41 attempts met by a seat that did nothing, 33 of them won:

| had | Blue Farm | Kinnan | RogThras | Sisay | RogSi | Hashaton | all |
|---|---|---|---|---|---|---|---|
| payable | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 1 / 0 |
| tapped out in its own turn | 1 / 1 | 0 | 1 / 0 | 3 / 2 | 0 | 0 | 5 / 3 |
| too few mana sources | 0 | 0 | 1 / 1 | 0 | 0 | 0 | 1 / 1 |
| removal only (not judged) | 1 / 1 | 0 | 1 / 1 | 3 / 3 | 0 | 0 | 5 / 5 |
| a card that does not fit | 3 / 3 | 1 / 1 | 2 / 2 | 0 | 3 / 2 | 2 / 1 | 11 / 9 |
| no such card | 2 / 2 | 5 / 4 | 3 / 3 | 1 / 1 | 5 / 4 | 2 / 1 | 18 / 15 |

Round 16 (`tr-r16`), 58 attempts met, 20 of them won:

| had | Blue Farm | Kinnan | RogThras | Sisay | RogSi | Hashaton | all |
|---|---|---|---|---|---|---|---|
| payable | 1 / 0 | 0 | 1 / 0 | 0 | 0 | 1 / 0 | 3 / 0 |
| payable, cannot tell | 2 / 0 | 0 | 1 / 1 | 0 | 0 | 1 / 0 | 4 / 1 |
| shut out by a shield | 0 | 0 | 1 / 1 | 0 | 0 | 1 / 1 | 2 / 2 |
| tapped out in its own turn | 0 | 1 / 0 | 1 / 1 | 3 / 1 | 1 / 1 | 0 | 6 / 3 |
| tapped out since | 0 | 1 / 0 | 0 | 0 | 0 | 0 | 1 / 0 |
| no moment for it | 0 | 0 | 1 / 0 | 0 | 1 / 1 | 0 | 2 / 1 |
| removal only (not judged) | 1 / 1 | 0 | 0 | 2 / 2 | 0 | 0 | 3 / 3 |
| a card that does not fit | 0 | 3 / 1 | 3 / 0 | 3 / 2 | 2 / 1 | 0 | 11 / 4 |
| no such card | 8 / 1 | 2 / 1 | 2 / 1 | 1 / 1 | 8 / 2 | 5 / 0 | 26 / 6 |

Round 15b (`tr-r15b`), 56 attempts met, 33 of them won:

| had | Blue Farm | Kinnan | RogThras | Sisay | all |
|---|---|---|---|---|---|
| payable | 1 / 0 | 0 | 0 | 0 | 1 / 0 |
| payable, cannot tell | 1 / 0 | 2 / 1 | 0 | 2 / 2 | 5 / 3 |
| tapped out in its own turn | 2 / 2 | 0 | 0 | 4 / 2 | 6 / 4 |
| tapped out since | 0 | 1 / 1 | 0 | 1 / 0 | 2 / 1 |
| free only at a price it could not pay | 0 | 0 | 0 | 2 / 0 | 2 / 0 |
| too few mana sources | 1 / 1 | 0 | 0 | 1 / 0 | 2 / 1 |
| removal only (not judged) | 4 / 3 | 3 / 2 | 1 / 0 | 2 / 2 | 10 / 7 |
| a card that does not fit | 4 / 3 | 4 / 2 | 2 / 0 | 2 / 1 | 12 / 6 |
| no such card | 1 / 0 | 3 / 2 | 11 / 8 | 1 / 1 | 16 / 11 |

