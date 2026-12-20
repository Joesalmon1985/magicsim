"""Methodology v5 round tooling: the 24-game goldfish layout (--layout gf24) and --replay-of."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402


@pytest.fixture(autouse=True)
def no_runs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "RUNS", tmp_path)          # rounds 1-8 are regenerated, never read from a checkout's runs/


def build(round_id="tr-r09", seed=1726, number=9, seen_from=None):
    src = seen_from or tr.default_seen_from(round_id, number)
    cells = tr.cell_defs_gf24(seed, number, tr.seen_deals(tr.deal_pool(src)))
    return cells, tr.manifest_games(cells, round_id)


def test_24_games_one_of_each_deck_each():
    cells, games = build()
    assert len(games) == 24 and len(cells) == 24
    for g in games:
        assert sorted(g["seats"]) == sorted(tr.BASE_ORDER)       # no duplicate pods
        assert g["mode"] == "gf" and g["table"] == "single"
    assert {c["games"] for c in cells} == {1} and not any(c["rotate_seats"] for c in cells)
    assert len({g["game_seed"] for g in games}) == 24            # no deal twice


def test_seat_balance_each_deck_in_each_seat_six_times():
    _, games = build()
    for deck in tr.BASE_ORDER:
        assert Counter(g["seats"].index(deck) for g in games) == {0: 6, 1: 6, 2: 6, 3: 6}
    for half in ("seen", "fresh"):
        sub = [g for g in games if g["seeds"] == half]
        assert Counter(tr.seat_rotation(g["seats"]) for g in sub) == {0: 3, 1: 3, 2: 3, 3: 3}


def test_twelve_seen_and_twelve_unseen():
    cells, games = build()
    assert Counter(g["seeds"] for g in games) == {"seen": 12, "fresh": 12}
    # seen deals are real earlier games, played with the same seed and seats
    played = {}
    for rn in range(1, 9):
        for g in tr.round_games(f"tr-r{rn:02d}"):
            played[g["game_seed"]] = g
    for g in (g for g in games if g["seeds"] == "seen"):
        old = played[g["game_seed"]]
        assert old["mode"] == "gf" and old["table"] == "single" and old["seats"] == g["seats"]
        assert g["origin"]["round"].startswith("tr-r0")
    # unseen deals are new: not in any earlier round, and from Random(R*100+50)
    fresh = [g for g in games if g["seeds"] == "fresh"]
    assert not any(g["game_seed"] in played for g in fresh)
    import random
    rng = random.Random(1726 * 100 + 50)
    assert [g["game_seed"] for g in fresh] == [rng.randrange(2**31) for _ in range(12)]


def test_seen_rule_prefers_the_previous_round_first():
    _, games = build()
    first = [g for g in games if g["seeds"] == "seen"][0]
    assert first["origin"]["round"] == "tr-r08"
    seen = tr.seen_deals(tr.deal_pool(["tr-r08"]) + tr.deal_pool(["tr-r07", "tr-r06"]))
    assert len(seen) == 12
    with pytest.raises(SystemExit):
        tr.seen_deals(tr.deal_pool(["tr-r08"]))                   # one round alone cannot balance the seats


def test_seen_is_chosen_per_round_so_a_gf24_round_feeds_the_next(tmp_path):
    cells, games = build()
    (tmp_path / "tr-r09").mkdir()
    (tmp_path / "tr-r09" / "manifest.json").write_text(json.dumps({"games": games}), encoding="utf-8")
    _, nxt = build("tr-r10", 1727, 10)
    seen10 = [g for g in nxt if g["seeds"] == "seen"]
    assert {g["origin"]["round"] for g in seen10} == {"tr-r09"}      # tr-r09 alone has 24 balanced deals
    # round 9's unseen deals (now reviewed) come before its seen ones
    assert {g["game_seed"] for g in seen10} == {g["game_seed"] for g in games if g["seeds"] == "fresh"}


def test_replay_of_reproduces_deals_and_seats(tmp_path):
    cells, games = build()
    (tmp_path / "tr-r09").mkdir()
    (tmp_path / "tr-r09" / "manifest.json").write_text(json.dumps({"seed": 1726, "number": 9, "games": games}),
                                                       encoding="utf-8")
    rp = tr.manifest_games(tr.cell_defs_replay("tr-r09"), "tr-r09b")
    assert [(g["game_seed"], g["seats"], g["seeds"]) for g in rp] == [(g["game_seed"], g["seats"], g["seeds"]) for g in games]
    assert {g["run_id"].split("-rp-")[0] for g in rp} == {"tr-r09b"}
    # replays also work for an old (non-gf24) round
    old = tr.manifest_games(tr.cell_defs_replay("tr-r08"), "x")
    ref = tr.manifest_games(tr.cell_defs(1725, 8), "tr-r08")
    assert [(g["game_seed"], g["seats"], g["mode"]) for g in old] == [(g["game_seed"], g["seats"], g["mode"]) for g in ref]


def test_main_flags_write_manifests(tmp_path, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "tr-r09", "--seed", "1726", "--number", "9",
                                      "--layout", "gf24", "--manifest-only", "--runs-dir", str(out)])
    tr.main()
    m = json.loads((out / "tr-r09" / "manifest.json").read_text(encoding="utf-8"))
    assert m["layout"] == "gf24" and m["size"] == 24 and m["fresh_seed"] == 172650 and m["seen_from"][0] == "tr-r08"
    assert len(m["cells"]) == 24 and all("game_seed" in c for c in m["cells"])
    monkeypatch.setattr(tr, "RUNS", out)
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "tr-r09b", "--replay-of", "tr-r09",
                                      "--manifest-only", "--runs-dir", str(out)])
    tr.main()
    r = json.loads((out / "tr-r09b" / "manifest.json").read_text(encoding="utf-8"))
    assert r["layout"] == "replay" and r["replay_of"] == "tr-r09" and (r["seed"], r["number"]) == (1726, 9)
    assert [(g["game_seed"], g["seats"]) for g in r["games"]] == [(g["game_seed"], g["seats"]) for g in m["games"]]
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "z", "--manifest-only", "--runs-dir", str(out)])
    with pytest.raises(SystemExit):
        tr.main()                                                # --seed/--number needed without --replay-of


def test_existing_layouts_unchanged():
    # same anchors as tests/test_rounds_v4.py: v3 first game, v4 24-game shape, rounds regenerate, no gf24 keys
    cells = tr.cell_defs(1724, 7, size=48)
    first = tr.manifest_games(cells, "tr-r07")[0]
    assert (first["cell"], first["game_seed"], first["seats"]) == ("gf-seen-single", 40155333, ["BlueFarm", "Kinnan", "RogThras", "Sisay"])
    g8 = tr.manifest_games(tr.cell_defs(1725, 8), "tr-r08")
    assert len(g8) == 24 and all("origin" not in g for g in g8)
    assert tr.layout_of(24, False) == "v4-24" and tr.layout_of(48, False) == "v3-48" and tr.layout_of(24, True) == "v4-eval48"


def test_sim_forced_game_seeds_env_is_wired():
    src = (ROOT / "commander_lab" / "sim.py").read_text(encoding="utf-8")
    assert "COMMANDER_LAB_GAME_SEEDS" in src
    assert "COMMANDER_LAB_GAME_SEEDS" in (ROOT / "scripts" / "train_round.py").read_text(encoding="utf-8")
