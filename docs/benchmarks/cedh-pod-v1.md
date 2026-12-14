# Benchmark `cedh-pod-v1`: CCA-001 against GCA-001

Four tournament-winning cEDH lists ([decks/benchmark/cedh-pod-v1/](../../decks/benchmark/cedh-pod-v1/README.md), exact
lists, no substitutions), played in the genuine XMage rules engine in simulation mode (B7 settings, four concurrent
games, engine seeded). **No LLM request was made by any run below** (each report line counts them: all zero).

* **CCA-001**, the Competitive Commander Agent ([docs/agents/competitive-v1.md](../agents/competitive-v1.md)), is the
  deck-aware pilot.
* **GCA-001**, the frozen Generalist (`configs/agents/generalist-v1-play.toml`, GCA-001 code with a catalogue covering
  these decks), is the baseline.

**Headline (honest).**
* CCA-001 makes Blue Farm a real combo deck. It wins 55% of its seats in an all-CCA pod, 10 of those 11 wins through
  the Thassa's Oracle lines, against 21% for GCA-001 piloting the same deck.
* The other three decks are not yet piloted better than the generalist.
  * Kinnan, Sisay and RogThras win mostly through combat.
  * Their combination lines are documented and assembled but not executed.
  * Head to head against GCA-001, CCA-001 seats won 10 of 23 decided games and GCA-001 seats 13.
* Against two upgraded-precon decks (mixed power), CCA-001's Blue Farm and Kinnan won 1 game of 8.
* After this cycle's engine fixes (patch 0008), **no CCA-001 seat caused a failed game**. The only failures left are:
  * GCA-001 piloting RogThras into 500 Squirrel tokens (the frozen generalist has no token bound);
  * one harness start-up failure.

Run ids: `cedh4-*` (final CCA-001, commit daf6778; patches 0001-0008) for every CCA-001 experiment. The GCA-001-only pod
is `cedh3-gca`: GCA-001 is frozen and identical in both runs, and the engine was the same. Seed 2026 throughout.
Machine-generated tables: [results-cedh4.md](results-cedh4.md), [results-cedh3.md](results-cedh3.md).

## Results

### 1. cEDH pod: four seats of one agent (20 games each)

| Deck | CCA-001 wins (`cedh4-cca`) | How | GCA-001 wins (`cedh3-gca`) |
|---|---|---|---|
| Blue Farm (Kraum + Tymna) | **11 / 20 (55%)** | Oracle + Consultation 6, Oracle + Tainted Pact 4, combat 1 | 4 / 19 (21%) |
| Kinnan | 4 / 20 (20%) | combat 4 | 6 / 19 (32%) |
| Sisay | 3 / 20 (15%) | combat 3 | 2 / 19 (11%) |
| RogThras (Rograkh + Thrasios) | 1 / 20 (5%) | combat 1 | 6 / 19 (32%) |
| **Games without a winner** | 1 draw, 0 failures | | 1 engine stall (GCA RogThras, 499 Squirrels), 1 start-up failure (bridge not ready after 240 s; no game directory, so 19 recorded) |

Median game length to a win:
* CCA-001: 27 player-turns (about 7 rounds);
* GCA-001: 35 (about 9 rounds).

CCA-001 line telemetry (`cedh4-cca`):
* Blue Farm had a line ready in 12 games and started it in all 12; the median first start was round 6.
* Kinnan and RogThras reached "ready" in 3 and 2 games but have no executable line (see weaknesses).
* Counterspells cast: 25-37 per deck over 20 games.
* Mulligans: RogThras 41 in 20 games, which looks too strict.

### 2. Head to head (mixed-a + mixed-b, 24 games)

Each deck is played 12 times by each agent, at a table of two CCA-001 and two GCA-001 seats.

| Deck | CCA-001 wins | GCA-001 wins |
|---|---|---|
| Blue Farm | **5 / 12** (Oracle + Consultation 3, combat 2) | 3 / 12 |
| Sisay | 3 / 12 | **7 / 12** |
| Kinnan | 1 / 12 | 2 / 12 |
| RogThras | 1 / 12 | 1 / 12 |
| **Total** | **10** | **13** |

