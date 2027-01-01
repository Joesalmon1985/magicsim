# The general pilot D against the six specialists and against XMage's own AI

State of 1 January 2027, late evening. Turns are game turns: every player's turn counts as one. At a table of four equal players each wins 25 %.

**In short**

- Against the six cEDH specialists, same deck and same deal: specialists 11 wins, D-11 9, of 18. Too few games to call either stronger. The planned comparison (576 games, round tr-p01) has not been played.
- Against XMage's AI at its lowest skill (1): D won 9 of 15 finished games; an equal player would win 3.8 (chance of 9 or more by luck: 0.4 %).
- Against XMage's AI at its highest skill (10): D won 0 of the 2 games decided. That says nothing yet; 22 games are still to be played.

## D-11 and the specialists

Each line is one deal, played twice: only the pilot of the named deck changes, the other three seats keep their pilots. "Held out" deals were not used for development.
The latest build, d-13, has not played against the specialists; these games are d-11's.

| Deck | Deals | Specialist won | D-11 won |
|---|---|---|---|
| Blue Farm | 3 | 2 | 2 |
| RogSi | 3 | 3 | 2 |
| Hashaton | 3 | 1 | 1 |
| Kinnan | 3 | 2 | 3 |
| Sisay | 3 | 1 | 1 |
| RogThras | 3 | 2 | 0 |
| **All** | **18** | **11** | **9** |

On the 12 held-out deals alone: specialists 7, D-11 6. The two differ on 4 deals: 3 only the specialist won, 1 only D-11.

| Deck | Deal | Specialist | D-11 |
|---|---|---|---|
| Blue Farm | development | [**won**, turn 27](games/specialists/bluefarm-tr-w01-126-specialist.md) | [**won**, turn 23](games/specialists/bluefarm-tr-w01d11-126-D-11.md) |
| Blue Farm | held out | [lost, turn 16](games/specialists/bluefarm-tr-w02-063-specialist.md) | [lost, turn 16](games/specialists/bluefarm-tr-w02n-063-D-11.md) |
| Blue Farm | held out | [**won**, turn 30](games/specialists/bluefarm-tr-w02n-199-specialist.md) | [**won**, turn 25](games/specialists/bluefarm-tr-w02n-199-D-11.md) |
| RogSi | development | [**won**, turn 9](games/specialists/rogsi-tr-w01r-005-specialist.md) | [**won**, turn 9](games/specialists/rogsi-tr-w01d11-005-D-11.md) |
| RogSi | held out | [**won**, turn 32](games/specialists/rogsi-tr-w02-074-specialist.md) | [lost, turn 28](games/specialists/rogsi-tr-w02n-074-D-11.md) |
| RogSi | held out | [**won**, turn 12](games/specialists/rogsi-tr-w02n-162-specialist.md) | [**won**, turn 12](games/specialists/rogsi-tr-w02n-162-D-11.md) |
| Hashaton | development | [lost, turn 32](games/specialists/hashaton-tr-w01-011-specialist.md) | [lost, turn 35](games/specialists/hashaton-tr-w01d11-011-D-11.md) |
| Hashaton | held out | [lost, turn 14](games/specialists/hashaton-tr-w02-041-specialist.md) | [lost, turn 35](games/specialists/hashaton-tr-w02n-041-D-11.md) |
| Hashaton | held out | [**won**, turn 13](games/specialists/hashaton-tr-w02n-306-specialist.md) | [**won**, turn 9](games/specialists/hashaton-tr-w02n-306-D-11.md) |
| Kinnan | development | [**won**, turn 27](games/specialists/kinnan-tr-w01-057-specialist.md) | [**won**, turn 23](games/specialists/kinnan-tr-w01d11-057-D-11.md) |
| Kinnan | held out | [**won**, turn 20](games/specialists/kinnan-tr-w02-084-specialist.md) | [**won**, turn 24](games/specialists/kinnan-tr-w02n-084-D-11.md) |
| Kinnan | held out | [lost, turn 20](games/specialists/kinnan-tr-w02n-251-specialist.md) | [**won**, turn 29](games/specialists/kinnan-tr-w02n-251-D-11.md) |
| Sisay | development | [stopped, turn 61](games/specialists/sisay-tr-w01-078-specialist.md) | [stopped, turn 61](games/specialists/sisay-tr-w01d11-078-D-11.md) |
| Sisay | held out | [lost, turn 18](games/specialists/sisay-tr-w02-141-specialist.md) | [lost, turn 18](games/specialists/sisay-tr-w02n-141-D-11.md) |
| Sisay | held out | [**won**, turn 23](games/specialists/sisay-tr-w02n-206-specialist.md) | [**won**, turn 27](games/specialists/sisay-tr-w02n-206-D-11.md) |
| RogThras | development | [**won**, turn 18](games/specialists/rogthras-tr-w01-030-specialist.md) | [lost, turn 20](games/specialists/rogthras-tr-w01d11-030-D-11.md) |
| RogThras | held out | [lost, turn 35](games/specialists/rogthras-tr-w02-069-specialist.md) | [lost, turn 34](games/specialists/rogthras-tr-w02n-069-D-11.md) |
| RogThras | held out | [**won**, turn 26](games/specialists/rogthras-tr-w02n-303-specialist.md) | [lost, turn 16](games/specialists/rogthras-tr-w02n-303-D-11.md) |

