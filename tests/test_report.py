import json
import shutil
from pathlib import Path

import pytest

from commander_lab import report

FIX = Path(__file__).parent / "fixtures" / "games"


@pytest.fixture(scope="module")
def games():
    return report.collect([FIX])


@pytest.fixture(scope="module")
def stats(games):
    return report.compute_stats(games)


def test_collect_finds_all_games_from_run_and_game_dirs(games):
    assert sorted(g.game_id for g in games) == ["g01", "g02", "g03", "g04"]
    assert [g.game_id for g in report.collect([FIX / "run1"])] == ["g01", "g02"]
    assert [g.game_id for g in report.collect([FIX / "run2" / "g04"])] == ["g04"]
    assert report.collect([FIX / "nope"]) == []
    assert [g.has_events_file for g in games] == [True, True, False, True]


def test_game_counts(stats):
    g = stats["games"]
    assert (g["total"], g["completed"], g["failed"], g["incomplete"]) == (4, 2, 1, 1)
    assert g["by_status"] == {"completed": 2, "failed": 1, "paused": 1}
    assert stats["paused"] == {"games": 1, "pause_events": 1}


def test_win_rates_and_wilson(stats):
    wr = stats["win_rates"]
    assert wr["overall"]["games_with_winner"] == 2
    t = wr["by_player_type"]
    assert (t["llm"]["n"], t["llm"]["wins"]) == (2, 0)
    assert (t["heuristic"]["n"], t["heuristic"]["wins"]) == (4, 1)
    assert (t["random"]["n"], t["random"]["wins"]) == (2, 1)
    assert wr["by_commander"]["Edgar Markov"]["wins"] == 1
    assert wr["by_commander"]["Korvold, Fae-Cursed King"]["n"] == 2
    assert wr["by_seat"]["1"]["wins"] == 1 and wr["by_seat"]["2"]["wins"] == 1
    assert wr["by_seat"]["0"]["rate"] == 0.0
    r = t["random"]
    assert r["rate"] == 0.5 and r["note"] == "small sample"
    assert r["ci95"][0] == pytest.approx(0.0945, abs=1e-3)
    assert r["ci95"][1] == pytest.approx(0.9055, abs=1e-3)


def test_wilson_properties():
    assert report.wilson_interval(0, 0) is None
    lo, hi = report.wilson_interval(30, 60)
    assert lo < 0.5 < hi
    assert report.wilson_interval(0, 5)[0] == 0.0
    assert "note" not in report._rate(10, 30) and report._rate(10, 29)["note"] == "small sample"


def test_game_length(stats):
    gl = stats["game_length"]
    assert gl["turns"] == {"n": 2, "mean": 10.0}
    assert gl["duration_s"] == {"n": 2, "mean": 450.0}


def test_latency_exact(stats):
    lat = stats["latency_ms"]
    o = lat["overall"]
    assert o["n"] == 15
    assert o["mean"] == pytest.approx(506.0)
    assert o["median"] == 40
    assert o["p95"] == pytest.approx(2300.0)
    llm = lat["by_source"]["llm"]
    assert (llm["decisions"], llm["n"]) == (6, 5)
    assert llm["mean"] == pytest.approx(1460.0)
    assert llm["median"] == 1000
    assert llm["p95"] == pytest.approx(2800.0)
    assert lat["by_source"]["heuristic"]["mean"] == 30
    assert lat["by_source"]["deterministic"]["n"] == 2
    assert lat["by_source"]["random"]["median"] == 10
    assert lat["by_source"]["fallback"]["mean"] == 100


def test_llm_telemetry_known_games_only(stats):
    llm = stats["llm"]
    assert llm["games_with_llm_seats"] == 4
    assert llm["requests"] == {"total": 5, "per_game": pytest.approx(5 / 3), "games_with_data": 3}
    assert llm["input_tokens"]["total"] == 160
    assert llm["output_tokens"]["total"] == 16
    assert llm["cache_read_tokens"]["total"] == 60
    assert llm["input_tokens"]["per_game"] == pytest.approx(160 / 3)
    assert "llm.requests" in stats["partial"]
    assert "llm.requests" not in stats["missing"]


def test_without_llm_and_bridge(stats):
    nl = stats["decisions"]["resolved_without_llm"]
    assert nl["decisions"] == 16 and nl["without_llm"] == 10
    assert nl["pct"] == pytest.approx(62.5)
    assert stats["decisions"]["bridge_auto_passes"] == {"total": 16, "games_with_data": 2}


def test_invalid_timeouts_errors(stats):
    assert stats["invalid_attempts"]["total"] == 3
    assert stats["invalid_attempts"]["games_with_data"] == 4
    # g03 has no events file and no telemetry: unknown, not zero
    assert stats["timeouts"] == {"total": 2, "games_with_data": 3}
    assert "timeouts" in stats["partial"]
    assert stats["engine_errors"]["total"] == 1


def test_null_not_zero_when_nothing_known():
    g3 = [g for g in report.collect([FIX]) if g.game_id == "g03"]
    s = report.compute_stats(g3)
    assert s["timeouts"]["total"] is None and "timeouts" in s["missing"]
    assert s["llm"]["requests"]["total"] is None and s["llm"]["requests"]["per_game"] is None
    assert "llm.requests" in s["missing"] and "llm.input_tokens" in s["missing"]
    assert s["decisions"]["bridge_auto_passes"]["total"] is None
    assert "bridge_auto_passes" in s["missing"]
    assert s["latency_ms"]["by_source"]["llm"]["mean"] is None
    assert "latency_ms.by_source.llm" in s["missing"]
    assert s["invalid_attempts"]["total"] == 0  # known from decision records
    md = report.render_markdown(s)
    assert "n/a" in md and "Missing" in md


def test_empty_stats():
    s = report.compute_stats([])
    assert s["games"]["total"] == 0
    assert s["latency_ms"]["overall"]["mean"] is None
    assert s["decisions"]["resolved_without_llm"]["pct"] is None
    assert s["invalid_attempts"]["total"] is None
    assert {"win_rates", "latency_ms.overall", "decisions_without_llm"} <= set(s["missing"])
    report.render_markdown(s)


def test_render_markdown(stats):
    md = report.render_markdown(stats)
    assert "small sample" in md
    assert "Wilson" in md and "| llm |" in md
    assert "62.5%" in md
    json.dumps(stats)  # serialisable


def test_game_summary():
    s = report.game_summary(FIX / "run1" / "g01")
    assert "Winner: Bob-H (seat 1)" in s
    assert "Cara-R > Dan-H > Alice-LLM" in s
    assert "seat 0: deterministic 1, llm 3" in s
    assert "Invalid decision attempts (in decision records): 1" in s
    assert "timeout" in s
    p = report.game_summary(FIX / "run2" / "g04")
    assert "paused" in p and "pause (reason=usage_limit, seat=0)" in p
    f = report.game_summary(FIX / "run1" / "g02")
    assert "error at bridge: boom" in f
    m = report.game_summary(FIX / "run2" / "g03")
    assert "Elimination order: unknown or none" in m


def test_privileged_never_walked(tmp_path):
    dst = tmp_path / "games"
    shutil.copytree(FIX, dst)
    nested = dst / "run1" / "g01" / "privileged" / "decoy"
    nested.mkdir()
    (nested / "game.json").write_text("{}", encoding="utf-8")
    assert len(report.collect([dst])) == 4
