# Regression scenarios

Gameplay scenarios made from mistakes the pilots really made, kept for good. Run by `scripts/scenario_suite.py`; the `row` ones also by the test suite
(`tests/test_regression_scenarios.py`). The boards in `scenarios/<deck>/` and `scenarios/skip/` are older, in `line_bench`'s and `skip_bench`'s format, and
are run by the same script.

A scenario asks for what a good player would have to do or avoid here, in general terms. It is never the only legal way to play well, and no pilot code
may know its seed, turn or board. One that fails is marked `open` with the reason; it is not taken out and not softened.

## One file, one mistake: `<id>.toml`

| key | meaning |
|---|---|
| `id` | the file name |
| `failure` | the entry of `data/training/failures.json`, `F-048`; put the file's path in that entry's `scenarios` |
| `capability` | one of the ledger's (`CAPABILITIES` in `scripts/failures.py`) |
| `deck` | the pilot asked: `bluefarm`, `kinnan`, `rogthras`, `sisay`, `rogsi`, `hashaton` |
| `kind` | `row`, `position` or `branch`, below |
| `source` | `{round, cell, seat, rows}`: rows are lines, from 1, of `decisions/seat<seat>.jsonl` |
| `know` | what the pilot could reasonably know then: open information and its own cards |
| `intent` | the right action or sequence, in words |
| `open` | only when it fails today: why, and who has it in hand |
| `code` | patterns below `commander_lab/agents/` whose change makes `--changed` run it (default `csi/*`) |
| `[[variation]]` | at least one: `id`, `why`, `change` and what differs. Fewer resources, an answer by an opponent, a missing piece, other legal targets, and where there is one a case in which the action must **not** be taken, or in which the safeguard must not stand in the way |

A variation takes everything else from the scenario. `open` is not taken over: say it again when the variation fails too. `answer`, `result` and `needs` are
replaced as a whole. A variation is run and counted as a case of its own, `<id>/<variation>`.

### `change`: the same words for a recorded prompt and for a position

`change = { Hashaton = { life = 30, tap = [..], untap = [..], battlefield_add = [..], battlefield_remove = [..], hand_add = [..], graveyard_add = [..] } }`.
Removing or tapping a card that is not there is an error: a variation that changes nothing proves nothing. For a position also `library_top` and
`library_size`. For a recorded prompt also `offer` and `unoffer` (what the engine lists as playable), `stack_add = [{name, owner}]`, `stack_remove`, and
`mode_order = "turned"`. Card texts come from `data/catalogue`.

## `row`: recorded prompts put to today's pilot, no engine

The quick check. It shows the decision at that prompt and never that the game goes well: method step 5 needs a position or a branch.

```toml
rows = { file = "bf-card-on-top", ask = [131, 133, 137], earlier = "same" }
[answer]
137 = { not_play = "Diabolic Intent" }
```

`file` is in `rows/`, made by `python scripts/scenario_rows.py <game folder> <seat> <rows> <name>`: only what the seat itself saw. One new pilot is given
the prompts of `ask` in this order. `earlier = "same"` (the default): when a prompt without a wish of its own is answered otherwise than in the record,
the later ones do not follow and the case is NOT RUN; `"any"` where they stand on their own.

Wishes: `play`, `not_play` (a card, or several: any of them), `pass`, `target`, `not_target`, `owner`, `not_owner` (of the target), `mode`, `not_mode` (words of the
option), `answer` (`"yes"`, `"no"`), `amount_min`, `amount_max`. `as_cast = true`: the target is one that the pilot named in its reason for the cast, one prompt
before; it asks that reason and target agree, not which target is best. `any = {..}` in place of prompt numbers: at one of the prompts, whichever.

## `position`: a board in XMage (engine patch 0011)

`line_bench`'s format (`[position.<seat>]` with `hand`, `battlefield`, `tapped`, `graveyard`, `exile`, `library_top`, `life`; `first`), with

| key | meaning |
|---|---|
| `expect` | `"win"` within `own_turns`, `"lose_not"`, `"setup"` with `[check]`, or `"happened"` with `[result]` |
| `mode` | `"ia"` (default) or `"gf"`: the rounds' configuration of the pilot |
| `pilots` | seats that play with the rounds' pilots as well; the others never cast, attack or block |
| `turns` | game turns played; without it four for each of `own_turns` |
| `needs` | the words of `[result]` that must be true for the situation to have come about; otherwise NOT RUN |

It cannot hold: counters, tokens, commander tax, a changed loyalty, spells on the stack, what was played earlier in the turn. A moment that turns on one of
these is a `branch`.

## `branch`: a recorded game played again up to a moment

`branch = { round = "tr-r16", cell = "ia-seen-03", seat = 3, row = 1067, turns = 0 }`, played by `scripts/branch_replay.py`: `turns` counts players' turns after the
one it takes over in (0: the rest of that turn), `change` is the answer given to that prompt instead, and with `new` only these seats play with today's pilot
while the others give their recorded answers for as long as their prompts are the recorded ones. It is judged by `[result]`, on what happened after that moment. A
moment that is not reached is NOT RUN.

### `[result]`: what happened, read from the engine's log

A card is `"Card"` or `"Seat: Card"`. Any word but `life_min`, `times_max` and `times_min` may be turned round with `not_`.

| word | true when |
|---|---|
| `won` | this seat won |
| `alive` | each of these seats is not out, and nobody else won |
| `cast`, `activated`, `countered`, `resolved` | each of these; `resolved` is cast and not countered |
| `cast_at` | `"Card -> object"` |
| `countered_own` | each of these seats countered a spell of its own |
| `attacked` | `"RogSi -> Hashaton"` |
| `on_battlefield`, `in_hand` | at the end |
| `had` | each came to the hand and is there, or was cast |
| `life_min` | `{Hashaton = 1}` |
| `times_max`, `times_min` | `{"Kinnan, Bonder Prodigy" = 3}`, casts and activations |
| `topped`, `top_kept` | each of these seats put a card on top of its library; and did not shuffle it from then to its next turn |
| `any_of` | `[{..}, {..}]`: one of these groups holds |

## Results

PASS, FAIL, OPEN (fails and is marked), NOT RUN. NOT RUN is never counted as a pass. With `--record` changed results go to `history.jsonl`; a case that
passed there and fails now is printed first as a REGRESSION, whether it is marked `open` or not.

## Before a scenario is committed

- Ask it of a clean build, not of a tree others are editing: `python scripts/scenario_suite.py --code COMMIT --kind row --only <id>`. What is red there is
  committed with `open` and its reason; when a fix lands, run it again on a clean build and take the mark away.
- Begin `ask` with the prompt at which the card was cast. A pilot asked only for the target does not know why it is being asked.
- The other card a pilot plays instead can hide the fault. Take it out of the hand rather than count the pass.
- `scenario_rows.py` refuses held-out deals and reserved human games (`commander_lab/held_out.py`).

Recorded prompts are played in one small process per deck (at most 12 cases), so they can run beside a round. A position costs about two minutes and a deck
about five more to start on a full machine; a branch replays the game up to its moment first (tr-r16 ia-seen-03 to row 942: 16 minutes).
