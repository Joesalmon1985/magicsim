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
* Object ids are `UUID.randomUUID()` (until engine patch 0013, below). They never reach the agents' decisions (the bridge uses short ids
  and names), and the comparison masks them.
* Two games with the same seed are the same game only with the same decks, agents, agent versions and
  bridge settings.

## Patch 0013: deterministic object ids (December 2026)

**Result:** with engine patch 0013 and a fixed Python string-hash seed, a seeded game replayed with the same build plays
the same game decision for decision, in strict order. Goldfish: 7 of 7 replayed pairs identical. Interactive: 6 of 6
with the pilots' wall-clock search cap off (`csi_decision_ms = 0`). With the default 400 ms cap it was 5 of 6: the cap
cut one search at a different point (see below). The engine was not the cause.

What still varied after P9, found by replaying training game `tr-r07-gf-fresh-dup-RogThras+Sisay` g01-77b9:

1. **A random pick from a hash-ordered set.** Gamble discarded a different card from the same hand (Delighted Halfling
   in one run, Magus of the Candelabra in the other). `CardsImpl.getRandom` collected the hand into a `HashSet` of card
   objects, which hash by identity, so the seeded index landed on a different card. The same pattern was in
   `PlayerImpl.seekCard` and `PutRandomCardFromLibraryIntoGraveyardEffect`.
2. **Random object ids.** Every `HashSet<UUID>`/`HashMap<UUID, ...>` (possible targets, the "Select a starting player"
   list, commanders in the command zone, Rograkh/Thrasios order) iterated in a different order each run.
3. **Identity-hashed sets of objects.** Agatha's Soul Cauldron granted abilities in a different order (turn 5 of the
   same game). The engine core builds many such sets: `Set<Ability> applicableAbilities` in `ContinuousEffects`, sets of
   cards to move, and so on.
4. **Unseeded shuffles.** "Put them on the bottom in a random order" used `Collections.shuffle` with its own unseeded
   generator.
5. **Python string hashing** (the pilots, not the engine). The payment specialist sorts the colours a cost still
   needs with a tie-break that follows a `set` of strings (`combo.py`, `PaymentSpecialist`). Python seeds string hashes per
   process, so a {B}{R} cost was paid Black-first in one run and Red-first in the other (turn 5). The engine state was
   identical up to that decision.

What the patch does (details in `patches/mage-bench/README.md`):

* `IdUtil.newId()` replaces `UUID.randomUUID()` for game objects. In a seeded match the ids come from per-thread streams
  derived from the seed. Each player's stream is keyed by player name, so the order the bridges join in does not matter.
  Each deck card gets its own child stream, and so do the game build and the game thread. Two kinds of id stay random,
  because otherwise the server's history would shift a game's ids. One is ids made inside static initialisers. The
  other is ids made while a mana-cost string is parsed into the JVM-wide cost cache. The first replays showed both: the
  first player to load "{1}{G}" drew two more ids than the next.
* Random picks use the collection's own order, and the "random order" library moves shuffle with the seeded generator.
* The engine core's sets and maps of game objects, every `Collectors.toSet()` in it, and three cards from the four lists
  keep insertion order (`LinkedHashSet`/`LinkedHashMap`).
* `scripts/train_round.py` sets `PYTHONHASHSEED=0` for its sims, unless the environment already sets it. Other entry
  points (`perf_bench.py`, `pod_round.py`, `lab sim`) need `$env:PYTHONHASHSEED = "0"` in the shell for exact replays.
* `scripts/compare_games.py` leaves out `observation.stop_reason` on each seat's **first** decision only. At game start
  the bridge records whether its wait for its step or the engine's first prompt came first. That is a race between
  processes, and it was the only difference left in the goldfish pairs.

Replays, same build (engine copy with 0001-0013), same agent code (`5fa8dd2`), same seed, two runs started 15 s apart
while a training round was also running on the machine (round ids `tr-r07det*`):

| Cell | Before (engine 0001-0012) | After (0001-0013) |
|---|---|---|
| `gf-fresh-dup-RogThras+Sisay` (the 77b9 game) | different from turn 1 (77b9 against `tr-r07det` g01-1295: Gamble) | identical, 3,876 decisions, strict (`tr-r07det4A/B`) |
| `gf-seen-single`, 6 games | 0/6 identical, default and strict (`tr-r07baseA/B`, run from a worktree on the live 0001-0012 engine): partner commanders listed in another order from the first decision, face-down labels ("Unknown (2c6cdb10)"); outcomes 5/6 the same | 6/6 identical, strict (`tr-r07det5A/B`) |
| `ia-seen-single`, 6 games | not run | 5/6 identical, strict (`tr-r07det6A/B`); g01 differs from turn 3 (the wall-clock cap, below) |
| `ia-seen-single`, 6 games, `csi_decision_ms = 0` in `csi-001.toml` and `csi-001-basic.toml` | not run | 6/6 identical, strict (`tr-r07det7A/B`) |
| P9 benchmark, seeded B0 against a repeat | 5/10 | not rerun |

