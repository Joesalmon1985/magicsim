# Four-deck pods with a strategy planner: report (17 Dec 2026, evening)

Brief: `docs/briefs/strategy-planner-pods-v1.md`. Branch `cedh-agent-v1`. No LLM in any game; every pilot sees only its
own seat's information; decklists untouched.

## Summary for Joe

Checkpoint written at 23:30 on 17 Dec for 00:00. The round loop carries on after it under the loss-driven brief
(`docs/briefs/loss-driven-development-v1.md` and its addendum) until you say stop.

**Where the four decks stand** (each round 48 games, one of each deck, seats rotated; wins):

| Round (build) | BlueFarm | RogThras | Sisay | Kinnan | No winner | Checker: misplay / selection / outmatched |
|---|---|---|---|---|---|---|
| 1 (`6faad59`, strategy layer) | 19 | 19 | 6 | 4 | 0 | 15 / 2 / 127 |
| 2 (`7bb8cce`) | 17 | 13 | 7 | 9 | 2 | 4 / 5 / 129 |
| 3 (`7fe4632`, 32 games) | 10 | 11 | 2 | 7 | 2 | 4 / 1 / 85 |
| 4 (`fcf679c`) | 13 | 20 | 8 | 5 | 2 | 9 / 7 / 122 |

Misplays per round fell from 15 to 4 after round 1. Round 4's 9 include 3 that replay correctly on the current build
and one bench false positive (two counters on one spell, one answer). Win counts swing a lot round to round; per the
new brief, the headline is avoidable mistakes, not win rate.

**What changed tonight** (each with a replay test or scenario from the game that showed it):
- **Win modes (your 21:50 direction):** speed, protected or wait, weighed from public answer risk. Blue Farm waited
  for Grand Abolisher and won (round 3 g02); it waited once at risk 0.90 and was beaten first (round 4 g26).
- **Shields:** an opposing Voice of Victory or Grand Abolisher raises that player's threat, and an answer goes at it
  before their turn.
- **Library safety:** no library exiler while any opposing item would resolve before our Oracle trigger (a level-2
  veto); the Thrasios library floor; Pact of Negation only to stop or protect a win.
- **Answer casting (your game 3):** an answer always goes with an explicit mana plan (Sisay's Force of Will was
  auto-paid wrongly three times), and "Sacrifice a legendary creature or {N}?" sacrifices when the mana is not there
  (RogThras's Louisoix's Sacrifice). In your game 4, RogThras's Louisoix's Sacrifice was cast at Emiel's activation.
- **Your games 4 and 5 as Sisay** (loop wins): the AIs had no answer that stops a repeatable activated loop at the end
  (case 5). One plausible earlier miss, Kinnan holding Pact of Negation through Cryptolith Rite (your Sisay's
  five-colour enabler, twice uncontested), is on the watch list. It cannot be tested from a human game.

**The new brief, as set up** (all pushed, tag `ldd-b5` = 983579d):
- **Goldfish mode:** one switch (`csi_goldfish`) turns off protect, disrupt and conserve and always takes the speed
  win. It is the same win engine; there is no second implementation.
- **Varied tables:** 48 games in seven compositions (one of each x16; 2 BlueFarm + 2 Kinnan x8; 2 RogThras + 2 Sisay
  x8; four with one deck doubled x4 each), every deck 48 seats. Every game's seed and seating is in a manifest, so
  you can be seated in exactly an AI's seat (`scripts/human_seat.py`, built by the coordinator).
- **Goldfish gate:** 48 a deck after each round's fixes (24 fixed regression seeds + 24 fresh), compared seed by seed
  with the previous accepted build.
- **Loss review:** every losing seat gets a digest (`scripts/loss_review.py`) and Questions A and B, with subagents
  doing the first pass and every finding that leads to code verified against the records. Round 4's 144 losses are
  in review now.
- **Round 5** (the first loss-driven round, build b5, varied tables) started at 23:15.

**A tooling idea from your Sisay games (not for now):** let a human seat declare a loop and have the remaining
iterations resolved, or shortcut an ability win like Mount Doom, so you need not play it out by hand.

## Phase 0: the human-benchmark fixes

Both proposals were checked against the current build (BlueFarm-Best-v2), each with a scenario from the game that
showed it (`scenarios/bluefarm/hb-*.toml`, engine scenario start):

| Scenario | From | What it checks | Result |
|---|---|---|---|
| hb-h02-oracle-alone | H02, own turn 5 | Breach + Grinding Station with the Oracle and LED milled: the Oracle wins alone at library <= devotion, no Consultation needed | won own turn 1 |
| hb-h03-vamp-fetch | H03, own turn 5 | Vampiric Tutor, Borne Upon a Wind and a fetch land: never crack the fetch with the tutored card on top | won own turn 1 |
| hb-h06-photo-distractions | H06, own turn 8 | Oracle in play, Consultation then Flash Photography, with Gifts and Demonic Tutor tempting the mana away | won own turn 1 |
| hb-h07-dt-freeze | H07, own turn 9 | Demonic Tutor for Brain Freeze, then the loop; Consultation not cast first, the Oracle never escape fodder | won own turn 1 |

