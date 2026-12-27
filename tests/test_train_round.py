"""Training round manifest (scripts/train_round.py): pure derivation, no engine."""
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402


def manifest(seed=1718, number=1):
    cells = tr.cell_defs(seed, number, size=48)
    return cells, tr.manifest_games(cells, "tr-t")


def deck(n):
    return re.sub(r"\d+$", "", n)


def test_shape():
    cells, games = manifest()
    assert len(games) == 48 and len(cells) == 28
    groups = Counter(g["group"] for g in games)
    assert len(groups) == 8 and set(groups.values()) == {6}
    assert Counter(c["table"] for c in cells) == {"single": 4, "dup": 24}
    assert Counter(deck(s) for g in games for s in g["seats"]) == {d: 48 for d in tr.BASE_ORDER}


def test_pairings_and_names():
    cells, games = manifest()
    pair = Counter(g["pairing"] for g in games if g["table"] == "dup")
    assert len(pair) == 6 and set(pair.values()) == {4}
    for g in games:
        assert len(set(g["seats"])) == 4
        assert not [1 for x in g["seats"] for y in g["seats"] if x != y and x in y]
        if g["table"] == "dup":
            assert Counter(deck(s) for s in g["seats"]) == {d: 2 for d in g["pairing"].split("+")}
    # every cell's config carries those seats with the mode's agent configs
    for c in cells:
        text = tr.config_text(c)
        assert [m for m in re.findall(r'^name = "(\w+)"', text, re.M)] == c["seat_names"]
        assert ("goldfish" in text) == (c["mode"] == "gf")
        assert f"seed = {c['run_seed']}" in text and f"games = {c['games']}" in text
        assert f"rotate_seats = {'true' if c['rotate_seats'] else 'false'}" in text


def seeds_of(games):
    return {(g["cell"], g["game_index"]): (g["run_seed"], g["game_seed"], tuple(g["seats"])) for g in games}


def test_seen_independent_of_seed_fresh_dependent():
    a = seeds_of(manifest(1718, 1)[1])
    b = seeds_of(manifest(1900, 1)[1])
    for k in a:
        assert (a[k] == b[k]) == ("-seen-" in k[0]), k
    # the round number changes fresh seatings (rotation) but never the seen ones
    c = seeds_of(manifest(1718, 2)[1])
    for k in a:
        if "-seen-" in k[0]:
            assert a[k] == c[k]
    assert any(a[k][2] != c[k][2] for k in a if "-fresh-" in k[0])


def test_registered_seeds():
    cells = {c["id"]: c for c in tr.cell_defs(1718, 1, size=48)}
    assert cells["gf-seen-single"]["run_seed"] == 1716 and cells["ia-seen-single"]["run_seed"] == 171701
    assert cells["gf-fresh-single"]["run_seed"] == 171801 and cells["ia-fresh-single"]["run_seed"] == 171802
    for p, (x, y) in enumerate(tr.PAIRINGS, start=1):
        assert cells[f"gf-seen-dup-{x}+{y}"]["run_seed"] == 180000 + p
        assert cells[f"ia-seen-dup-{x}+{y}"]["run_seed"] == 180100 + p
        assert cells[f"gf-fresh-dup-{x}+{y}"]["run_seed"] == 171800 + 10 + p
        assert cells[f"ia-fresh-dup-{x}+{y}"]["run_seed"] == 171800 + 20 + p
        assert cells[f"gf-seen-dup-{x}+{y}"]["seat_names"] == [f"{x}1", f"{y}1", f"{x}2", f"{y}2"]
        # round 1: fresh dups rotated left by 1; round 2 by 2
        assert cells[f"gf-fresh-dup-{x}+{y}"]["seat_names"] == [f"{y}1", f"{x}2", f"{y}2", f"{x}1"]
    assert cells["gf-seen-single"]["seat_names"] == tr.BASE_ORDER
    assert cells["gf-fresh-single"]["seat_names"] == ["RogThras", "Sisay", "BlueFarm", "Kinnan"]   # left by 2N mod 4 = 2
    r2 = {c["id"]: c for c in tr.cell_defs(1718, 2, size=48)}
    assert r2["gf-fresh-single"]["seat_names"] == tr.BASE_ORDER                                    # 4 mod 4 = 0
    assert r2["gf-fresh-dup-BlueFarm+Kinnan"]["seat_names"] == ["BlueFarm2", "Kinnan2", "BlueFarm1", "Kinnan1"]


def test_game_seeds_follow_sim_derivation():
    _, games = manifest()
    g = [x for x in games if x["cell"] == "gf-seen-single"]
    rng = random.Random(1716)
    assert [x["game_seed"] for x in g] == [rng.randrange(2**31) for _ in range(6)]
    # one-game sims play the written order
    d = [x for x in games if x["cell"] == "gf-seen-dup-BlueFarm+Kinnan"]
    assert d[0]["seats"] == ["BlueFarm1", "Kinnan1", "BlueFarm2", "Kinnan2"]
    # singles rotate left by game index
    assert g[1]["seats"] == ["Kinnan", "RogThras", "Sisay", "BlueFarm"] and g[4]["seats"] == g[0]["seats"]


def test_gf_seen_single_matches_pod_r4():
    run = ROOT / "runs" / "pod-r4"
    found = {}
    for d in sorted(run.glob("20[0-9][0-9]*-g*")) if run.exists() else []:
        try:
            gj = json.loads((d / "game.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        m = re.search(r"-g(\d+)-", d.name)
        if m and int(m.group(1)) <= 6:
            found[int(m.group(1))] = gj
    if len(found) < 6:
        pytest.skip("runs/pod-r4 absent or incomplete")
    mine = [x for x in manifest()[1] if x["cell"] == "gf-seen-single"]
    for i in range(6):
        assert found[i + 1]["game_seed"] == mine[i]["game_seed"]
        assert [s["name"] for s in sorted(found[i + 1]["seats"], key=lambda s: s["seat"])] == mine[i]["seats"]


def test_scheduling_costs():
    c = {x["id"]: x for x in tr.cell_defs(1, 1, size=48)}
    assert tr.slots_for(c["gf-seen-single"], 4) == 4 and tr.slots_for(c["gf-seen-single"], 8) == 4
    assert tr.slots_for(c["gf-seen-single"], 2) == 2
    assert tr.slots_for(c["gf-seen-dup-BlueFarm+Kinnan"], 4) == 1