Without `PYTHONHASHSEED` the 77b9 game ran identically through turn 5, with the engine's id streams equal for 197,829
ids, and then diverged on the colour tie described above (`tr-r07det3A/B`).

**What remains non-deterministic**

* **The pilots' wall-clock cap.** `csi_decision_ms = 400` cuts a decision's next-turn searches after 400 ms of wall time
  (`agents/csi/planner.py`). Under load a search is cut at a different node. Interactive g01: Kinnan's main-phase choice
  differed from an identical observation (1,259 ms against 416 ms latency): Transmute Artifact in one run, Rhystic Study
  in the other. With `csi_decision_ms = 0` (node budgets only, slower decisions) the same cell replayed 6 of 6, so set it for exact
  replays of interactive games.
  Goldfish games did not hit the cap in these runs.
* Cards outside the four `cedh-pod-v1` lists are not changed. Nineteen card files still call `UUID.randomUUID()`, five call
  `Collections.shuffle` without the seeded generator, and many build identity-hashed sets. Engine-core hash sets of
  other element types, and fields copied with `new HashSet<>(other)`, were left alone.
* Class initialisers deeper than 32 frames above an id would draw seeded ids. Other lazy JVM-wide caches that create
  objects could shift ids in the first game on a server. Neither showed up in the id traces of the 77b9 replays
  (`-Dxmage.ids.trace`). Same-path replays (the same cell, the same server history) are covered. Comparisons across
  execution paths (a fresh server against a reused one) were not retested.
* Game event ids, and game, table and match ids, stay random. None of them orders anything a player sees.
* The same seed played twice in one server JVM gives both games the same object ids. The lab plays games one after
  another on a server, so the ids never coexist. A server hosting two tables with the same seed at once would need
  this revisited.
* As before: `RandomUtil` is one per JVM, so one game at a time per server.

**Cost.** Each seeded id costs a bounded stack check (to recognise class initialisers): about 10 microseconds in a
micro-benchmark run while the machine was busy. One 27-turn goldfish game drew about 200,000 seeded ids, so roughly 2 s of server time per game.
Game durations in the replays above were not controlled: other runs and an engine test suite shared the machine.

**Effect on recorded seeds.** Deals and opening hands do not change: all 24 seats of the 6 `gf-seen-single` games had
the same first hand on 0001-0012 and on 0001-0013. Later decisions can change, because choice and target lists now come
out in a different (fixed) order. Games recorded before the patch are therefore not a before/after reference for games
played after it. Rebaseline any seed you compare across the change.

**Deploying to `upstream/mage-bench`.** Do this only while nothing runs on the live engine. The rebuild replaces the
jars under `%USERPROFILE%\.m2` that every lab JVM loads. Merge the branch, then from the repository root run
`powershell -ExecutionPolicy Bypass -File scripts\setup.ps1`. It applies 0013 on top of the applied 0001-0012 and
rebuilds the patched modules and the card sets. Check it with
`git -C upstream\mage-bench apply --reverse --check patches\mage-bench\0013-deterministic-object-ids.patch`, which exits
0 once the patch is applied, then replay one cell twice and compare with `--strict`. To undo it, run
`git -C upstream\mage-bench apply -R` with the same patch, then rebuild the same modules: `mvn -o -DskipTests -pl
Mage,Mage.Common,Mage.Server,Mage.Client,Mage.Client.Bridge,Mage.Client.Observer install`, then `-pl Mage.Sets install`.

## Exact-replay mode: no wall clock in game decisions (December 2026)

After 0013 was deployed, round 7 seed 1724 was replayed twice from the main checkout (`tr-r07live0013A/B`,
`PYTHONHASHSEED=0`). Of 7 games, 4 were identical. All three divergences came from pilot limits measured in wall time.
None came from the engine or the bridge.