Failures: 1 engine stall (mixed-a game 1, GCA-001 RogThras, 502 Squirrels). The same seed stalled the same way in
cedh3. 0 LLM requests.

### 3. Goldfish: CCA-001 against three inert seats (5 games per deck)

Turns count every seat's turn, so rounds ≈ turns / 4.

| Deck | Pilot wins | Turns to the pilot's wins | How |
|---|---|---|---|
| Blue Farm | 5 / 5 | 37, 53, 54, 71, 80 | Oracle + Tainted Pact 2 recorded as such, combat 3 (see note) |
| Sisay | 4 / 5 | 45, 46, 54, 67 | combat |
| Kinnan | 3 / 5 | 48, 53, 63 | combat; Kinnan + Basalt loops ran (Thrasios draws) but no line wins |
| RogThras | 2 / 5 | 60, 63 | combat |

The other goldfish games ended when the inert seats outlasted the pilot by decking or life loss. 0 failures.

Note: full-recording replays of the same seeds (run `diag-bf2`) show both kinds of win. Game 4 is Oracle + Tainted Pact
on round 10. Others are genuine combat wins after about 15-20 rounds, with Ad Nauseam and tutors cast but no Oracle line
assembled. The pilots mostly fail to assemble their combinations even when unopposed.

**Goldfish speed is the clearest gap to real cEDH.**
* Blue Farm's fastest win took about 9 rounds, where a human pilot's goldfish wins in turns 3-5.
* The agent tutors for pieces and lands correctly, but it develops slowly.
* The fast-mana and Ad Nauseam lines are not executed yet.

### 4. Mixed power: Blue Farm + Kinnan (CCA-001) against Pantlaza + Éowyn (GCA-001), 8 games

| Deck | Wins |
|---|---|
| Pantlaza, Sun-Favored (GCA-001) | 5 |
| Éowyn (GCA-001) | 2 |
| Blue Farm (CCA-001) | 1 (Oracle + Tainted Pact) |
| Kinnan (CCA-001) | 0 |

Why, from a full-recording diagnosis (`diag-mp`):
* The precons deploy large creature boards; the cEDH decks run few blockers and kill each other's engines.
  For example, Blue Farm bounced Kinnan with Chain of Vapor: legitimate free-for-all play.
* The run before the final fix (cedh3, 0/8) also showed Blue Farm casting Demonic Consultation as a "board wipe" and
  exiling its own library. The generalist's sweeper specialist scored it 70.7. CCA-001's hold on win-now pieces is now
  decisive, with a replay test (commit daf6778).

### 5. Ablations (one cEDH specialist switched off on the CCA-001 seats; mixed-a + mixed-b, 8 games each)

Not run. The ablation runs were stopped part-way at Joe's request (2026-12-14) to move to a watch-one-game-and-fix
loop. The configs and runner remain (`--ablations`); no ablation numbers are reported.

### 6. Failures and stalls, counted

| Run | Games | Failed | Cause |
|---|---|---|---|
| `cedh2-*` (old engine and agent, discovery run; stopped during goldfish RogThras) | 84 | 15 + 1 killed | 12 engine stalls, 2 decision-limit timeouts, 1 process exit; details below |
| `cedh3-*` (patch 0008 complete; agent d40f6e6) | 91 (+1 not started) | 2 + 1 | both stalls: GCA-001 RogThras with 499-502 Squirrels; 1 bridge start-up failure |
| `chk3-*` (goldfish check after the fixes) | 12 | 0 | |
| `cedh4-*` (final; excluding the stopped ablations) | 72 | 1 (+1 draw) | the stall: GCA-001 RogThras Squirrels in mixed-a game 1 (same seed as cedh3) |

What the cedh2 failures were, and what fixed them (each confirmed from a `jstack` dump of the stalled game thread or a
full-recording replay):

