"""The dev24 layout (docs/cedh/training/METHOD.md, section 1): every count, for rounds 19 to 28."""
import itertools
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

FIRST, LAST = 19, 28
HALVES = {("gf", "seen"): 3, ("gf", "fresh"): 3, ("ia", "seen"): 9, ("ia", "fresh"): 9}


def write(runs: Path, rid: str, number: int, layout: str, cells: list) -> None:
    (runs / rid).mkdir(parents=True)
    (runs / rid / "manifest.json").write_text(json.dumps({"round": rid, "seed": 1717 + number, "number": number, "layout": layout,
                                                          "games": tr.manifest_games(cells, rid)}), encoding="utf-8")


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """Rounds 16 to 18 (six24), then 19 to 28 (dev24), each made from the manifests before it."""
    runs, was = tmp_path_factory.mktemp("runs"), tr.RUNS
    tr.RUNS = runs
    out = {}
    try:
        old = {"gf": [{"game_seed": 1000 + i, "origin": {"round": "tr-r15"}} for i in range(8)],
               "ia": [{"game_seed": 1000 + i, "origin": {"round": "tr-r15"}} for i in range(16)]}
        for n in range(16, LAST + 1):
            ids, used = tr.default_seen_from(f"tr-r{n}", n), tr.used_game_seeds(runs, f"tr-r{n}")
            if n < FIRST:
                prev, history = tr.six_earlier(ids)
                cells = tr.cell_defs_six24(1717 + n, n, prev, used, old if prev is None else None, history)
            else:
                _, prev, older, history = tr.dev_earlier(ids)
                cells = tr.cell_defs_dev24(1717 + n, n, prev, older, history, used)
                assert cells == tr.cell_defs_dev24(1717 + n, n, prev, older, history, used)      # the same every time
            write(runs, f"tr-r{n}", n, "six24" if n < FIRST else "dev24", cells)
            out[n] = cells
    finally:
        tr.RUNS = was
    return out


def dev(played):
    return {n: c for n, c in played.items() if n >= FIRST}


def test_games_and_names(played):
    for cells in dev(played).values():
        assert Counter((c["mode"], c["seeds"]) for c in cells) == HALVES
        assert {c["id"] for c in cells} == {f"{m}-{k}-{i + 1:02d}" for (m, k), n in HALVES.items() for i in range(n)}
        assert len({c["game_seed"] for c in cells}) == 24 and all(c["games"] == 1 and len(set(c["seat_decks"])) == 4 for c in cells)


def test_every_deck_sits_equally_often_in_every_seat_of_each_mode(played):
    for cells in dev(played).values():
        for m, each in (("gf", 1), ("ia", 3)):
            assert tr.seat_counts([c["seat_decks"] for c in cells if c["mode"] == m]) == {(d, s): each for d in tr.SIX_DECKS for s in range(4)}


def test_pairs_are_even_within_a_round_and_over_rounds(played):
    total = Counter()
    for n, cells in played.items():
        for part, most in ((cells, 1), ([c for c in cells if c["mode"] == "ia"], 2)) if n >= FIRST else ():
            met = Counter(frozenset(p) for c in part for p in itertools.combinations(c["seat_decks"], 2))
            assert len(met) == 15 and max(met.values()) - min(met.values()) <= most, (n, sorted(met.values()))
        total.update(frozenset(p) for c in cells for p in itertools.combinations(c["seat_decks"], 2))
        assert max(total.values()) - min(total.values()) <= 2, (n, sorted(total.values()))


def test_seen_deals_are_the_previous_rounds_unseen_ones_with_their_pods(played):
    def deals(cells, m, kind):
        return [(c["game_seed"], tuple(c["seat_decks"])) for c in cells if (c["mode"], c["seeds"]) == (m, kind)]
    for n in range(FIRST + 1, LAST + 1):
        for m in tr.MODES:
            assert deals(played[n], m, "seen") == deals(played[n - 1], m, "fresh")
        assert not any("note" in c["origin"] for c in played[n])
    assert set(deals(played[FIRST], "gf", "seen")) < set(deals(played[18], "gf", "fresh"))
    seen = deals(played[FIRST], "ia", "seen")
    assert seen[:6] == deals(played[18], "ia", "fresh")
    before = {x for n in (16, 17) for k in ("seen", "fresh") for x in deals(played[n], "ia", k)}
    assert set(seen[6:]) <= before
    notes = [c["origin"].get("note") for c in played[FIRST] if (c["mode"], c["seeds"]) == ("ia", "seen")]
    assert notes == [None] * 6 + [tr.SEEN_OLDER] * 3


def test_an_unseen_deal_played_before_is_refused():
    rng = tr.random.Random(1736 * 100 + tr.DEV_FRESH_BASE)
    with pytest.raises(SystemExit, match="already played"):
        tr.cell_defs_dev24(1736, 19, {}, {}, Counter(), {rng.randrange(2**31)})


def test_reserved_human_games_are_not_opened(tmp_path):
    for name in ("human-x", "tr-a"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "manifest.json").write_text(json.dumps({"games": [{"game_seed": 5 if name == "tr-a" else 6}]}), encoding="utf-8")
    assert tr.used_game_seeds(tmp_path, "") == {5}


def test_the_command_writes_the_manifest_and_wants_the_round_before(tmp_path, played):
    for n in (16, 17):
        write(tmp_path, f"tr-r{n}", n, "six24", played[n])
    cmd = [sys.executable, str(ROOT / "scripts" / "train_round.py"), "--round", "tr-r19", "--seed", "1736", "--number", "19",
           "--layout", "dev24", "--manifest-only", "--runs-dir", str(tmp_path)]
    assert "come from round 18" in subprocess.run(cmd, capture_output=True, text=True).stderr
    write(tmp_path, "tr-r18", 18, "six24", played[18])
    subprocess.run(cmd, check=True, capture_output=True)
    m = json.loads((tmp_path / "tr-r19" / "manifest.json").read_text(encoding="utf-8"))
    assert m["layout"] == "dev24" and m["size"] == 24 and m["fresh_seed"] == 173680 and m["eval_round"] is False
    assert [g["game_seed"] for g in m["games"]] == [c["game_seed"] for c in played[19]]
    assert len(list((tmp_path / "tr-r19" / "cfg").glob("*.toml"))) == 24