| Game | Where it first differed | Cause |
|---|---|---|
| `gf-seen-single` g01 | seat 1 (Kinnan) #765, turn 6: `p69` (tap Basalt Monolith, dig on) against `p140` (cast Valley Floodcaller) | Kinnan's draw-the-deck stops after `kinnan_dig_seconds` (100 s) of the turn. Run A stopped one decision later than run B ("100 s" against "101 s"; both had 4 draws, 47 cards left) |
| `gf-seen-single` g02 | seat 3 (BlueFarm) #76, turn 3: Command Tower against Badlands. The other seats' `board[1].battlefield[0]` difference at #75/#92 is this land, seen one decision later | the csi planner's `csi_decision_ms = 400` cut the next-turn search. In run A (977 ms) the `progress` recommendation is missing, while run B (513 ms) has "progress: land Badlands (+2.5)" |
| `gf-seen-single` g03 | seat 2 (BlueFarm) #173, turn 6: Marsh Flats against Starting Town (`game_seq` 1144 in both runs). The other seats' `game_seq` differences come after it | the same `csi_decision_ms` cut. Run A has the progress recommendation "Marsh Flats -> Badlands (+21.5)" and run B (437 ms) does not |

The battlefield-order difference in g02 is therefore a consequence, not an engine order source: the two runs played
different lands.

**The fix** (`commander_lab/replay_mode.py`). With `COMMANDER_LAB_DETERMINISTIC=1` set:
* the planner's wall-time cut (`Valuer.late`) is off, and only the node budget `csi_decision_nodes` cuts a decision's
  searches;
* Kinnan's dig stops after `kinnan_dig_interactions` (default 300) of this turn's interactions instead of
  `kinnan_dig_seconds`;
* the X = 100 build stops after `kinnan_turn_interactions` (default 540) instead of `kinnan_turn_seconds`.

Interactions are counted as the interaction budget already counts them (`cushion.budget_left`: the seat's decision
counter since its first decision of the turn). `scripts/train_round.py` and `scripts/accept_gate.py` set the variable
for their sims (`COMMANDER_LAB_DETERMINISTIC=0` in the environment restores wall time for a round). Live and human play
keep the wall-time limits. The runner's stall watchdog counts too in this mode (below, "Stall watchdog").

**Stall watchdog in exact-replay mode** (`runner.StallWatch`, migration step M0, December 2026). The watchdog used to
fail a game after `stall_minutes` (20 in the round configs) of wall time without a new turn, in every mode, so a slow
but legitimate turn (a Kinnan dig, a Mount Doom kill under machine load) failed or not depending on the machine. With
`COMMANDER_LAB_DETERMINISTIC=1`:
* the game fails as `engine_stall` when one seat has made `[game] stall_decisions_per_turn` decisions (default 12000)
  since the turn count last advanced. A Mount Doom kill is about 1,800 decisions; the round configs cap a seat's turn at
  `bridge_max_interactions_per_turn = 6000` and a seat's game at `max_decisions_per_seat = 20000`, so only a runaway
  reaches the count;
* the wall-time check stays only as a last-resort safety net for an engine hang, which makes no decisions:
  `[game] stall_minutes_deterministic` (default 120) without a new turn, never less than `stall_minutes`.

The engine event records which check fired (`stall_watchdog`, `kind` = `decisions` or `wall_time`). Live and human play
keep `stall_minutes`. `max_runtime_minutes` (60 in the round configs) is still wall time in both modes; it now binds
before the 120-minute safety net, so a round game slower than an hour is still cut by the clock.

Calibration: 100 s was 92 interactions in `tr-r07live0013` g01, turn 6 (4 draws at 23 interactions, two Tithe taxes per
draw). In `tr-r07det10` g01, turn 5, 301 interactions took 195 s (no tax). Under the count, Kinnan digs further in a
round game than in live play, and stays well inside the 20-minute watchdog. Lower `kinnan_dig_interactions` if round
games should match live play more closely.

Other wall-clock reads in `commander_lab` only time and log, or run the runner and bridge watchdogs and the waits
(latency fields, `staple` timing stats, `seat` timing, `runner` stall and deadline checks). None of them chooses an
action.

Replays of round 7, seed 1724, `--size 48`, both runs of a pair at once, strict compare:

| Cell | Wall-time limits (`tr-r07live0013A/B`, main checkout) | `COMMANDER_LAB_DETERMINISTIC=1` (`tr-r07det10*A/B`, `wip/engine-determinism`) |
|---|---|---|
| `gf-fresh-dup-RogThras+Sisay` | identical | identical (Sisay2 wins, 31 turns) |
| `gf-seen-single`, 6 games | 3/6 identical (g01, g02, g03 differ as above) | 6/6 identical |

