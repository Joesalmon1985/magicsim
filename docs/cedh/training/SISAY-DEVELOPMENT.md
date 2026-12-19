# Sisay development planner (csi/sisay_dev.py)

Branch wip/sisay-development, from tp-b4. Addresses F-061 (search unused), F-062 (low-impact fetches) and F-067
(Sisay not cast) of training round 2. Switch: `csi_sisay_dev` (default 1). Not played in a live game yet.

## The goal

The planner works backwards from the board `sisay_convert` already turns into a win: Derevi, Empyrial Tactician
and Emiel the Blessed on the battlefield, a net-positive repeatable source (Gaea's Cradle with four or more
creatures, or Bloom Tender making four or more colours), and Sisay out to fetch Mount Doom (or Mount Doom out).
When Derevi and Emiel are both out and the executor has a useful plan, the planner is silent.

## The model (seat-visible)

* **Power.** The engine's own number when Sisay is out, and its line "Colors among other legendary permanents
  you control: N (...)"; otherwise 2 + the colours among our other legends (catalogue mana costs; hybrid counts
  both colours). The search text, as the engine reports it: "{W}{U}{B}{R}{G}: Search your library for a legendary
  permanent card with mana value less than {this}'s power, put that card onto the battlefield". At a search prompt
  the power is read from the prompt itself ("... mana value less than 6").
* **Mana units.** Each source's one tap as units, each the set of colours it can be: duals two colours, Treasures
  and City of Brass all five, Sol Ring two colourless, Cradle one green per creature, Bloom Tender one unit per
  colour it reports. Exotic Orchard takes the colours the opponents' lands make; a fetch land the colours of the
  deck's lands of its two types still in the library. Payment is an exact matching of pips to units, then
  generic from the rest. Kinnan adds a generic-only unit per nonland tap; Agatha's Soul Cauldron lets any unit pay
  Sisay's search; under any Collector Ouphe artifacts make nothing.
* **Now and next turn.** Now: untapped, usable sources and the floating pool. Next turn: every source we control
  except sacrificial ones (they may be spent now) and a tapped Mana Vault, plus one land from hand a turn (lands
  played earlier stay). Gaea's Cradle is counted with the creatures out at that point of the plan.

## The search

