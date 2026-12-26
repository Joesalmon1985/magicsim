# Posture: how a seat means to play, and the record a later training would read

Code: `csi/posture.py` (the settings), `csi/plan_point.py` (the record), `scripts/plan_points.py` (the record from games already played). Both are off:
`posture` in `configs/agents/parts.toml`, `COMMANDER_LAB_PLAN_POINTS`. Design: `review-2026-12/D-control.md`, sections 3 to 5. No network is trained.

Eleven numbers from -1 to 1. 0 is the pilot of today: each factor is then the number 1.0 and no signal is read. Otherwise a weighed number is multiplied by
`2 ** (k * x)`, k = .5 (a full setting: 1.41 or .71). They never decide rules, legality, payment, or a step of a committed win or set-up: those are chosen
before the posture is asked. (`taxes` is the one that is asked where a win or set-up begins; never while it runs.)

| dimension | +1 | where it acts | answers changed at +1 / -1, of 7,443 (six interactive games of round 22) |
|---|---|---|---|
| daring | go for the win into a possible answer | `interact/protect.win_mode`: the risk of an answer | 0 / 0 |
| immediacy | win soon | `win_mode`: the cost of waiting; the planner's worth of a win next turn (decks with the card model) | 6 / 4 |
| interaction | keep mana and cards for an answer | `interact/keep`: our own play's gain against the answer's | 0 / 0 |
| expenditure | spend cards | `interact/counters`: an answer's price; `specialist._priority`: how much of the plan a play may cost | 7 / 5 |
| disruption | answers at the others' plays, fewer for our own | `counters`: the price, down for theirs, up for ours; `interact/aim`: what a target must be worth | 11 / 9 |
| proactivity | act on a smaller gain | `specialist._priority`, tutors, after combat: the margin over the pass | 8 / 4 |
| life | pay more life | `life.floor`, `life.nauseam`: 5 x k lower at +1, never below 3. Goldfish: the owner's 10 does not move | 0 / 0 |
| aggression | attack, leave fewer at home | the attack planner's price of an open board | 0 / 2 |
| taxes | wait a turn until optional taxes can be paid | `tax_ways.begins`: a win or set-up that was found starts now, or waits (below) | see below |
| commitment, acceleration | | recorded, act nowhere: no switching cost is shared by the decks, and progress is not split into mana and cards | 0 / 0 |

Every play that changed did so in the stated direction. The numbers are small, and why:
- daring: no record of the round's 48 games shows `win_mode` being asked; the coordinator commits to wins before it. To matter, daring needs another place.
- interaction: the plays held back are worth 0 to .5 where the answer is worth about 1, far from the edge. At four times the strength -1 changed 2 answers.
- life: floors moved (Ad Nauseam 10 to 8), no answer did. **Against opponents +1 goes below the owner's 10**; leave it at 0 or below until that is allowed.
- aggression: the price counts only when our life after their attack would be 12 or less. `profile.combat["aggression"]` would reach every attack.
- proactivity, immediacy and part of expenditure need the values of the card model: RogThras, Sisay and Hashaton play without it.

**taxes** (Rhystic Study, Mystic Remora, Esper Sentinel, Smothering Tithe: whatever gives an opponent something "unless you pay"). The rule at 0, for every
deck, is in `tax_ways.py`: such a tax holds nothing back, and is paid when the plan survives every way the engine may pay it. The number moves one decision, taken
once a turn where a found win or set-up would start, from public information: how many taxes it raises and their price (up to the point where an endless loop pays
them), our mana now and next turn, the owners' hand sizes, the nearest opposing win.
- `harm`: the chance that the cards given away bring an answer their owners do not hold already, .15 a card. `saved`: how much less that is with next turn's mana.
- Above 0 it waits when `x * saved > (1 - x) * cost of the turn`, the cost being .1 with no opponent near a win and 1 with a win on their next turn. At .5 both
  sides are weighed at par; at 1 it waits whenever the next turn's mana saves anything. Once only: the turn after, it starts whatever is asked. Never when an opponent
  is a turn from winning. While it waits no spell of ours is cast that turn but a permanent that makes mana; lands are played.
- Below 0 it starts, and keeps the mana of taxes it could pay without harm, when `(1 + x) * harm < -x * .15 a mana`. A loop still pays.
- Whatever the number: outside a loop no tax is paid where the engine could tap a rock that does not untap, and none once the finisher of an attack is cast.
- Measured on the 84 recorded starts of rounds 21 and 22 with such taxes in play: +1 waits in 15, -1 keeps the mana in 59, 0 changes none.
- What was decided and on what stands in the decision's plan json (`taxes`).