Cost: in `gf-seen-single` the median pilot decision took 8 ms with the flag and 11 ms without it. The 95th percentile
was 747-832 ms with the flag and 856-968 ms without it. The slowest decision took 13.5-19.2 s with the flag and 9.0-11.0
s without it. Kinnan's longer dig made g01 the longest game, at 605-1,172 s. The machine load was not controlled.
Games played with the flag are not a reference for games played without it: g02 and g03 changed winners (BlueFarm on
turn 23 against Kinnan on turn 25; Sisay on turn 28 against BlueFarm on turn 27).

## Patch 0014: one random stream per seat (December 2026)

**Result:** each player now has their own seeded generator for everything that concerns their own cards. When one
seat's decision changes, the other seats' shuffles and draws stay the same. They change only when the game itself
changes for them, through an opponent's card or the game ending at another time. Same seed and same build still replay
exactly: 5 of 5 replayed goldfish pairs were identical in strict order.

**Why.** The acceptance gate (`scripts/accept_gate.py`) replays the same 12 goldfish games on two builds. Before 0014
all randomness came from one game-wide stream (`RandomUtil`, patch 0004). If one seat drew one more random number,
every later shuffle at the table moved. This happened, for example, when Kinnan fetched Tropical Island instead of
Island, or took a mulligan. The other decks then played different games, although none of their own decisions had got
worse, and most of the differences in the last gate were this kind of drift.

**What is per seat now** (engine patch 0014, in seeded games only):

| Randomness | Stream |
|---|---|
| Library shuffles: opening, mulligans, fetches, tutors, every `shuffleLibrary` (`Library.shuffle`) | the library owner's |
| Smoothed London mulligan's random draws (`SmoothedLondonMulligan`; the lab's games use the plain London mulligan, which only shuffles) | the mulliganing player's |
| "Put them on the top/bottom in a random order" (`PlayerImpl.putCardsOnTop/BottomOfLibrary` without a chosen order) | the owner of the cards (else the acting player's) |
| A random card from a set of cards (`Cards.getRandom`: random discard, "at random" from a hand or library) | the player who owns every card in it; a random discard (`PlayerImpl.discard` at random) uses the discarding player's |
| Seek (`PlayerImpl.seekCard`), "put a random card from your library into your graveyard" | the player's |
| Coin flips and die rolls (`PlayerImpl.flipCoinResult`, `rollDieResult`) | the flipping or rolling player's |
| Random modes ("choose one at random", `Modes`), random targets (`TargetImpl` random choice), "attacks a random opponent", Alchemy's draft from a spellbook | the controller's or the choosing player's |

**Seeds.** Each player's seed is a SplitMix64 mix of the game seed and a stable seat key
(`RandomUtil.playerSeed`). The key is the player's index in the configured seat order (`MatchOptions.seatOrder`, by
name, as patch 0004 already fixes it). A player missing from that list gets a key from their name instead. So the streams do
not depend on the order the bridges join in. With `rotate_seats` the seat order rotates per game, so a deck's stream
follows its seat, not the deck. The game's own stream keeps the game seed, as before.

**Still on the game's stream:** the "who chooses the starting player" roll (`GameImpl.pickChoosingPlayer`), the
match's player shuffle (`MatchImpl`), the AI target pruning (`TargetOptimization`, server AI players only),
`ChoiceImpl.setRandomChoice` (not called in the engine core), `MoveCounterTargetsEffect`'s random counter type, a random
pick from cards with different owners, booster, draft, planechase and Momir code (not used in Commander games), and
card code that calls `RandomUtil` itself. 67 card files in `Mage.Sets` do. None is in the four `cedh-pod-v1`
lists. Those cards still shuffle with the owner's stream, because a shuffle always goes through `Library.shuffle`. A
random pick through `Cards.getRandom` uses the owner's stream too. The five card files that call `Collections.shuffle`
without the seeded generator are unchanged since 0013. `Session`'s random strings draw on the game stream, but only at
login, before a game seeds it.

**Unchanged:** the per-player generators live in a JVM-wide map, like the game stream. A draw made in a game copy (a
simulation) advances the same stream as before. Unseeded games, and so all XMage unit tests, clear the map and use the
game stream exactly as before. As before, a server runs one game at a time.

**Switches and diagnostics.** `-Dxmage.random.perPlayer=false` turns the per-player streams off. Every player then
shares the game stream again, which gives the 0013 deals. `-Dxmage.random.trace=<file>` appends one `seat` line per
player at game start, then one line per shuffle (owner, size, resulting card-id order) and one per draw from the top of
a library (owner, card name). Pass either through `[perf] jvm_flags`. `scripts/compare_seat_streams.py A B` compares
two traces seat by seat: how many shuffles and draws match before the first difference. Its `--names` option reads the
player names from another trace, for traces made with `perPlayer=false`, which have no `seat` lines.

