"""Selection and config writing of the human goldfish benchmark, on synthetic rounds."""
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import human_goldfish as hg  # noqa: E402

ROUND = "tr-t"


def make_game(root: Path, cell: str, gid: str, seat_names, winner, engine_seed=11, complete=True, status="completed"):
    run_id = f"{ROUND}-{cell}"
    gdir = root / "runs" / run_id / gid
    (gdir / "decisions").mkdir(parents=True)
    (gdir / "privileged").mkdir()
    seats = [{"seat": i, "name": n, "deck_path": f"X:/old/runs/{run_id}/decks/{hg.seat_deck(n).lower()}.resolved.dck"}
             for i, n in enumerate(seat_names)]
    game = {"game_id": gid, "run_id": run_id, "status": status, "winner": winner, "turns": 12, "engine_seed": engine_seed,
            "game_seed": engine_seed, "seats": seats, "app_version": "commander-lab 0.1.0 (abc1234)"}
    (gdir / "game.json").write_text(json.dumps(game), encoding="utf-8")
    if complete:
        for i in range(len(seat_names)):
            (gdir / "decisions" / f"seat{i}.jsonl").write_text(json.dumps({"message": "Mulligan for free, draw another 7 cards?",
                "decision": {"choice": "no"}, "observation": {"board": [{"is_you": True, "hand": [{"name": f"C{k}"} for k in range(7)]}]}}) + "\n",
                encoding="utf-8")
        (gdir / "privileged" / "game_events.jsonl").write_text(
            "\n".join(json.dumps({"type": "game_action", "message": m}) for m in
                      ["TURN 1 for " + seat_names[0] + " (40)", "TURN 2 for " + seat_names[1] + " (40)",
                       "TURN 3 for " + seat_names[0] + " (40)"]) + "\n", encoding="utf-8")
    decks = root / "runs" / run_id / "decks"
    decks.mkdir(exist_ok=True)
    for n in seat_names:
        (decks / f"{hg.seat_deck(n).lower()}.resolved.dck").write_text("NAME:x\n1 Island\n", encoding="utf-8")
    cfg = root / "runs" / ROUND / "cfg"
    cfg.mkdir(parents=True, exist_ok=True)
    body = ("[game]\nmax_runtime_minutes = 60  # c\nstall_minutes = 20\nengine_seed = true\nmax_turns = 60\n\n[sim]\nseed = 5\nrotate_seats = true\n\n")
    for n in seat_names:
        ac = "configs/agents/csi-001-basic-goldfish.toml" if hg.seat_deck(n) in ("Sisay", "RogThras") else "configs/agents/csi-001-goldfish.toml"
        body += f'[[seats]]\nname = "{n}"\ntype = "competitive"\ndeck = "decks/x.txt"\nagent_config = "{ac}"\n\n'
    (cfg / f"{cell}.toml").write_text(body, encoding="utf-8")
    return gdir


def verdict(root, name, rows):
    d = root / "runs" / ROUND / "verdicts"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}-gf.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def v(cell, gid, seat, q1="no", cls="nothing", conf="high"):
    return {"game": gid, "cell": cell, "seat": seat, "deck": "Sisay", "mode": "gf", "q1": q1, "q2_note": f"class: {cls}; x", "confidence": conf}


SINGLE = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]


def build(tmp_path):
    root = tmp_path
    rows = []
    for i, (q1, cls, conf, winner) in enumerate([("no", "nothing", "high", "Kinnan"), ("no", "nothing", "medium", "BlueFarm"),
                                                  ("yes", "nothing", "high", "Kinnan"), ("no", "mistake", "high", "Kinnan"),
                                                  ("uncertain", "reasonable", "low", "Kinnan"), ("no", "reasonable", "medium", "RogThras"),
                                                  ("no", "nothing", "high", "Sisay")]):
        cell = f"gf-c{i}-single"
        make_game(root, cell, f"g{i}", SINGLE, winner, engine_seed=100 + i)
        rows.append(v(cell, f"g{i}", "Sisay", q1, cls, conf))
    # incomplete record, and a dup table whose seat 'Sisay2' lost
    make_game(root, "gf-inc-single", "g20", SINGLE, "Kinnan", complete=False)
    rows.append(v("gf-inc-single", "g20", "Sisay"))
    make_game(root, "gf-d-dup", "g30", ["Sisay2", "RogThras1", "Sisay1", "RogThras2"], "RogThras2", engine_seed=300)
    rows += [v("gf-d-dup", "g30", "Sisay2", conf="medium"), v("gf-d-dup", "g30", "Sisay1", conf="medium")]
    verdict(root, "Sisay", rows)
    return root


