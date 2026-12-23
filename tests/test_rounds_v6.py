"""Round layout v6 (mix24): goldfish and interactive, seen and unseen, six games each, seats balanced within each mode."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import train_round as T  # noqa: E402


def pool(first, n=12):
    return [{"game_seed": first + i, "seat_decks": T.rot(T.BASE_ORDER, i), "origin": {"round": "old", "cell": f"c{i}"}} for i in range(n)]


@pytest.mark.parametrize("number", [13, 14, 15, 16])
def test_six_of_each_kind_and_every_deck_three_times_in_each_seat_of_each_mode(number):
    cells = T.cell_defs_mix24(1730, number, {"gf": pool(1), "ia": pool(1, 24)}, set())
    assert Counter((c["mode"], c["seeds"]) for c in cells) == {(m, s): 6 for m in T.MODES for s in T.SEEDS}
    assert len({c["game_seed"] for c in cells}) == 24                       # no deal twice, not even across the modes
    for c in cells:
        assert sorted(c["seat_decks"]) == sorted(T.BASE_ORDER)
    for m in T.MODES:
        for d in T.BASE_ORDER:
            assert Counter(c["seat_names"].index(d) for c in cells if c["mode"] == m) == {k: 3 for k in range(4)}


def test_the_unseen_deals_are_fixed_by_the_seed_and_refused_when_played_before():
    pools = {"gf": pool(1), "ia": pool(1, 24)}
    a, b = T.cell_defs_mix24(1730, 13, pools, set()), T.cell_defs_mix24(1730, 13, pools, set())
    assert a == b
    fresh = next(c["game_seed"] for c in a if c["seeds"] == "fresh")
    with pytest.raises(SystemExit, match="already played"):
        T.cell_defs_mix24(1730, 13, pools, {fresh})


def test_too_few_seen_deals_stop_the_round():
    with pytest.raises(SystemExit, match="not enough seen deals"):
        T.cell_defs_mix24(1730, 13, {"gf": pool(1, 4), "ia": pool(1, 24)}, set())


def test_used_seeds_come_from_every_other_manifest(tmp_path):
    for name, seeds in (("tr-a", [1, 2]), ("tr-own", [3])):
        (tmp_path / name).mkdir()
        (tmp_path / name / "manifest.json").write_text(json.dumps({"games": [{"game_seed": s} for s in seeds]}), encoding="utf-8")
    (tmp_path / "odd").mkdir()
    (tmp_path / "odd" / "manifest.json").write_text("not json", encoding="utf-8")
    assert T.used_game_seeds(tmp_path, "tr-own") == {1, 2}


def test_each_mode_plays_its_own_agent_configs():
    cells = T.cell_defs_mix24(1730, 13, {"gf": pool(1), "ia": pool(1, 24)}, set())
    for c in cells:
        assert ("goldfish" in T.config_text(c)) == (c["mode"] == "gf")