Uniform-cost search over abstract states (turn offset, our legends, Sisay out, library legends, plan cards in
hand, units left this turn, creatures, Cradle, Bloom Tender). Actions: Sisay fetches a library legend with mana
value below her power (paid WUBRG); a loop piece, a colour-adding legend or Bloom Tender is cast from hand; Sisay is
cast ({2}{W} plus 2 per earlier cast, from the engine's "Commander N time played" line); the turn ends. Fetch
candidates: Derevi, Emiel, Gaea's Cradle, and per new colour set one legend (a creature first: it feeds Cradle).
Order: turns, then steps, then earlier steps. Horizon four turns, 6000 nodes. The first goal state found is the
shortest plan; with none, the path to the best board (Sisay out, pieces, colours).

The plan goes into the decision's plan JSON under `sisay_dev`: `next`, `steps` ("+turn kind card"),
`turns_to_loop`, `power`, `reason`, and `target`, `rule` or `held` when those apply.

### Worked example (tr-r02 ia g06-6265, Sisay seat, row 246)

Sisay at power 6 (the prompt: "mana value less than 6") with Derevi out, Emiel and Gaea's Cradle in the library, six creatures, and two
colourless (Sol Ring) left once the search was paid. The record fetched Emiel. Next turn's sources are Bayou (B/G),
Plateau (R/W), Savannah (G/W), Sol Ring and Tundra (W/U): once B, R, G and U are paid nothing is left for W, so
after Emiel no WUBRG is payable on any later turn without a draw, and Cradle never comes. With Cradle fetched
first its green pays G, Savannah pays W, and Emiel is fetched next turn: the loop board in one turn. The planner
picks Gaea's Cradle at the prompt.

## Behaviour (own turn, main phase, empty stack)

1. Sisay is cast whenever the engine offers her, unless a mana permanent in hand cast first gives Sisay out AND
   a payable fetch on an earlier turn (the search's first-fetch turn, compared). A land drop comes first unless
   the plan's step is payable without it.
2. The search is activated when the plan's step is a fetch, and when the plan has no step this turn but the
   search is payable. At the prompt every candidate is placed and the search rerun; the shortest plan wins (Mount
   Doom on ties once the loop board is reachable). Without a reachable loop board: power up to 5, then loop
   pieces, Cradle, Doom, other legends, Deadpool and Ertai last. The executor's own fetches are left to it.
3. With the plan's step unavailable, plan pieces in hand, then Demonic Tutor, Eladamri's Call or Worldly Tutor for
   the plan's next piece (with an intent naming it). Bodies from hand are pushed only when the plan reaches the
   loop board.
4. In our upkeep and draw step a tutor that leaves the plan's main-phase step unpayable is vetoed (level 4).
5. The plan's steps are level 5, above the reference pilot's bodies and digs (level 6).
6. Interactive mode: an opposing Opposition Agent (BlueFarm's list) on the battlefield: no searches and no library
   tutors (the reference's own are vetoed); casts continue. Collector Ouphe (RogThras's list) is in the mana
   model. Grand Abolisher only matters on its controller's turn and is not handled.

## Not modelled

Draws, Selvala's X mana as payment for plan steps (she counts as the loop's source, below), Shang-Chi's creature-only mana, Mox Amber and Chrome Mox mana, Relic of Legends' tap of a
legendary creature, Chord of Calling and Green Sun's Zenith as plan tutors, opposing counterspells and removal,
combat. Each makes the plan later than it could be, not sooner, except draws of opposing interaction.

## Selvala as converter (branch wip/sisay-selvala, from tp-b8)

Selvala's "{G}, {T}: Add X mana in any combination of colors, where X is the greatest power among creatures you
control" is sisay_convert's third repeatable source (Source kind `selvala`): X from the engine's hint line on the card
("Greatest power among creatures you control: N"), every colour, and {G} to activate; Derevi untapping her nets
X - 4 a blink. Only blinks tap her: the blink's mana plan is her tap entry and then her {G} (a pool GREEN or a green
one-mana source), as the bridge pays a mana ability with a mana cost (the nested "Pay {G}" consumes the next plan
entry). The engine then asks the split as `GAME_GET_MULTI_AMOUNT`, message "Distribute mana among colors", items
W U B R G, total X (the owner's game play-20261217-225020 seq 897; training round 5 gf g02-0d8e row 130), answered by
`selvala_amounts`: the colours the next steps need first ({G} for her next activation when nothing else makes green,
then {W}{U}{B}{R}{G} for Sisay's search or {B}{R} for a ping), the rest spread over B, R, G, plus three black for the
blink's {3}, which the engine pays from the new mana in its order (colourless, black, blue, ...). With Selvala out,
generic costs spend green last. The same text granted by Agatha's Soul Cauldron to a creature is read when it is that
creature's only mana ability (the order of granted abilities is not seen, so no ability index is guessed); Bloom
Tender's text likewise. Cryptolith Rite needed nothing: its granted "{T}: Add one mana of any color." lines were
already one-mana sources.

sisay_dev: on the real board the goal is sisay_convert's simulation (which now models Selvala). On planned boards
Selvala is a third net-positive source (`selvala_closes`): she taps that turn (out untapped now, or a turn after she
arrives), a green source pays her first {G}, and the kill fits the interaction budget at ceil(6 / (X - 4)) blinks on
her plus one for Mount Doom and the ping, per ping; X is the greatest of Sisay's power (out), our other creatures'
engine powers and Emiel's 4. She is a fetch candidate while the board has no net-positive source. A Selvala-only loop
board is taken only when the same search without Selvala goals finds no Gaea's Cradle or Bloom Tender board as soon
(those lines are proven in play).

Evidence: the line bench scenario `scenarios/sisay/selvala-l1.toml` (Derevi, Emiel, Selvala, Lotho, Magda, Sisay at
power 7, three lands, Mount Doom in the library) run through XMage: the bridge tapped Selvala inside Emiel's payment,
the split answers were accepted and the engine's pool after each matched the plan (three black eaten); Sisay fetched
Mount Doom with Selvala's colours and the loop pinged (run selvala-s4, opponents at 12, 12 and 30: one fetch, 36
blinks, 23 split answers, 14 pings killed the two at 12, and the attack finished the third at 16 on turn 1; 489
decisions, no engine errors). When Selvala's {G} cannot be paid at the start, Gaea's Cradle is still fetched first as
before. Tests: `tests/test_sisay_selvala.py` (fixture
`tests/fixtures/sisay-selvala.json`, rows with `_source`).

Not handled: Selvala tapped inside a ping's or a search's payment; Agatha's Soul Cauldron's "spend mana as though it
were mana of any color" for her {G}; the lethal-hold guard (`_lethal_hold`, a level-3 veto) overrides the executor
when it thinks the attack is lethal (scenario run selvala-s2, opponents down to 5 each: "16 through against life 15" summed
the three life totals, the split killed two of three, and the last kill came next turn).

## Size scan

`python scripts/sisay_dev_scan.py <runs dir>` (decision replay only). Results are in the stage 4 commit message.

## Training round 4 review (tr-r04, build tp-b5): changes

Replay tests: `tests/test_sisay_development_r4.py` (fixture `tests/fixtures/sisay-development-r4.json`, each row
with its `_source`). Against tp-b6: 19 failed, 1 passed (the d714 control); after: 20 passed.

* S1 (verified; 8cca 98/102 and 143/146, 95f3 106/113, 2dfc 297/305, 9b12 210/218). The prompt replaced the
  library by the prompt's own list (mana value below the power), so Derevi and Emiel were absent from every
  candidate's later fetches, no candidate reached the loop board and a power-raising legend won. The planner's
  power was not wrong: the "power 6-7" in the record is the plan's final power, and the engine's (3) was used for
  the fetch itself. Now activation and prompt both call `best_fetch` on a board whose search is paid
  (`paid_board` at activation; the prompt's units after payment), with the assumed library plus the prompt's
  cards, the prompt's power, and the fetch restricted to the listed names. The record carries `power_now` and
  the activation's `planned` target.
* S2 (verified; ae5f, b167, 7f9b, c4e2, d160, 9b12). Main phase, land drop unused, a land offered: the planner
  plays the land first, choosing the land whose board gives the best plan (loop board soonest, else Sisay and her
  first fetch soonest; ties to Mount Doom, then most colours). A plan step this turn that is not offered because
  it counts an uncracked fetch land cracks it first (d160 row 54). The fetch land's target is still the reference's.
* S3 (verified cad7 131 and b074 149; rejected d714 110: the blockers killed Selvala, Sisay survived to row 116).
  On our attack declaration Sisay is held back while she is the engine (Mount Doom and the loop not both out)
  unless the attack is lethal or no untapped creature of the defender can kill her (summed power below her
  toughness, no deathtouch). The reference attack plan is recomputed (generalist `plan_attack`), the declarations
  with Sisay are vetoed at level 4 and the same attack without her is recommended at level 5.
* S4 (verified b074, b5cf, 8cca). The goal test on the real board is sisay_convert's own simulation: now (turn 0)
  or with every source untapped (later turns, "converts next turn"); on planned boards it also needs one source
  per pip of {W}{U}{B}{R}{G} (Mount Doom not out) and of a ping's {B}{R} (Gaea's Cradle pays one {G}), and
  legendary sources of a missing colour are fetch candidates. The record's `convert` gives the executor's reason.
  The blink veto did not hold because it fired only on "no outlet" abandons; every abandonment now vetoes the
  reference engine's blinks (except while a Sisay cast is offered).
* S5 (verified ad8b; the discard at row 232 was Gran-Gran's loot, not cleanup, and the valuer was the generalist
  `sacrifice` specialist). The executor reads Mount Doom's zone (`doom_zone`) and never plans a fetch for it
  outside the library; discard prompts veto plan pieces (Derevi, Emiel, Gaea's Cradle, Bloom Tender, Mount Doom
  while not out, the plan's named steps) while anything else can go; with Doom in the graveyard and the loop out,
  Colossal Skyturtle's channel (the list's one card that returns it) is recommended with Doom as its target.
* S6 (verified a17c). Of the four pod lists only Kinnan's The One Ring prevents our damage. A Ring first seen on an
  opponent's battlefield protects that opponent until a later turn of theirs begins (memory per permanent id);
  protected opponents are not counted in the kill and the record says so. Force of Will held while the Ring
  resolved is not changed here (the stop logic answers win attempts, not card advantage; reported).
* S7 (verified 409e). City of Brass's damage is a trigger, so it read as painless; it is painful now. The
  simulation tracks our life, prefers painless sources, never lets a painful tap take life to the floor
  (`sisay_convert_life_floor`, default 12) and Derevi never untaps a painful source.
* S8 (verified 0a8b). The planner's search activations carry an exact mana plan (pool, Bloom Tender, then one
  source per pip, Mount Doom allowed before the loop) and answer the any-colour prompts of their own taps.

Unproven without a live game: the bridge accepting the planner's mana plan for dual lands and Hierarch-type
sources; land-first costing nothing in lines that want a land held (Mox Diamond); the attack guard's blocker
estimate (tricks and flash blockers not predicted); the Ring's protection on a board first seen mid-game.
