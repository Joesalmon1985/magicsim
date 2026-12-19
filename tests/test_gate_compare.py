import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import gate_compare as gc  # noqa: E402


def row(cell, idx, winner, turn, seats=("BlueFarm", "Kinnan", "RogThras", "Sisay"), status="completed", seed=1, mode="gf"):
    return {"cell": cell, "game_index": idx, "game_seed": seed, "mode": mode, "seats": list(seats),
            "status": status, "winner": winner, "own_turn": turn}


def test_pairing_skips_undecided_and_other_modes():
    old = [row("a", 0, "Kinnan", 5), row("a", 1, "Sisay", 7), row("a", 2, "Kinnan", 4), row("ia", 0, "Kinnan", 3, mode="ia")]
    new = [row("a", 0, "Kinnan", 4), row("a", 1, None, None, status="running"), row("b", 0, "Kinnan", 3, seed=9)]
    pairs, info = gc.pair_games(old, new, "gf")
    assert [(o["game_index"], n["game_index"]) for o, n in pairs] == [(0, 0)]
    assert info["compared"] == 1 and info["in_both"] == 2
    assert info["undecided_in_one_build"] == [["a", 1]]
    assert info["not_in_new"] == 1 and info["not_in_old"] == 1


def test_seed_mismatch_reported():
    pairs, info = gc.pair_games([row("a", 0, "Kinnan", 5, seed=1)], [row("a", 0, "Kinnan", 5, seed=2)])
    assert len(pairs) == 1 and info["seed_mismatch"] == [["a", 0]]


def test_classify():
    o = row("a", 0, "Kinnan", 5)
    assert gc.classify(o, row("a", 0, "Kinnan", 5)) == "same"
    assert gc.classify(o, row("a", 0, "Kinnan", 4)) == "faster win"
    assert gc.classify(o, row("a", 0, "Kinnan", 6)) == "slower"
    assert gc.classify(o, row("a", 0, "Sisay", 3)) == "different winner"


def test_turn_distribution_and_cumulative():
    d = gc.turn_distribution([4, 4, 6, 11, 15])
    assert d["4"] == 2 and d["6"] == 1 and d["11+"] == 2 and d["1"] == 0
    cum = gc.cumulative_pct([4, 4, 6, 11], seats=8)
    assert cum[4] == 25.0 and cum[5] == 25.0 and cum[6] == 37.5 and cum[10] == 37.5
    assert gc.cumulative_pct([], 0)[4] is None


def test_deck_stats_strips_duplicate_suffix():
    rows = [row("a", 0, "Kinnan1", 5, seats=("Kinnan1", "Sisay1", "Kinnan2", "Sisay2")),
            row("a", 1, "Sisay2", 7, seats=("Kinnan1", "Sisay1", "Kinnan2", "Sisay2"))]
    s = gc.deck_stats(rows)
    assert s["Kinnan"]["seats"] == 4 and s["Kinnan"]["wins"] == 1 and s["Kinnan"]["median"] == 5
    assert s["Sisay"]["wins"] == 1 and s["Sisay"]["mean"] == 7


def test_own_turn_index_and_claim_regex():
    tmap = {1: "A", 2: "B", 3: "A", 4: "B", 5: "A"}
    assert gc.own_turn_index(tmap, "A", 4) == 2
    assert gc.own_turn_index({}, "A", 4) is None
    assert gc.CLAIM_RE.search("next-turn win p=1.00") and not gc.CLAIM_RE.search("next-turn win 0.07")
