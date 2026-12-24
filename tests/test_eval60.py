"""The tournament layout (eval60), its mixed tables, and the guard that keeps its deals out of everything else."""
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

from commander_lab import held_out as H  # noqa: E402

CELLS = tr.cell_defs_eval60(1761)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """The command, in this process: its return code and what it wrote to stderr."""
    was = tr.RUNS

    def go(*args):
        monkeypatch.setattr(sys, "argv", ["train_round.py", "--manifest-only", "--runs-dir", str(tmp_path), *args])
        try:
            tr.main()
        except SystemExit as exc:
            return SimpleNamespace(returncode=1, stderr=str(exc))
        return SimpleNamespace(returncode=0, stderr=capsys.readouterr().err)
    yield go
    tr.RUNS = was


def test_every_set_four_times_and_every_deck_once_in_every_seat_of_it():
    assert len(CELLS) == 60 and len({c["game_seed"] for c in CELLS}) == 60 and len({c["id"] for c in CELLS}) == 60
    assert {c["mode"] for c in CELLS} == {"ia"}
    for decks in tr.EVAL_SETS:
        games = [c["seat_decks"] for c in CELLS if set(c["seat_decks"]) == set(decks)]
        assert len(games) == 4
        assert Counter((d, s) for g in games for s, d in enumerate(g)) == {(d, s): 1 for d in decks for s in range(4)}
        assert Counter(p for g in games for p in zip(g, g[1:])) == {(x, y): 1 for x in decks for y in decks if x != y}
    assert tr.seat_counts([c["seat_decks"] for c in CELLS]) == {(d, s): 10 for d in tr.SIX_DECKS for s in range(4)}
    assert CELLS == tr.cell_defs_eval60(1761)
    assert {c["game_seed"] for c in CELLS}.isdisjoint(c["game_seed"] for c in tr.cell_defs_eval60(1762))


def test_mixed_tables():
    lone = tr.odd_seats(CELLS)
    of = {c["id"]: c for c in CELLS}
    assert len(lone) == 30 and lone == tr.odd_seats(CELLS)
    assert set(Counter(tuple(sorted(of[c]["seat_decks"])) for c in lone).values()) == {2}
    assert Counter(of[c]["seat_decks"][s] for c, s in lone.items()) == {d: 5 for d in tr.SIX_DECKS}
    assert set(Counter((of[c]["seat_decks"][s], s) for c, s in lone.items()).values()) <= {1, 2}
    assert set(Counter(lone.values()).values()) == {7, 8}
    new, old = tr.with_builds(CELLS, "r18", "new"), tr.with_builds(CELLS, "r18", "old")
    assert [c["id"] for c in new] == [c["id"] for c in old]
    for a, b in zip(new, old):
        assert a["seat_builds"].count(None) == 1 and a["seat_builds"][a["odd_seat"]] is None
        assert b["seat_builds"].count("r18") == 1 and b["seat_builds"][b["odd_seat"]] == "r18" and a["odd_seat"] == b["odd_seat"]
    assert all(c["seat_builds"] == ["r18"] * 4 for c in tr.with_builds(CELLS, "r18", None))


def test_a_config_names_a_build_only_for_an_old_seat():
    c = tr.with_builds(CELLS, "r18", "old")[0]
    assert tr.config_text(c).count('build = "r18"') == 1 and "build =" not in tr.config_text(CELLS[0])


def test_old_pilots_count_in_the_memory_a_round_may_take():
    free = (10.0, 10.0 + 3.0 + 3 * 3.8 + 0.1)                             # room for three workers and little more
    assert tr.fitting_workers(4, 0, free) == 3 and tr.fitting_workers(4, 1.3, free) == 2 and tr.fitting_workers(1, 1.3, (30.0, 31.0)) == 1
    cells = tr.with_builds(CELLS, "r18", None)
    assert {round(tr.frozen_gb(c), 2) for c in cells} == {0.6, 1.45} and tr.frozen_gb(CELLS[0]) == 0


def test_the_register_closes_the_tournaments_and_nothing_already_played():
    closed = H.closed_deals()
    assert {c["game_seed"] for c in CELLS} <= set(closed)                 # holds until 1761 is marked spent
    assert closed[CELLS[0]["game_seed"]] == "tournament seed 1761"


def test_a_spent_tournament_opens_and_reserved_human_seeds_are_closed():
    rows = [H.Row((1761,), 60, "tournament after round 23", "spent (analysed)"), H.Row((1762,), 60, "Tournament", "held-out"),
            H.Row((77,), 2, "reserved human benchmark", "held-out"), H.Row((1736,), 24, "training round 19", "held-out")]
    closed = H.closed_deals(rows)
    assert len(closed) == 60 + 3 and 77 in closed and CELLS[0]["game_seed"] not in closed
    H.refuse([CELLS[0]["game_seed"]], "x", rows)
    with pytest.raises(H.HeldOut, match="tournament seed 1762"):
        H.refuse([1, H.tournament_deals(1762)[7]], "x", rows)
    with pytest.raises(H.HeldOut, match="stays closed"):
        H.refuse_run("human-g1")


def test_the_command_and_every_way_round_it(tmp_path, run):
    r = run("--round", "ev-a", "--seed", "1761", "--number", "23", "--layout", "eval60")
    assert r.returncode == 0, r.stderr
    m = json.loads((tmp_path / "ev-a" / "manifest.json").read_text(encoding="utf-8"))
    assert m["layout"] == "eval60" and m["size"] == 60 and m["frozen"] is None and "seat_builds" not in m["games"][0]
    r = run("--round", "ev-a-old", "--seed", "1761", "--number", "23", "--layout", "eval60", "--frozen", "r18", "--odd", "new")
    assert r.returncode == 0, r.stderr                                     # the same deals with older pilots
    m = json.loads((tmp_path / "ev-a-old" / "manifest.json").read_text(encoding="utf-8"))
    assert m["size"] == 30 and m["frozen"] == "r18" and m["games"][0]["seat_builds"].count("r18") == 3
    for args, why in ((("--round", "x", "--replay-of", "ev-a"), "held-out deals"),
                      (("--round", "x", "--replay-of", "human-g1"), "stays closed"),
                      (("--round", "x", "--seed", "1761", "--number", "19", "--layout", "dev24", "--seen-from", "ev-a"), "something else"),
                      (("--round", "x", "--seed", "1736", "--number", "19", "--layout", "eval60"), "something else"),
                      (("--round", "x", "--seed", "999", "--number", "19", "--layout", "eval60"), "register it"),
                      (("--round", "ev-a", "--seed", "1761", "--number", "23", "--layout", "eval60", "--frozen", "r18"), "use a new --round"),
                      (("--round", "x", "--seed", "1736", "--number", "19", "--frozen", "r18"), "belongs to")):
        r = run(*args)
        assert r.returncode and why in r.stderr, (args, r.stderr)
        assert not (tmp_path / "x").exists()


def test_a_tournament_deal_in_a_seen_pool_stops_the_round(tmp_path, run):
    games = [dict(g, mode=m, seeds="fresh") for m in tr.MODES for g in tr.manifest_games(CELLS[:6] if m == "gf" else CELLS[6:21], "t")]
    (tmp_path / "tr-r18").mkdir()
    (tmp_path / "tr-r18" / "manifest.json").write_text(json.dumps({"layout": "dev24", "games": games}), encoding="utf-8")
    r = run("--round", "tr-r19", "--seed", "1736", "--number", "19", "--layout", "dev24")
    assert r.returncode and "held-out deals" in r.stderr, r.stderr
    assert not (tmp_path / "tr-r19").exists()