**Evidence.** Engine copy with 0001-0014 (`mage-bench-det`, the lab at `wip/seat-rng`), `gf-seen-single` game 1
(sim seed 1716, game seed 40155333, seats BlueFarm, Kinnan, RogThras, Sisay), `PYTHONHASHSEED=0`,
`COMMANDER_LAB_DETERMINISTIC=1`. The forced change is a copy of `csi-001-goldfish.toml` for BlueFarm only, with
`csi_mull_free = 0`, so BlueFarm takes the free mulligan on its first decision (in the base game it keeps). Run
folders `runs/tr-seatrng-*`, traces and configs in `runs/tr-seatrng/`.

| Runs | Change | Result |
|---|---|---|
| A, B | none (0014) | `compare_games --strict`: **IDENTICAL**, 280 of 280 decisions (BlueFarm wins, turn 11). Traces identical for all four seats |
| R1, R2 | none (0014), all three `gf-seen-single` games (game seeds 40155333, 415447270, 743623164) | `--strict`: **IDENTICAL**, 3 of 3 games (280, 221 and 298 decisions) |
| F, F2 | none (both with BlueFarm's free mulligan) | `--strict`: **IDENTICAL**, 6,630 of 6,630 decisions (Sisay wins, turn 30). Traces identical: 24, 34, 30 and 26 events |
| A, F | BlueFarm takes the free mulligan (0014) | BlueFarm differs from its first decision. **Kinnan, RogThras, Sisay: every shuffle and draw identical** over the whole of A (28, 20 and 10 events; F goes on to turn 30). Their own choices (non-pass decisions, choices by card name) stay the same until an opponent acts differently. Kinnan's first different decision is on turn 2: in A, BlueFarm's Intuition makes Kinnan pick a card for BlueFarm. RogThras (14 of 14) and Sisay (6 of 6) match over all of A |
| F, H | BlueFarm also mulligans to six in H (0014) | Kinnan identical over 30 events and Sisay over 14 (all of H: BlueFarm wins on turn 19). RogThras matches 23 of 26 events and its own choices until turn 4. There, in H, it casts Borne Upon a Wind in a position that differs from F's, and the spell draws a card. That is an interaction, not the random stream |
| D, G | the same forced mulligan, `-Dxmage.random.perPlayer=false` (the shared stream of 0013) | the drift that 0014 removes. Opening hands still match, because all opening shuffles come before the mulligans. Then **each other seat's next shuffle differs**: Kinnan's mulligan shuffle (event 17), RogThras's and Sisay's (event 11). Kinnan put a different card on the bottom on turn 1 (Legolas's Quick Reflexes against Colossal Skyturtle), because its six-card hand was a different one |

So with 0014, a changed decision in one seat leaves the other seats' library order and draws alone. Their games can
still change through real interaction: an opponent's spell that targets them or asks them to choose, the pilots
reading a different board, or a different game length. In the gate, a difference in a seat whose own decisions did
not change now points to that interaction, not to random drift.

**Tests.** `SeatRandomTest` (4 tests): another player's shuffles, coin flips and die rolls, and draws from the game
stream do not change a player's shuffles, random discard pick or coin flip. A shuffle follows the owner's seeded
Fisher-Yates walk. Seat seeds are distinct from each other and from the game seed. An unseeded game uses the game
generator. `TestPlayer`'s copies of the coin and die implementations use the player's generator, as `PlayerImpl`
does. Run with the existing tests: 157 tests (`SeatRandomTest`, `DeterministicIdsTest`, mulligan, shuffle, random,
discard, coin, dice, library, Gamble and seek tests), no failures.

**Effect on recorded seeds.** Deals change: every seat's opening hand now comes from its own stream (A against D:
different hands from the same seed). Rebaseline every seed compared across this patch. Games played with 0014 are
not a reference for games played before it. The two builds compared in a gate must both run 0014.

**Deploying.** As for 0013: only while nothing runs on the live engine. Merge the branch, then run
`powershell -ExecutionPolicy Bypass -File scripts\setup.ps1`. 0014 changes `Mage` and `Mage.Tests` only (no card
sets), so the rebuild of the patched modules is enough. To check it, run
`git -C upstream\mage-bench apply --reverse --check patches\mage-bench\0014-per-seat-random-streams.patch` (exit 0),
then replay one cell twice with `--strict`.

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
