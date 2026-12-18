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

Draws, Selvala's X mana, Shang-Chi's creature-only mana, Mox Amber and Chrome Mox mana, Relic of Legends' tap of a
legendary creature, Chord of Calling and Green Sun's Zenith as plan tutors, opposing counterspells and removal,
combat. Each makes the plan later than it could be, not sooner, except draws of opposing interaction.

## Design only: Selvala as converter

tr-r02 ia g06-6265 later had Derevi, Emiel and Selvala out. Selvala's "{G}, {T}: Add X mana in any combination of
colors" untapped by Derevi nets X - 4 a blink and makes B and R directly. sisay_convert cannot steer the colour
split prompt yet, so Selvala is not a goal source here; once that prompt has an intent answer, add Selvala with
X > 4 (Sisay's power counts) as a third net-positive source in `_goal` and in sisay_convert's Source kinds.

## Size scan

`python scripts/sisay_dev_scan.py <runs dir>` (decision replay only). Results are in the stage 4 commit message.
