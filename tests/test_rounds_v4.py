"""Methodology v4 round tooling: the 24-game layout, dup-pairing rotation, old-round reproducibility, the eval layout,
the acceptance rules and the human benchmark's slow-win / multi-round / pinned-build selection."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import accept_gate as ag  # noqa: E402
import human_goldfish as hg  # noqa: E402
import test_human_goldfish as thg  # noqa: E402
import train_round as tr  # noqa: E402


def games_of(cells, rid="t"):
    return tr.manifest_games(cells, rid)


# ---------------------------------------------------------------- 24-game layout

def test_v4_layout_is_24_games_in_eight_groups_of_three():
    cells = tr.cell_defs(1725, 8)                         # default size 24
    games = games_of(cells)
    assert len(games) == 24
    groups = Counter(g["group"] for g in games)
    assert groups == {"gf-seen-single": 3, "gf-fresh-single": 3, "ia-seen-single": 3, "ia-fresh-single": 3,
                      "gf-seen-dup": 3, "gf-fresh-dup": 3, "ia-seen-dup": 3, "ia-fresh-dup": 3}
    # every dup group plays three different pairings, one game each
    for g in ("gf-seen-dup", "gf-fresh-dup", "ia-seen-dup", "ia-fresh-dup"):
        pairs = [c["pairing"] for c in cells if c["group"] == g]
        assert len(pairs) == len(set(pairs)) == 3
    assert {c["games"] for c in cells if c["table"] == "single"} == {3}
    assert tr.slots_for(next(c for c in cells if c["table"] == "single"), 4) == 3


def test_v4_seen_seeds_are_the_registered_deals_and_fresh_come_from_the_round_seed():
    cells = {c["id"]: c for c in tr.cell_defs(1725, 8)}
    assert cells["gf-seen-single"]["run_seed"] == 1716 and cells["ia-seen-single"]["run_seed"] == 171701
    assert cells["gf-fresh-single"]["run_seed"] == 172501 and cells["ia-fresh-single"]["run_seed"] == 172502
    for c in cells.values():
        if c["table"] != "dup":
            continue
        p = tr.PAIRINGS.index(tuple(c["pairing"].split("+"))) + 1
        base = {"gf-seen": 180000, "ia-seen": 180100}.get(f"{c['mode']}-{c['seeds']}")
        if base:
            assert c["run_seed"] == base + p
        else:
            assert c["run_seed"] == 172500 + (10 if c["mode"] == "gf" else 20) + p
    # the seen single deals are games 1-3 of the v3 seen cell: the same game seeds
    v3 = {g["cell"]: g for g in games_of(tr.cell_defs(1725, 8, size=48)) if g["game_index"] < 3}
    seen = [g for g in games_of(tr.cell_defs(1725, 8)) if g["cell"] == "gf-seen-single"]
    old = [g for g in games_of(tr.cell_defs(1725, 8, size=48)) if g["cell"] == "gf-seen-single"][:3]
    assert [g["game_seed"] for g in seen] == [g["game_seed"] for g in old] and v3


def test_dup_rotation_balances_over_six_consecutive_rounds():
    for start in (1, 8, 20):
        tot = {g: Counter() for g in ("gf-seen", "gf-fresh", "ia-seen", "ia-fresh")}
        for n in range(start, start + 6):
            rot = tr.dup_rotation(n)
            for g, idx in rot.items():
                assert len(idx) == len(set(idx)) == 3
                tot[g].update(idx)
            # within one round every pairing is played once by goldfish and once by interactive
            assert sorted(rot["gf-seen"] + rot["gf-fresh"]) == list(range(6))
            assert sorted(rot["ia-seen"] + rot["ia-fresh"]) == list(range(6))
        for g, c in tot.items():
            assert dict(c) == {i: 3 for i in range(6)}, (start, g, c)
    assert tr.dup_rotation(1) == tr.dup_rotation(7)       # the schedule is periodic in 6 rounds, a function of the number only
    assert tr.dup_rotation(1)["gf-seen"] == [0, 1, 2] and tr.dup_rotation(2)["gf-seen"] == [1, 2, 3]


def test_manifest_records_rotation_and_eval_flag(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "x-r05", "--seed", "1726", "--number", "5",
                                      "--manifest-only", "--runs-dir", str(tmp_path)])
    tr.main()
    m = json.loads((tmp_path / "x-r05" / "manifest.json").read_text(encoding="utf-8"))
    assert m["layout"] == "v4-24" and m["size"] == 24 and m["eval_round"] is True and m["eval"] is False
    assert m["dup_rotation"]["gf-seen"] == ["Kinnan+Sisay", "RogThras+Sisay", "BlueFarm+Kinnan"]       # window from (5-1) % 6 = 4
    assert m["dup_rotation"]["gf-fresh"] == ["BlueFarm+RogThras", "BlueFarm+Sisay", "Kinnan+RogThras"]
    assert len(m["games"]) == 24
    assert "evaluation round" in capsys.readouterr().err        # fifth round started without --eval warns


def test_runs_dir_requires_manifest_only(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "x", "--seed", "1", "--number", "1", "--runs-dir", str(tmp_path)])
    with pytest.raises(SystemExit):
        tr.main()


# ---------------------------------------------------------------- the evaluation layout

def test_eval_layout_is_48_unseen_games():
    for n in (5, 10):
        cells = tr.cell_defs(1727, n, eval_=True)
        games = games_of(cells)
        assert len(games) == 48 and tr.is_eval_round(n)
        assert {c["seeds"] for c in cells} == {"fresh"} and not any("seen" in c["id"] for c in cells)
        assert Counter((g["mode"], g["table"]) for g in games) == {(m, t): 12 for m in ("gf", "ia") for t in ("single", "dup")}
        for mode in ("gf", "ia"):
            pairs = Counter(c["pairing"] for c in cells if c["mode"] == mode and c["table"] == "dup")
            assert len(pairs) == 6 and set(pairs.values()) == {2}
        seeds = [(c["mode"], c["run_seed"]) for c in cells]
        assert len(seeds) == len(set(seeds))              # no deal played twice
    assert not tr.is_eval_round(7) and tr.is_eval_round(15)


# ---------------------------------------------------------------- old rounds stay reproducible

def test_v3_layout_unchanged_anchor():
    cells = tr.cell_defs(1724, 7, size=48)
    assert tr.cell_defs(1724, 7, size=48) == tr.cell_defs_v3(1724, 7)
    games = games_of(cells, "tr-r07")
    assert len(cells) == 28 and len(games) == 48
    first = games[0]
    assert (first["cell"], first["game_seed"], first["seats"]) == ("gf-seen-single", 40155333, ["BlueFarm", "Kinnan", "RogThras", "Sisay"])


@pytest.mark.parametrize("rid", ["tr-r01", "tr-r02", "tr-r03", "tr-r04", "tr-r05", "tr-r06", "tr-r07"])
def test_rounds_1_to_7_regenerate_their_manifests(rid):
    mp = ROOT / "runs" / rid / "manifest.json"
    if not mp.exists():
        pytest.skip(f"{mp} not available in this checkout")
    m = json.loads(mp.read_text(encoding="utf-8"))
    cells = tr.cell_defs(m["seed"], m["number"], size=48)
    assert [{k: c[k] for k in m["cells"][0]} for c in cells] == m["cells"]
    assert games_of(cells, rid) == m["games"]


def test_v3_manifest_keeps_its_original_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["train_round.py", "--round", "old", "--seed", "1724", "--number", "7", "--size", "48",
                                      "--manifest-only", "--runs-dir", str(tmp_path)])
    tr.main()
    m = json.loads((tmp_path / "old" / "manifest.json").read_text(encoding="utf-8"))
    assert set(m) == {"round", "seed", "number", "build", "builds", "cells", "games"} and len(m["games"]) == 48


# ---------------------------------------------------------------- acceptance rules

def deckrow(seats, turns):
    import statistics
    return {"seats": seats, "wins": len(turns), "median": statistics.median(turns) if turns else None, "turns": sorted(turns)}


def report(old, new, compared=12, mismatch=None, games=None):
    return {"pairing": {"compared": compared, "undecided_in_one_build": [], "not_in_new": 0, "not_in_old": 0,
                        "seed_mismatch": mismatch or []},
            "decks": {"old": old, "new": new}, "games": games or [], "summary": {"identical_decisions": 5, "diverged": 7}}


OLD = {"Sisay": deckrow(12, [6, 7, 8]), "Kinnan": deckrow(12, [4, 5, 5, 6])}


def test_accept_passes_equal_and_better():
    new = {"Sisay": deckrow(12, [5, 7, 8]), "Kinnan": deckrow(12, [4, 5, 5, 6])}
    res = ag.evaluate(report(OLD, new), {"targets": ["Sisay"], "require_target_improvement": True})
    assert res["verdict"] == "pass", res["checks"]


def test_accept_fails_lost_win_or_slower_median():
    lost = {"Sisay": deckrow(12, [6, 7]), "Kinnan": deckrow(12, [4, 5, 5, 6])}
    assert ag.evaluate(report(OLD, lost))["verdict"] == "fail"
    slow = {"Sisay": deckrow(12, [6, 7, 8]), "Kinnan": deckrow(12, [5, 6, 6, 7])}
    res = ag.evaluate(report(OLD, slow))
    assert res["verdict"] == "fail" and any(c["check"] == "Kinnan median" and c["status"] == "fail" for c in res["checks"])
    assert ag.evaluate(report(OLD, slow), {"max_median_slower": 1.5})["verdict"] == "pass"        # parameter
    assert ag.evaluate(report(OLD, slow), {"explained": ["Kinnan:median"]})["verdict"] == "pass"  # overseer explained it
    assert ag.evaluate(report(OLD, lost), {"max_win_loss": 1})["verdict"] == "pass"
    # a target deck gets zero tolerance even when the general tolerance is loose
    assert ag.evaluate(report(OLD, lost), {"max_win_loss": 1, "targets": ["Sisay"]})["verdict"] == "fail"


def test_accept_incomplete_and_target_improvement():
    assert ag.evaluate(report(OLD, OLD, compared=9))["verdict"] == "incomplete"
    assert ag.evaluate(report(OLD, OLD, mismatch=[["a", 0]]))["verdict"] == "incomplete"
    res = ag.evaluate(report(OLD, OLD), {"targets": ["Sisay"], "require_target_improvement": True})
    assert res["verdict"] == "fail"
    assert ag.evaluate(report(OLD, OLD), {"targets": ["Nobody"]})["verdict"] == "incomplete"
    gone = {"Sisay": deckrow(12, []), "Kinnan": OLD["Kinnan"]}
    assert ag.evaluate(report(OLD, gone))["verdict"] == "fail"


def test_port_bases_and_dry_run(capsys):
    assert ag.check_port_bases(23000, 26100) is None
    assert ag.check_port_bases(23000, 26000) is not None and ag.check_port_bases(23000, 23050) is not None
    rc = ag.main(["--round", "tr-r08", "--seed", "1725", "--number", "8", "--old-tree", "oldT", "--new-tree", "newT",
                  "--old-label", "tp-b9", "--new-label", "tp-b10", "--targets", "Sisay", "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0 and "DRY RUN" in out and "PYTHONHASHSEED=0" in out and "--build-root" in out and "oldT" in out
    assert "--port-base 23000" in out and "--port-base 26100" in out and "tr-r08-acc-tp-b9" in out
    assert "gf-seen-single,gf-fresh-single,gf-seen-dup,gf-fresh-dup" in out and "gate_compare.py" in out


# ---------------------------------------------------------------- human benchmark 2

def seat_turns(gdir: Path, seat: str, others, n_own: int):
    lines = []
    t = 0
    for _ in range(n_own):
        t += 1
        lines.append(f"TURN {t} for {seat} (40)")
        for o in others:
            t += 1
            lines.append(f"TURN {t} for {o} (40)")
    (gdir / "privileged" / "game_events.jsonl").write_text(
        "\n".join(json.dumps({"type": "game_action", "message": m}) for m in lines) + "\n", encoding="utf-8")


def setup_round(tmp_path, monkeypatch, rnd):
    monkeypatch.setattr(thg, "ROUND", rnd)
    root = tmp_path
    rows = []
    others = ["BlueFarm", "Kinnan", "RogThras"]
    for cell, gid, winner, own in [("gf-a-single", "g1", "Kinnan", 5), ("gf-b-single", "g2", "Sisay", 8),
                                   ("gf-c-single", "g3", "Sisay", 5), ("gf-d-single", "g4", "Sisay", 7)]:
        names = ["Sisay"] + others
        gdir = thg.make_game(root, cell, gid, names, winner, engine_seed=hash(gid) % 1000)
        seat_turns(gdir, "Sisay", others, own if winner == "Sisay" else 4)
        rows.append({"game": gid, "cell": cell, "seat": "Sisay", "deck": "Sisay", "mode": "gf", "q1": "no",
                     "q2_note": "class: nothing; x", "confidence": "high", "q1_line": "Selvala line" if gid == "g2" else "Derevi"})
    d = root / "runs" / rnd / "verdicts"
    d.mkdir(parents=True, exist_ok=True)
    (d / "Sisay-gf.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return root


def test_slow_wins_are_opt_in_and_respect_the_threshold(tmp_path, monkeypatch):
    root = setup_round(tmp_path, monkeypatch, "tr-v4a")
    plain = hg.candidates(root, "tr-v4a", "sisay")
    assert [c["verdict"]["game"] for c in plain] == ["g1"] and plain[0]["kind"] == "loss"
    slow = hg.candidates(root, "tr-v4a", "sisay", include_slow_wins=True)          # default threshold = 6
    assert sorted(c["verdict"]["game"] for c in slow) == ["g1", "g2", "g4"]        # g3 won on own turn 5: not slow
    assert {c["verdict"]["game"]: (c["kind"], c["own_turn"]) for c in slow}["g2"] == ("slow-win", 8)
    strict = hg.candidates(root, "tr-v4a", "sisay", include_slow_wins=True, slow_turn=7)
    assert sorted(c["verdict"]["game"] for c in strict) == ["g1", "g2"]
    assert hg.GOLDFISH_TARGET["sisay"] == 6
    assert {c["verdict"]["game"]: c["engine"] for c in slow}["g2"] == "selvala"    # engine from the review text


def test_selection_across_rounds_and_engine_variety(tmp_path, monkeypatch):
    root = setup_round(tmp_path, monkeypatch, "tr-v4a")
    monkeypatch.setattr(hg, "ROOT", root)
    c1 = hg.candidates(root, "tr-v4a", "sisay", True)
    for c in c1:
        c["hand"] = [f"{c['verdict']['game']}-{i}" for i in range(7)]
    chosen = hg.select_games(c1, 3)
    assert len(chosen) == 3
    # a candidate sharing engine and hand with an already chosen one is passed over for a different one
    a = dict(c1[0], engine="x", hand=list("abcdefg"), round="r1")
    b = dict(c1[1], engine="x", hand=list("abcdefg"), round="r2")
    c = dict(c1[2], engine="y", hand=list("hijklmn"), round="r3")
    order = [x["engine"] for x in hg.select_games([a, b, c], 2)]
    assert sorted(order) == ["x", "y"]
    pub, key = hg.build_set(chosen, "sisay", ["tr-v4a"], "s")
    assert all(k["kind"] in ("loss", "slow-win") and k["round_cfg_round"] == "tr-v4a" for k in key["games"].values())
    text = json.dumps(pub).lower()
    for secret in ("slow", "engine", "selvala", "kind", "own_turn"):
        assert secret not in text


def test_pinned_worktree_never_moves_benchmark_one():
    with pytest.raises(SystemExit):
        hg.ensure_play_worktree("tp-b8", hg.HGOLD)
    assert hg.HGOLD2 != hg.HGOLD and hg.HGOLD2.name == "CommanderAILab-hgold2"


def test_set_names_separate_state_and_pinned_tree_is_read_from_key(tmp_path, monkeypatch):
    monkeypatch.setattr(hg, "SET", "v2")
    assert hg.state_dir("sisay", tmp_path).name == "sisay-v2"
    monkeypatch.setattr(hg, "SET", None)
    assert hg.state_dir("sisay", tmp_path).name == "sisay"
    monkeypatch.setattr(hg, "ROOT", tmp_path)
    assert hg.play_tree("sisay") == hg.HGOLD                       # no key yet: benchmark 1's tree
    hg._save(hg.state_dir("sisay", tmp_path) / "key.json", {"games": {}, "play_tree": str(tmp_path / "pin")})
    assert hg.play_tree("sisay") == tmp_path / "pin"


def test_baseline_record_is_private_and_complete(tmp_path):
    gdir = thg.make_game(tmp_path, "gf-a-single", "g1", ["Sisay", "BlueFarm", "Kinnan", "RogThras"], "Sisay", engine_seed=7)
    seat_turns(gdir, "Sisay", ["BlueFarm", "Kinnan", "RogThras"], 7)
    kk = {"seat": "Sisay", "seat_index": 0, "ai_opening_hand": [f"C{k}" for k in range(7)]}
    rec = hg.baseline_record(gdir, kk, tmp_path)
    assert rec["seat_won"] is True and rec["seat_win_own_turn"] == 7 and rec["winner_own_turn"] == 7
    assert rec["deal_matches_original"] is True and rec["status"] == "completed" and rec["mulligans"] == 0