- **"The irreversible step locks the line"** was already in place on the current build. Most of the AI's errors in H02,
  H03, H06 and H07 came from builds of 16 Dec or earlier:
  - Finishers (Consultation, Tainted Pact, Flash Photography, Brain Freeze) are vetoed outside a verified win.
  - Once a line is under way, casts and escapes outside it are held.
  - The Station loop's exile picks protect the finish.
  - Consultation names a card that is still in the library when no Oracle finish comes before the next draw.
- **"Oracle alone wins":** the win search already counted it (`oracle (devotion)`). In 3 of the 4 Station-loop
  scenarios the plan won that way at library 1. As a backstop, the Station loop's executor now casts the Oracle as soon
  as the library is within devotion + 2, instead of milling on to 0 (`f46c9ea`).
- The Blue Farm build was frozen beforehand as `BlueFarm-Best-v2` (`2e15bdc`; `docs/cedh/bluefarm/best-v2.md`).

## Phase 1: how many games at once

Each CSI decision has a wall-time cap on its next-turn searches (`csi_decision_ms`, 400 ms). New telemetry counts how
often the cap, rather than the node budget, cut a decision's searches short (`late_decisions` in each game's agent
stats; `scripts/pod_report.py`). Seed 1712, the same deals at each setting (the games are deterministic: game 2
played out identically at concurrency 2 and 6):

| Concurrency | Games | Games per hour | Cap cut the search short | Any budget cut it | Blue Farm p95 latency | Memory in use |
|---|---|---|---|---|---|---|
| 2 | 4 | 74 | 0.1% of 918 decisions | 0.4% | 211 ms | - |
| 4 | 8 | 153 | 0.5% of 1274 | 0.9% | 196 ms | 13.8 GB |
| 6 | 12 | 90 | 1.1% of 3995 | 1.4% | 417 ms | 25.1 GB of 31.9 |

Decision: **concurrency 4**.
- The cap binds in under 1% of decisions at every setting, so it is not the limit, and the node budget stays the
  real control.
- At 6, memory reached 25 of 32 GB (Joe may be playing a game at the same time). Blue Farm's 95th-percentile latency
  doubled, and throughput did not rise: a single 52-turn game set the batch's length.
- 8 was not run: eight gate shards once nearly exhausted the machine's 32 GB, and a pod game holds four seats.

Calibration ran with "training" recording (no rationale); the pod rounds use "full" recording for the loss
analysis.

## Phases 2 and 3: the strategy layer as built