An answer that stops a win of this turn, or the last chance to, has no price and is not touched.

## How to set it
- **Weights** in an agent's configuration: `ps_<dimension>_<signal>`, and `ps_<deck>_<dimension>_<signal>` over it. A dimension is the sum of weight x signal,
  cut to -1..1. Signals, each 0 to 1: `always`, `threat` (1: an opposing win on their next turn), `p_next` (our win by our next turn, card model only),
  `answer_risk`, `low_life`, `hand` (.5: as many cards as the others), `turn` (of 10), `mana` (sources, of 8), `commander`,
  `taxes` (price of the optional taxes in play, of 8), `taxhand` (the largest hand among their owners, of 7).
- **Directly:** `ps_set_<dimension>`; those not named are 0. **Strength:** `ps_k_<dimension>`. A name that says none of these stops the game's start.
- **From outside,** where a network would stand: `player.posture.source = f(signals, request)`, which gives all eleven numbers, or None for the configuration's. Ten numbers, from
  before `taxes`, still load: that one is then 0.
- A game without opponents is neutral unless the numbers are set directly or from outside.
- One run: `COMMANDER_LAB_PARTS="posture=on" COMMANDER_LAB_PARAMS="ps_set_daring=1"`, with `scripts/pilot_replay.py --dump / --against`.

**When.** At a priority decision with no turn plan, no loop and no play of ours under way, and only if the turn, stack, life, hand, boards or clocks changed.
It then stands through every prompt and payment. A posture that is not zero is in the decision's plan json (`posture`, with `why`: dimension, signal, share).

## The record
`<game>/training/seatN.jsonl`, one line for each planning point, schema `commander-lab/plan-point/v1`. A committed win or set-up gives one line, where it begins.

| field | holds |
|---|---|
| `point`, `deck`, `build`, `params` | a random id; our deck; commit; hash of the parameters and switches |
| `state` | what the seat saw: turn, step, our hand, life, mana, zones, stack, combat; the opponents by seat offset, with hand size and `shown` cards |
| `derived` | our chances now and next turn, risk of an answer, opposing clocks, the signals; `taxes`: each optional tax in play (seat, price, for a cast or a draw, what it gives, the owner's hand) and `plan`: what the win or set-up found this turn asks and gives away, null when none was found |
| `options` | every legal choice and the pass: part and specialist that asked for it, level, score, value, p_next, veto; null where nothing valued it |
| `posture`, `chosen`, `intention`, `expected` | eleven numbers and why (ten in older lines); index into options; purpose, card, target, plan; win turn, chance, gain over the pass |
| `label` | added after the game: carried_out, target_as_meant, replanned_because, won, win_turn, game_turn, own_next_turn_reached, status |

`plan_point.inputs(line)` is the line without `point` and `label`: the only thing a training may read as input. `plan_point.split(game)` says 'train' or 'held'
(one in five), by deal: seen deals come back in every round. Which row a line came from stands in `seatN.index.jsonl`, for the label alone.

    python scripts/plan_points.py tr-r22 --runs ../CommanderAILab-perfbase/runs --out DIR      recorded games; the pilot of today values them
    python scripts/plan_points.py --label GAME_FOLDER                                          a game that wrote its lines while it was played
    python scripts/plan_points.py tr-r22 --runs ../CommanderAILab-perfbase/runs --audit        every opposing card named against the open zones

A line from a recorded game holds today's values with the choice that was played, so its outcome belongs to it. Size: about 3.9 KB a line, 11 to 93 lines a seat;
the four files of a game together 0.38 MB (gf-fresh-03, ia-seen-12) to 1.0 MB (ia-fresh-02, a long one).

## Left out of the inputs, and why
- `privileged/` (all hands), opposing lists, winner: hidden. `next_observation`: the future. Seeds, game id, deck paths: they name a deal that comes back.
- Times and latency, the engine's object ids (numbered anew in each line), rationale and plan text: nothing to learn a position from.
- The names of cards that lie face down. **The engine writes out our own** (`Face Down: Lotus Petal` while Necropotence's cards wait in exile): cards of
  the library not seen yet. The line says `face down`; the older `audit_hidden_info` does not see them.
- `countered`: no decision record says that a spell of ours was countered.

Tests: `tests/test_posture.py`, `tests/test_plan_points.py` (poison, same view gives the same line, every opposing card lay open, split by deal).
