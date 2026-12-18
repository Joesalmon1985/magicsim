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