| Symptom | Cause | Fix |
|---|---|---|
| Stall: game thread in `ManaOptions.subtractCostAddMana` / `addManaVariation` | the available-mana estimate (run for every game view) grew without bound on boards with many multi-colour sources, triggered mana and repeatable filters | patch 0008: at most 256 variations, 48 simulated mana events and 32 filter repeats per calculation; the trigger check is hoisted. XMage mana, untap and Kinnan tests: 211 run, 0 failures |
| Stall: 500 Squirrel tokens (CCA-001 RogThras) | the agent stacked about ten Squirrel Girl activations, each "create X, X = Squirrels" | CCA-001 never stacks a second activation of a token ability and stops making tokens at 40 creatures |
| Stall: 500 Squirrel tokens (GCA-001 RogThras) | the same doubling by the frozen generalist | not fixed (GCA-001 is frozen); still the only stall in cedh3 and cedh4 |
| Timeout at the decision limit (Kinnan goldfish) | Hullbreaker Horror's "choose up to one" trigger answered Cancel and re-asked about 500 times a turn | CCA-001 never cancels a mode prompt |
| Pilot died to its own lands (Kinnan goldfish) | Basalt Monolith untaps stacked and paid from Ancient Tomb, Mana Confluence and City of Brass | the loop taps first, untaps only with floating mana and waits for the pending untap |
| Tainted Pact stopped early (Blue Farm goldfish) | "Put Pact of Negation into your hand?" matched the Pact of Negation payment rule | the Tainted Pact rule runs first |
| Blue Farm decked itself (mixed power) | Demonic Consultation scored as a board wipe by a generic specialist | decisive hold on win-now pieces; replay test |

Zero LLM requests in every run; each runner summary records `"llm_requests": 0`.

## Combo Lab

* **Decision level** (`tests/test_competitive.py`, 38 tests, all passing). Each catalogued executable line is driven
  through its steps:
  * Oracle + Consultation and Oracle + Tainted Pact, including the response timing and the card name;
  * the Kinnan + Basalt loop bounded for Thrasios;
  * Breach-line holds;
  * X tutors respecting the announced X;
  * fetches matching land types;
  * the regressions above, one of them a replay of a recorded engine decision.
* **Engine level**: Blue Farm's Oracle lines won 10 pod games, 3 head-to-head games, 1 mixed-power game and at least 2
  goldfish games in the real engine. The other decks' lines are catalogued
  ([combination-catalogue](../cedh/combination-catalogue.md)), but as of cedh4 none was executed to a win in the engine.

Representative timelines, from full-recording smoke runs (an earlier agent build; the same lines):
* [Blue Farm wins with Thassa's Oracle + Demonic Consultation on round 4](../cedh/timelines/cca-smoke2-g01-bluefarm-oracle.md)
* [A long Kinnan game won through combat](../cedh/timelines/cca-smoke2-g02-kinnan.md)

## Known weaknesses (strategic)

1. **Only Blue Farm executes its combination lines.**
   * Kinnan: the Basalt loop runs (26-72 loop steps per experiment) but only for Thrasios draws; there is no executable
     win from it (Finale of Devastation, a Walking Ballista-style outlet).
   * Sisay and RogThras: the lines are assembled (Sisay "ready" in 7 of 20 pod games) but have no scripted steps.
2. **Slow development.** Goldfish wins take 9-20 rounds. Fast-mana sequencing is generic, Ad Nauseam is only a draw spell, and the Breach lines are not
   executed.
3. **Mulligans too strict for RogThras** (41 in 20 pod games), and generally aggressive (`mulligan_aggression = 4.0`).
4. **Heavy counterspell spending**: 25-47 counters per experiment. The stack specialist may counter mid-value spells.
5. **Plan thrashing**: RogThras switches between Squirrel Girl lines and Witness/Snap/Cradle. No hysteresis yet.
6. **Weak against creature decks** (mixed power 1/8): the cEDH decks have few blockers, and the agent does not race or
   prioritise defence.
7. **Head to head, CCA-001 Sisay (3/12) underperforms GCA-001 Sisay (7/12).** CCA-001's holds (counterspells, combo
   pieces) make the deck play less on board; there is no Sisay line to compensate.

## Engine and scalability limitations

