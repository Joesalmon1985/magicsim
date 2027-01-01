"""Automated rounds run on the fast engine, and the way before it stays one switch away."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import train_round  # noqa: E402

from commander_lab import pool  # noqa: E402


@pytest.fixture(autouse=True)
def no_switches(monkeypatch):
    for name in ("COMMANDER_LAB_PERF", "COMMANDER_LAB_PATCH_CLASSES"):
        monkeypatch.setenv(name, "x")           # so that monkeypatch puts back what was there
        monkeypatch.delenv(name)
    for name in ("DUEL_CLASSES", "DUEL_GAMES"):
        monkeypatch.setattr(train_round, name, getattr(train_round, name))


def test_fast_is_one_kept_process():
    import os
    train_round.use_engine("fast")
    assert os.environ["COMMANDER_LAB_PERF"] == "reuse_seats=true,one_process=true"
    assert os.environ["COMMANDER_LAB_PATCH_CLASSES"].endswith("eng30")
    assert pool.worker_gb() == pool.NODE_GB


def test_classic_changes_nothing():
    import os
    train_round.use_engine("classic")
    assert "COMMANDER_LAB_PERF" not in os.environ and "COMMANDER_LAB_PATCH_CLASSES" not in os.environ
    assert (train_round.DUEL_CLASSES.rsplit("/")[-1], train_round.DUEL_GAMES) == ("eng26", 4)
    assert pool.worker_gb() == pool.WORKER_GB


def test_a_switch_given_by_hand_wins(monkeypatch):
    import os
    monkeypatch.setenv("COMMANDER_LAB_PERF", "one_process=false,server_heap_mb=2048")
    train_round.use_engine("fast")
    assert os.environ["COMMANDER_LAB_PERF"] == "reuse_seats=true,one_process=false,server_heap_mb=2048"
