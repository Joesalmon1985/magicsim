"""Exact-replay mode: no wall-clock limit decides a game action.

Some pilot limits are wall time: the csi planner cuts a decision's next-turn searches after ``csi_decision_ms``, and
Kinnan's draw-the-deck stops after ``kinnan_dig_seconds`` / ``kinnan_turn_seconds`` of the turn. Under load those
cuts land at different points, and two runs of the same seed play different games (round tr-r07live0013, three of
seven pairs; docs/performance/p9-reproducibility.md).

With ``COMMANDER_LAB_DETERMINISTIC=1`` in the environment those limits are counted instead: the planner keeps only its
node budget (``csi_decision_nodes``), and Kinnan's dig and turn stop after a number of this turn's interactions
(``kinnan_dig_interactions``, ``kinnan_turn_interactions``). Live and human play keep the wall-time limits; the
runner's stall watchdog (``[game] stall_minutes``) stays the safety timeout in both modes.

``scripts/train_round.py`` and ``scripts/accept_gate.py`` set the variable for their sims (an explicit value in the
environment wins, so ``COMMANDER_LAB_DETERMINISTIC=0`` restores the wall-time limits).
"""

from __future__ import annotations

import os

ENV = "COMMANDER_LAB_DETERMINISTIC"


def deterministic() -> bool:
    """True when wall-clock limits must not decide game actions (exact replays)."""
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")
