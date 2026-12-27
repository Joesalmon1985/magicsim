"""The answers that stay beside a win at our cleanup.

tr-r19 ia-fresh-02 rows 247-254: fifteen cards, a win next turn read as certain, and Pact of Negation, Fierce Guardianship and Force of
Negation were discarded for Wheel of Fortune, Gifts Ungiven and Flash Photography."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_shields as B
from tests.test_bf_payoff import CAT, interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-shields.json").read_text(encoding="utf-8"))["cleanup"]


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_the_free_answers_stay_and_the_win_with_them():
    seen = []
    for i in range(1, 3):
        got, d, _ = interactive(ROWS[:i])
        seen.append(got)
        kept = d.rationale.split("cleanup: keep ")[1].split(";")[0]
        assert {"Tainted Pact", "Pact of Negation", "Fierce Guardianship", "Force of Negation"} <= set(kept.split(", ")), d.rationale
    assert not {"Pact of Negation", "Fierce Guardianship", "Force of Negation", "Tainted Pact"} & set(seen)


def ctx(commander=True):
    return NS(catalogue=CAT, view=NS(me=NS(battlefield=[NS(is_commander=commander)])))


@pytest.mark.parametrize("name, commander, blue, at_least", [
    ("Fierce Guardianship", True, True, 6), ("Fierce Guardianship", False, True, 0), ("Pact of Negation", False, False, 5),
    ("Mindbreak Trap", False, False, 4), ("Force of Will", False, True, 4), ("Force of Will", False, False, 0), ("Flusterstorm", False, False, 1), ("Wheel of Fortune", True, True, 0),
    ("Voice of Victory", True, True, 0)])
def test_an_answer_counts_by_how_it_is_paid(name, commander, blue, at_least):
    assert B.rank(ctx(commander), name, blue) == at_least


def played(monkeypatch, core, chance):
    monkeypatch.setattr(B, "_core", lambda *_a: core)
    monkeypatch.setattr(B, "winning", lambda V, s, hand: chance(hand))
    monkeypatch.setattr(B, "replace", lambda s, **k: s)
    kept = ("Thassa's Oracle", "Tainted Pact", "Wheel of Fortune", "Gifts Ungiven")
    s = NS(hand=(*kept, "Pact of Negation", "Fierce Guardianship", "Badlands"), battlefield=frozenset())
    return kept, B.beside(ctx(), None, s, kept)


def test_only_what_the_win_does_not_need_goes(monkeypatch):
    kept, got = played(monkeypatch, ("Thassa's Oracle", "Tainted Pact"), lambda hand: 1.0)
    assert set(got) == {"Thassa's Oracle", "Tainted Pact", "Pact of Negation", "Fierce Guardianship"}


def test_a_second_attempts_piece_stays_before_a_wheel(monkeypatch):
    monkeypatch.setattr(B, "_core", lambda *_a: ("Beseech the Mirror", "Brain Freeze"))
    monkeypatch.setattr(B, "winning", lambda V, s, hand: 1.0)
    monkeypatch.setattr(B, "replace", lambda s, **k: s)
    kept = ("Beseech the Mirror", "Brain Freeze", "Wheel of Fortune", "Ranger-Captain of Eos", "Tainted Pact")
    got = B.beside(ctx(), None, NS(hand=(*kept, "Pact of Negation", "Fierce Guardianship"), battlefield=frozenset()), kept)
    assert set(got) == {"Beseech the Mirror", "Brain Freeze", "Pact of Negation", "Fierce Guardianship", "Tainted Pact"}


def test_without_a_win_or_with_a_worse_one_nothing_changes(monkeypatch):
    kept, got = played(monkeypatch, (), lambda hand: 1.0)
    assert got == kept
    kept, got = played(monkeypatch, ("Thassa's Oracle", "Tainted Pact"), lambda hand: 1.0 if "Wheel of Fortune" in hand else 0.6)
    assert got == kept
