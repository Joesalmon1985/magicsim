"""What a search finds by its words (resolve.py), and a new hand that would throw the answer away (keep.py)."""

import json

import pytest

from commander_lab.agents.csi.interact import Interaction
from commander_lab.agents.csi.interact.resolve import ANY, Search
from commander_lab.agents.generalist.core import Recommendation
from tests import test_answer_mode as mode
from tests.test_answer_mode import ROOT, _catalogue, ask, seat

ROWS = json.loads((ROOT / "tests/fixtures/new-hand.json").read_text(encoding="utf-8"))
CAT, COUNSEL = _catalogue(), "Demonic Counsel"
FOUR = ["Mox Opal", "Dark Ritual", "Demonic Tutor", "Scalding Tarn"]                       # artifact, instant, sorcery, land


@pytest.fixture
def rogsi(monkeypatch):
    text = (ROOT / "decks/benchmark/cedh-six-v1/rogsi.txt").read_text(encoding="utf-8")
    monkeypatch.setitem(mode.COMMANDERS, "rogsi", ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    monkeypatch.setattr(mode.Path, "read_text", lambda self, encoding="utf-8": text if self.name == "rogsi.txt" else open(self, encoding=encoding).read())
    return mode.pilot("rogsi")


def yard(*names):
    return lambda row: seat(row, "RogSi").__setitem__("graveyard", [{"name": n, "rules": CAT.get(n)["rules"]} for n in names])


def test_a_demon_card_is_a_demon():
    demon = Search("a demon card")
    assert not demon.finds(CAT.get("Pyroblast")) and not demon.finds(CAT.get("Bloom Tender"))
    assert demon.finds({"name": "x", "types": ["Creature"], "subtypes": ["Demon"]})
    assert Search("a creature card").finds(CAT.get("Bloom Tender")) and Search(ANY).finds(CAT.get("Pyroblast"))
    assert Interaction._to_hand(COUNSEL, CAT, FOUR) == Search(ANY)
    assert Interaction._to_hand(COUNSEL, CAT, FOUR[:3]) == demon == Interaction._to_hand(COUNSEL, CAT)


def test_the_counsel_waits_for_four_card_types(rogsi):
    """tr-r16 ia-seen-04 RogSi row 98: cast for Pyroblast with an empty graveyard; the pick was refused, the card and two mana were lost."""
    assert ask(rogsi, ROWS["counsel"], yard()) != COUNSEL
    assert ask(rogsi, ROWS["counsel"], yard(*FOUR)) == COUNSEL


def waits(p, change=lambda row: None, level=5):
    """The spells the rule holds back in row 262, where the progress adviser wanted Windfall."""
    got, choose = {}, p.controller.choose
    p.controller.choose = lambda ctx, *a, **k: got.update(ctx=ctx) or choose(ctx, *a, **k)
    ask(p, ROWS["windfall"], change)
    ctx = got["ctx"]
    key = next(str(c["id"]) for c in ctx.choices if c["name"] == "Windfall")
    want = Recommendation({"choice": key}, 6.5, "progress: cast Windfall", "csi", features={"csi_level": level})
    return [r.reason.split(" waits")[0] for r in p.csi.interact.keep_hand(ctx, [want])]


def without(name):
    def change(row):
        me = seat(row, "RogSi")
        me["hand"] = [h for h in me["hand"] if h["name"] != name]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != name]
    return change


def nobody_near(row):
    for b in row["observation"]["board"]:
        if not b.get("is_you"):
            b["battlefield"] = [p for p in b["battlefield"] if "Land" in (CAT.get(p["name"]) or {}).get("types", [])]


def test_a_new_hand_waits_while_an_answer_is_held(rogsi):
    """Row 262: Demonic Tutor had just brought Pyroblast against Kinnan, about to win; Windfall threw it away."""
    assert waits(rogsi) == ["Windfall"]


@pytest.mark.parametrize("change, level", [(without("Pyroblast"), 5), (nobody_near, 5), (lambda row: None, 3)],
                         ids=["no answer in the hand", "nobody is about to win", "a step of our line"])
def test_and_is_free_otherwise(rogsi, change, level):
    assert waits(rogsi, change, level) == []


def test_a_commander_offered_as_an_ability_has_a_price(rogsi, monkeypatch):
    """tr-r16 ia-fresh-04 row 73: all four mana went into Silas Renn, with Mindbreak Trap in the hand and Sisay about to win."""
    assert ask(rogsi, ROWS["silas"]) != "Silas Renn, Seeker Adept"

    def rich(row):
        me = seat(row, "RogSi")
        land = next(p for p in me["battlefield"] if p["name"] == "Underground Sea")
        me["battlefield"] += [dict(land, id=f"x{i}") for i in range(5)]

    def no_will(row):                                                    # Jeska's Will goes before both since 27 Dec 2026 (F-383): its {R} pays for the Blast as well
        rich(row)
        without("Jeska's Will")(row)
    assert ask(rogsi, ROWS["silas"], rich) != "Silas Renn, Seeker Adept"
    assert ask(rogsi, ROWS["silas"], no_will) == "Red Elemental Blast"      # at Kinnan: Silas Renn is never cast (owner's ruling, F-324)
    from commander_lab.agents.csi import specialist
    monkeypatch.setattr(specialist, "COLOURS_ALONE", frozenset())        # a commander that may be cast is, once the answers' mana is there too
    assert ask(rogsi, ROWS["silas"], no_will) == "Silas Renn, Seeker Adept"
