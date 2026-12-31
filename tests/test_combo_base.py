"""The one base of combinations: up to date with every list, complete, and it claims nothing it did not look up."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]

import combo_base as cb  # noqa: E402
from spellbook_import import fold, kept  # noqa: E402

BASE = {c["id"]: c for c in json.loads((cb.COMBOS / "base.json").read_text(encoding="utf-8"))["combinations"]}
PRESENT = json.loads((cb.COMBOS / "present.json").read_text(encoding="utf-8"))["decks"]


def test_worked_out_from_the_lists_as_they_are() -> None:
    """Fails when a deck list or a source changes: run scripts/combo_base.py."""
    base, present = cb.make()
    assert present["decks"] == PRESENT and {c["id"]: c for c in base["combinations"]} == BASE


def test_every_piece_is_in_the_deck_and_a_commander_leads_it() -> None:
    for i, d in cb.lists().items():
        for r in PRESENT[i]["combinations"]:
            c = BASE[r["id"]]
            assert all(any(fold(x) in d["names"] for x in g) for g in c["groups"]), (i, r["id"])
            assert all(fold(x) in d["heads"] for x in c.get("commander", ()))
            assert all(x != [] for x in r.get("any", {}).values())


@pytest.mark.parametrize("deck,cards", [("cEDH-blue-farm", {"Thassa's Oracle", "Demonic Consultation"}), ("cEDH-kinnan", {"Basalt Monolith", "Kinnan, Bonder Prodigy"}),
                                        ("cEDH-rogsi", {"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"})])
def test_known_ones_are_found_commanders_included(deck: str, cards: set[str]) -> None:
    assert any({g[0] for g in BASE[r["id"]]["groups"]} <= cards | {"Thrasios, Triton Hero"} and len(BASE[r["id"]]["groups"]) == len(cards) for r in PRESENT[deck]["combinations"])


def test_what_was_agreed_is_not_raised_and_high_brackets_are_not_flagged() -> None:
    assert {r["flag"] for r in PRESENT["B2-mindskinner"]["combinations"] if "flag" in r} <= {"agreed"}
    assert not any("flag" in r for i, d in PRESENT.items() if i.split("-")[0] in ("B4", "B5", "cEDH") for r in d["combinations"])


def test_a_combination_with_a_card_we_do_not_have_is_not_taken() -> None:
    use = {"card": {"name": "Sol Ring"}, "zoneLocations": ["B"], "mustBeCommander": False, "quantity": 1}
    v = {"id": "1", "status": "OK", "uses": [use], "requires": [], "produces": [], "manaNeeded": "", "manaValueNeeded": 0, "easyPrerequisites": "", "notablePrerequisites": "",
         "description": "", "notes": "", "identity": "C", "bracket": 1, "legalities": {"commander": True}, "popularity": 1}
    assert kept(v, {"sol ring": "Sol Ring"}) and kept(v, {}) is None and kept(v | {"status": "E"}, {"sol ring": "Sol Ring"}) is None
