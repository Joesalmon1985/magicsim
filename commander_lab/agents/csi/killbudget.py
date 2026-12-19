"""The interactions a verified kill may use this turn (counts, never time, so exact replays stay exact).

tr-r08 gf-fresh-single g02-2c4f (Sisay, row 136): the Derevi + Emiel + Gaea's Cradle loop with Mount Doom read 'does
not kill: 19/32 pings, 262 blinks; interaction budget: 19 of 32 pings fit this turn'. Each Mount Doom ping needs
Derevi's untap on Mount Doom and its {1}{B}{R} from one-shot black and red sources, so the kill was about 13 blinks a
ping, over 4,000 interactions: past the loop executors' ordinary budget (sisay_convert_budget 2990, just under the
bridge's per-turn cut-off of 3000). The executor ran pings it could not finish, then the general advisers spent the
pool (Chord of Calling) and it abandoned with 1 floating, on three Sisay seats.

The rule: the ordinary budget bounds development and partial plans; a plan the executor's own simulation verifies
as a kill this turn may plan with ``kill_turn_budget`` instead (5990 in the training configs, with the bridge's cut-off
raised to 6000 in configs/cedh/pod-csi-v1.toml). Bounded by the engine stall watchdog (stall_minutes = 20): at the
0.13 s an interaction measured in 2c4f (rows 136-313), 6000 interactions are about 13 minutes. Absent the parameter
(human-play and older configs, bridge cut-off 3000) the extra is 0 and nothing changes.
"""

from __future__ import annotations

from typing import Any


def kill_extra(ctx: Any, ordinary_key: str = "sisay_convert_budget") -> int:
    """Interactions a verified kill may use beyond the ordinary loop budget this turn (0 when not configured)."""
    ordinary = int(ctx.p(ordinary_key, ctx.p("sisay_convert_budget", 496)))
    return max(0, int(ctx.p("kill_turn_budget", ordinary)) - ordinary)
