"""Tymna is cast (tr-r13b gf-seen-03 row 28): when next turn's search counted the pile a drawn Beseech the Mirror casts free, for some plays and
not for others, she was held back and the mana went to a creature the search does not value."""
import json
from pathlib import Path

from tests.test_bf_tutors import _play

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-unlikely.json").read_text(encoding="utf-8"))["tymna"]


def test_tymna_is_not_held_back_for_a_draw(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    name, d, _ag = _play(ROWS)
    assert name == "Tymna the Weaver", d.rationale