`commander_lab/agents/csi/strategy.py`. At every priority decision (opponents' turns included) the pilot picks one
strategy from public information, by fixed rules, in this order:

| Strategy | Chosen when | Expert that carries it out |
|---|---|---|
| **stop_win** | An opposing spell on the stack wins or completes a known line (Thassa's Oracle; Consultation or Tainted Pact with the Oracle ready; a spell completing any line in `data/cedh/lines.toml` with the other pieces on its controller's battlefield) | Counter it, level 2 (above the staple layer's reservation of the counter for our own line). Pact of Negation last, Force of Will second last. |
| **win** | CSI's search verified a win for us this turn | The turn plan and win search (CSI-001 as before) |
| **conserve** | An opponent's board has a known line assembled (1.0), or is one piece short with mana to cast it next turn (0.5-0.7), and we hold an answer | Casts outside a verified win that would leave our answer unpayable are held (level 4). With the engine assembled, bounce or remove a piece (Chain of Vapor, Snapback, Otawara, Cyclonic Rift ...) aimed at it. |
| **develop_mana** | Otherwise, when the nearest route's obstacle is mana | The CSI valuer (as before) |
| **develop_cards** | Otherwise | The CSI valuer (as before) |

- **Threat estimate:** read only from what the seat can see:
  - the stack;
  - each opponent's battlefield, graveyard, hand size, and mana sources (tapped and untapped).
  Opponents' hands and libraries are never read.
- **Logging:** every decision record carries the strategy, its reason, the threats behind it, and the expert that
  acted (`plan.strategy`). The rationale starts with `[strategy]`, and each game's agent stats count the strategy mix.
- **The four decks:**
  - **Blue Farm and Kinnan** run CSI-001 (card model, turn plans) with the strategy layer.
  - **RogThras and Sisay** run CSI-001-basic (`configs/agents/csi-001-basic.toml`, written by
    `scripts/csi_config.py`). That is the frozen reference pilot's play (CCA-001 with the Staple Card Specialist,
    including their own lines' specialists) with the card model off, plus the shared experts (stop a win, conserve).
- **Tests:** `tests/test_strategy.py` (9). Among them:
  - an opposing Oracle on the stack with a counter in hand is stop_win;
  - a verified win with no threat is win;
  - an opponent a castable piece from a line with our counter held is conserve;
  - a free answer needs no mana kept;
  - Hullbreaker Horror (seven mana) against four mana sources is no conserve.

## Round 1: the baseline (seed 1713, build `6faad59`)

`runs/pod-r1`: 48 games at concurrency 4 with full recording, seats rotated every game. Wall time 35.5 minutes
(81 games/hour; full recording is slower than calibration's training recording). 0 LLM requests, 0 seat
time-outs, 0 stalls. The wall-time cap alone cut 2.1% of CSI's searches (any budget: 2.6%).

| Deck | Pilot | Wins | Win rate | Wins by seat 0/1/2/3 (of 12 each) | Median game turn of its wins (about own turn) | p95 latency |
|---|---|---|---|---|---|---|
| Blue Farm | CSI-001 + strategy | 19 | 40% | 4 / 6 / 4 / 5 | 25 (6) | 416 ms |
| RogThras | CSI-001-basic | 19 | 40% | 4 / 6 / 4 / 5 | 29 (7) | 5 ms |
| Sisay | CSI-001-basic | 6 | 12% | 1 / 2 / 1 / 2 | 43.5 (11) | 5 ms |
| Kinnan | CSI-001 + strategy | 4 | 8% | 0 / 2 / 0 / 2 | 40 (10) | 71 ms |

(Blue Farm's and RogThras's seat splits really are identical; checked game by game.)

Strategy mix, as a share of decisions with a search:

| Deck | Conserve | Develop cards | Develop mana | Win | Stop a win |
|---|---|---|---|---|---|
| Blue Farm | 46% | 41% | 9% | 3% | 1% |
| Kinnan | 38% | 38% | | 22% | 2% |
| RogThras | 40% | 58% | | | 2% |
| Sisay | 51% | 48% | | | 1% |

### Why each deck lost (`scripts/pod_losses.py`, `runs/pod-r1-losses.md`)

Three players lose each game: 144 losses in all. The checker reads only recorded facts:
- the losers' own decision records;
- the engine's game log, to tell how each player died.

| Deck | Combat lethal | No answer castable | Answered, still lost | Eliminated earlier (other) | Not seen | Self-inflicted | Losses |
|---|---|---|---|---|---|---|---|
| Blue Farm | 23 | 0 | 0 | 4 | 2 | 0 | 29 |
| Kinnan | 21 | 14 | 1 | 3 | 5 | 0 | 44 |
| RogThras | 10 | 14 | 2 | 3 | 0 | 0 | 29 |
| Sisay | 23 | 13 | 0 | 5 | 1 | 0 | 42 |

- **Combat is the largest cause: 77 of 144 losses.**
  - Who dealt the kills: Sisay 27, RogThras 25, Kinnan 14, Blue Farm 8.
  - 47 of the 77 came from five or fewer attackers: chip damage over several turns. The rest were swarms of 10 to 59 creatures, mostly RogThras's squirrels.
  - At no lethal attack did the dying seat hold a castable answer to a creature.
- **No answer castable: 41 losses.** These were wins on the stack, mostly Blue Farm's Thassa's Oracle lines. Usually the engine offered the loser no play at all: nothing in hand could be cast.
- **No loss was self-inflicted** (no decking or paying itself to death), and no loss came from an answer held but not used.
- **"Not seen": 8 losses.** These are wins the strategy layer had no rule for, such as Sisay's Consecrated Sphinx turns and Kinnan's Green Sun's Zenith win.
- **Kinnan's 4 wins out of 48 are the deck problem.** Its turn plans were made and then dropped. Three engine-level reasons came out of the full records (below): its verified wins did not convert.

### Fixes after round 1 (`e021657`)

Each fix comes from a round-1 game record and has a replay test in `tests/test_csi_pods.py`. All four tests fail on
the round-1 build and pass on the fixed build.

| Game | What went wrong | Fix |
|---|---|---|
| g02-230e (Kinnan) | Kinnan's Basalt loop drew 16 cards with Thrasios at a pool of 6-7 mana. It found Finale of Devastation, but the build-up for X=34 (3, 4, 5 ...) read as "three untaps with no growth". The loop stopped, and the generic layer spent the pool on Grim Monolith. | The stall check measures pool growth per goal: a new goal, or a Thrasios draw, starts the history afresh. |
| g06-4d88 (Kinnan) | RogThras's Collector Ouphe was in play. The "verified" Basalt Monolith win was tried and refused on three turns running, and Pongify killed a Thrasios instead of the Ouphe. | An opponent's Collector Ouphe, Null Rod or Stony Silence switches off our artifacts' mana and the Kinnan engine in the card model. Our removal or bounce aims at an artifact lock first. |
| g05-274e (Kinnan) | Sisay's Deafening Silence was in play. After Transmute Artifact, the plan's Nature's Rhythm was never offered. | Deafening Silence allows one noncreature spell a turn in the model. The pilot counts its own casts each turn. |
| g02-230e (Blue Farm) | Thassa's Oracle was on the stack under two opposing Pacts of Negation. Blue Farm cast Demonic Consultation in response, exiled its library, the Oracle was countered, and Blue Farm decked. It held Force of Will. | **Protect our win** (stop-a-win expert): an opposing counterspell over one of our line's spells is countered in turn, at level 2. Demonic Consultation and Tainted Pact are vetoed at level 3 while any opposing spell is on the stack. |

### Combat as a threat (after round 1)

Combat caused more than half of round 1's losses, so stop-a-win and the loss checker now look beyond the stack. The
whole-session coordinator suggested this. Pure heuristics from seat-visible information; no rules changed.

- **Threat model** (`strategy.combat_threats`): each of our creatures counts as blocking the biggest attacker. No trample or evasion is counted.

  | Score | When |
  |---|---|
  | 1.0 | Attackers declared at us are lethal. |
  | 0.9 | Before the active opponent's combat, their untapped creatures able to attack this turn are lethal. |
  | 0.6 | Their creatures would be lethal on their next turn (a pressure signal). |

- **Experts' answers:**
  - At 0.9 or more, **stop a win** casts or activates an answer to a creature at level 2. The target is the biggest attacker, attacking creatures first. The answers: Chain of Vapor, Snapback, Otawara, Pongify, Dismember, Cyclonic Rift, Abrupt Decay ...
  - At 0.6 with such an answer held, **conserve** holds casts that would leave the answer unpayable.
- **Loss checker:** a loss is "combat lethal" when the player's last life loss before losing came in the same turn and was combat damage. The detail says whether the strategy layer saw lethal coming and whether it used an answer.
- **Not done:** keeping blockers back when we attack. Our decks' creatures are few and small, but it is the next step for Sisay and Kinnan.
- **Tests:** `tests/test_strategy.py`, 3 new:
  - declared lethal with Chain of Vapor castable is stop a win, aimed at the biggest attacker;
  - lethal before combat counts our untapped blockers;
  - summoning-sick attackers are only a pressure signal;
  - pressure plus an answer held is conserve.

### Benches on the combat build (`7bb8cce`)

- **Kinnan (k7):** 9 of 9.
- **Blue Farm (b17):** 48 of 51. The three failures (`hb-h02-oracle-alone`, `necro-l1`, `necro-l5`) depend on the library:
  - `line_bench` gives the whole run one seed (4242), and each scenario's library is shuffled by its position in the
    list.
  - Phase 0 added four `hb-` scenarios, which moved every later scenario to a new position and a new library.
  - The same build gave `necro-l1` "won on own turn 3" at position 19 and "no win by turn 2" at position 1. The agent
    code from before the strategy layer (`f46c9ea`) also fails at position 1.
  - So these are draws, not regressions.
  - Next step: give each scenario a seed derived from its id, so adding scenarios never moves another's library.

## Executioners and weights (brief addendum, as built)

Joe's direction at 20:40 (quoted in the brief's addendum): every deck gets competent executioners, a selector chooses
between them by weights, and losses should come from selection, not from misplays.

**The executioners** (`commander_lab/agents/csi/strategy.py`, `specialist.py`):

| Executioner | Signal (0-1): how much the position calls for it | What it does |
|---|---|---|
| **protect** | 1.0 when one of our spells that wins or completes a line is on the stack under an opposing counterspell and we can cast a counter | Counter their counter, level 2. Pact of Negation last. |
| **disrupt** | An opposing win on the stack: its threat score (0.8-1.0). Lethal combat at us: 0.9-1.0 x 0.7. | Counter the win (Pact last, Force of Will second last). Or an answer to a creature, aimed at the biggest attacker. With an assembled engine on the board, bounce or remove a piece. |
| **win** | 1.0 with a verified win this turn | The turn plan and win search (CSI-001). For RogThras and Sisay, their own line specialists. |
| **conserve** | The biggest threat (0.5-1.0), when we hold an answer | Hold casts that would leave the answer unpayable (level 4). |
| **develop_mana** | 1.0 when the nearest route's obstacle is mana | The CSI valuer |
| **develop_cards** | 1.0 always | The CSI valuer |

Kept on as safety rules whatever the selection: never cast Consultation or Tainted Pact under an opposing spell; our
removal aims at an artifact lock first.

**The selector:**
- It picks the executioner with the highest **weight x signal**. Ties go by the order above.
- Every decision record keeps all the candidates' utilities (`plan.strategy.utilities`), so a later analysis can see
  how close the choice was.

**The weights** are named per deck in the agent config: 24 parameters, `sw_<deck>_<executioner>`, written by
`scripts/csi_config.py` into `csi-001.toml` and `csi-001-basic.toml`.

| Default weight | protect | disrupt | win | conserve | develop_mana | develop_cards |
|---|---|---|---|---|---|---|
| All four decks | 3.0 | 2.0 | 1.5 | 1.0 | 0.45 | 0.4 |

- These defaults reproduce round 1's fixed order exactly:
  - protect, then disrupt (a stack threat of 0.8 or more beats a win: 1.6 > 1.5);
  - then win, then disrupt against combat (0.63-0.7 x 2 = 1.26-1.4);
  - then conserve, develop_mana, develop_cards.
- Training then means changing these numbers per deck and measuring over registered seeds, with a deterministic search.
- They are kept in `[params]`, not a separate `[strategy.weights]` table, because the config loader
  (`generalist/core.py`) is part of the frozen reference, hash-checked by `tests/test_reference_freeze.py`.

**Loss attribution** (`scripts/pod_losses.py`, "Selection versus misplay") gives every loss an executioner and a verdict:

| Verdict | Meaning | Recorded as |
|---|---|---|
| **misplay** (competence) | The executioner that had to act missed or misplayed. | A verified win dropped for an engine reason (the win executioner). Our winning spell countered while we could counter back (protect). A win on the stack or a lethal attack with an answer castable and not used, or a win the threat model has no rule for (disrupt). Self-inflicted. |
| **selection** (weights) | Another executioner was chosen when this one was needed. | We held an answer that costs mana but had no mana left when the win came: development was chosen over conserve. |
| **outmatched** | Nothing the seat held could have stopped it. | No answer in hand; or only a free counter, with no window (the win came through an ability it cannot counter). |

This is a lower bound on misplays. A chip-damage loss with no answer in hand counts as outmatched, though a faster
development choice might have raced it; the checker cannot see that.

**Competence evidence per executioner:** `scripts/exec_bench.py` collects every pod position where disrupt (stack or
combat) or protect had to act, and replays each through that deck's current pilot.

## Round 2 (seed 1714, build `7bb8cce`: round-1 fixes and combat threats)

48 games, 39.3 minutes, 73 games/hour, 0 seat time-outs. One game ended at the decision cap and one in an engine
stall. Reports: `runs/pod-r2-report.md`, `runs/pod-r2-losses.md`.

| Deck | Wins (round 1) | Wins by seat 0/1/2/3 | Median game turn of its wins (round 1) |
|---|---|---|---|
| BlueFarm | **17** (19) | 4/3/6/4 | 22 (25) |
| RogThras | **13** (19) | 1/4/4/4 | 32 |
| Kinnan | **9** (4) | 1/2/4/2 | 33 (40) |
| Sisay | **7** (6) | 1/3/2/1 | 36 |
| No winner | 2 | | |

Kinnan's wins more than doubled: the round-1 fixes (stall history per goal, artifact locks, Deafening Silence) removed
its "step not offered" and "payment refused" plan drops (19 in round 1, 2 in round 2).

**Turn plans (verified wins):**

| Deck | Made | Done | Dropped: opponent interaction | Dropped: step not offered |
|---|---|---|---|---|
| BlueFarm (round 1) | 58 | 3 | 28 | 10 |
| BlueFarm (round 2) | 85 | 6 | **63** | 2 |
| Kinnan (round 1) | 40 | 10 | 10 | 16 |
| Kinnan (round 2) | 25 | 6 | 17 | 2 |

Most "opponent interaction" drops were harmless triggers of the opponents' permanents (Rhystic Study 23, Mystic Remora
8, Lotho 5, The Cabbage Merchant 4, ...). From round 3, the plan waits for those to resolve. A real counterspell
still drops it.

**Selection versus misplay** (the loss checker as refined after round 2; round 1 re-scored with it):

| Round | Misplay | Selection | Outmatched |
|---|---|---|---|
| Round 1 | 15 (BlueFarm 5, Kinnan 10) | 2 | 127 |
| Round 2 | **4** (BlueFarm 1, Kinnan 2, RogThras 1) | 5 (conserve: RogThras 3, Kinnan 1, BlueFarm 1) | 129 |

Round 2's misplays, each now fixed or named:

| Game | Deck | Executioner | What happened | Status |
|---|---|---|---|---|
| g47-6ec4 | Kinnan | develop | With unlimited mana, the generic "draw with spare mana" rule stacked about 24 Thrasios activations; Kinnan drew from an empty library. | Fixed: a library floor of 8 for Thrasios (level-3 veto, and Kinnan's own loop). |
| g43-59f7 | RogThras | conserve | The staple rule Pacted Kinnan's commander cast; the upkeep went unpaid. | Fixed: Pact of Negation only under protect or disrupt. |
| g20-f73f | BlueFarm | win | A Breach line dropped twice: "crack Lion's Eye Diamond" was not offered. | Open: a model and engine mismatch. |
| g35-9caf | Kinnan | win | "cast Tezzeret the Seeker" was not offered. | Open, as above. |

The 5 selection losses are all one pattern: a deck held a counter that costs mana and had spent its mana developing
when the win came. Weight training (conserve against develop) is the lever for these.

**The refined checker:**
- A death to the controller's own Pact of Negation upkeep is self-inflicted. It counts as outmatched when the Pact
  stopped a win.
- Decking is split three ways:
  - milled by an opponent (Brain Freeze): outmatched;
  - Commandeer taking the winner's Consultation, which then exiles our library: outmatched;
  - our own draws or exile: a misplay.
- A death with no reason logged after combat damage that turn counts as combat.
- A win through abilities only (Mount Doom) counts as outmatched.
- "Not seen" with no answer in hand counts as outmatched.

## Joe's human games (read only, `..\CommanderAILab-play\runs\play-*`)

Joe played Blue Farm against the three best pilots (BlueFarm csi-001, RogThras and Sisay csi-001-basic). The
privileged records were used for this analysis only, never as input to a pilot.

| Game | Winner | How | AI losses: misplay / selection / outmatched |
|---|---|---|---|
| play-20261217-212001 g01-e13e | Joe, game turn 20 | Voice of Victory, then Thassa's Oracle and Demonic Consultation | 0 / 0 / 3 |
| play-20261217-212947 g01-7b6b | Joe, game turn 20 (round 5) | A long chain (Wheel, Brain Freeze, Mnemonic Betrayal, Intuition, Voice of Victory, Oracle and Consultation) | 0 / 0 / 3 |
| play-20261217-215105 g01-097a | Joe, game turn 24 | Snapback on RogThras's Collector Ouphe, Intuition twice (the second escaped), Brain Freeze on himself, then Thassa's Oracle and an escaped Demonic Consultation | 2 / 0 / 1 (corrected) |
| play-20261217-225020 g01-c64c (Joe as Sisay) | Joe, game turn 20 (loop conceded by hand, not played out) | Sisay fetched Lotho, Samut, Selvala and Emiel; Emiel blinks Selvala for net mana; Mount Doom. RogThras's Louisoix's Sacrifice at Emiel's activation was countered by Joe's Pact | 0 / 0 / 3 (one plausible earlier miss, below) |
| play-20261217-230240 g01-8abc (Joe as Sisay) | Joe, game turn 36 (loop, conceded by hand) | Silence, a Sisay fetch, then the same Emiel and Selvala loop. Kinnan answered three spells (Mental Misstep, Legolas's Quick Reflexes, Dispel) | not yet reviewed |

Six of the nine AI losses end under Joe's Voice of Victory: nobody can cast a spell on Joe's turn.

**Game 4 (Joe as Sisay), Question B.** At the end, Kinnan (Pact of Negation) and BlueFarm (Red Elemental Blast) could
have countered Joe's Pact over RogThras's Louisoix's Sacrifice. That would only have delayed him: Joe had 5 mana
floating plus Cryptolith Rite with five untapped creatures, and Emiel's {3} activation repeats. Case 5, proven from
public state. Earlier windows: Kinnan held Pact of Negation through Joe's Cryptolith Rite (round 4), the enabler for
Sisay's five-colour fetches. Plausible case 4 (the threat model does not see "Sisay + a five-colour enabler" as an
engine). It cannot be replayed from a human game, so it is on the watch list, not fixed. Game 5 repeated the
uncontested Rite.

**Game 3, corrected (17 Dec, 22:30).** The first reading ("Force of Will never offered") was wrong. The parent session
showed it from the AI seats' own records, and I verified it:
- **Sisay chose Force of Will three times** (decision rows 168, 247 and 281: at Necropotence, Gifts Ungiven and Joe's
  Demonic Tutor) and the cast was abandoned each time. No mana plan was sent, so the engine paid automatically: Command
  Tower for {U}, then lands for the generic. It cancelled at the last {U} with Mox Diamond and Loki's Scepter still
  untapped. The cast was payable. This is a **misplay** (Question B case 1, incorrect mana sequencing).
- **RogThras declined "Sacrifice a legendary creature or {2}?"** for Louisoix's Sacrifice at Joe's Demonic Tutor
  (rows 253 and 293). It could not pay {2}, so the counter fizzled. The frozen reference sequencing declines every cost
  that hurts. This is a **misplay** (Question B case 1, misunderstood alternative cost).
- BlueFarm held no answer: outmatched.

Both are fixed for every deck (a9a7f39), each with a replay test from the seat's own record that fails on the old build:
- an answer always goes with an explicit mana plan;
- "Sacrifice a … or {N}?" sacrifices when the untapped mana cannot pay {N}.

Two more points from game 3, checked from the AI seats' records:
- **Sisay's Mental Misstep on Joe's Esper Sentinel** (round 1, row 30): the reference stack rule scored Sentinel's
  public danger at 6.2. Spending a free counter on a one-drop tax piece is arguable; it is not a demonstrable misplay.
  It goes on the loss-review list as plausible (resource reserved for a real threat).
- **BlueFarm's Intuition on Joe's turn** (round 6, row 394): cast in response to Joe's Arcane Signet, piling three
  answers (An Offer You Can't Refuse, Fierce Guardianship, Force of Negation). That is the conserve idea working: it
  fetched protection, at instant speed, on a non-threatening spell. Not a misplay.

What the games changed:

| Finding | Change |
|---|---|
| Joe deploys Voice of Victory before the combo when opponents show counters. | **Win modes**: speed, protected or wait, weighed from public risk (Joe, 21:50: a decision, not a fixed rule). Weights `sw_<deck>_speed / protected / wait`, logged in the turn plan. |
| An opponent's resolved Voice of Victory leaves no window on their turn. | **Shield threat**: an opposing Voice of Victory, Grand Abolisher, Myrel or Dosan raises their threat, and disrupt or conserve bounces it before their turn. |
| Game 2: for Joe's Intuition, Sisay chose Voice of Victory out of Diabolic Intent, Into the Flood Maw and Voice of Victory. Its tutor scoring picked the card best for itself, and Voice then shielded Joe's win. | **An opponent's Intuition** gets the least dangerous card. Sisay's own record is a replay test; the pilot now gives Into the Flood Maw. |

Two points checked in game 2's final round, from the AI seats' own records:
- **Sisay's Deflecting Swat** was castable three times, with Tataru Taru, Smothering Tithe and Wheel of Fortune on the
  stack. None of those has a target to redirect. Wheel of Fortune then discarded the Swat.
- **RogThras's Chord of Calling** was offered 80 times. No creature it could fetch stops an Oracle win.

Neither seat held a counterspell, so the window to stop Joe was on earlier turns.

## Round 3 (seed 1715, build `7fe4632`: trigger waits, shields, win modes; stopped at 32 games)

32 finished games in 27 minutes (30 with a winner; one hit the decision cap and one stalled in the engine), 71
games/hour, 0 seat time-outs. Stopped at 22:24 (see "Decisions made without
asking"). Reports: `runs/pod-r3-report.md`, `runs/pod-r3-losses.md`.

| Deck | Wins of 32 | Win rate (round 2) | Mean game turn of its wins |
|---|---|---|---|
| RogThras | 11 | 34% (27%) | 31.5 |
| BlueFarm | 10 | 31% (35%) | 22.8 |
| Kinnan | 7 | 22% (19%) | 33.6 |
| Sisay | 2 | 6% (15%) | 37.5 |
| No winner | 2 | | |

**What the round showed:**
- **The harmless-trigger wait did not fire.** Blue Farm made 35 verified-win plans and finished 1; 29 were dropped
  for "opponent interaction". In the live engine an opponent's trigger carries `ability_text` and `source_card`, and
  the round-2 fix looked only for items without them. Rhystic Study alone dropped 11 plans. Fixed for round 4, with
  the live shape in the test.
- **Blue Farm decked itself twice with Tainted Pact** (misplays), plus a third decking that was an answered win:
  - g01-b823: Pact escaped from the graveyard under Sisay's Mindbreak Trap. Escape is an activation in the engine,
    and the exile guard covered casts only.
  - g04-9333: Pact cast over Sisay's Mystic Remora trigger. The Remora draw set off Blue Farm's own Faerie
    Mastermind, and it drew from the empty library before the Oracle trigger resolved.
  - g12-667a: RogThras's Louisoix's Sacrifice countered the Oracle trigger after Pact had exiled the library. This
    was the speed win's risk coming true (no shield was castable, so no win mode was offered). Counted as outmatched.
- **The first win-mode decision:** g02-80cb, Blue Farm chose wait (answer risk 0.65), cast Grand Abolisher, and won
  the game.

| Round | Misplay | Selection | Outmatched |
|---|---|---|---|
| Round 3 (32 games) | 4 (BlueFarm 3, Kinnan 1) | 1 (Kinnan conserve) | 85 |

**Fixes for round 4** (build `fcf679c`):
- Opposing abilities in the live shape count as harmless when they target only players.
- The exile guard is now a level-2 veto (a new level in CSI's own arbiter), so the reference win planner's level-2
  support no longer overrides it. It covers escape and activation, and refuses a library exiler while any opposing
  item would resolve before our Oracle trigger.
- The library floor (Thrasios) and the Pact of Negation guard, both from round 2.

## Round 4 (seed 1716, build `fcf679c`: live trigger shape, exile guard as a level-2 veto, library and Pact guards)

48 games in 45 minutes (64 games/hour), 0 seat time-outs. 46 had a winner; 2 reached the decision cap. Reports:
`runs/pod-r4-report.md`, `runs/pod-r4-losses.md`, per-loss digests in `runs/pod-r4/reviews/`.

| Deck | Wins of 48 | Win rate (round 3, round 2) | Median winning game turn | Earliest | Latest |
|---|---|---|---|---|---|
| RogThras | 20 | 42% (34%, 27%) | 31 | 24 | 42 |
| BlueFarm | 13 | 27% (31%, 35%) | 25 | 12 | 40 |
| Sisay | 8 | 17% (6%, 15%) | 37 | 30 | 41 |
| Kinnan | 5 | 10% (22%, 19%) | 31 | 29 | 37 |
| No winner | 2 | | | | |

The loss checker's first pass (144 losing performances):

| Deck | Misplay | Selection | Outmatched | Stalled |
|---|---|---|---|---|
| BlueFarm | 3 | 2 | 28 | 2 |
| Kinnan | 3 | 1 | 37 | 2 |
| RogThras | 1 | 2 | 23 | 2 |
| Sisay | 2 | 2 | 34 | 2 |

The checker's misplays:
- **Our win countered with a counter castable**, 3 cases (Kinnan g11 and g48, Sisay g26): protect did not answer the
  counter.
- **Drew from an empty library after its own Demonic Consultation**, 2 cases (BlueFarm g18, RogThras g22).
- **A verified win dropped**, 2 cases: Kinnan g08 (payment refused) and BlueFarm g46 (a step the engine did not
  offer).
- **Pact of Negation cast with its upkeep unpayable**, not to stop a win (Sisay g43).
- **A win with no stack signal** (BlueFarm g28, Sisay's win).

Selection: held an answer it could not cast (four cases of combat with no instant-speed answer castable, three
of development over conserve). Blue Farm waited for protection once (risk 0.90) and was beaten first (g26).

Round 4 is the last round under the first brief. Its losses go through the loss-driven review (Questions A and B,
below) alongside round 5's, since b5 is the build they test.

## Loss-driven rounds (brief `loss-driven-development-v1` with the goldfish-tables addendum)

Round 5 (build `ldd-b5`, seed 1717, varied tables) started at 23:15. Results, the per-deck review metrics (brief
section 7) and the goldfish gate follow per round, with a cumulative history kept separately for multiplayer and
goldfish.

## Decisions made without asking

- **20:38, "Yes, stop it".** Joe typed this in the pod session; Joe's later answer was "whatever is sensible". Taken
  as the leftover XMage server (Java 3124, from the interrupted Kinnan bench), which the coordinator stopped. The pod
  work carried on.

- **21:30, no fixed "Voice of Victory first".** Joe's direction (21:50) came while the scenario was being written. The
  rule became a weighed decision (speed, protected or wait), and the scenario `pr-l1-voice-first` checks only that
  the position wins.
- **21:55, benches before round 3.** Blue Farm b18 was 49 of 52. The 3 failures (hb-h02, necro-l1, necro-l5) are the
  seed-position failures diagnosed earlier: adding scenarios changes each one's library. Kinnan k8 was 9 of 9.
- **22:24, round 3 stopped at 32 finished games.**
  - It ran slower than planned and would have ended about 22:55.
  - Mid-round I found that its build missed every live opponent trigger (they carry `ability_text`; the harmless
    check required none).
  - Round 4 on the fixed build was worth more than 16 more games on the known bug. Seed 1715 is recorded as spent,
    with the stop noted.
- **Round 4 started without a line bench.** The changes after round 3 are narrow (turn-plan trigger shape, library
  and Pact guards, the exile guard) and covered by replay and unit tests. A line bench and a pod cannot share the
  port base.
- **The CSI arbiter gained a level-2 veto.** The exile guard has to stand over the reference win planner's level-2
  support. Only CSI's own arbiter changed; the reference is untouched (`test_reference_freeze` passes).
- **22:40, answer casting fixed for every deck before the loss-driven rounds.** The parent session showed that Joe's
  game 3 losses were competence bugs. They were fixed with replay tests from the seats' own records that fail on the
  old build. A first attempt, an affordability veto, was dropped: the records showed those casts were payable, so it
  would not have fired.
- **22:55, build b5 is the first goldfish baseline.** The goldfish-mode switch is new in b5, so no earlier build can
  play pure goldfish. Round 5's goldfish gate runs b5 itself on the fixed and fresh seeds; later builds are compared
  with it.
- **22:55, a frozen worktree per accepted build** (`..\CommanderAILab-ldd`, detached at the round's tag). Pods and
  baseline goldfish run from it while fixes are made in the main checkout. Its `runs`, `upstream` and
  `engine-tools\target` are junctions to the main checkout (gitignored), so results land in one place. Round 5's first
  start failed on the missing engine tools; the empty run folders were removed and it was restarted at 23:15.
- **23:05, no counter-war rule from Joe's game 4.** Countering Joe's Pact would not have stopped a repeatable loop, so
  under the brief there is no rule without a demonstrated misplay. It stays a candidate.
- **23:20, round 4's losses reviewed under the new method** (four subagents, one per deck, verified before any code
  change), although round 4 ran under the first brief. Its build is close to b5, and the reviews are ready while
  round 5 plays.
- **Round 4's one exec-bench failure (BlueFarm g44) is a false positive.** Two opposing counters targeted its
  Consultation, it had one castable counter, and a Pact of Negation there would have lost the game on the upkeep.
  Passing was right.
