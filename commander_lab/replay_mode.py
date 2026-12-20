"""Exact-replay mode: no wall-clock limit decides a game action.

Some pilot limits are wall time: the csi planner cuts a decision's next-turn searches after ``csi_decision_ms``, and
Kinnan's draw-the-deck stops after ``kinnan_dig_seconds`` / ``kinnan_turn_seconds`` of the turn. Under load those
cuts land at different points, and two runs of the same seed play different games (round tr-r07live0013, three of
seven pairs; docs/performance/p9-reproducibility.md).

With ``COMMANDER_LAB_DETERMINISTIC=1`` in the environment those limits are counted instead: the planner keeps only its
node budget (``csi_decision_nodes``), and Kinnan's dig and turn stop after a number of this turn's interactions
(``kinnan_dig_interactions``, ``kinnan_turn_interactions``). Live and human play keep the wall-time limits.

The runner's stall watchdog (``runner.StallWatch``) counts too in this mode: a game fails as ``engine_stall`` when one
seat has made ``[game] stall_decisions_per_turn`` decisions (default 12000) since the turn last advanced. A Mount Doom
kill is about 1,800 decisions, and the bridge cuts a seat off at ``bridge_max_interactions_per_turn`` (6000 in the
training configs), so only a runaway reaches the count. The wall-time watchdog stays as a last-resort safety net for
an engine hang, which makes no decisions: ``stall_minutes_deterministic`` (default 120) without a new turn, never less
than ``stall_minutes``. Outside this mode ``stall_minutes`` is the watchdog, as before. ``max_runtime_minutes`` is
still wall time in both modes.

``scripts/train_round.py`` and ``scripts/accept_gate.py`` set the variable for their sims (an explicit value in the
environment wins, so ``COMMANDER_LAB_DETERMINISTIC=0`` restores the wall-time limits).
"""

from __future__ import annotations

import os

ENV = "COMMANDER_LAB_DETERMINISTIC"


def deterministic() -> bool:
    """True when wall-clock limits must not decide game actions (exact replays)."""
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")
