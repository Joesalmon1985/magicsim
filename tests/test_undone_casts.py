"""A cast the engine undid is found, with the decision it belongs to."""
import json

from scripts.undone_casts import main, undone


def _row(choice, note="", kind="GAME_SELECT", said=""):
    return json.dumps({"turn": 2, "player": "Sisay", "decision_type": kind, "message": "Play", "observation": {"log": [note]},
                       "legal": {"choices": [{"id": "p1", "name": "Bloom Tender"}, {"id": "p2", "name": "Forest"}]},
                       "decision": {"choice": choice}, "is_pass": choice == "no", "rationale": said,
                       "next_observation": {"log": [note]}}, separators=(",", ":"))


def test_the_undone_cast_is_named_and_the_pilots_words_are_not_read(tmp_path):
    f = tmp_path / "seat0.jsonl"
    f.write_text("\n".join([_row("p2"), _row("p1"), _row("0", kind="GAME_CHOOSE_ABILITY"),
                            _row("no", "no mana source left, Pay {G}"), _row("p2", said="this was cancelled before"), _row("no")]) + "\n",
                 encoding="utf-8")
    got = undone(f)
    assert [(u["row"], u["card"]) for u in got] == [(1, "Bloom Tender")]


def test_a_cell_or_a_game_folder_is_read_and_nothing_read_is_not_zero(tmp_path, capsys):
    game = tmp_path / "tr-x-ia-01" / "20260101-000000-g01-aaaa"
    (game / "decisions").mkdir(parents=True)
    (game / "decisions" / "seat0.jsonl").write_text("\n".join([_row("p1"), _row("no", "no mana source left, Pay {G}")]) + "\n", encoding="utf-8")
    for arg in (game, tmp_path / "tr-x-ia-01", tmp_path / "tr-x-*", tmp_path / "tr-x-ia-*" / "*-g01-*"):
        assert main([str(arg), "--rows"]) == 0
        out = capsys.readouterr().out
        assert out.startswith("1 undone in 1 logs") and "tr-x-ia-01 row 0" in out
    assert main([str(tmp_path / "nowhere")]) == 2
    out = capsys.readouterr().out
    assert "no decision log read" in out and "undone" not in out
    assert main([str(game), str(tmp_path / "nowhere")]) == 2          # one of two led nowhere: the count is not the whole
