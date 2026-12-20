# RogThras lines: working backwards from the wins

Branch `wip/rogthras-lines` (from `tp-b4`). Data: `data/csi/rogthras-lines.toml`. Code:
`commander_lab/agents/csi/rogthras.py`, hooked into `csi/specialist.py` (the csi-001-basic path, RogThras only)
and recorded by `csi/player.py` as `rog_lines` in each decision's plan JSON. Tests: `tests/test_rogthras_lines.py`.

Training round 2 reviewers saw RogThras assemble its engines and never run them, and cast tutors for other things
(F-008, F-037, F-068, F-073) or have X tutors rolled back (F-079). `data/cedh/lines.toml` and
`competitive/plans.py` are hash-frozen, so the line table lives on the CSI side.

Every card below is in `decks/benchmark/cedh-pod-v1/rogthras.txt`; card text is the engine's (the records'
`rules`). The list has no Underworld Breach, Thassa's Oracle, Worldly Tutor or Sylvan Tutor.

## Engines

N = creatures we control, S = Squirrels we control (Squirrel Girl counts herself).

| line | pieces | net per iteration | decisions per iteration (est.) |
|---|---|---|---|
| `witness_snap_cradle` | Eternal Witness, Snap, Gaea's Cradle, a land that makes U | N - 4 green (Snap {1}{U}: U from the blue land, 1 from Cradle's N; untap Cradle + blue land; Witness {1}{G}{G} from the pool returns Snap). Storm +2 | about 10 |
| `oboro_talon_cradle` | Oboro Breezecaller, Talon Gates of Madara, Gaea's Cradle | N - 5 (Talon {T}: C + Cradle N, Oboro {2} untaps Cradle by returning Talon, Talon's {4} hand ability replays it). N - 4 with Training Grounds or Biomancer's Familiar. The first replay is free with the land drop | about 9 |
| `squirrel_vitality_shangchi` | The Unbeatable Squirrel Girl, Enduring Vitality (or Cryptolith Rite), Shang-Chi (or Samut, Hazoret's Champion) | S - 4 an activation, and S doubles | about 4 |
| `squirrel_earthcraft` | Squirrel Girl, Earthcraft, basic Forest | S - 4, but every mana is an Earthcraft activation | budget-bound: not executed |

Notes from the card text:
* Oboro's ability is `{2}, Return a land you control to its owner's hand: Untap target land`: no {T}, so its
  summoning sickness does not matter.
* Talon Gates' `{4}: Put this card from your hand onto the battlefield` is listed by the bridge as a `land`
  action when the land drop is used (tr-r02-gf-fresh-single g01-f02b seat 2, rows 655-677). Its enter trigger
  (`up to one target creature phases out`) can take no target.
* Springheart Nantuko (as a creature) makes an Insect on each Talon entry, so N grows by one each iteration.
* Gaea's Cradle is legendary, so Minamo can untap it too (not modelled).

## Finishers

| line | pieces | condition |
|---|---|---|
| `finale_haste` | Finale of Devastation in hand | X >= 10 and X >= the highest life total: creatures get +X/+X and haste. Needs untapped attackers for every living opponent past their untapped blockers. Squirrel Girl's tokens count |
| `samut_squirrel_army` | Samut, Hazoret's Champion (battlefield or hand) + Squirrel Girl | double the Squirrels until 1/1 hasty attackers reach the sum of life totals plus blockers. Squirrels tapped for mana do not attack |
| `thrasios_dig` | Thrasios (battlefield, command zone or hand) + an unbounded engine | `{4}: scry 1, then a land or a draw`, until a finisher turns up. **Not a verified win**: the library order is unknown. Stops five cards above an empty library |

## Tutor map (from the list only)

| tutor | finds | goes to |
|---|---|---|
| Green Sun's Zenith {X}{G} | green creature, mana value X or less | battlefield |
| Chord of Calling {X}{G}{G}{G} | creature, mana value X or less (convoke not used) | battlefield |
| Finale of Devastation {X}{G}{G} | creature, mana value X or less (graveyard too) | battlefield |
| Nature's Rhythm {X}{G}{G} | creature, mana value X or less | battlefield |
| Invasion of Ikoria {X}{G}{G} | non-Human creature (Witness, Squirrel Girl, Shang-Chi and Samut are Human) | battlefield |
| Formidable Speaker {2}{G} | creature (discard a card) | hand |
| Pia, Aether Ascetic {2}{G} | enchantment (discard a card) | hand |
| Spellseeker {2}{U} | instant or sorcery with mana value 2 or less (Snap, Chatterstorm) | hand |
| Gamble {R} | any card (then a random discard) | hand |
| Crop Rotation {G} | land (sacrifice a land) | battlefield |
| Sylvan Scrying {1}{G} | land | hand |

X tutors announce the piece's mana value as X.

## What the executor does

On each of our main-phase priority decisions with an empty stack, `rogthras.simulate` reads the seat-visible board
and returns:
* **win**: a finisher is reachable this turn with exact arithmetic (Finale's X and attackers, or the Squirrel
  army's size and the mana for its doublings), within the interactions left under the bridge's per-turn cap;
* **dig**: an engine nets at least 1 an iteration, Thrasios is available and a finisher is still in the library;
* **none**: with the reason (missing pieces, too few creatures, budget).

For win and dig, the executor plays the next step at execution level (CSI level 3): play the land drop first, then
the finisher or Squirrel Girl growth, Thrasios (cast with commander tax, then activated), or the engine's own step.
It answers its own prompts: Snap's creature (our Witness) and lands to untap (Cradle, then the blue land), Witness's
return (Snap), Oboro's target (Cradle) and returned land (Talon Gates), Talon Gates' phasing (none), Squirrel Girl's
ability choice, colour prompts, Finale's X and creature, Thrasios's scry (keep finisher cards, bottom the rest).
Payments are explicit mana plans: they keep the loop's blue land and Cradle for the loop, and never spend
Shang-Chi's restricted mana on a spell. When a step cannot be made, the turn's record says why (`abandoned`).

Snap is vetoed in goldfish mode as an interaction card. A CSI level-3 recommendation on the same action is the
veto's existing exemption, so the loop can run in goldfish games without changing `csi/goldfish.py`.

## What the planner does

With no win or dig and no engine assembled, the planner ranks the engine lines by missing pieces (then line
priority) and, for the nearest line with at most two missing, biases the turn at progress level (CSI level 5): play
the missing land, cast the missing piece, or cast the tutor that finds it (X = the piece's mana value), and pick that
piece at the tutor's prompt. Finale of Devastation is kept as the finisher and never cast as a development tutor.
On any library search during our turn (a tutor the reference cast, Crop Rotation, Sylvan Scrying, a fetch land)
the nearest line's missing piece is picked if offered; with an engine already assembled, a finisher first. The
chosen line, its missing pieces and options go into `rog_lines.develop` in the plan JSON.

With Squirrel Girl on the battlefield, Samut, Hazoret's Champion can also arrive through Chord of Calling, Nature's
Rhythm or Finale with X = 2; the simulation counts that route's mana and, when Enduring Vitality or Cryptolith Rite
is the mana source, one lost attacker per mana spent.

## X-cost tutors (F-079)

Every X tutor cast on our turn carries an explicit mana_plan and the X it pays is announced at the X prompt
(`guard_x_cast` in rogthras.py, called from csi/player.py), whether the planner or the reference chose the cast. The
payment leaves out Shang-Chi (its two mana are for creature abilities) and Mox Amber, and any source the engine marks
"Can't use activated abilities". The two rollbacks in the records:
* tr-r02 g01-ca4a seat 2 rows 81-83: Chord of Calling X = 4 "mana 7" counted Shang-Chi's creature-only mana; the
  explicit payment covers X = 2.
* tr-r02 g01-93e0 seat 3 rows 268-270: Finale X = 11 "from exact mana (13 available)" counted Mox Diamond, switched
  off by an opponent's Collector Ouphe; the explicit payment covers X = 10 (Gaea's Cradle counted as its 7 creatures).

If the engine still rolls an X tutor back (it is back in hand on the same turn after its X was announced), it is
recast once with a fresh payment; a second rollback ends it for the turn and the planner does not cast it again.
In both recorded rollbacks the engine stopped listing the tutor as castable afterwards, so the retry could not have
happened there: the explicit first payment is what prevents them.

## Reviewer claims checked against the records

* 0706 RogThras2 "Oboro no longer summoning sick": irrelevant, Oboro's ability has no {T}.
* 93e0 seat 3 "Earthcraft on the battlefield": wrong, Earthcraft was in the graveyard at row 268.
* a67a seat 1 round 8: the Samut on the battlefield was Samut, Tyrant of Naktamun (no haste for others); with 15
  Squirrels and Thrasios the board was a dig, not a verified win.
* 811b RogThras2 row 221 (Witness, Cradle, Snap in hand, 7 creatures): the goldfish veto stopped Snap in rows
  223/225. That is a real cause, and the level-3 exemption above removes it.
* 0706 RogThras1 row 668 (Witness, Cradle, Snap, 6 creatures, Thrasios on the battlefield): the pilot cast
  Delighted Halfling. The executor now casts Snap on Witness.

## Not verified without a live game

* Oboro's prompt order (target then returned land) has never been recorded; the handler assumes the target first.
* Talon Gates' `{4}` ability choice prompt and its colour of payment.
* Whether the bridge offers a pool word plus tap entries in the mana_plan order the executor sends for every
  source (taken from Sisay's working pattern).
* Decision counts per iteration are estimates from the records.

## Size (replay of the records, decision by decision)

Every RogThras seat in runs/tr-r01g-gf-* and runs/tr-r02-* (72 seats) replayed in order through the new pilot, own
main-phase priority rows with an empty stack. A turn counts once per seat. "Diverged" means the new pilot chose
differently from the recorded one on at least one such row; later rows still show the recorded board, so these are
first-step counts, not finished lines.

| line | turns with a step | diverged |
|---|---|---|
| win: Squirrel Girl engine | 4 | 3 |
| win: Oboro + Talon + Cradle | 3 | 3 |
| win: Samut + Squirrel army | 3 | 1 |
| win: Witness + Snap + Cradle | 1 | 1 |
| win: Finale | 1 | 0 |
| dig: Squirrel Girl engine | 13 | 10 |
| dig: Witness + Snap + Cradle | 6 | 2 |
| dig: Oboro + Talon + Cradle | 5 | 5 |
| planner (piece or tutor castable, recorded pilot did something else): Oboro line | | 27 |
| planner: Squirrel Girl line | | 11 |
| planner: Witness line | | 10 |

## Round 4 (tr-r04): what the live prompts showed, and the changes

The first recordings of Oboro Breezecaller and Talon Gates of Madara in a running loop (ia g04-6076 seat 3 rows
526-682; gf g01-77bb RogThras1 rows 150-305):

- Oboro's activation asks two "Select a land" prompts. The first lists every land on the battlefield, opponents'
  included: that is the untap target. The second lists only ours: that is the land returned as the cost. The
  executor already answered them in that order (6076 rows 536-538).
- Talon Gates' {4} is offered as a "land" action on the card in hand (choice id = Talon's card id), with a
  mana_plan; the stack shows "{4}: Put Talon Gates of Madara from your...". Its enter trigger then asks "Select up to
  one creature" (all creatures listed) and is answered "no".
- Talon Gates' "{T}: Add {C}" was never paid: competitive.mana._taps drops a land whose rules include a filter
  ability ("{1}, {T}: Add one mana of any color"), and with it the plain {C}. Talon stayed untapped every time Oboro
  returned it (6076 rows 544, 552, 560; 77bb 159-189). rogthras.fix_taps now adds a land's plain "{T}: Add" abilities
  when _taps left the land out.
- Oboro was paid from floating mana while Gaea's Cradle stood untapped, so the untap was wasted (6076 row 552), and
  Thrasios spent the pool the next iteration needed (77bb row 189, abandoned three rows later). Oboro's payment now
  taps Talon's {C} and an untapped Cradle first (pay_forced); Talon's {4} taps an untapped Cradle first; a Thrasios
  draw only spends floating mana above what the engine's next step needs (engine_reserve).

Other changes from the round 4 verdicts (tests/test_rogthras_lines_2.py, rows in tests/fixtures/rogthras-lines-2.json):

- Finale of Devastation: a level-2 veto on the reference casting it as a development tutor (5b36 X=1, 6ae9 and 8a16
  X=3, 45b7 X=4, 6076 X=7) unless X >= 10 is payable. The planner itself casts it only for the nearest line's last
  missing creature when no other tutor in hand finds it. The X answer for a reference cast no longer says "for the
  finish".
- Springleaf Drum is left out of a payment that taps every untapped creature for mana (b074 rows 115, 153, 404:
  Nature's Rhythm cancelled after its X).
- Opposing locks read from the battlefield, limited to the ones in the pod lists: Deafening Silence and Lavinia
  (Sisay), Opposition Agent (BlueFarm), Collector Ouphe (already handled by the payer). Under Deafening Silence the
  Witness + Snap loop is not ready; if Boseiju or Cyclonic Rift is offered the plan removes it first. Under
  Opposition Agent the planner does not tutor. Grand Abolisher, Voice of Victory and Teferi, Time Raveler do not stop
  our own main-phase loops and are not modelled.
- Gamble: line pieces that are permanents are deployed first when Gamble's {R} and the fetched piece stay payable
  (b5cf row 257: Samut first); a land piece of the line waits for the next land drop, and Gamble with it (0a8b row
  19). Gamble is the planner's last tutor.
- With Finale in hand, Squirrel Girl counts as a dig target, and the "no finisher" reason says how many attackers
  Finale is short (b5cf).
- Ragavan is hard-cast for {R} rather than dashed, unless the finisher this turn is an attack (replayed: 06ff rows 88, 144; b5cf 31, 261; 63ce 33;
  a34d 1078; 22 dash prompts in tr-r04, all answered with the dash).
- Mystic Remora's cumulative upkeep is declined when an assembled line, or the nearest line's next play, needs the
  mana. In all 15 paid upkeeps in tr-r04 the planner had no such use, so the reference's payment stands there: this
  rule has fired on no recorded row.
- The land drop: an untapped land over one that enters tapped when a spell in hand is castable with the mana (06ff
  row 3: Deserted Temple, not Shifting Woodland, with Sol Ring in hand).

### rog_lines abandonments in runs/tr-r04-*/ (52 rows)

Replayed row by row with the new code (scratch replay: earlier rows fed through the new pilot, boards as recorded).
A recorded board that the old steps had already drained stays unpayable; "path changed" means the steps that led
there are different now, which only a live game can confirm.

| count | reason | games | with the change |
|---|---|---|---|
| 19 | Oboro's {2} cannot be paid | 81f0, 77bb | path changed (Talon's {C}, Cradle first, Thrasios reserve); 5 rows now take an Oboro step, 14 recorded boards are still unpayable |
| 12 | no progress in 24 steps | 81f0, 26f8, 6076 | 6076 (wasted Cradle untaps) addressed; all 12 take a step on replay, but the guard counts the new pilot's own history, so unproven; the Squirrel Girl rows (81f0 1207-1239, 26f8 235-244) were not examined |
| 9 | Finale cannot be paid yet and no engine runs | a34d | not addressed |
| 5 | Snap is not offered | e665 | removed: Deafening Silence makes the Witness loop not ready (no plan to abandon) |
| 4 | Oboro's ability is not offered | 81f0, 77bb | not addressed (Oboro tapped for mana by the reference, 77bb 405-414) |
| 1 | Squirrel Girl's {1}{G}{G}{G} cannot be paid | 26f8 | not addressed |
| 1 | Eternal Witness's {1}{G}{G} cannot be paid | a34d | not addressed |
| 1 | Thrasios cannot be cast (Eternal Witness is not offered) | 2dfc | not addressed |

## Round 6 (tr-r06): a development direction every turn

The tr-r06 goldfish review (22 losses) found the planner silent: "no line this turn" on nearly every turn, no engine
in 20 of 22 seats, the executor in 2. The planner spoke only when a line was at most two pieces away and something
was castable for it. Changes (tests/test_rogthras_lines_3.py, rows in tests/fixtures/rogthras-lines-3.json):

- develop() always holds a target line (target_line: fewest missing pieces, a piece already in hand counting half,
  one less when something can be done for it now; the previous target is kept on ties) and emits the next step in
  this order: the line's own land, else the land drop the hand needs (land_choice: untapped, adds a colour the hand's
  spells need, no pain land when another does as well, never Gaea's Cradle with no creature, Talon Gates kept for
  Oboro), Rograkh (free), rocks that pay for themselves (Moxen, Sol Ring; Mox Diamond only with a land to discard),
  the line's piece, a tutor for a missing piece (X = the piece's mana value), other rocks and dorks, Thrasios, and a
  Thrasios draw when nothing else is castable. rog_lines records line, missing, next and turns every time.
- Replay of all own-turn main-phase rows of the 24 goldfish RogThras seats (136 turns): turns with a planner step
  32 recorded (the tp-b7 replay matches the record exactly), 122 now. The rest: an engine already assembled and
  lethal on board (1fe9 T8), or no line piece, tutor, mana card, commander or Thrasios mana in hand.
- Green Sun's Zenith (c30d RogThras1 rows 107-112): the X-tutor payment left Mox Amber out always (it made no mana
  beside Shang-Chi alone in g01-ca4a). It is now left out only when we control no coloured legendary creature other
  than Shang-Chi. The reference's X tutors also get the planner's target and X = its mana value.
- Squirrel Girl engine (f2f4 rows 154-168): "ready" now means the activations run away from the untapped mana we
  have (squirrel_runs: S doubles, each new Squirrel taps for one); the dig activates Squirrel Girl before Thrasios.
  With nothing untapped the Samut finish is no longer announced.
- Searches into hand (Spellseeker): the target line's missing piece that no tutor in hand reaches is taken first, the
  piece itself if offered, else a tutor that finds it (c30d 128: Green Sun's Zenith; 65ff 41 and 1704 92: Crop
  Rotation). 65ff RogThras1 row 69 still takes Snap: the Witness line missed Witness and Snap, neither reachable, and
  Spellseeker is the only tutor in the list for Snap.
- Gamble (4705 row 42-46, verified: the Gamble resolved, Oboro was found and the random discard took it, one card
  in seven): the line's own land is the land drop before Gamble (Talon Gates, not City of Brass).

## Round 7 (tr-r07): committing to a line (I-001 / F-119)

Branch `wip/rog-planner-commit` (from `cedh-agent-v1` 239f5de). Tests: `tests/test_rogthras_lines_4.py` (rows in
`tests/fixtures/rogthras-lines-4.json`). Statistics script: `scripts/rog_flip_stats.py`.

### What the records showed (scripted, all 24 RogThras goldfish seats of tr-r07, 141 own turns with a planner record)

`python scripts/rog_flip_stats.py "runs/tr-r07-gf-*" --replay`:

| measure | tr-r07 record (tp-b8) |
|---|---|
| seats with a cross-turn line change | 16 of 24 |
| own turns whose target differs from the previous turn's | 20 |
| own turns with a change inside the turn | 30 (44 changes) |
| own turns where some missing piece of the target is in no tutor's reach | 114 |
| own turns where every missing piece of the target is out of reach | 66 |
| own turns with a castable tutor never cast | 30 (Finale 10 by design, GSZ 7, Chord 6, Invasion 5) |
| own turns with a cast that served no line, tutor or mana | 63 (81 casts; Mockingbird 9, Magus 6, Marwyn 6, Nantuko 6) |

Flip triggers (cross-turn): 10 of 20 had the same missing count before and after (a tie), 7 a line with fewer missing,
3 a line with more missing. Root causes found in the code:
1. `_budget_left` cleared the turn's memory at every turn change, `target` included, so the "keep the previous target
   on ties" rule of tp-b8 only ever worked inside a turn; each turn chose afresh and ties went to the table's
   priority (squirrel 4 > witness 3 > oboro 2).
2. The rank was the count of missing pieces (a piece in hand half), minus one when anything could be done for the line
   now. A blue land in hand made the Witness line "nearer" until the land was played (most in-turn flips), and a line
   whose pieces no tutor reaches ranked like one with tutors in hand.
3. An assembled Cradle loop below break-even dropped out of the candidates (no missing pieces), so the planner
   switched to another line (a374, e90e, c548).

### The design

* **Commitment.** `target` (and `target_since`) survive the turn change. `target_line` holds the committed line
  unless another line's estimate is at least `SWITCH_MARGIN` = 1.0 lower, or the committed line is impossible (a
  missing piece has no card left in the library or a zone it can be used from). Every record says `commit`: held,
  committed, or switched from X (estimate) to Y (estimate).
* **Estimate** (`_estimate`, seat-visible only: our hand, battlefield, graveyard, command zone, the library as the list
  minus what we see, untapped sources). Per missing slot: in hand 0.5 if castable / the land drop now, else 1 (a
  second land in hand waits a turn more); a tutor in hand that finds it 0.5 to the battlefield, 1 to the hand, +0.5 if
  not payable now, +0.5 for Gamble; a tutor in hand that finds a tutor in the library that finds it 2 (Finale never a
  link); otherwise a draw, costing `DRAW_BASE + DRAW_OUTS / outs` = 3 + 4 / outs, where outs are the library cards
  that fill the slot or are a tutor that finds one (a creature piece has about seven, Gaea's Cradle or Talon Gates
  four, Snap three), if a card for it is still in the library, else impossible (10). Each
  tutor serves one slot (`_assign`: cheapest assignment, exhaustive). Finale counts only for the last missing creature.
  A Cradle line adds the creatures it is short of a net-positive iteration once assembled (`body_need`: Witness 5,
  Oboro 6, 5 with a reducer or a creature Springheart Nantuko), 0.25 per creature in hand and 0.5 per creature not in
  hand. Mana: the steps' mana (cast costs, tutor cost with X, the cast after a tutor to hand) against
  `mana_per_turn` (untapped sources' best ability, tapped lands and mana permanents one each, Cradle its creatures),
  growing by one a turn: each further turn of mana adds one. Locks that stop a line add 10 (as before).
* **Steps** (develop, unchanged order otherwise): land, Rograkh, free rocks, the line's piece, a tutor for a missing
  piece, then, new:
  - **bodies** when the committed Cradle line has every piece and is short of creatures: castable creatures, mana
    creatures first, cheapest first, Rograkh and Thrasios included; never a goldfish interaction card (Collector
    Ouphe) or a creature that changes control as it enters (Gilded Drake). Record `next: body <card>`.
  - **side tutor** when nothing is castable for the committed line: a tutor in hand (not Finale or Gamble) for the
    nearest other line's piece. The commitment is unchanged (`side` in the record).
  - **dig first**: when every missing piece of the committed line is a draw, the Thrasios draw is taken before casts
    that serve no line (lands, line pieces, tutors, mana permanents, ramp, cost reducers, and creatures for a Cradle
    line still come first).
* **Searches** (`search_pick`): the offered line piece or tutor after which the nearest line is nearest (the committed
  line counted `SWITCH_MARGIN` nearer); no improvement or a tie: the tp-b8 rule (`_search_pick_slots`).

### Effect on the recorded boards (replay; first-step counts: later rows still show the recorded boards)

Same 24 seats, rows fed in order through one agent per seat (memory kept across turns as in a live game):

| measure | tp-b8 code | this branch |
|---|---|---|
| cross-turn target changes | 19 | 11 |
| own turns with an in-turn change | 22 | 12 |
| own turns per target line (squirrel / witness / oboro) | 53 / 46 / 42 | 49 / 26 / 66 |

Every remaining change is either the committed line becoming impossible (a piece discarded, dead or exiled: e90e
RogThras1 T7, fa96 T2, e534 T6) or another line becoming at least 1.0 nearer after a draw. Planner steps in the
replay: land 100, line piece 97, tutor 23, Thrasios 22, side tutor 11, body 1 (bodies are rare because the recorded
boards seldom hold a castable non-interaction creature while a Cradle loop is assembled).

Two tp-b8 test expectations changed with the estimate (tests/test_rogthras_lines_3.py): 8680 rows 29/50 still cast
Sylvan Scrying but for the Oboro line's Talon Gates (one as a side step); c30d row 107 now casts Green Sun's Zenith
for Eternal Witness (X = 3; the Witness line is nearer on that board), and the tp-b8 regression (Mox Amber in the X
payment, X = 4 announced for Squirrel Girl) is kept on a copy of the row with Eternal Witness in the graveyard;
1704 row 92's Spellseeker may take Green Sun's Zenith or Crop Rotation (neither is Snap).

### Not modelled / unproven

* Eternal Witness returning a dead piece (a piece in the graveyard makes its line impossible).
* The mana estimate ignores colours and Shang-Chi's creature-only mana.
* A line whose pieces are all in place but which is not ready for reasons other than creatures (Squirrel Girl with too
  little mana) is not a candidate: the planner picks another line, as before.
* Live play: see the replay results in the branch report (tr-r07rp-rogplan-*).

### Live replays of the original seeds (build 4a38b119, `train_round.py --seed 1724 --number 7 --only <cell> --port-base 29000`)

Runs are in `runs/tr-r07rp-rogplan-<cell>`. Other seats run at the same build, because the change only touches the RogThras pilot.
Results are compared with `scripts/compare_games.py`, `scripts/rog_flip_stats.py` and a per-seat first-difference script.

| Cell (original) | Original result | Replay result | First difference | RogThras planner effect |
|---|---|---|---|---|
| gf-fresh-dup-Kinnan+RogThras (e90e) | Kinnan2 won own turn 9 | Kinnan2 won own turn 8 | Kinnan1 index choice, T1; the board diverges on Kinnan1's T2 | RogThras1 held oboro for T1–T6 (the original flipped to witness on T2–T4). It reached Oboro on T6 but was one creature short with no body in hand. No win. |
| gf-seen-dup-RogThras+Sisay (c548) | **RogThras2 won own turn 9** | Sisay2 won own turn 10 | RogThras2 T4: Formidable Speaker fetched Oboro, where the original fetched Witness (planner-caused) | **Worse.** At 4a38b11 oboro and witness were tied at 7.0, so commitment kept oboro, and Gaea's Cradle never came. The original's Witness line won on T9. RogThras1 assembled Witness + Snap on T5, dug without finding a kill, then switched to squirrel when witness became impossible. |
| gf-seen-dup-Kinnan+RogThras (e9ea) | Kinnan2 won own turn 9 | **RogThras2 won own turn 9 (game turn 26)** | Kinnan2's attack choice, T3 | RogThras2 kept squirrel from T4 to T8 and won through it. RogThras1 held oboro for T1–T5. |
| gf-fresh-dup-RogThras+Sisay (77b9) | RogThras2 won own turn 9 | Sisay2 won own turn 6 | RogThras1's board, T1 (engine; the old-code replay in tr-r07det also diverged on T1) | Neither seat flipped across turns. The game ended on own turn 6, before either RogThras seat could get there. |
| gf-seen-dup-BlueFarm+RogThras (a374) | BlueFarm1 won own turn 3 | BlueFarm1 won own turn 3 | none | Identical game. BlueFarm wins too early for the change to have any effect. |
| gf-fresh-dup-BlueFarm+RogThras (4bd2) | BlueFarm1 won own turn 5 | BlueFarm1 won own turn 5 | RogThras1 T2: Speaker fetched Oboro, where the original fetched Squirrel Girl | No effect on the outcome. |

RogThras won 2 of the 6 original games and 1 of the 6 replays. The numbers are too small and the engine divergence too large to call that better or worse. The c548 loss is the one change clearly caused by the planner.

That tie led to the follow-up in dfbdb6c: a draw now costs 3 + 4 / outs instead of a flat 5. In the c548 T4 state, Cradle costs 4.0 for both lines and the two lines still tie at 6.0, so commitment would still pick Oboro. The follow-up does not fix c548.

What it does change: on recorded boards, squirrel targets rise from 34 to 49 turns, against 53 for the old code, and Cradle-dependent witness and oboro targets fall. The c548 and 4bd2 replays were not rerun on dfbdb6c.

**The line_bench scenario** `scenarios/rogthras/commit-squirrel-dff9.toml` (dff9 row 247: get Squirrel Girl, Shang-Chi and Enduring Vitality onto the battlefield in two own turns):
- On dfbdb6c, the first three attempts failed at the engine (join_table: bridge processor shut down) before any decision was made. The retry on port base 29500 **passed** after 97 decisions.
- The old planner (239f5de) **also passed** (65 decisions). The scenario therefore demonstrates that the line can be executed, but it does not tell the old planner from the new one. The pilot draws and plays live cards, so the recorded misstep, Nature's Rhythm for Witness, did not recur on the old code either.

**Still unproven**
- No replay shows a RogThras win sooner than in the original game.
- Commitment can lock onto a line whose last piece is a Cradle draw when another line ties (c548).
- The body step was reached once on 141 recorded turns.

### Tie rules and "assembled this turn" (c848047, ded9f3e)

**c848047, ties within the margin:**
- Among lines within SWITCH_MARGIN of the nearest, only those with the fewest draw-only pieces are candidates. A draw-only piece is one that no tutor in hand reaches. The rule applies to the first commitment and to holding a line.
- A held line gives way to another that is nearer or equal, has as many draw-only pieces, shares one of them, and has a higher table priority. In c548 T4, witness (priority 3) beats oboro (priority 2) because both wait on Gaea's Cradle. Priority is fixed, so this cannot flap between turns.
- search_pick scores each card on offer by what target_line would pick afterwards: fewest draw-only pieces first, then the estimate. It starts from the line target_line picks now, so Formidable Speaker follows the same rule.

**ded9f3e, `Distance.this_turn`:**
- A line counts as assembled this turn when every missing piece is payable now: in hand and castable, or reached by a payable tutor in hand that is neither Gamble nor a tutor chain. It must also have no creature shortfall, and its steps must fit this turn's mana.
- Such a line beats a held line that is not. The case is seen-single g06 T5: Squirrel Girl through Speaker, with Samut in hand filling Shang-Chi's slot and Enduring Vitality in play, estimated 1.5. Witness was held at 2.0 by the margin.
- In the c848047 replay, Speaker went out as a side tutor and Samut was discarded to it. The recorded tp-b8 pilot won that game on its turn 6.

**Tests:** c548 seat 2 rows 103 and 109, a unit test of the first commitment, and 69d3 seat 1 row 162. Each fails on the commit before its fix and passes after.

**Live replay of all 18 RogThras goldfish games on c848047** (`runs/tr-r07rp2-rogplan`; `gate.md` comes from `gate_compare.py --old runs/tr-r07`):
- RogThras won 2 of 18 games, against 5 in tr-r07: own turns [5, 9] against [6, 6, 9, 9, 9]. 8 games had a different winner. For comparison, the noise run tr-r07g-b8 had 5 different winners in 24 games with RogThras's win count unchanged.

How the four lost RogThras wins break down:
- **seen-single g06:** caused by the planner (the hysteresis held witness; fixed in ded9f3e).
- **c548:** the T4 fix held: Speaker fetched Witness, as in the original. The original then drew Crop Rotation for Cradle on T6, but the replay's draws had diverged by then (the first difference was on T1, seat 0), and Cradle never came.
- **fresh-single g04:** RogThras's own play matched the original decision for decision through T5. Sisay won first after Kinnan's attack choice diverged on T3. This is noise.
- **77b9:** RogThras2 matched the original through T5. Sisay1 won on its own turn 7. This is noise.

The one new RogThras win was fresh-single g01: RogThras on own turn 5, where BlueFarm won on turn 6 in the original.

Flips in the live records (rog_flip_stats on runs/tr-r07rp2-rogplan-gf-*, 24 RogThras seats):

| | tp-b8 live | c848047 live |
|---|---|---|
| Seats with a flip between turns | 16 | 12 |
| Turns with a flip between turns | 20 | 13 |
| Turns with a flip within the turn | 30 (44 flips) | 21 (28 flips) |

On recorded boards, ded9f3e gives 15 flips between turns and 9 turns with a flip within the turn.

**Live replay of the same 18 games on ded9f3e** (`runs/tr-r07rp3-rogplan`, `gate.md`):

| | tr-r07 (tp-b8) | c848047 | ded9f3e |
|---|---|---|---|
| RogThras wins (of 18) | 5 | 2 | 4 |
| Winning own turns | 6, 6, 9, 9, 9 | 5, 9 | 5, 6, 7, 9 |
| Median winning own turn | 9 | 7 | 6.5 |
| Games with a different winner from tr-r07 | n/a | 8 | 7 |
| Live seats with a flip between turns | 16 | 12 | 12 |
| Live turns with a flip between turns | 20 | 13 | 15 |
| Live turns with a flip within the turn (flips) | 30 (44) | 21 (28) | 23 (31) |

On ded9f3e:
- **seen-single g06:** the pilot switched to the Squirrel line through the "assembled this turn" rule and won on own turn 6, the same result as the original. This fix is validated against its original seed.
- **New RogThras wins:** fresh-single g01 (own turn 5, where BlueFarm won on turn 6 in the original) and fresh-single g02 (own turn 7, where Sisay won on turn 8).
- **Lost RogThras wins:**
  - fresh-single g03 (Sisay won on turn 7; the original RogThras win was on turn 6).
  - c548 (Sisay2 won on turn 9; the game first diverged on T2, seat 3).
  - 77b9 (Sisay1 won on turn 8).
  - These were not traced decision by decision on ded9f3e. On c848047, g04 and 77b9 were noise: RogThras's play matched the original until another seat won first.

Against the noise reference (5 of 24 winners changed, per-deck win counts unchanged), losing one win in 18 games is within noise. The win turns are earlier (median 6.5 against 9), but four wins cannot establish that. No faster goldfish performance is claimed.

## wip/rog-routes: I-030, I-043 and draw-the-deck parity

Card texts below come from the agent catalogue (`data/catalogue/lab-decks-v1.json`). Unit tests are in
`tests/test_rogthras_routes.py`, using rows from `tests/fixtures/rogthras-lines-5.json`. Scenarios are in
`scenarios/rogthras/`.

### Squirrel Girl + Earthcraft (I-043, task 1): written out, blocked by the bridge

The cards:
- **The Unbeatable Squirrel Girl** {1}{G}{G}{G}, a 4/4 Squirrel. When it enters or attacks, it makes a 1/1 Squirrel. Its activated ability costs {1}{G}{G}{G} and creates X 1/1 green Squirrel tokens, where X is the number of Squirrels you control.
- **Earthcraft** {1}{G}: "Tap an untapped creature you control: Untap target basic land."
- **Forest**, the only basic land in the list that makes {G}. The deck's one Island pays only the generic {1}. Dryad Arbor is not basic.

The loop, with S Squirrels and a Forest on the battlefield:
1. Tap Forest for {G}, which floats.
2. Activate Earthcraft by tapping a Squirrel. No haste is needed, because the cost has no {T}. Untap Forest. This goes on the stack and resolves.
3. Repeat steps 1-2 until the pool holds {1}{G}{G}{G}. That takes four Squirrels.
4. Activate Squirrel Girl. Each activation doubles the Squirrels.

Each activation therefore nets S - 4 green, and the new tokens pay for the next one. With Samut, Hazoret's Champion the untapped Squirrels attack with haste. Without haste, the mana is the outlet: Thrasios draws, or Finale. Each green costs one Earthcraft activation, which is about three decisions (choose, target, pass to resolve), so the line is limited by the interaction budget.

Why there is no executor:
- The bridge never lists a mana-only permanent at priority. In `BridgePublishedQueryBuilder.java`, around lines 372-378: "mana-only objects stay out of the list (the payment flow taps them)". A choice id must be one of the projected choices (`BridgeDecisionFlowService.applyChooseAction`). So the pilot cannot tap Forest and float its {G} at priority (step 1).
- Earthcraft's ability is not a mana ability. It uses the stack, so it cannot be activated inside a payment either. Each `GAME_PLAY_MANA_AUTO` message takes one `mana_plan` entry (one tap or one pool word), so a cost can tap Forest only once.
- The records agree. Earthcraft's "Tap an untapped creature you control: Untap targe..." was offered as an activation thousands of times in the training runs and never chosen, and no record shows the prompt order of a resolved activation.

The line therefore keeps `steps = []` in `data/csi/rogthras-lines.toml`, and the planner never targets it (test: `test_squirrel_earthcraft_stays_out_of_the_planner`). The bridge change it needs, proposed for the engine rebuild, is to list basic lands' mana abilities at priority as `activate` choices (or add a "mana" action that floats one source's mana). After that change, the executor would follow the Oboro pattern: tap Forest at priority, Earthcraft targeting Forest with a Squirrel as the cost (a `tap_cost_target` answer), and Squirrel Girl when the pool holds {1}{G}{G}{G}.

### Candelabra of Tawnos / Magus of the Candelabra (I-043, task 2)

The cards: Candelabra {1} artifact and Magus {G} 1/2 creature both have "{X}, {T}: Untap X target lands."

- **`untappers(b)`, `untap_bonus(b)`, `untap_step(b)`.** An untapper counts when Gaea's Cradle and at least two creatures are on the battlefield, the untapper is untapped, and it is not under "can't use activated abilities" (Collector Ouphe). Magus also needs to be free of summoning sickness or have ability haste (Shang-Chi, Samut). Each untapper is one more Cradle tap: N - 1 more green. The step announces X = 1 and targets Cradle. If Cradle is untapped, the payment taps Cradle itself (N green: one pays X, N - 1 float). Otherwise it is paid outside the loop's reserve.
- **Prompts.** `_prompt` answers the X prompt with 1 and the land target with Cradle (`mem["untap"]`, once per step). `_hold_stack` lets the ability resolve.
- **Where it is counted:**
  - `mana_per_turn`, which feeds the planner's turn-mana estimate.
  - Finale's `have`.
  - The Squirrel army's payability: `army_unpayable` is re-checked with N - 1 green per untapper.
  - `mana_card` (Candelabra is "free" with Cradle and two creatures; Magus is a "dork").
  - The planner's new step 3b: when nothing in hand is payable for the committed line, but the untap would pay its next piece or tutor, it untaps Cradle first.
- **Where the executor uses it:** in the dig, before a loop iteration when the pool cannot pay a draw; in the army, when Squirrel Girl's activation cannot be paid; and in the Finale and assemble branches when the payment is short.
- **Tests:** `test_magus_untaps_cradle_in_the_mana_count_and_the_oboro_estimate`, `test_candelabra_under_collector_ouphe_is_not_counted`, `test_the_dig_takes_magus_before_a_loop_iteration_when_the_pool_is_short` (which also covers the X and target prompts), and `test_candelabra_pays_the_second_squirrel_girl_activation_for_the_army`. The army test is a synthetic board, with Cradle and five creatures against opponents at 3 life: one activation is short, the Candelabra untap pays the second, and without Candelabra no win is claimed.
- **Scenario:** `untap-candelabra-army.toml`.

### Chatterstorm (I-043, task 3)

The card: Chatterstorm {1}{G} sorcery. "Create a 1/1 green Squirrel creature token. Storm."

- **Storm count.** `csi_casts` (player.py) counts every spell we cast this turn. It is a floor for storm, because it does not count opponents' spells.
- **Finale shortfall.** When Finale of Devastation is short of attackers past the blockers and Squirrel Girl does not double, Chatterstorm with `short - 1` copies fills the gap. Without an engine, the storm must already be there. The Witness loop casts two spells an iteration. Chatterstorm is cast before Finale, so Finale's +X/+X and haste reach the tokens.
- **`chatter_army`.** With Samut, Hazoret's Champion on the battlefield or castable, and an unbounded engine, the loop's storm and Chatterstorm make enough hasty Squirrels for every life total past the blockers.
- **What is not modelled:** under Deafening Silence, Chatterstorm is not used. Storm from the opponents' spells is not counted. Other engines than Witness (Oboro) add no storm.
- **Tests:** `test_chatterstorm_fills_finales_attacker_shortfall_from_the_witness_loops_storm` and `test_chatterstorm_with_samut_on_the_battlefield_is_a_storm_army`.
- **Scenario:** `chatterstorm-finale-blockers.toml`.

### Draw-the-deck parity with Kinnan (task 4)

With a Cradle loop running (`CUSHION_LINES`), Thrasios on the battlefield or castable, and a kill verified this turn, the plan is `dig` with `then = <finisher>`: "digs the deck first, then wins this turn (X verified)". Thrasios draws until one of these stops it:
- the library is down to `rog_dig_keep` cards (default 1: one card is kept for the next draw step, because every RogThras kill is a combat kill; 0 empties the library);
- the interactions left would drop below the kill's own estimate + `cushion.MARGIN` (40) + one draw's cost (`draw_cost`, which includes opposing Smothering Tithe taxes);
- 100 s of wall time since the turn's first rog decision (`rog_dig_seconds`, Kinnan's `KINNAN_DIG_SECONDS`).

The stop is recorded in the decision record's `rog_lines.dig`: draws, stop, library, budget, seconds and protected. Then the kill goes.

Other rules:
- **Dig floor.** With a verified kill, the dig's library floor is 0. Without one, it stays `DIG_RESERVE`, so the library is never emptied without a kill this turn.
- **Squirrel engine excluded.** Its mana is its attackers, so its kill goes at once.
- **Creatures before Finale.** They come from hand, cheapest first, each tried once a turn. The pilot skips interaction cards, control-exchange creatures, X costs, and Witness and Snap. A creature is cast only while Finale's {G}{G} and the lethal X stay payable without tapping an attacker, the interactions keep the kill's estimate + MARGIN, and the turn is under 180 s (`rog_turn_seconds`).
- **Creatures during the dig.** In a Cradle loop with net under 3, a cheap creature from the drawn cards raises Cradle's N.
- **Protection.** In interactive games only (`csi_goldfish = 0`), once a turn, before the kill's loop or finisher: Veil of Summer or Silence (`strategy.PROTECT_SPELLS`; the list holds Veil). It is paid outside the loop's reserve, and not under Deafening Silence. Switch: `rog_protect`.
- **Taxes.** Opposing taxes are paid from the pool while a loop runs (`cushion.loop_running`).
- **Switch:** `rog_draw_deck = 0` turns the dig off.
- **Tests:**
  - `test_13f8_471_a_verified_kill_draws_the_deck_first`
  - `test_the_dig_stops_at_an_empty_library_then_the_kill`
  - `test_the_dig_stops_on_the_interaction_budget_keeping_the_kill`
  - `test_the_dig_stops_on_wall_time`
  - `test_no_verified_kill_keeps_five_cards`
  - `test_bodies_before_finale_keep_its_green_and_lethal_x`
  - `test_protection_first_only_in_interactive_games`
- **Scenario:** `drawall-witness-magus.toml`.
- **Changed tests:**
  - `test_r1_oboro_taps_an_untapped_cradle_rather_than_wasting_the_untap` now expects Veil of Summer first (interactive), then the Oboro step with the dig off.
  - The 6076-552 half runs with `rog_protect = 0, rog_draw_deck = 0`.

### I-030 (task 5): a verified kill is finished first

**13f8 RogThras1 rows 471-476 (own turn 7).** Row 471 reported "Finale X=27: 8 attackers for 8 needed". After Snap resolved, Eternal Witness was in hand, the attacker count was 7, and row 476 dug ("digs (not a verified win)"). Finale was never cast.

Two fixes:
- **The kill search counts the bounced Witness.** In the Witness loop, Witness in hand and not on the battlefield is the loop's next cast and an attacker under Finale's haste. The Finale branch recasts it before anything else.
- **The verified kill is latched for the turn (`mem["latch"]`).** If a later re-check does not see the kill, the loop's own step is taken, recorded as `latched`, for at most `LATCH_STEPS` (8) steps while the engine is ready. Only then does the dig or a development play get a turn.

**846b (rows 196-209).** Finale went at X = 2 for Oboro. That is kept: Finale as the last missing creature's tutor is the planner's rule. Once Samut, Hazoret's Champion is drawn, `finisher_in_library` counts Squirrel Girl, and Green Sun's Zenith counts when Girl is in the library. Chatterstorm counts with Finale in hand or Samut ready. The plan is then `assemble`: Green Sun's Zenith X=4 for Squirrel Girl, where the record shows Shang-Chi cast and "no finisher left".

Tests: `test_13f8_476_the_bounced_witness_keeps_the_verified_finale_kill`, `test_13f8_a_latched_kill_survives_a_re_check_that_misses_it`, `test_846b_209_samut_drawn_green_suns_zenith_finds_squirrel_girl`, `test_finisher_in_library_counts_squirrel_girl_once_samut_is_drawn`. Each fails on cca477d and passes after.

### Line bench (19 Dec 2026)

All runs used `scripts/line_bench.py --deck rogthras --agent-config configs/agents/csi-001-basic-goldfish.toml --shards 2 --port-base 34000 --interactions 3000 --max-decisions 6000`, with `--only` set to the four scenarios below. `cushion-finale-witness` was included as a regression check.

| Run | chatterstorm-finale-blockers | cushion-finale-witness | drawall-witness-magus | untap-candelabra-army |
|---|---|---|---|---|
| rog-routes-1 | PASS, 412 s, 1421 decisions | PASS, 207 s | FAIL (no win) | FAIL (won own turn 2) |
| rog-routes-2 | PASS, 70 s, 615 decisions | PASS, 256 s | FAIL (no win) | PASS, 21 decisions |
| rog-routes-3 | PASS, 74-83 s | PASS, 147-156 s | PASS, 26-32 s | PASS |

What each run showed, and the fix that followed:

- **rog-routes-1, untap-candelabra-army.** The scenario was wrong, not the code: it had four creatures, so the board was one activation short even with Candelabra. The planner correctly reported "activation 2 of 2 cannot be paid". Birds of Paradise was added.
- **rog-routes-1, Chatterstorm.** It was cast after the dig, at storm ~210, and the copies took 280 s to resolve. Chatterstorm is now cast in the dig as soon as our casts reach the storm Finale's shortfall needs. The tokens then also raise Gaea's Cradle's N. In rog-routes-2 the game took 70 s, against 412 s.
- **rog-routes-1, drawall.** The progress guard ("no progress in 24 steps") abandoned the dig after 14 draws. The general measure's first element, hand + pool / 4, fell while the dig spent its pool. The reference then cast Mockingbird with the loop's mana, and Finale was discarded at cleanup. Two fixes:
  - A Thrasios dig is now measured by the library alone (`_stalled`).
  - A dig before a verified kill that has no next step, or stalls, stops, and the kill goes now (`dig abandoned: ...`).
- **rog-routes-2, drawall.** The dig stalled at 14 draws again. The fallback worked, but the kill's loop netted nothing. Snap paid with "Tropical Island, Gaea's Cradle" tapped only Tropical Island, so Cradle stayed untapped and Snap's untap was wasted. Snap's payment now lists Cradle first (`snap_payment`).
- **rog-routes-3.** All four scenarios won on own turn 1. Two digs still ended "dig abandoned: no progress in 24 steps" (drawall after 14 draws, Chatterstorm after 41), and the kill fallback won both games. The cause was the same in both: Thrasios's draw put Talon Gates of Madara onto the battlefield, and the Staple adviser counted Talon Gates' own enter trigger on the stack as a threat. It phased out Thrasios "to dodge the object on the stack", and Thrasios was never offered again. The Staple package is frozen (reference-v1, `tests/test_reference_freeze.py`), so the fix is in `rogthras._prompt`: Talon Gates' phase-out with only our own objects on the stack targets nothing (test: `test_talon_gates_does_not_phase_out_our_dig_outlet`, row 5541-151). Talon Gates is only in the RogThras list. The Staple adviser's rule (`threatened = bool(s.view.stack)`) is still wrong for any future deck with Talon Gates: it belongs in the next reference version.
  - Not yet re-run live: the engine was being rebuilt.

- **rog-routes-4, on the rebuilt engine (patch 0013, code 333db9d): 3/4.**
  - drawall-witness-magus now digs its full 100 s and wins (1163 decisions, 155 s), which confirms the Talon Gates fix live.
  - chatterstorm-finale-blockers failed with engine_stall (620 s). Its dig drew 52 cards, then the kill broke in three places, each fixed in f139e7d (3 tests, fail before / pass after):
    1. **Finale branch.** The plan counted 0 iterations, because its mana included the attackers', and the step said "no engine runs" with the Witness loop on the battlefield. The reference then cast Valley Floodcaller, Samut, Tyrant of Naktamun and the rest, and spent Finale at X=41 for Shang-Chi. Now the loop on the battlefield runs (`engine_line`).
    2. **`_hold_stack`.** It read `stack[-1]`, but the records list the top first (I-024). With our own trigger above Snap, the reference cast Nature's Rhythm mid-loop. Now the pilot passes when every object is ours and one is the loop's.
    3. **`samut_squirrel_army`.** It looped the engine to 850 floating green while Squirrel Girl's activation was not offered, an engine state after Samut, Tyrant of Naktamun gave our spells split second. That state is not understood. The step now stops once the pool already pays the activations.

- **rog-routes-5 (f139e7d, chatterstorm-finale-blockers only): FAIL, "lost (draw from empty library)".**
  - The three rog-routes-4 fixes held. The dig drew all 89 cards, creatures were cast before Finale, Finale resolved at X=73, and 21 attackers were declared.
  - With the Squirrel Girl attack trigger on the stack, the reference flashed Valley Floodcaller and then cycled Cloud of Faeries. RogThras lost to the empty library before combat damage.
  - Two fixes:
    1. Outside the main phase, with an empty library and only our objects on the stack, the pilot passes (no card draw).
    2. A draw-the-deck dig keeps one card (`rog_dig_keep = 1`; 0 draws every card). Every RogThras kill is a combat kill, so one card covers the next draw step if the attack does not kill.
  - Both have tests (rows 1d38-1100/1101), failing before and passing after.

Time and decisions in rog-routes-3:
- **Draw-the-deck.** About 14-24 decisions a draw. The cushion scenario drew 35 cards in its 100 s bound and then won at 147 s.
- **Chatterstorm.** One cast, few copies.
- **Candelabra.** One untap (X = 1); the army won in 21 decisions.

### Not verified without a live game

- The untap prompts are confirmed live in the bench. Magus asked "Announce the value for {X}", then "Select a lands (1 targets)", answered with Gaea's Cradle. Candelabra asked only for X; the engine chose its one legal target itself, because Cradle was the only tapped land.
- How long a full RogThras dig takes. Each Thrasios draw costs about 14-26 decisions in the Witness or Oboro loops, so the 100 s bound and the interaction budget will usually stop it well before an 80-card library is empty.
- Whether `csi_casts` matches XMage's storm count. It misses opponents' spells, which is safe, and copies are not casts.

## Round 8 (tr-r08, build tp-b9): spare mana, tutor order, X spells, Chatterstorm

RogThras won 1 of 12 goldfish seats. Branch `wip/r08-rog`. Tests: `tests/test_rogthras_lines_r08.py` (rows in
`tests/fixtures/rogthras-lines-r08.json`; every test fails on tp-b9).

### What the records showed

- **The target line rarely flipped without cause.** Across the 11 goldfish losses the development target changed
  about once a game, each time by the margin rule (a tutor or a draw made another line clearly nearer). The
  "flips" in the verdicts are mostly the reference's own `[assembly]` tutoring for other lines while the planner
  returned nothing.
- **Mana went to off-line casts, not digs.** With the committed line one draw short, the dig waited while any
  "useful" cast was offered. Every creature counted for a Cradle line, every mana-producing rule counted as ramp
  (Elvish Spirit Guide's exile-from-hand, a land's channel). The planner then left the choice to the reference,
  which cast Rhystic Study, Samut, Ragavan, Flesh Duplicate (c11b T5, ecdf T4, 6068 T6-T9).
- **Tutor order ignored the estimate's assignment.** c11b row 259: Nature's Rhythm (first by name) took Enduring
  Vitality, which Pia also finds. Shang-Chi, which only Rhythm found, stayed missing on T7.
- **Wan Shi Tong (F-075).** 60c6: {U}{U} from Minamo plus Talon Gates, whose any-colour mana costs {1} more, so it
  cannot be paid. 6068: the reference's plan named one colourless source, and the generic X prompt announced
  X = 4 from "available mana" (the payer covers X = 1). The engine undid each cast without an event.
- **Chatterstorm (F-074).** It never had a winning use in these games (no engine assembled with it in hand), and
  it was discarded at cleanup twice (e91e) as "the least useful".

### The rules

1. **Tutors follow the assignment** (`assigned_tutors`): a tutor is cast for the slot `_estimate` / `_assign`
   counted it against.
2. **Digs before off-line casts** (`rog_dig_first`): when nothing payable advances the committed line, the only
   casts that still go before a Thrasios dig are lands, lasting mana, line pieces, tutors and cost reducers. A
   Cradle line's creature also goes first, but only while the loop is short of creatures and it costs 2 or less.
   If such a cast exists and the reference could pick an off-line one instead, the planner casts it itself. With
   Candelabra or Magus able to untap Gaea's Cradle (three or more creatures), the untap comes first.
3. **Off-turn digs** (`rog_eot_dig`): mana still open on an opponent's turn goes into Thrasios draws.
   - Goldfish: any opponent's turn, stack empty, outside combat.
   - Interactive: only on the turn of the player just before us (learned from the active player), after combat,
     and only with no interaction castable.
   - Never with a draw punisher (Orcish Bowmasters) on the table, and never at `DIG_RESERVE`.
4. **X spells** (`guard_x_spell`, `x_vetoes`, `rog_x_veto`): any X spell the reference casts gets the planner's
   explicit payment, and the X prompt announces the X that payment covers. If even X = 0 is unpayable, the cast is
   vetoed. Convoke spells are exempt.
5. **Discards keep the lines** (`discard_keep`, `rog_discard_keep`): a line piece, tutor, Finale, Samut or
   Chatterstorm is never discarded while another card can go. In goldfish, an interaction card goes first.
6. **Chatterstorm kick** (`chatter_kick`, `rog_chatter_kick`): Squirrel Girl with the grant and ability haste,
   and too few Squirrels for the doubling to run. Chatterstorm is cast when its 1 + storm Squirrels make the
   doubling run away.

### Candelabra / Magus and draw-the-deck in these games

- **Draw-the-deck** (`rog_draw_deck`) had no chance in any goldfish loss: no unbounded engine was ever assembled
  (every planner record is `none`).
- **Candelabra untaps** were available on three boards and went unused:
  - e91e RogThras2 T6: five or six creatures and the Oboro line one draw short. Rule 2 now untaps before the digs.
  - c499 T4-T5 and 8de6 T4-T5: Candelabra was on the battlefield with Cradle, but no line piece was payable with
    the untap and no dig followed.
