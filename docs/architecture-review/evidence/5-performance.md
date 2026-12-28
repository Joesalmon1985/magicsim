# 5. Where the time goes

Build: `v11-reference` (dbbcc737). Sample: 24 of round 24's 384 seats, four per deck, drawn with `random.Random(11)`; 2,448 decisions replayed plainly for times, then once more under cProfile for shares (four processes at once). Tool: `tools/profile_pilots.py`. The profiler exaggerates small functions called often.

## A whole game (all 96 games of round 24, field `perf`)

| | seconds per game |
|---|---|
| Play, wall clock | 149 |
| Start of the table | 8 |
| The four pilots together | **111** |
| Records | 1.2 |
| Building requests, checks, loop guard | 0.7 |

Pilots mostly think one after another, so they fill about three quarters of a game. XMage, the bridge and waiting share the rest, about 40 seconds. If pilots cost nothing, a game would last about 40 to 50 seconds: rounds could be about three times faster and no more without work on the engine. The 10x and 100x of the brief are possible for the pilot only.

## A decision

| | |
|---|---|
| median | 13.6 ms |
| 90% under | 128 ms |
| 99% under | 3.3 s |
| slowest | 39 s |
| share of all time in the slowest 1% | **51%** |
| in the slowest 5% | **80%** |

| Deck | seconds per game and seat |
|---|---|
| RogSi | 61.6 |
| Blue Farm | 15.5 |
| Kinnan | 5.0 |
| Sisay | 4.1 |
| RogThras | 3.0 |
| Hashaton | 1.9 |

Four seats per deck: the order is telling, the figures are rough.

## Inside the pilot (share of time, functions include what they call)

| | |
|---|---|
| Search for a win this turn (`planner.search_win`) | **71%**, called 117,284 times: 48 searches for each decision |
| applying one play in the model (`model.apply`) | 43%, 4.4 million calls: 1,800 for each decision |
| paying (`model.pay`, `turbo.pay`) | about 28%, 10.9 million calls |
| value of a position, asked by comparing searches (`planner.value`) | 63% (contains searches) |
| 42 advisers proposing and vetoing (`evaluate`) | 44% (contains searches) |
| building the context before any advice | 43% (contains searches: "what would each search target win?") |

These overlap; they do not add up.

## What follows

1. The time is not spent on many cards or many rules but on **the same win search asked again and again** with a slightly changed position, by parts that do not know of each other. One search per decision whose visited positions are kept would remove most of it.
2. A few very long searches hold half the time. A limit in counted positions, with the best plan so far, caps them; the old code cannot cut them safely because some callers read "nothing found" as "there is nothing".
3. `apply` and `pay` cost about 60 to 100 microseconds each in plain Python with copying. Small frozen states with cached hashes, payment solved once per set of sources, and no name folding (5 million calls) should give several times. A compiled core is a later step, and only if the search is still the limit then.
4. During a committed plan nothing needs to be searched while the board is as foreseen.
5. The target of the design (a tenth of the pilots' time) needs points 1 and 2 only. A hundredth would need 3 and 4 as well and is not promised.
