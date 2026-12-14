# P9: reproducible games

**Result:** with `[game] engine_seed = true`, a seed fixes the deal, the starting player and the engine's random events. In the test game, two runs played the same game decision for decision, also across benchmark levels (seeded B0 and B4). Over 10 seeded games, outcomes repeated in 59 of 60 pairs and full decision paths in about half. The rest diverge through orders that depend on random object ids (see below). In the
recorded test, every one of 1,513 decisions across the four seats matched (turn, step, game sequence
number, prompt, seat-visible board, legal options, chosen answer), as did the outcome. It took four
changes. Each was found by comparing two runs with `scripts/compare_games.py`.

| Step | Change | Result of two runs, seed 777 (`runs/...`) |
|---|---|---|
| 1 | seed XMage's `RandomUtil` per game (engine patch 0004) | different from the first decision: hands differ (`p9-seeded-a/b`) |
| 1b | the per-game spectator path also passes the seed (`TablesPanel`, not only `ObserverMageFrame`) | still different from the first decision (`p9s2-a/b`) |
| 2 | fix the turn order to the configured player order | identical except one seat from decision 91: a creature-type list in a different order (`p9s3-a/b`) |
| 3 | deterministic identity hash codes (`-XX:hashCode=3`) | **identical: 1,513 of 1,513 decisions, same outcome** (`p9h3-a/b`) |
| 4 | subtype sets in declaration order (engine patch 0006) | **seeded B0 and B4 identical, strict order: 1,513 of 1,513** (`p9o-b0s`, `p9o-b4`) |

## What each source of nondeterminism was

1. **Engine randomness.** Shuffles, the starting-player roll, coin flips and every other random game event
   use one generator per JVM (`mage.util.RandomUtil`). Patch 0004 seeds it at the start of each game
   (`GameImpl.start`, before commander placement and the opening shuffles) from the game's seed, which the lab
   already derives per game from `[sim] seed`. Agents never see the seed or the generator.
2. **Seat order.** Seats go to clients in the order they join the table (`Table.getNextAvailableSeat`). The
   four bridges join at the same moment from separate processes, so turn order is a race. A seeded game now
   also fixes the turn order to the configured player order (`MatchOptions.seatOrder`). Note for unseeded
   runs: `[sim] rotate_seats` changes the configured order, but in the original implementation the join race
   decides the actual turn order.
3. **Identity hash order.** Some choice lists come from `HashSet`s of enum constants (for example
   `SubType.getCreatureTypes()`, collected with `Collectors.toSet()`). Enums hash by identity, and HotSpot's
   default identity hash is a thread-local random number, so the iteration order changes from one JVM run to
   the next. When an agent picks an option by position, the game then changes. With
   `-XX:hashCode=3` (an experimental HotSpot flag: hash codes from a global counter), these orders repeat. The
   lab adds the flag to its JVMs whenever `engine_seed` is on. Measured cost: none (84.8–86.0 s active play
   with it against 86.0–86.2 s without, same game).

## Comparing across execution paths

The identity-hash fix makes the same execution path repeat exactly. Different paths hash objects in a
different order before the game starts: a persistent server has already loaded classes and served a
previous table. With step 3 alone, B4's game 1 matched seeded B0 except one creature-type list in another
order, and in the B3 smoke test the agent, which picks by position, chose a different creature type there.
Engine patch 0006 removes that source: `SubType`'s sets are built in declaration order, so the list is the
same in every JVM. After it, seeded B0 and B4 play the same game in strict comparison.

`compare_games.py` by default still treats an indexed choice list as the same when it offers the same
options and the same option was chosen, in any order, so a remaining hash-ordered list elsewhere shows up
only if it changes a decision. `--strict` also requires the order.

## Over many games: outcomes repeat, about half the games repeat decision for decision

The single test game above repeats exactly. Over the 10-game benchmark seeds (`--seed 2026`), the
results are:

| Comparison (10 seeded games each) | Same decisions, every seat | Same outcome (winner, turns, elimination order) |
|---|---|---|
| seeded B0 against a repeat of itself (`bench-b0s-rep-c1`) | 5/10 | 10/10 |
| B1 against seeded B0 | 6/10 | 10/10 |
| B2 against seeded B0 | 6/10 | 10/10 |
| B3 against seeded B0 | 5/10 | 10/10 |
| B4 against seeded B0 | 6/10 | 10/10 |
| B4 against seeded B0, a later pair of runs (`det-*`) | 5/10 | 9/10 |

So the optimised levels repeat the baseline as often as the baseline repeats itself: the remaining
differences are in the engine, not introduced by the optimisations. Every first difference found was
an order or a label that comes from XMage's object ids, which are `UUID.randomUUID()` and change every
run:

* a face-down card's label ("Unknown (78d5e9cb)" against "Unknown (83528bd3)");
* the order of targets on a stack object, or of information lines on a card;
* the server's message sequence number (`game_seq`), when a different order produced a different number
  of updates;
* the cards revealed by a "look at the top cards" effect, meaning the library order had changed earlier
  through an effect that orders cards by id.

When the agent then picks by position, the rest of the game takes a different path. It usually reaches
the same result: the outcome was the same in 59 of 60 pairs.

One attempt did not help and was reverted: a generator confined to the game's thread, in case
off-thread view builds drew from the shared generator. It still gave 5/10, so the game's random
sequence is not what diverges. Making object ids deterministic would need a seeded id source across about
45 call sites in the engine core and 19 card files. Cards are created when players join the table, on
network threads in join order, so the ids would have to be derived per player and card rather than drawn
from one sequence. It is left as future work.

**What this means in practice:** seeded games give matched deals, matched starting players and matched
random events for comparisons between agents or between execution paths, and usually the same result.
Exact decision-for-decision replay holds for about half the games and should not be relied on for every
game.

## Remaining caveats

* `RandomUtil` is one per JVM. A seeded game is reproducible only while its server runs one game at a time,
  which is how the lab runs (one server per worker, games in sequence). One server hosting several
  simultaneous tables would interleave their random draws.
* The identity-hash fix holds as long as the order in which objects are first hashed is repeatable. That is
  true for the enum sets above, created during class initialisation. Hash-ordered collections of objects
  first hashed on network or timer threads could still vary. None showed up in the test game; a longer
  batch of paired games is the check (P11 runs every benchmark level on seeded games and compares them).
* Object ids are `UUID.randomUUID()`. They never reach the agents' decisions (the bridge uses short ids
  and names), and the comparison masks them.
* Two games with the same seed are the same game only with the same decks, agents, agent versions and
  bridge settings.

## How to check it yourself (PowerShell, repository root)

```powershell
.venv\Scripts\python scripts\perf_bench.py --config configs\perf\b0-seeded.toml --games 1 --seed 777 --run-id seed-a --label seed-a
```

```powershell
.venv\Scripts\python scripts\perf_bench.py --config configs\perf\b0-seeded.toml --games 1 --seed 777 --run-id seed-b --label seed-b
```

```powershell
.venv\Scripts\python scripts\compare_games.py (Get-ChildItem runs\seed-a -Directory -Filter 2026*)[0].FullName (Get-ChildItem runs\seed-b -Directory -Filter 2026*)[0].FullName
```

It prints `IDENTICAL` and exits 0 when every decision matches (add `--strict` to also require choice lists in the same order).

## Uses

* Matched-seed comparisons between agents or agent versions: the same deals, the same starting player.
* Controlled comparisons between execution paths. Every benchmark level from B0s on plays the same games,
  so a level that changes behaviour shows up as a decision difference, not only as a speed difference.
* Exact replay of a game for debugging: rerun its seed (`game.json` records `engine_seed`).
