"""The hidden-information audit must catch a planted leak and pass a clean game."""

import json
from pathlib import Path

from commander_lab.audit import audit_hidden_info
from commander_lab.runner import parse_privileged_outcome


def make_game(tmp: Path, prompt: str, opp_hand_in_obs: bool = False) -> Path:
    g = tmp / "g"
    (g / "privileged").mkdir(parents=True)
    (g / "llm").mkdir()
    (g / "decisions").mkdir()
    seats = [{"seat": 0, "name": "Alice", "decklist": ["1 Sol Ring", "1 Forest"]},
             {"seat": 1, "name": "Bob", "decklist": ["1 Counterspell", "1 Island"]}]
    (g / "game.json").write_text(json.dumps({"game_id": "g", "seats": seats}))
    snap = {"type": "state_snapshot", "game_seq": 10, "seq": 1, "stack": [],
            "players": [{"name": "Alice", "hand": [{"name": "Sol Ring"}], "battlefield": []},
                        {"name": "Bob", "hand": [{"name": "Counterspell"}], "battlefield": [{"name": "Island"}]}]}
    over = {"type": "game_over", "game_seq": 99, "seq": 2, "message": "Player Alice is the winner"}
    (g / "privileged" / "game_events.jsonl").write_text(json.dumps(snap) + "\n" + json.dumps(over) + "\n")
    (g / "llm" / "seat0.jsonl").write_text(json.dumps({"game_seq": 12, "prompt": prompt}) + "\n")
    board = [{"name": "Alice", "is_you": True, "hand": [{"name": "Sol Ring"}]},
             {"name": "Bob", "is_you": False, "hand_size": 1}]
    if opp_hand_in_obs:
        board[1]["hand"] = [{"name": "Counterspell"}]
    (g / "decisions" / "seat0.jsonl").write_text(json.dumps(
        {"decision_id": "g:s0:00001", "game_seq": 12, "observation": {"board": board}}) + "\n")
    return g


def test_audit_clean(tmp_path):
    r = audit_hidden_info(make_game(tmp_path, "YOU: life 40\n  hand: Sol Ring\nBob: life 40, hand 1\n  battlefield: Island"))
    assert r["ok"] and r["llm_prompts_checked"] == 1 and r["observations_checked"] == 1


def test_audit_catches_prompt_leak(tmp_path):
    r = audit_hidden_info(make_game(tmp_path, "Bob is holding Counterspell"))
    assert not r["ok"] and r["violations"][0]["card"] == "Counterspell"


def test_audit_catches_structural_leak(tmp_path):
    r = audit_hidden_info(make_game(tmp_path, "clean", opp_hand_in_obs=True))
    assert not r["ok"] and r["structural_violations"]


def test_winner_parsed_from_game_over(tmp_path):
    g = make_game(tmp_path, "x")
    assert parse_privileged_outcome(g, ["Alice", "Bob"])["winner"] == "Alice"
