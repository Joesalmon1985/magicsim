"""A board nobody played is an error, never a pass: 'did not lose' is true of a game that never ran."""
import json

import pytest

from scripts import line_bench


def _run(tmp_path, monkeypatch, expect, rows, meta):
    monkeypatch.setattr(line_bench, "ROOT", tmp_path)
    cfg = tmp_path / "runs" / "bench-t-configs"
    cfg.mkdir(parents=True)
    (cfg / "scenarios.json").write_text(json.dumps([{"id": "b1", "expect": expect}]), encoding="utf-8")
    game = tmp_path / "runs" / "bench-t" / "20270101-000000-g01-abcd"            # any year
    (game / "decisions").mkdir(parents=True)
    pilot = line_bench.PILOT["rogthras"]
    (game / "game.json").write_text(json.dumps(dict(meta, seats=[{"seat": 0, "name": pilot}])), encoding="utf-8")
    (game / "decisions" / "seat0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(line_bench, "own_turns", lambda *a: 1)
    return line_bench.summarise("rogthras", "t")[0]


@pytest.mark.parametrize("expect", ["lose_not", "win"])
def test_a_game_that_never_ran_is_an_error(tmp_path, monkeypatch, expect):
    row = _run(tmp_path, monkeypatch, expect, [], {"status": "failed", "termination_reason": "engine_error"})
    assert row["result"] == "ERROR" and "not played" in row["why"]


def test_a_played_board_still_passes(tmp_path, monkeypatch):
    row = _run(tmp_path, monkeypatch, "lose_not", [{"turn": 1, "decision_type": "GAME_SELECT", "latency_ms": 1}],
               {"status": "timeout", "termination_reason": "max_turns"})
    assert row["result"] == "PASS"
