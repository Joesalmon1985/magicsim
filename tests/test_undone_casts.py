"""A cast the engine undid is found, with the decision it belongs to."""
import json

from scripts.undone_casts import undone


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
