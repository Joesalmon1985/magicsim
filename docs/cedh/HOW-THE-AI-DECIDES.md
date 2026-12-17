# How the AI decides: CSI-001 playing Blue Farm

This note is for Joe. It explains in plain English how the CSI-001 pilot chooses what to do in a game of
Magic, from the moment XMage asks it a question to the moment it answers. There is no code in it. Where it
quotes a name in `this style`, that is the name of a setting you can change in
`configs/agents/csi-001.toml` (through `scripts/csi_config.py`, which writes that file).

CSI-001 is the card-centric pilot for the Blue Farm deck (Kraum, Ludevic's Opus and Tymna the Weaver). It
is built on top of the frozen reference pilot (tag `BlueFarm-Reference-v1`), which it reuses for most of the
detailed play. What CSI adds is a model of its own cards and a planner that works backwards from the ways the
deck wins. Since 16 December it also plans whole turns ahead and then carries those plans out step by step.

## 1. The ground rules

Some things are true of every decision, whatever the situation.

- **XMage is the referee.** The engine decides what is legal. The AI only ever picks from the choices
  XMage offers. If its own model of the game disagrees with the engine, the engine wins.
- **It sees only what its seat would see.** Its own hand, the battlefield, graveyards, exile, the stack and
  library sizes. It never looks at opponents' hands or any library's order, except a card it has itself been
  shown (Vampiric Tutor's card on top).
- **No language models, no neural networks, no outside services.** Every decision is worked out by
  ordinary rules and searches running on your machine. A benchmark run sends no requests to Claude or any
  other service and costs nothing from your Claude allowance.
- **No dice.** The same position always gets the same choice; exact ties go to the option XMage listed
  first. That is why batches on the same seeds can be compared.
- **It plays the published list.** The decklist is pinned exactly as published. The AI never swaps or
  invents cards.

## 2. The big picture

Think of the pilot as a small team with a captain.

| Member | What it does | Where it comes from |
|---|---|---|
| **Card advisers** (the reference specialists) | Each one knows a family of cards or a kind of situation: mana, land drops, tutors, counterspells, mulligans, the Breach loop, and so on. Each gives a score to the choices it cares about. | The frozen reference pilot |
| **Staple Card Specialist** | Knows the individual cEDH staples (Lion's Eye Diamond, Demonic Consultation, Brain Freeze and many more) and how each should be used. | The frozen reference pilot |
| **The strategic context** | A model of Blue Farm's own game: every card's value in its current zone, the routes to a win, and searches for a win this turn and next turn. | CSI-001 |
| **The CSI specialist** | Judges each choice XMage offers against that context. | CSI-001 |
| **The arbiter** | Decides between the advisers by an order of priority (section 3, step 6), not just by adding up scores. | CSI-001 |
| **The turn plan** (the captain) | When a win is found for this turn, it writes the whole turn down as a script and runs it. While a plan is running, nobody else votes. | CSI-001, added 16 December |

Usually the team works as a committee: each adviser scores, the arbiter picks. When a winning line is found
for this turn, the committee steps aside and the captain runs the script until it is finished or something
goes off script.

## 3. One decision, step by step

Here is what happens when XMage asks a question. The most common question is "you have priority: what do you
want to play?". Other questions are covered in section 7.

```mermaid
flowchart TD
    A[XMage asks a question] --> B{Is a turn plan running?}
    B -- yes --> C[Monitor: has anything gone off script?]
    C -- no --> D[Take the next scripted step: the choice, how to pay for it, any target]
    C -- yes --> E[Abandon the plan and record why]
    E --> F
    B -- no --> F[Build the strategic context: model, card values, routes, win searches]
    F --> G{Planning point: is there a verified win this turn?}
    G -- yes --> H[Write the turn plan, pay for the whole sequence, take step 1]
    G -- no --> I[Advisers score every choice]
    I --> J[Arbiter picks by level of priority]
    J --> K[Work out how to pay]
    D --> L[Record the decision, the plan and any deviation]
    H --> L
    K --> L
    L --> M[Answer XMage]
```

### Step 1: read the question

The AI gets the question, the legal choices and the game as its seat sees it, and works out what kind of
question it is: priority (play something or pass), a target, a yes or no, a colour of mana, and so on.

### Step 2: is a turn plan already running?

If a plan was written earlier this turn, the AI does not think the situation through again. The monitor
checks that the last step really happened and nothing has gone off script (section 4 lists the checks). If
all is well, the AI takes the next step from the script, pays with the mana the plan set aside, and answers
any follow-up question (which land to fetch, which card a tutor finds) the way the plan says. If its own spell
must resolve first, it passes priority. On a deviation the plan is dropped, the reason is recorded, and the
AI carries on from step 3, often writing a fresh plan from the new position.

### Step 3: build the strategic context

This is CSI's main piece of thinking, done once per decision in a few dozen milliseconds on average.

**A model of the game.** The AI turns what it sees into a simplified state: hand, untapped mana sources and
their colours, floating mana, graveyard, library (the unseen cards, order unknown), life, land drop, timing,
and whether Thassa's Oracle's trigger is waiting. It knows each card in the deck well enough to move cards
between zones and pay costs: tutors, rituals, fetch lands, Lion's Eye Diamond, Underworld Breach, the Oracle
and its partners.

**Card evaluations.** Each card in the deck gets a value for where it is right now: a Thassa's Oracle in hand
is worth far more than one in the library; a fetch land in hand is worth the dual land it can find.

**Routes worked backwards from a win.** Blue Farm has a handful of ways to win, and the planner keeps each
one as a route.

| Route | What it needs |
|---|---|
| Oracle and Consultation | Thassa's Oracle, then Demonic Consultation in answer to its trigger. {U}{U}{B} in all. |
| Oracle and Pact | Thassa's Oracle, then Tainted Pact in answer to its trigger. {U}{U}{1}{B}. |
| Breach loop | Underworld Breach, then escape Lion's Eye Diamond and Brain Freeze over and over until the library is gone, then Thassa's Oracle. |
| Breach recursion | Underworld Breach, escaping Thassa's Oracle or its partner from the graveyard. |
| Flash Photography | A token copy of Thassa's Oracle once the library has been exiled. |

For each route the planner asks which pieces are where, what is missing, and what would find it (a tutor, a
draw, Gifts Ungiven). That is "working backwards": from the win to what must be true one step earlier.

**The win-now search.** The planner then searches for a sequence of actions this turn that ends in a win:
play this land, crack that fetch, cast this ritual, tutor for that, cast the Oracle, cast Consultation in
response. It tries the actions in a sensible order and stops after a fixed budget (`csi_depth` actions deep,
`csi_budget` positions per search). Every action is paid for on the model's state after the actions before
it. A line only counts as a win if the whole sequence can be paid for, in order, from what is actually
available. A win found this way is called a **verified win**.

**The next-turn search.** If there is no win this turn, the planner asks how likely a win is next turn. It
skips to its next turn (lands untap, one card drawn, more if Tymna will draw) and searches again for each
card it might draw, weighting each by its chance. This gives a probability, for example "a 32% chance to win
next turn if I play this land now". This is the quantity development turns try to raise.

**The value of a position.** Every position the AI might move to gets one number:

- a verified win this turn is worth `csi_win_now` (1,000);
- otherwise it is `csi_win_next` (100) times the chance of winning next turn;
- plus a smaller progress term for being closer along the routes (`csi_progress_weight`), with some credit
  for keeping several routes open (`csi_route_breadth`);
- minus penalties for things the planner knows are bad, such as holding key spells that cannot be cast next
  turn.

### Step 4: a planning point

The AI stops to plan the whole turn at three kinds of moment: when it gets priority in its main phase after
drawing, when something new has happened (a card drawn or revealed, a spell resolved), and when it gets
priority in response to something. If no plan is running and the win-now search has found a verified win, the
AI writes it down as a **turn plan** (section 4) and takes the first step at once.

There is one exception. If the win depends on a random outcome, such as Ad Nauseam's reveals or Gamble's
random discard, the AI does not commit to it in advance. Each step after the random event is planned afresh.

### Step 5: the advisers score

With no plan running, every adviser looks at the choices it understands and scores them. The CSI specialist
compares each choice with the value of the position it leads to. The reference advisers and the Staple Card
Specialist score from their own rules: "play a land first", "crack Lion's Eye Diamond only with Breach in
play", "Demonic Consultation in response to our own Oracle trigger", and so on.

Each score is tagged with a **level** saying what kind of reason it is.

### Step 6: the arbiter decides by level

The arbiter does not just add scores up. It picks the choice supported at the highest level, and only uses
the scores to break ties within a level.

| Level | Kind of reason | Example |
|---|---|---|
| 1 | Rules and legality; a step of a committed turn plan | The engine's legal choices; "step 3 of 4: cast Thassa's Oracle" |
| 2 | Win now, or stop a loss | Casting Demonic Consultation with the Oracle trigger on the stack |
| 3 | Carry out a winning sequence | A step of a verified win, or of a line that wins next turn |
| 4 | Protect what the plan needs | Do not cast Tainted Pact when it would exile the Oracle; the most expendable card when one must go |
| 5 | Progress towards a win | The land, tutor or ritual that most raises the chance of winning later |
| 6 | General good play | The reference pilot's ordinary scores |

Two details matter in practice.

- A level 4 objection is a **veto**: it blocks a choice unless something at level 2 or 3 supports it. This is
  how the pilot avoids, for example, cracking Lion's Eye Diamond for mana it cannot use, or casting a ritual
  that floats mana with nothing to spend it on.
- A level 3 objection from CSI is a hard veto unless something at level 1 or 2 supports the choice. This is
  used for choices the model knows the engine will not let it finish.

If nothing scores above level 6, the result is exactly what the reference pilot would have done.

### Step 7: pay

XMage then asks how to pay. The bridge can tap sources automatically or follow an explicit **mana plan**:
which source to tap, with which ability, in order. Automatic payment is often wrong on a combo turn (once it
paid for Thassa's Oracle with the only land that could make the {B} Demonic Consultation needed next). So on a
verified win the AI sends the model's own payment for each spell, naming floating mana by colour and a Simian
Spirit Guide in hand by its card. For ordinary casts the reference pilot's mana planner decides.

### Step 8: record

Every decision is written to the game's decision log with the choice, the reason, the level that decided it,
the mana plan, the timing, and (new) the turn plan: its objective, its steps, which step is next, its log, and
what happened at this decision ("planned", "step 2 of 4", "waiting for Lotus Petal to resolve", "plan done",
"abandoned: ..."). These logs are what the comparison scripts and this note's examples are built from.

## 4. Turn plans in detail

### Why plan whole turns?

Before turn plans, the AI re-thought every action. That was slow, and worse, inconsistent: an adviser could
spend mana halfway through a combo on something that looked good in isolation, or the next search could pick
a different line and leave the first half-built. The turn plan writes the winning turn down and plays it out.

### What a plan contains

A plan has an **objective** ("verified win (oracle_consultation)", or a development objective), a list of
**steps** and a record of progress. A step is one thing XMage will be asked to do: play a land, crack a fetch
land and pick its target, cast a spell (with its target, or the pile for Gifts Ungiven), crack Lion's Eye
Diamond, escape a card. "Drop a fetch land and crack it for Tundra" becomes two steps, because XMage asks
them separately.

Plans are as long as they need to be. A typical Oracle win is two to four steps; a Breach line can be five or
six.

### How a plan is paid for

The plan is written from the win-now search, which paid for every step in order on the model's state after
the step before. So the plan's mana is allocated for the whole sequence before step 1 is taken. When each
spell is cast, the AI sends the exact payment from the plan. Two safety checks sit around this. The plan
waits for its own spells to resolve before the next step, as the model assumed. And a payment from the
reference pilot is checked against what the lands really make (Gemstone Caverns without its counter makes
only colourless); if it cannot pay, the model's own payment is sent instead.

### Who is in charge while a plan runs

The plan has one owner. While it runs, no adviser votes and no new searches are run (plan steps are tagged
level 1 in the record). Three things are left to others. The Breach loop itself goes to the existing loop
executor once Underworld Breach has resolved. Questions the plan has no answer for, and XMage's "pay from
your floating mana" prompts, go back to the advisers. If a card the plan meant to escape from the
graveyard went to hand instead (a Gifts Ungiven pile can do this), the plan casts it from hand.

### When a plan is abandoned

| Deviation | How the monitor spots it |
|---|---|
| The engine refused a payment, or a step did not happen | The spell the plan just cast is still in hand (or the escaped card is still in the graveyard) |
| An opponent interrupts | An opponent's spell, or an ability that interferes (Ranger-Captain of Eos, Spellskite, Orcish Bowmasters), is on the stack. Since 17 December, other opponents' triggers (Rhystic Study, Mystic Remora, Esper Sentinel ...) only tax or draw: the plan waits for them to resolve and carries on. Before that fix they caused about two-thirds of dropped plans in the pods. |
| A step is no longer available | XMage no longer offers the next step |
| A step can no longer be paid for | The model can no longer pay for the next step (unless it is the last step and XMage offers it, since XMage only offers what can be paid) |
| The Oracle's trigger never came | The step meant for "in response to the Oracle trigger" finds no trigger once our stack has resolved |
| A random outcome | Wins that depend on a random result are never committed to in the first place |

On a deviation the plan is dropped, the reason is logged and counted, and the AI decides afresh, writing a
new plan at once if a new verified win exists.

### Development plans

On a turn with no win, a development plan scripts the turn step by step, each step the action that most
raises the next-turn win chance, stopping when nothing beats ending the turn or once unknown cards are
revealed. In the one batch run with them they won no more games (section 6), so they are switched off
(`csi_dev_plan = 0`).

## 5. A worked example from a real game

This is game 32 of the development set, turn 5, replayed through the turn-plan code. Its decision records
are a test fixture, so the tests re-check this exact sequence.

**The position.** Blue Farm is at 40 life with 82 cards in its library. On the battlefield it has Badlands
and Otawara, Soaring City untapped, plus Orcish Bowmasters and an Orc Army token. In hand: Thassa's Oracle,
Demonic Consultation, Scalding Tarn, Diabolic Intent, Lotho, Corrupt Shirriff, Red Elemental Blast, Redirect
Lightning and Wheel of Fortune. It has not played a land this turn.

**The planning point.** Main phase, priority, empty stack. The Oracle and Consultation route has both pieces
in hand and needs {U}{U}{B}. Badlands and Otawara are one {U} short. The win-now search finds the fix: play
Scalding Tarn and crack it for Tundra. Paying in order, the Oracle takes Otawara and Tundra and leaves Badlands
for Consultation. The whole line is paid for: a verified win.

**The plan.** The AI writes the turn plan "verified win (oracle_consultation)":

| Step | What | Paid with |
|---|---|---|
| 1 | Play Scalding Tarn | (land drop) |
| 2 | Crack Scalding Tarn, find Tundra | 1 life |
| 3 | Cast Thassa's Oracle | Otawara and Tundra |
| 4 | Cast Demonic Consultation in answer to the Oracle's trigger, naming a card not in the library | Badlands |

**Carrying it out.** The record shows each decision:

1. Priority: the plan plays Scalding Tarn (step 1 of 4).
2. Priority again: the plan activates the Tarn (step 2). XMage asks which ability; there is only one.
3. The fetch ability is on the stack. The plan passes priority: "waiting for Scalding Tarn to resolve".
4. XMage asks which Island or Mountain card to find. The plan answers Tundra.
5. Priority: the plan casts Thassa's Oracle (step 3) with the mana plan "Otawara, then Tundra", so Badlands
   stays untapped.
6. The Oracle spell is on the stack. The plan passes: "waiting for Thassa's Oracle's trigger". Casting
   Consultation now would exile the library before the Oracle had even entered play.
7. The Oracle resolves and its trigger goes on the stack. The plan casts Demonic Consultation (step 4),
   paying with Badlands.
8. Consultation resolves and exiles the library. The plan passes while the trigger resolves. With no cards in
   the library, the Oracle's trigger wins the game.

Plans made: 1. Steps taken: 4. Passes while waiting: 2. Plans abandoned: 0. No adviser was consulted after
step 1, and every payment was the plan's own.

## 6. What the numbers say so far

A goldfish game is won if Blue Farm wins within 10 of its own turns, with opponents who never interfere.

**The development set** is the same 40 games every time (seed 31415), used to try each change.

| Build | Won by turn 10 | Won by turn 5 | Median turn | Latency mean / 95th percentile |
|---|---|---|---|---|
| Reference (BlueFarm-Reference-v1) | 29/40 | 2 | 7 | 2 ms / 4 ms |
| CSI-001 before turn plans | 29/40 | 5 | 7 | 64 ms / 441 ms |
| First turn plans | 26/40 | 7 | 7 | 64 ms / 473 ms |
| Plans paying from the pool, Spirit Guide, Treasure | 31/40 | 8 | 7 | 58 ms / 331 ms |
| Development plans switched on (then switched off again) | 30/40 | 7 | 7 | 55 ms / 323 ms |
| Wheel loop fixed | 32/40 | 8 | 7 | 58 ms / 328 ms |
| Six more fixes from the second held-out set | 31/40 | 8 | 7 | 58 ms / 347 ms |

**Held-out sets** are 100 games on seeds not used in development, each run once for both pilots. Each set,
once looked at, turned up fixes, so it could no longer judge the build after them. That is why there are six.

| Seeds, CSI build | Pilot | Won by turn 10 | By turn 5 | By turn 6 | Median turn | Latency mean / 95th |
|---|---|---|---|---|---|---|
| 86420, afternoon | Reference | 73/100 | 10 | 26 | 7 | 3 / 6 ms |
| | CSI-001 | 81/100 | 17 | 38 | 7 | 73 / 511 ms |
| 27182, 17:25 build | Reference | 73/100 | 20 | 36 | 7 | 3 / 5 ms |
| | CSI-001 | 76/100 | 27 | 42 | 6 | 72 / 438 ms |
| 16180, 18:40 build | Reference | 72/100 | 20 | 34 | 7 | 3 / 6 ms |
| | CSI-001 | 80/100 | 25 | 44 | 6 | 85 / 485 ms |
| 14142, 19:20 build | Reference | 64/100 | 11 | 27 | 7 | 2 / 5 ms |
| | CSI-001 | 70/100 | 16 | 36 | 6 | 78 / 452 ms |
| 17320, 20:15 build | Reference | 75/100 | 13 | 27 | 7 | 2 / 5 ms |
| | CSI-001 | 82/100 | 18 | 37 | 7 | 81 / 461 ms |
| 22360, final build | Reference | 72/100 | 17 | 27 | 7 | 2 / 5 ms |
| | CSI-001 | 79/100 | 22 | 37 | 7 | 73 / 441 ms |

Compared seed by seed, CSI won more games the reference lost than the other way round on every set:

| Seeds | CSI won, reference lost | Reference won, CSI lost | Both won: CSI faster | Both won: CSI slower |
|---|---|---|---|---|
| 86420 | 17 | 9 | 29 | 13 |
| 27182 | 14 | 11 | 30 | 12 |
| 16180 | 18 | 10 | 26 | 11 |
| 14142 | 18 | 12 | 25 | 10 |
| 17320 | 18 | 11 | 28 | 20 |
| 22360 | 16 | 9 | 30 | 15 |
| All six | 101 | 62 | 168 | 81 |

No single set's win split is beyond luck, but all six together are (a sign test gives 0.3%), and the speed
difference is overwhelming (well under one in a thousand). The builds differ from set to set, so the pooled
figures describe CSI-001 as it was through the day, not one build. Over the 600 games CSI won 468 and the
reference 429.

Between the sets: five of CSI's 20 losses on the third set were crashes, from a bug in an afternoon fix
when a planned card was offered by neither route. That bug was
fixed, as was the Necropotence rule behind three more losses (section 8). The fourth set proved hard for both
pilots, and showed that one of the second set's fixes (Rain of Filth, section 8) did more harm than good, so
it was taken out. The fifth set's one self-inflicted loss (and one on the fourth) came from our own Demonic
Consultation on the stack, which the model never resolved: under a Valley Floodcaller trigger, passing looked
like no win, and an adviser cast another spell instead of letting Consultation resolve into Flash
Photography. That was fixed too, and the sixth set measures the final build.

The targets for this work were a median winning turn of 5 and 90% of games won by turn 10. Neither is met:
the final build wins 79% by turn 10 with a median of turn 7, 22% by turn 5 and 37% by turn 6. It took 79 of
its 82 winning chances, with no self-inflicted losses. Latency is within target: a mean of 73 ms and a 95th
percentile of 441 ms.

**The mirror** puts four real Blue Farm pilots at one table, two CSI-001 and two reference, rotating seats,
for up to 15 rounds a game. No game made any request to a language model.

| Mirror | Games | CSI-001 seats won | Reference seats won | No winner |
|---|---|---|---|---|
| 17:25 build, seed 1 | 24 | 12 | 12 | 0 |
| 20:15 build, seed 2 | 48 | 25 | 22 | 1 (time limit) |
| Final build, seed 3 | 48 | 32 | 16 | 0 |

On the final build CSI-001 won twice as many games as the reference, 32 to 16 (about a 3% chance by luck).
The earlier builds were level, 37 to 34, so one batch is not yet proof.

**Turn plans** run at a little over one victory plan per winning game. On the final set 101 were made and
only 4 dropped: one each for a step XMage did not offer, a refused payment, and two steps the model could no
longer pay for. On latency, the first held-out 95th percentile was 511 ms against a 500 ms target, so the
limit on next-turn searches was cut to 400 ms; it has stayed under 500 ms since.

### 17 December: line-execution work and new held-out sets

The 16 December tables above are kept as a record. On 17 December the work turned to execution: making
CSI carry out every line it finds, on a bench of 47 catalogued lines (`scripts/line_bench.py`, each line set
up from a chosen position at four difficulty levels) and on new 100-game held-out sets. Section 11 lists what
changed. CSI-001 alone was measured on these sets; the reference's numbers are in the tables above.

| Set (seed) | CSI build | Won by turn 10 | By turn 5 | By turn 6 | Median turn | Self-inflicted losses |
|---|---|---|---|---|---|---|
| 60221 | `8bb0beb` (BlueFarm-Best-v1) | 85/100 | - | - | 6 | - |
| 70711 | `93cbc76` | 81/100 | 32 | 44 | 6 | 1 |
| 41421 | `5263c50` | 86/99 | - | - | 6 | 0 |
| 91138 | `3680578` | 80/100 | - | - | 6 | 4 |
| 52817 | `d2151be` | 94/100 | 37 | 53 | 6 | 0 |
| 60913 | `de81ab9` | 92/100 | 40 | 55 | 6 | 1 |

Every self-inflicted loss was a fault in carrying out a line, and each was fixed with a replay test before the
next set. The bench went from 35/39 in the morning to 47/47 (`7cea941`). The mirror of `8bb0beb` on seed 4
went 32-16 to CSI. `docs/cedh/bluefarm/competence-v1.md` audits the sets game by game: missed wins, failed
executions and development turns. `docs/cedh/bluefarm/best-v2.md` records the frozen build.

## 7. The other decision types

Priority is the decision that matters most, but XMage asks many other questions.

| Question | Who answers | How |
|---|---|---|
| **Mulligan** | The reference mulligan adviser | Keeps a hand with enough mana sources and a plan: tutors, fast mana, engines or combo pieces. |
| **Search (tutor or fetch target)** | The turn plan if one is running; otherwise CSI | The plan's scripted target; otherwise the card leading to the most valuable position. |
| **Gifts Ungiven or Intuition piles** | The turn plan, then CSI | A pile the plan named, or the one that leaves the best card whichever way it is split. |
| **Yes or no** (bargain, "put Thassa's Oracle into your hand?" for Tainted Pact) | CSI and the Staple Card Specialist | CSI compares the two positions. |
| **Colour of mana** | The Breach-loop executor, CSI, or the mana adviser | The colour the next spell needs: blue for Brain Freeze, red for Wheel of Fortune in the Wheel loop. |
| **Card to exile for escape, or to discard** | CSI | The most expendable card in the graveyard, keeping the pieces of every route. |
| **Responding on an opponent's turn** | The reference counterspell advisers, with CSI's vetoes | Counter a winning spell; keep mana and cards the next turn's win needs. |

## 8. Blind spots

These are the known limits, roughly in order of how often they cost a game.

- **Opponents are not modelled.** The planner assumes nobody will interfere. If an opponent interrupts a
  plan, the monitor drops it and decides again, but the AI never plans around interaction: it does not hold
  up protection, bait a counterspell, or wait for a better window.
- **Draws are counted, not read**, and random outcomes (Ad Nauseam, Gamble) are planned a step at a time.
- **Some cards are simplified.** Lion's Eye Diamond is assumed to make three blue (the colour the loop
  needs). Wheel of Fortune and Necropotence are valued as digging deeper, not card by card. Necropotence pays
  for up to `csi_necro_cards` (10) cards a turn, never below `csi_dig_life_floor` (12) life. Mox Opal needs
  three artifacts, which the model counts, but token artifacts other than Treasure are not tracked.
- **Simian Spirit Guide and the bridge's automatic payment.** The bridge's automatic payment never uses a card
  in hand, and taps sources before using floating mana. This is a gap in the bridge, not an XMage rules bug. So
  the AI counts Spirit Guide only in payments it plans itself, naming the card in hand; XMage accepted all 8
  such casts in the first batch. It names floating mana in its plans for the same reason.
- **Loops.** Four Breach loops are modelled and searched: Brain Freeze, the Wheel of Fortune loop, Grinding
  Station with a 0-cost artifact, and milling the opponents out once Thassa's Oracle is exiled. Each has its
  own executor that counts its fuel (cards to exile for escape) exactly. Lines built on Hullbreaker Horror
  (Kinnan) are not modelled.
- **Single cards the model gets wrong.** The second held-out set found four: Starting Town enters tapped after
  turn 3, a later land drop sacrifices City of Traitors, Gemstone Caverns makes only colourless mana without
  its luck counter, and Flash Photography must copy the Oracle. The third found a fifth, worth three games on
  its own: with Necropotence in play every discarded card is exiled, so the Breach loop's first crack of Lion's
  Eye Diamond exiles a Thassa's Oracle held in hand. Each is now fixed. A deck of 100 different cards almost
  certainly has more like them, and each held-out batch is the way to find them.
- **Rain of Filth.** After Rain resolves, each land can be sacrificed for black mana. Since 17 December the
  AI's payment names each land's sacrifice ability, so those casts go through. A Rain line that needs a long
  shot (Ad Nauseam or Gamble after it) is vetoed.
- **Search budgets.** Each search stops after a fixed number of positions, so a very long line can be
  missed. A decision over `csi_decision_ms` cuts the next-turn searches short, never the win-now search.
- **The goldfish is kind.** The headline numbers come from games where the opponents never interact. The
  mirror (section 6) is the only test with real opposition.

## 9. Settings you can change

All of these are in the `[params]` section of `configs/agents/csi-001.toml`, written by
`scripts/csi_config.py`. Change them in the script, re-run it, and run a batch to see the effect.

| Setting | Default | What it does | Turn it up to… / down to… |
|---|---|---|---|
| `csi_turn_plan` | 1 | Commit to a verified win as a turn plan. 0 goes back to deciding every action afresh. | 0 to compare with the old behaviour |
| `csi_dev_plan` | 0 | Script development turns as plans too. | 1 to try development plans |
| `csi_depth` | 6 | Actions searched per turn. | Up to find longer lines (slower) |
| `csi_budget` | 2500 | Positions per win search. | Up to find more lines (slower) |
| `csi_decision_ms` | 400 | Wall-clock limit for next-turn searches in one decision. | Down for speed |
| `csi_win_now` | 1000 | Value of a verified win this turn. | Leave it far above everything else |
| `csi_win_next` | 100 | Value of a certain win next turn (scaled by its chance). | Up to make development more eager |
| `csi_progress_weight` | 1.0 | Weight of being closer along the routes. | Up to favour assembling pieces |
| `csi_route_breadth` | 0.5 | Credit for keeping several routes open. | Up to favour flexibility |
| `csi_progress_margin` | 1.0 | How much better a choice must be for CSI to endorse it at level 5. | Up to defer to the reference more |
| `csi_necro_cards` | 10 | Most cards Necropotence pays for in one turn (never below `csi_dig_life_floor`, 12 life). | Up to dig deeper, down to keep life |
| `csi_veto_margin` | 4.0 | How much worse a choice must be for CSI to veto it at level 4. | Down for stricter vetoes |

Weights for individual cards live in the code, and each is named in the decision record when it decides
something.

## 10. Where to look

Decision logs are in `runs/gate-<label>-bluefarm/<game>/decisions/`, one line per decision.
`scripts/csi_compare.py --ref ref-dev40 --csi <label>` gives the tables above. `tests/test_csi.py` replays
recorded decisions from real games, including the worked example.

## 11. What changed on 17 December

The 17 December changes, grouped by kind, each with a replay test from the game that showed it. The commit
history on `cedh-agent-v1` has the detail.

**New lines and loops**
- Breach with Grinding Station and a 0-cost artifact is modelled, searched and run, and it keeps its finish:
  it never exiles Lion's Eye Diamond, Demonic Consultation or the Oracle as escape fodder.
- Milling the opponents out with Brain Freeze once the Oracle is exiled. Copies are split so the loop never runs
  out of fuel. The mill step never runs while the Oracle or its trigger is on the stack. Brain Freeze never
  mills us while one of our own draw triggers is waiting (Faerie Mastermind after a Wheel).
- Rain of Filth's sacrifice mana is named in payment plans.
- Kinnan's Basalt Monolith engine is run by its own executor to an outlet, with an exact count of iterations.
  It never accepts the engine's open-ended loop offer.

**Cards the model now gets right**
- Sevinne's Reclamation returns the Oracle or Breach.
- Gifts Ungiven and Intuition piles are proved against every split an opponent could make.
- Final Fortune is cast only for a proved extra-turn win.
- Smothering Tithe makes Treasures at the rate observed.
- Wheel of Fortune under Necropotence exiles the hand.
- Necropotence is sized by whether an end step is left (up to 15 cards).
- Shuffles: a card tutored or put back by a shuffle is not assumed known. A seeded shuffle model lets
  the planner try outcomes.
- An X tutor (Nature's Rhythm, Chord of Calling) pays for X.
- Mystic Remora's cumulative upkeep is paid only when opponents have been seen casting noncreature spells
  since it entered, which never happens in a goldfish.

**Paying**
- Floating mana pays first: the bridge's automatic payment taps lands before using the pool.
- Commander casts are paid the model's way, so a pay-life colour (Starting Town) is named.
- Bridge patch 0012 lets each payment prompt use pool mana.

**Plans**
- A plan's bargain and Beseech the Mirror's free cast survive the tutor pick that comes in between.
- A plan never draws from an empty library.

**Development**
- The mulligan asks the planner: a Monte Carlo look-ahead estimates each hand's winning turn. A one-land
  hand is sent back.
- When no line is close, CSI casts a mana rock the horizon would otherwise count as already cast.
- A look-ahead by expected winning turn exists but is off (`csi_look_ahead`), because it did not pay for itself.

## 12. Four-player pods: executioners and their weights (17 December, evening)

Brief: `docs/briefs/strategy-planner-pods-v1.md`, with Joe's addendum. Results: `docs/cedh/pods/REPORT.md`.

In a four-player game, at every decision where the pilot could act (on opponents' turns too), it first asks: which job
is this moment for? Each job has its own **executioner**: an expert built to do that one job well. A selector picks
one.

| Executioner | Its job | When it is called for |
|---|---|---|
| **protect** | Counter the opponent's counterspell over our winning spell | Our Oracle, Consultation, or a spell finishing one of our lines is on the stack under their counter, and we hold a counter we can cast. |
| **disrupt** | Stop an opponent's win | Their winning spell is on the stack: counter it. Or an attack at us is lethal: bounce or kill the biggest attacker. Or an engine is assembled on their board: bounce or destroy a piece. |
| **win** | Execute our own win | CSI has verified a win this turn. The turn plan runs it step by step. |
| **conserve** | Keep an answer ready | An opponent is close to winning and we hold an answer. Spells that would leave the answer unaffordable are held back. |
| **develop_mana** / **develop_cards** | Build towards a win | Nothing more urgent. The planner's valuer picks the best development play. |

**How the selector picks.**
- Each executioner gets a signal from 0 to 1: how strongly the position calls for it.
  - An opponent's Thassa's Oracle on the stack is 1.0 for disrupt.
  - An opponent one card from a combo with mana open is about 0.6 for conserve.
  - A lethal attack is 0.9-1.0, scaled by 0.7, for disrupt.
- The signal is multiplied by that executioner's **weight**, and the biggest product wins.
- The weights are named per deck in the agent config: `sw_bluefarm_win`, `sw_kinnan_conserve`, and so on, 24 numbers.

| Default weight (all decks) | protect | disrupt | win | conserve | develop_mana | develop_cards |
|---|---|---|---|---|---|---|
| | 3.0 | 2.0 | 1.5 | 1.0 | 0.45 | 0.4 |

With these defaults, stopping an opponent's win on the stack beats taking our own (2.0 against 1.5), and taking our
win beats answering an attack (1.5 against 1.4 at most).

**Why weights.** Each executioner should be competent on its own. Then a deck can be trained by tuning only its six
weights over many registered seeds with a deterministic search, and a loss means the wrong executioner was chosen,
not that the chosen one played badly. The pod report counts both kinds for every round:
- **misplay:** the executioner that had to act got it wrong. The goal is to drive this to zero.
- **selection:** a different executioner should have been chosen (for example, development spent the mana a held
  counter needed).

**What it sees.** The same seat-visible information as everything else:
- the stack;
- each opponent's battlefield and graveyard;
- each opponent's hand size and mana;
- combat.

Opponents' hands and libraries are never read.

### Speed win or protected win

Joe (17 December, 21:50): the AI should decide "when it is safe to go for the win without protection vs waiting until
there is protection". When a verified win exists and Voice of Victory or Grand Abolisher is castable,
`strategy.win_mode` values three options:

| Mode | What it does | Value |
|---|---|---|
| **speed** | Go for the win now. | weight x (1 - risk) - risk x failure cost |
| **protected** | Cast the shield first, then the win, this turn (only when the win still verifies after paying for it). | weight x (1 - risk x 0.15) - residual risk x failure cost - 0.05 |
| **wait** | Cast the shield now, win next turn (when the shield and the win do not fit in one turn). | as protected, x (1 - 0.8 x the opponents' clock) - 0.10 |

- **Risk**, from public information only: for each opponent, cards in hand (0.06 each, up to 7), one and two
  untapped mana (0.15 each), and 0.15 per counterspell it has cast this game. The opponents' chances are combined.
- **Failure cost**: 1.0 for a line that exiles our library (Thassa's Oracle with Consultation or Tainted Pact): a
  failed attempt loses the game. 0.5 for others.
- **Clock**: the biggest threat from the threat model (board and combat).
- **Weights** per deck: `sw_<deck>_speed`, `sw_<deck>_protected` and `sw_<deck>_wait`, all 1.0 by default.
- The chosen mode and every option's value go into the turn plan's objective ("[protected r=0.62 speed=-0.24
  protected=0.84]") and into `csi_stats.win_mode`. A loss can then be read as "went unprotected and was answered" or
  "waited and was beaten".

### Opponents' shields, Intuition, and our library

- An opponent's resolved shield (Voice of Victory, Grand Abolisher, Myrel, Dosan) is a threat: 0.8 when that player
  also has a line under way or four or more cards in hand. Disrupt and conserve then bounce or remove it before its
  owner's turn; on their turn nothing can be cast.
- When an opponent's Intuition makes us choose, we give them the least dangerous card. Danger, highest first:
  Thassa's Oracle; library exilers, Underworld Breach and Brain Freeze; shields and combo pieces; tutors and Lion's
  Eye Diamond; counterspells; then everything else.
- A Thrasios activation is vetoed (level 3) when the library, less the draws already on the stack, is down to 8.
  Kinnan's own loop stops its Thrasios draws there too.