"Stopped": the game reached the limit of 60 turns without a winner.

### D with other decks at a table with a specialist

29 deals in which another deck was under test and at least one specialist sat opposite: D-11 won 6, the earlier pilot of that deck 2. In D-11's games a specialist won 20.

## D against XMage's own AI

Three seats are XMage's "Computer - mad", one is D. Six tables of four decks each that D was never developed on; D plays each of the four in turn. The build is a working state between d-11 and d-13 (commit c6012c61).

### Skill 1, the lowest

| Table | Bracket | D's deck | Result | Turn |
|---|---|---|---|---|
| t1-1 | B2 | Inspirit, Flagship Vessel | technical failure, not counted | - |
| t1-2 | B2 | Omarthis, Ghostfire Initiate | technical failure, not counted | - |
| t1-3 | B2 | Odric, Lunarch Marshal | [lost to Wolverine, Best There Is](games/xmage-ai/skill-1-t1-3.md) | 29 |
| t1-4 | B2 | Wolverine, Best There Is | cut off when the match was stopped, not counted | - |
| t2-1 | B3 | Gonti, Canny Acquisitor | [**won**](games/xmage-ai/skill-1-t2-1.md) | 40 |
| t2-2 | B3 | Iron Spider, Stark Upgrade | [lost to Omnath, Locus of Mana](games/xmage-ai/skill-1-t2-2.md) | 38 |
| t2-3 | B3 | Jaws, Relentless Predator | [**won**](games/xmage-ai/skill-1-t2-3.md) | 33 |
| t2-4 | B3 | Omnath, Locus of Mana | cut off when the match was stopped, not counted | - |
| t3-1 | B3 | Kratos, God of War | [lost to Anikthea, Hand of Erebos](games/xmage-ai/skill-1-t3-1.md) | 31 |
| t3-2 | B3 | Anikthea, Hand of Erebos | [**won**](games/xmage-ai/skill-1-t3-2.md) | 30 |
| t3-3 | B3 | Tinybones, Bauble Burglar | [lost to Anikthea, Hand of Erebos](games/xmage-ai/skill-1-t3-3.md) | 35 |
| t3-4 | B3 | Galadriel, Light of Valinor | cut off when the match was stopped, not counted | - |
| t4-1 | B4 | Bruse Tarl, Boorish Herder + Silas Renn, Seeker Adept | [lost to Braids, Conjurer Adept](games/xmage-ai/skill-1-t4-1.md) | 39 |
| t4-2 | B4 | Braids, Conjurer Adept | [**won**](games/xmage-ai/skill-1-t4-2.md) | 29 |
| t4-3 | B4 | Solphim, Mayhem Dominus | [**won**](games/xmage-ai/skill-1-t4-3.md) | 25 |
| t5-1 | B4 | Myrkul, Lord of Bones | technical failure, not counted | 40 |
| t5-2 | B4 | Umbris, Fear Manifest | [lost to Kwain, Itinerant Meddler](games/xmage-ai/skill-1-t5-2.md) | 45 |
| t5-3 | B4 | Kwain, Itinerant Meddler | [**won**](games/xmage-ai/skill-1-t5-3.md) | 35 |
| t6-1 | B5 | Kona, Rescue Beastie | [**won**](games/xmage-ai/skill-1-t6-1.md) | 28 |
| t6-2 | B5 | Estrid, the Masked | [**won**](games/xmage-ai/skill-1-t6-2.md) | 47 |
| t6-3 | B5 | Noctis, Prince of Lucis | [**won**](games/xmage-ai/skill-1-t6-3.md) | 38 |

### Skill 10, the highest the menu offers

| Table | Bracket | D's deck | Result | Turn |
|---|---|---|---|---|
| t1-1 | B2 | Inspirit, Flagship Vessel | [lost: D was out before XMage froze](games/xmage-ai/skill-10-t1-1.md) | 30 |
| t2-1 | B3 | Gonti, Canny Acquisitor | cut off when the match was stopped, not counted | - |
| t3-1 | B3 | Kratos, God of War | [lost to Tinybones, Bauble Burglar](games/xmage-ai/skill-10-t3-1.md) | 29 |
| t4-1 | B4 | Bruse Tarl, Boorish Herder + Silas Renn, Seeker Adept | cut off when the match was stopped, not counted | - |

Not yet played at skill 1: t4-4, t5-4, t6-4. At skill 10: every table and seat not listed. XMage's AI thinks against the clock, so a busy computer weakens it; at most three games ran at once.

## The wider picture

With all decks together, on deals held out from development, d-11 won 121 of 318 against 93 of 318 for the earlier pilots on the same deals: [BASELINE](../pool/BASELINE.md).

What comes next: [NEXT-STEPS](../NEXT-STEPS.md).

## Reading a game report

Each result links to a short turn-by-turn report: life, hand and board at the start of each turn, then what was played. In the match against XMage's AI, `Pilot` is D. In the others the file name says which deck to follow and which pilot played it.
