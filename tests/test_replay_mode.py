"""Exact-replay mode (commander_lab/replay_mode.py): no wall-clock limit decides a game action."""

from __future__ import annotations

import time

from commander_lab.agents.csi.planner import Params, Valuer
from commander_lab.replay_mode import deterministic


def test_flag_reads_the_environment(monkeypatch):
    monkeypatch.delenv("COMMANDER_LAB_DETERMINISTIC", raising=False)
    assert not deterministic()
    for v in ("1", "true", "YES"):
        monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", v)
        assert deterministic()
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "0")
    assert not deterministic()


def test_planner_wall_time_cut_is_off_in_replay_mode(monkeypatch):
    """tr-r07live0013 g02/g03: BlueFarm's next-turn 'progress' search was cut by csi_decision_ms in one run and not
    in the other (977 ms against 513 ms), so a different land was played. In replay mode only the node budget cuts."""
    p = Params()
    p.decision_ms = 1
    v = Valuer(catalogue={}, p=p)
    v.start_decision()
    v.t_mark = time.perf_counter() - 10               # 10 s into the decision
    monkeypatch.delenv("COMMANDER_LAB_DETERMINISTIC", raising=False)
    assert v.late()
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    assert not v.late()


def test_rogthras_dig_clock_counts_interactions_in_replay_mode(monkeypatch):
    from types import SimpleNamespace
    from commander_lab.agents.csi import rogthras
    b = SimpleNamespace(dig={"t0": 0.0, "used": 330})
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    assert rogthras._elapsed(b) == 110.0
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "0")
    assert rogthras._elapsed(b) > 1000     # wall clock since t0 = 0


def test_rogthras_dig_has_no_clock_in_replay_mode(monkeypatch):
    """tr-r08fix-rog3 gf-fresh-single g03 (ecdf deal) turn 5: the Snap/Witness/Cradle dig, planned at about 15 draws
    inside the 2990-interaction budget, was stopped by the counted 100 s clock (303 interactions, 6 draws) and the
    turn passed without a kill. In replay mode the interaction budget alone bounds the dig (rogthras.dig_clocks)."""
    from types import SimpleNamespace
    from commander_lab.agents.csi import rogthras
    params: dict = {}
    ctx = SimpleNamespace(p=lambda k, d=None: params.get(k, d))
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    assert rogthras.dig_clocks(ctx) == (0.0, 0.0)
    params["rog_dig_interactions"] = 300
    assert rogthras.dig_clocks(ctx)[0] == 100.0
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "0")
    assert rogthras.dig_clocks(ctx) == (100.0, 180.0)