def test_candidates_filters(tmp_path):
    root = build(tmp_path)
    cands = hg.candidates(root, ROUND, "sisay")
    got = sorted((c["verdict"]["game"], c["seat"]["name"]) for c in cands)
    # kept: g0, g1 (nothing), g5 (reasonable medium), g30 twice (dup, one game). dropped: q1 yes, mistake, uncertain,
    # winner == seat (g6), incomplete records (g20)
    assert got == [("g0", "Sisay"), ("g1", "Sisay"), ("g30", "Sisay1"), ("g30", "Sisay2"), ("g5", "Sisay")]


def test_selection_order_and_one_seat_per_game(tmp_path):
    root = build(tmp_path)
    chosen = hg.select_games(hg.candidates(root, ROUND, "sisay"), 4)
    ids = [c["verdict"]["game"] for c in chosen]
    assert len(set(ids)) == len(ids) == 4            # g30 once only
    assert ids[0] == "g0"                            # nothing/high first
    assert "g5" in ids and ids.index("g5") == 3      # reasonable only after every 'nothing' game


def test_set_and_key_separate_public_from_private(tmp_path, monkeypatch):
    root = build(tmp_path)
    chosen = hg.select_games(hg.candidates(root, ROUND, "sisay"), 4)
    monkeypatch.setattr(hg, "ROOT", root)
    pub, key = hg.build_set(chosen, "sisay", ROUND, "seed")
    text = json.dumps(pub).lower()
    for secret in ("winner", "nothing", "reasonable", "confidence", "engine_seed", "hand", "review"):
        assert secret not in text
    assert sorted(g["number"] for g in pub["games"]) == [1, 2, 3, 4]
    k = key["games"]["1"]
    assert k["tier"] in ("nothing", "reasonable/uncertain") and k["ai_opening_hand"] == [f"C{i}" for i in range(7)]
    pub2, _ = hg.build_set(chosen, "sisay", ROUND, "seed")
    assert pub == pub2                               # numbering is deterministic
    dup = next((g for g in pub["games"] if g["table"] == "duplicate"), None)
    if dup:
        assert "Sisay (AI)" in dup["opponents"]


def test_config_reproduces_the_game(tmp_path, monkeypatch):
    root = build(tmp_path)
    monkeypatch.setattr(hg, "ROOT", root)
    g = json.loads((root / "runs" / f"{ROUND}-gf-d-dup" / "g30" / "game.json").read_text())
    key = {"game_dir": f"runs/{ROUND}-gf-d-dup/g30", "seat": "Sisay2", "cell": "gf-d-dup", "round_cfg_round": ROUND}
    play = tmp_path / "play"
    out = hg.write_config(key, tmp_path / "cfg.toml", hgold=play, root=root)
    cfg = tomllib.loads(out.read_text(encoding="utf-8"))
    assert cfg["sim"]["seed"] == g["engine_seed"] == 300 and cfg["sim"]["rotate_seats"] is False
    assert [s["name"] for s in cfg["seats"]] == ["Sisay2", "RogThras1", "Sisay1", "RogThras2"]
    assert [s["type"] for s in cfg["seats"]] == ["human", "competitive", "competitive", "competitive"]
    assert "agent_config" not in cfg["seats"][0]
    assert cfg["seats"][2]["agent_config"].endswith("configs/agents/csi-001-basic-goldfish.toml")
    assert cfg["seats"][2]["agent_config"].startswith(str(play).replace("\\", "/"))
    assert all("resolved.dck" in s["deck"] and Path(s["deck"]).exists() for s in cfg["seats"])
    assert cfg["game"]["max_runtime_minutes"] == 240 and cfg["game"]["stall_minutes"] == 120
    assert cfg["game"]["bridge_max_interactions_per_turn"] == 3000 and cfg["game"]["max_decisions_per_seat"] == 9000
    assert cfg["game"]["engine_seed"] is True and cfg["game"]["max_turns"] == 60
    assert cfg["perf"]["recording"] == "full"
    ai = hg.write_config(key, tmp_path / "ai.toml", hgold=play, root=root, human=False, max_turns=4)
    c2 = tomllib.loads(ai.read_text(encoding="utf-8"))
    assert [s["type"] for s in c2["seats"]] == ["competitive"] * 4 and c2["game"]["max_turns"] == 4
    assert c2["seats"][0]["agent_config"].endswith("csi-001-basic-goldfish.toml")


def test_public_list_hides_everything_private(tmp_path, monkeypatch):
    root = build(tmp_path)
    monkeypatch.setattr(hg, "ROOT", root)
    chosen = hg.select_games(hg.candidates(root, ROUND, "sisay"), 3)
    pub, key = hg.build_set(chosen, "sisay", ROUND, "s")
    sd = hg.state_dir("sisay", root)
    hg._save(sd / "set.json", pub)
    hg._save(sd / "key.json", key)
    rows = "\n".join(hg.public_lines("sisay")).lower()
    for secret in ("winner", "kinnan wins", "nothing", "reasonable", "hand", "high", "medium"):
        assert secret not in rows.replace("kinnan", "")
    assert "join as" in rows and "not played" in rows
