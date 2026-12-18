# What each deck's pilot can and cannot do today (map of 18 Dec 2026, build 7bfa974)

From a read-only code survey by a subagent; line numbers are as of that build. It is the starting point for the
development-planning work in brief section 8. Correct it when the code changes.

## The uneven state of the four pilots

| Capability | Blue Farm | Kinnan | RogThras | Sisay |
|---|---|---|---|---|
| CSI card model (`csi/model.py`: state, actions, apply) | yes | yes (engine pieces via `csi/kinnan.py`) | **no** (`csi_model = 0`) | **no** (`csi_model = 0`) |
| Win-now search (`planner.search_win`) | yes, 5 routes | yes, `kinnan.check_win` | **no** | **no** |
| Next-turn win chance (`Valuer.p_next`) | yes | yes | **no** | **no** |
| Value of a position | yes | yes, with Kinnan progress | **no** | **no** |
| Verified-win turn plans | yes | yes, plus `_kinnan_step` loop executor | **no** | **no** |
| Route objects (`planner.Route`) | 5, hard-coded | none: `route_status` loops over Blue Farm's routes with no deck check, so Kinnan's "obstacle" text is Blue Farm-shaped | none | none |
| Lines in `data/cedh/lines.toml` (reference pilot) | 7 | 6 | 5, mostly "assembly" or "documented", not executable | 6, mostly "assembly" or "documented" |
| Deck module | (the default) | `csi/kinnan.py` | none | `competitive/sisay.py` (fetch order, engine) |
| Mulligan | land rule, then a Monte Carlo of the expected winning turn (`planner.opening_hand_plan`) | land rule plus the reference scorer | reference scorer | reference scorer |
| Tutor target | by position value; a win this turn first | the same | reference score table (completes best line 40, piece 25 ...) | the same, and `sisay_pick` for her fetch |

With `csi_model = 0`, `player.py:194` skips the strategic context. RogThras and Sisay keep only the shared guards
(`specialist.py:91-98`) and the strategy executioners; everything else is the frozen reference pilot.

## How development is chosen today (Blue Farm and Kinnan)

- Each candidate action is valued: 100 x next-turn win chance plus a progress term (`planner.Valuer.value`, :400;
  progress :362-398). A gain of 1.0 over passing is endorsed at level 5; a drop of 4.0 is vetoed at level 4
  (`specialist._priority`, :1585-1788).
- The horizon is one turn. Progress beyond that is a hand-weighted sum (best route fraction, tutors, mana, colours).
- **Development plans** (`turnplan.plan_development`, :101): a greedy script of up to 5 steps on the same value.
  One 40-game batch: 30 won by turn 10 against 31 before and 32 after, so it was left off (`csi_dev_plan = 0`).
- **Look-ahead** (`specialist._look_ahead`, `planner.expected_turn`; parameter `csi_lookahead_weight`, 0 in the
  config): 33 against 32 won, mean winning turn 7.50 against 7.53, latency 136 ms against 86 ms. Left off.
- Both experiments optimised the same one-turn value, so neither tested a plan that works backwards from a win
  over several turns.

## Goldfish mode

`csi_goldfish` is read in two places only (`player.py:171`): the protect, disrupt and conserve weights become 0,
and the win mode is always speed. Search, plans, mulligan and card logic are unchanged.

## Three representations of a winning line

1. `planner.Route` (Blue Farm only): pieces, mana, zones.
2. `csi/kinnan.py` roles (maker, rock, outlet): no Route objects.
3. `competitive/plans.Line` from `lines.toml` (all four decks): pieces, zones, mana, steps, outlets, `implemented`.

A goal-directed development planner for all four decks needs one representation it can work backwards from.

## Goldfish speed on record

- Reference pilot, 5 games a deck (`docs/cedh/goldfish-gate.md`): median winning turn Kinnan 8, Sisay 8,
  RogThras 9, Blue Farm 8.
- CSI Blue Farm: median 6 to 7, 79 to 94% by turn 10 (`HOW-THE-AI-DECIDES.md`).
- No CSI-era goldfish numbers exist for Kinnan, Sisay or RogThras. Training round 1 provides the first.
