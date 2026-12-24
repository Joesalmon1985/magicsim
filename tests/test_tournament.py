"""scripts/tournament.py on made-up results: what it counts, what it leaves out, and that it does not claim more than it can."""
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import tournament as T  # noqa: E402
import train_round as tr  # noqa: E402

CELLS = tr.cell_defs_eval60(1761)
TREE = "commander-lab 1 (abc1234)"


def arm(runs, rid, winner, frozen=None, odd=None, spoil=None, app=TREE):
    """A played arm; ``winner(game)`` names the winning seat."""
    cells = tr.with_builds(CELLS, frozen, odd) if frozen else CELLS
    games = tr.manifest_games(cells, rid)
    (runs / rid).mkdir()
    (runs / rid / "manifest.json").write_text(json.dumps({"layout": "eval60", "seed": 1761, "frozen": frozen, "odd": odd, "games": games}), encoding="utf-8")
    for g in games:
        d = runs / g["run_id"] / "20270101-000000-g01-aaaa"
        d.mkdir(parents=True)
        rec = {"finished_at": 1, "status": "completed", "game_seed": g["game_seed"], "seats": [{"name": n} for n in g["seats"]],
               "winner_seat": winner(g), "turns": 20, "perf": {"active_s": 240}, "app_version": app}
        agents = {str(i): {"build": b or f"this tree, {app}"} for i, b in enumerate(g.get("seat_builds") or [])}
        if spoil:
            spoil(g, rec, agents)
        (d / "game.json").write_text(json.dumps(rec), encoding="utf-8")
        (d / "agents.json").write_text(json.dumps(agents), encoding="utf-8")


def run(runs, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["tournament.py", "ev", "--runs-dir", str(runs), "--out", str(runs / "page.md"), *args])
    assert T.main() == 0
    return json.loads((runs / "ev" / "stats" / "tournament.json").read_text(encoding="utf-8")), (runs / "page.md").read_text(encoding="utf-8")


ALL = ("--old", "ev-old", "--lone-new", "ev-n", "--lone-old", "ev-o")


def test_figures():
    lo, hi = T.interval(15, 60)
    assert 0.157 < lo < 0.159 and 0.372 < hi < 0.374
    assert T.interval(0, 10)[0] == 0 and T.interval(0, 0) == (0.0, 1.0)
    assert T.sign_test(5, 5) == 1.0 and T.sign_test(0, 0) == 1.0 and T.sign_test(8, 0) == pytest.approx(2 / 256)


def test_a_plain_tournament_claims_no_progress(tmp_path, monkeypatch):
    arm(tmp_path, "ev", lambda g: g["seats"].index("Kinnan") if "Kinnan" in g["seats"] else 0)
    res, page = run(tmp_path, monkeypatch)
    new = res["arms"]["new"]
    assert new["deck"]["Kinnan"] == [40, 40] and sum(k for k, _ in new["deck"].values()) == 60
    assert all(n == 60 for _, n in new["seat"].values()) and all(n == 10 for _, n in new["deck_seat"].values())
    assert len(new["set"]) == 60 and res["mixed"] is None and "Not answered" in page


def test_a_better_pilot_shows_in_the_pairs(tmp_path, monkeypatch):
    def better(g):                         # a new pilot among old ones wins; an old one among new ones does not
        s = g["odd_seat"]
        return s if g["seat_builds"][s] is None else (s + 1) % 4
    arm(tmp_path, "ev", lambda g: 0)
    arm(tmp_path, "ev-old", lambda g: 0, "r18")
    arm(tmp_path, "ev-n", better, "r18", "new")
    arm(tmp_path, "ev-o", better, "r18", "old")
    res, page = run(tmp_path, monkeypatch, *ALL)
    j = res["mixed"]["all"]
    odd0 = sum(p["seat"] == 1 for p in res["mixed"]["pairs"] if p["arm"] == "lone_new")
    assert j["pairs"] == 60 and j["deals"] == 30 and j["only_old"] == 0 and j["only_new"] == (30 - odd0) + odd0
    assert j["deals_new"] == 30 and j["p"] < 0.001 and "The new pilot is better" in page
    assert res["arms"]["lone_new"]["odd"] == [30, 30] and res["arms"]["lone_old"]["odd"] == [0, 30]


def test_equal_pilots_are_not_told_apart(tmp_path, monkeypatch):
    rng = random.Random(3)
    for rid, args in (("ev", ()), ("ev-old", ("r18",)), ("ev-n", ("r18", "new")), ("ev-o", ("r18", "old"))):
        arm(tmp_path, rid, lambda g: rng.randrange(4), *args)
    res, page = run(tmp_path, monkeypatch, *ALL)
    assert res["mixed"]["all"]["p"] > 0.05 and "Not decided" in page
    for row in res["same_deals"].values():
        assert sum(row) == 40


def test_unfinished_and_wrong_games_are_named_and_left_out(tmp_path, monkeypatch):
    def spoil(g, rec, agents):
        if g["cell"].endswith("01a"):
            rec.update(status="failed", termination_reason="seat_error")
        if g["cell"].endswith("02a"):
            agents["0"]["build"] = "this tree, x"
        if g["cell"].endswith("03a"):
            rec["game_seed"] = 1
    arm(tmp_path, "ev", lambda g: None)
    arm(tmp_path, "ev-old", lambda g: 1, "r18", spoil=spoil)
    res, page = run(tmp_path, monkeypatch, "--old", "ev-old")
    old = res["arms"]["old"]
    assert old["played"] == 57 and len(old["problems"]) == 3 and "seat_error" in page and "not by" in page
    assert res["arms"]["new"]["no_winner"] == 60


def test_two_versions_of_todays_pilots_are_flagged(tmp_path, monkeypatch):
    arm(tmp_path, "ev", lambda g: 0)
    arm(tmp_path, "ev-old", lambda g: 0, "r18")
    arm(tmp_path, "ev-n", lambda g: 0, "r18", "new", app="commander-lab 1 (def5678)")
    _, page = run(tmp_path, monkeypatch, "--old", "ev-old", "--lone-new", "ev-n")
    assert "WARNING: today's pilots were not the same" in page


def test_an_arm_in_the_wrong_place_is_refused(tmp_path, monkeypatch):
    arm(tmp_path, "ev", lambda g: 0)
    arm(tmp_path, "ev-old", lambda g: 0, "r18")
    with pytest.raises(SystemExit, match="is not the"):
        run(tmp_path, monkeypatch, "--lone-new", "ev-old")


def test_the_commands_say_how_long():
    text = T.commands("ev-1", 1761, 23, "r18", 3)
    assert text.count("train_round.py") == 4 and "60 games, about 80 min" in text and "30 games, about 40 min" in text and "about 4.0 h" in text
