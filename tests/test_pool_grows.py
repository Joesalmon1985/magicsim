"""A round that began with too little memory for all its workers adds them when there is room (scripts/train_round.py, run_pool)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

from commander_lab import pool  # noqa: E402


@pytest.fixture
def played(tmp_path, monkeypatch):
    """Play ``n`` cells with made-up workers and memory readings; returns the round's lines and the games at once, by game."""
    clock = [1000.0]

    def go(n, max_games, readings, minutes=10.0):
        """``readings``: (GB in use, limit) at the start and after each game, the last one repeated."""
        left, lines, at_once, live = list(readings), [], [], set()

        class FakeWorker:
            def __init__(self, idx, port_base, round_dir, answers):
                assert idx not in live, "two workers on the same ports"
                live.add(idx)
                self.idx, self.job, self.t0, self.answers, self.proc = idx, None, 0.0, answers, SimpleNamespace(pid=0)

            def give(self, c, job):
                self.job = c
                at_once.append(len(live))
                self.answers.put((self, {"done": job["run_id"], "ok": True}))
                clock[0] += minutes * 60

            def finish(self):
                live.discard(self.idx)
                self.answers.put((self, None))

        monkeypatch.setattr(tr, "PoolWorker", FakeWorker)
        monkeypatch.setattr(tr, "config_text", lambda c: "")
        monkeypatch.setattr(tr, "RUNS", tmp_path)
        monkeypatch.setattr(tr, "expected_s", lambda c: None)
        monkeypatch.setattr(tr, "stamp", lines.append)
        monkeypatch.setattr(tr.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(pool, "commit_gb", lambda: left.pop(0) if len(left) > 1 else left[0])
        (tmp_path / "cfg").mkdir(exist_ok=True)
        tr.run_pool("r", [{"id": f"c{i}", "games": 1, "run_seed": i, "game_seed": i} for i in range(n)], max_games, 46000, tmp_path)
        assert sum(ln.startswith("START") for ln in lines) == n and len(at_once) == n
        return [ln for ln in lines if ln.startswith("memory: room")], at_once
    return go


FULL, FREE = (30.0, 34.0), (15.0, 34.0)       # room for none beside the first; room for four


def test_a_worker_is_added_when_memory_comes_free(played):
    added, at_once = played(8, 3, [FULL, FULL, FREE])
    assert len(added) == 2 and "worker 1 added: 2 games at once" in added[0] and "worker 2 added: 3 games at once" in added[1]
    assert at_once[:2] == [1, 1] and max(at_once) == 3


def test_none_is_added_without_room_or_when_all_are_playing(played):
    assert played(5, 3, [FULL]) == ([], [1] * 5)
    added, at_once = played(6, 2, [FREE])
    assert added == [] and max(at_once) == 2


def test_a_young_worker_counts_with_all_it_will_take(monkeypatch):
    one = 10.0 + pool.RESERVE_GB + pool.WORKER_GB
    monkeypatch.setattr(pool, "commit_gb", lambda: (10.0, one + 0.1))
    assert tr.room_for_one_more(0, 0.0) and not tr.room_for_one_more(1, 0.0) and not tr.room_for_one_more(0, 0.6)
    monkeypatch.setattr(pool, "commit_gb", lambda: (10.0, one + pool.WORKER_GB + 0.1))
    assert tr.room_for_one_more(1, 0.0) and not tr.room_for_one_more(2, 0.0)


def test_two_are_not_added_at_once_on_the_same_free_memory(played):
    for_two = (34.0 - pool.RESERVE_GB - 2 * pool.WORKER_GB + 0.2, 34.0)      # room for one more, not for one beside a young one
    added, _ = played(4, 4, [FULL, for_two], minutes=0.5)
    assert len(added) == 0                                                   # the first worker itself is still young
