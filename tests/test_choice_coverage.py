"""The coverage of the strategy calls of a round (scripts/choice_coverage.py), read from the records of its decisions."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import choice_coverage as C  # noqa: E402


def ask(question, chosen, offered, today, held=False, **about):
    return {"question": question, "chosen": chosen, "policy": "explore", "chance": 1 / len(offered), "offered": list(offered), "today": today, "about": about} | (
        {"held": True} if held else {})


def row(n, turn, name="", action="cast", asked=(), **decision):
    return {"decision_id": f"g:s0:{n:05}", "turn": turn, "legal": {"choices": [{"id": "p1", "name": name, "action": action}]},
            "decision": decision or {"choice": "p1" if name else "no"}, "plan": json.dumps({"kind": "priority", "choices": list(asked)} if asked else {"kind": "priority"})}


ROWS = [
    row(1, 3, asked=[ask("answer", "keep", ("spend", "keep"), "spend", keep="Swan Song", spend="Swan Song")]),
    row(2, 3, asked=[ask("answer", "keep", ("spend", "keep"), "spend", held=True, keep="Swan Song", spend="Swan Song")]),
    row(3, 4, "Swan Song"),                                                             # another turn: the card was kept as long as the answer stood
    row(4, 5, asked=[ask("answer", "spend", ("spend",), "spend", spend="Dispel")]),       # one way: no choice
    row(5, 6, "Sol Ring", asked=[ask("build", "mana", ("mana", "cards"), "cards", mana="Sol Ring", cards="Rhystic Study")]),
    row(6, 6, attackers="p7", asked=[ask("attack", "home", ("attack", "home"), "attack")]),
    row(7, 8, "Mox Opal", None, asked=[ask("find", "mana", ("piece", "mana"), "mana", mana="Mox Opal", piece="Food Chain")])]


def test_each_question_once_and_whether_the_drawn_way_was_played(tmp_path, capsys, monkeypatch):
    game = tmp_path / "tr-x-ia-seen-01" / "20270101-000000-g01-0000"
    (game / "decisions").mkdir(parents=True)
    (game / "game.json").write_text(json.dumps({"seats": [{"seat": 0, "name": "Kinnan"}]}), encoding="utf-8")
    (game / "decisions" / "seat0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ROWS), encoding="utf-8")
    found, seats = C.of_round("tr-x", tmp_path)
    got = {r["question"]: r for r in C.table(found)}
    assert seats == 1 and {q: (r["asked"], r["two+"], r["other"], r["done"], r["judged"]) for q, r in got.items()} == {
        "answer": (2, 1, 1, 1, 1), "build": (1, 1, 1, 1, 1), "attack": (1, 1, 1, 0, 1), "find": (1, 1, 0, 1, 1)}
    assert got["answer"]["drawn"] == {"keep": 1} and got["answer"]["offered"] == {"spend": 1, "keep": 1}
    monkeypatch.setattr(sys, "argv", ["choice_coverage", "tr-x", "--runs", str(tmp_path), "--examples", "1", "--out", str(tmp_path / "o.json")])
    assert C.main() == 0 and "attack: tr-x-ia-seen-01 Kinnan T6 row 00006: home" in capsys.readouterr().out
    assert json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))["by_deck"][0]["deck"] == "Kinnan"
    monkeypatch.setattr(sys, "argv", ["choice_coverage", "tr-y", "--runs", str(tmp_path)])
    assert C.main() == 1
