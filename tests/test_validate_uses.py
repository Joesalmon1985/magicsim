"""Mana that nobody can use, a rock that makes none, and an enchantment cast in combat that is only its channel (csi/validate.py, ability_named.py)."""

import copy
import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import validate as V
from tests import rogsi_rows, test_answer_mode as mode
from tests.test_competitive import _replay
from tests.test_csi import _catalogue

ROWS = json.loads((mode.ROOT / "tests/fixtures/validate-uses.json").read_text(encoding="utf-8"))
mode.COMMANDERS.setdefault("rogthras", ("Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"))


def ask(key, change=lambda row: None):
    row = copy.deepcopy(ROWS[key])
    change(row)
    p = rogsi_rows.agent(row | {"agent": "csi-001-basic"}) if row["player"] == "RogSi" else mode.pilot(row["player"].lower())
    req = _replay(row)
    req.player_name = row["player"]
    d = p.decide(req)
    assert not [k for k in p.memory.unsupported if k.startswith("validate_error")]
    pick = str(d.params.get("choice"))
    return (next((str(c.get("name")) for c in row["legal"]["choices"] if pick == str(c.get("id"))), "pass"),
            [r["card"] for r in json.loads(d.plan or "{}").get("refused") or []])


@pytest.mark.parametrize("key, card", [("mox", "Chrome Mox"), ("plunge", "Infernal Plunge"), ("trap", "Cabal Ritual"), ("hashaton", "Cabal Ritual"),
                                       ("misdirection", "Culling the Weak"), ("spirit", None)])
def test_the_recorded_cards_are_kept(key, card):
    """F-094, F-091 (four rows) and F-095."""
    name, refused = ask(key)
    assert name not in (card, "Touch the Spirit Realm")
    assert card is None or card in refused


CAT = _catalogue()


def context(hand=(), stack=()):
    return SimpleNamespace(catalogue=CAT, view=SimpleNamespace(hand=[SimpleNamespace(id=f"h{n}", name=x) for n, x in enumerate(hand)],
                                                               me=SimpleNamespace(name="A", battlefield=[]), opponents=[], stack=[{"name": x, "controller": "B"} for x in stack]))


def cast(name):
    return {"id": "x", "name": name, "action": "cast"}


@pytest.mark.parametrize("name, hand, why", [
    ("Chrome Mox", (), "no card in hand to imprint"),
    ("Chrome Mox", ("Sol Ring", "Tropical Island"), "no card in hand to imprint"),
    ("Chrome Mox", ("Sol Ring", "Dispel"), ""),
    ("Mox Diamond", ("Dispel",), "no land in hand"),
    ("Mox Diamond", ("Dispel", "Tropical Island"), ""),
    ("Mox Opal", (), "")])
def test_a_rock_that_makes_no_mana(name, hand, why):
    got = V.blank(context(hand), cast(name))
    assert got == "" if not why else why in got


def said(reason, by="staple", weighted=3.0):
    return {"specialist": by, "reason": reason, "weighted": weighted}


@pytest.mark.parametrize("name, voices, pays, stack, refused", [
    ("Infernal Plunge", [said("ramp: Infernal Plunge early", "ramp"), said("mana before other spells", "sequencing")], True, (), True),
    ("Infernal Plunge", [said("ramp", "ramp"), said("Infernal Plunge: +2 R enables Necropotence")], True, (), False),
    ("Infernal Plunge", [said("ramp", "ramp"), said("Infernal Plunge: +2 R enables Necropotence")], False, (), True),
    ("Cabal Ritual", [said("+1 B enables Mindbreak Trap")], True, (), True),
    ("Cabal Ritual", [said("+1 B enables Mindbreak Trap")], True, ("Dark Ritual",), False),
    ("Cabal Ritual", [said("+1 B enables Necropotence"), said("feeds the threshold", "assembly")], False, (), False),       # another reason stands
    ("Dispel", [said("early", "ramp")], True, (), False)])                                                                 # makes no mana
def test_a_ritual_needs_somebody_who_can_use_it(monkeypatch, name, voices, pays, stack, refused):
    monkeypatch.setattr(V, "_pays_after", lambda *_a: pays)
    assert bool(V.idle_mana(None, context(stack=stack), cast(name), voices)) is refused
