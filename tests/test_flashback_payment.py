"""The payment of a flashback step is noted at that card's own cost (specialist._note_payment), not at Sevinne's Reclamation's."""
import json

from tests.rogsi_rows import ROOT
from tests.test_reserve import asked

WISH = json.loads((ROOT / "tests/fixtures/own-pieces.json").read_text(encoding="utf-8"))["pitch"]


def test_a_flashback_is_paid_by_its_own_cost(monkeypatch):
    """Strike It Rich {2}{R}, and its mana cost {R} where another card gives it flashback."""
    from dataclasses import replace

    from commander_lab.agents.csi.model import Act, Src
    from commander_lab.agents.csi.specialist import _note_payment
    a, ctx = asked(monkeypatch, WISH)
    s = replace(ctx.csi.state, graveyard=frozenset({"Strike It Rich"}), regrown=frozenset(),
                sources=(Src("Sol Ring", "C", 2), Src("Badlands", "BR")))
    for regrown, paid in ((frozenset(), {"Sol Ring", "Badlands"}), (frozenset({"Strike It Rich"}), {"Badlands"})):
        ctx.memory.__dict__.pop("csi_payment", None)
        _note_payment(ctx, "x", replace(s, regrown=regrown), Act("flashback", "Strike It Rich"))
        assert {x for x, _c in ctx.memory.__dict__["csi_payment"][1]["x"]} == paid


def test_only_a_flashback_given_by_a_spell_counts_as_regrown():
    """The engine offers Strike It Rich at its own {2}{R} without any spell of ours: the search must not count that as {R}."""
    from types import SimpleNamespace

    from commander_lab.agents.csi.turbo import _regrown
    s = SimpleNamespace(graveyard=frozenset({"Strike It Rich", "Diabolic Intent"}))

    def offered(name, text):
        return _regrown(SimpleNamespace(choices=[{"name": name, "action": "activate", "playable_abilities": [text]}]), s)
    assert offered("Strike It Rich", "Flashback {2}{R}") == frozenset()
    assert offered("Strike It Rich", "Flashback {R}") == {"Strike It Rich"}
    assert offered("Diabolic Intent", "Flashback {1}{B}") == {"Diabolic Intent"}
    assert offered("Fierce Guardianship", "Flashback {2}{U}") == frozenset()      # not in our graveyard