* Patch 0008 makes the available-mana estimate an approximation on very large boards:
  * past 256 variations, the rarest colour mixes may be missing;
  * past 48 simulated mana events, extra triggered mana is not counted;
  * past 32 repeats, filters are not simulated further.
  Paying costs is unaffected; only what the engine lists as playable may be conservative.
* XMage itself stays slow on boards of hundreds of tokens: every game view copies every permanent and every action
  re-applies continuous effects. Only GCA-001 still builds such boards.
* One harness start-up failure (a bridge not ready after 240 s) in about 200 games.

## Next cycle (prioritised)

1. Executable Kinnan win: Basalt/Grim + Kinnan into Finale of Devastation or an outlet. The loop machinery exists.
2. Scripted Sisay and RogThras lines: Sisay's Derevi + Emiel engines (Bloom Tender, Cradle, Selvala) and Marvin + Ioreth; RogThras'
   Squirrel Girl + Earthcraft with a bounded token count and an outlet.
3. Breach and Hullbreaker lines for Blue Farm and Kinnan (documented, not executed).
4. Mulligan tuning per deck, and plan hysteresis (keep a line unless another is two stages closer).
5. Counterspell economy: counter only win attempts, engines and lethal threats; measure the effect with the `stack`
   ablation.
6. Faster goldfish: sequence fast mana before tutors; then measure against a target of round 5.
7. Bound GCA-001's token doubling only if a GCA-002 is created (GCA-001 stays frozen); otherwise keep counting those
   stalls as baseline failures.
8. The full matrix: every deck × agent × seat, 50+ games each, once the lines above exist.


## How to reproduce

From the repository root, in PowerShell. Engine patches 0001-0008 must be applied (`scripts\setup.ps1`).

The whole benchmark (pods, head to head, goldfish, mixed power), then the report:

```powershell
.venv\Scripts\python scripts\run_cedh_benchmark.py --prefix cedh4
```

The same plus the ten specialist ablation runs:

```powershell
.venv\Scripts\python scripts\run_cedh_benchmark.py --prefix cedh4 --ablations
```

One experiment, for example the CCA-001 pod:

```powershell
.venv\Scripts\python scripts\run_cedh_benchmark.py --prefix cedh3 --only cca
```

Any config directly:

```powershell
.\lab.cmd sim --config configs\cedh\cedh-pod-v1.toml --games 20 --seed 2026 --run-id my-run
```

Summarise any runs:

```powershell
.venv\Scripts\python scripts\cedh_report.py runs\cedh4-cca runs\cedh3-gca
```

Decision-level Combo Lab and unit tests:

```powershell
.venv\Scripts\python -m pytest -q tests\test_competitive.py
```

Engine tests for the patches:

```powershell
cd upstream\mage-bench; mvn -B -pl Mage.Tests test "-Dtest=DeadpoolTradingCardTest,ManaOptionsTest,ManaOptionsLimitTest" "-Dsurefire.failIfNoSpecifiedTests=false"
```

## Method

* Same seed (2026) and seat rotation for every experiment, so the CCA-001 and GCA-001 pods are dealt the same games.
  Their play diverges from the first different decision.
* **Head to head:** `cedh-mixed-a` seats CCA-001 on Blue Farm and Sisay and GCA-001 on Kinnan and RogThras;
  `cedh-mixed-b` swaps the pilots. Together, each deck is played equally often by each agent, against a mixed table.
* **Goldfish:** CCA-001 on one deck against three inert seats that never cast, attack or block. This measures how fast
  and how reliably a pilot assembles and executes its win in the real engine (the Combo Lab in the engine).
* **Mixed power:** Blue Farm and Kinnan (CCA-001) against the Pantlaza and Éowyn precons (GCA-001).
* **Ablations** (configured, not run this cycle): the head-to-head pair with one cEDH specialist switched off.
* A game that makes no progress for five minutes ends as `failed/engine_stall` and counts as a failure (no winner).
* Win method for a CCA-001 winner: "combo line" when its plan was executing a catalogued line at the end, otherwise
  "board/combat". GCA-001 keeps no plan, so its wins are not classified.
