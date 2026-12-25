"""The ability a priority decision named is the one picked at "Choose spell or ability to play"; Treasure Vault is given up for X only
inside a plan (tr-r15b ia-seen-01 row 191, tr-r14 gf-seen-01 row 28)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import ability_named as N
from tests.test_kin_turns import replayed
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-named.json").read_text(encoding="utf-8"))
VAULT, TOKENS = "Treasure Vault", "{X}{X}, {T}, Sacrifice {this}: Create X Treasure ..."
OFFERED = ["{T}: Add {C}.", "{X}{X}, {T}, Sacrifice Treasure Vault: Create X Treasure tokens."]


def rec(action, score, reason, **_kw):
    return SimpleNamespace(action=action, score=score, reason=reason)


def context(kind, message, choices, memory=None, turn=3):
    return SimpleNamespace(kind=kind, req=SimpleNamespace(message=message), choices=choices, view=SimpleNamespace(turn=turn),
                           memory=memory or SimpleNamespace())


def asked(choice, chosen, offered, message=None, turn=3):
    """The answer to the engine's question after ``chosen`` was sent for ``choice``."""
    before = context("priority", "Play spells and abilities", [choice])
    N.note(before, {"choice": chosen})
    ctx = context("choose_ability", message or f"Choose spell or ability to play: {choice['name']}",
                  [{"index": i, "description": d} for i, d in enumerate(offered)], before.memory, turn)
    got = N.answer(ctx, rec)
    assert N.answer(ctx, rec) == []                                               # once: a payment may ask the same of its source
    return got[0].action["choice"] if got else None


def test_the_named_ability_is_picked_wherever_it_stands():
    c = {"id": "p1", "name": VAULT, "action": "activate", "playable_abilities": [TOKENS]}
    assert asked(c, "p1", OFFERED) == "1" and asked(c, "p1", OFFERED[::-1]) == "0"


def test_a_cast_is_a_cast():
    c = {"id": "p1", "name": "Elvish Spirit Guide", "action": "cast"}
    assert asked(c, "p1", ["Exile Elvish Spirit Guide from your hand: Add {G}.", "Cast Elvish Spirit Guide"]) == "1"


def test_a_rock_tapped_for_its_mana_is_not_untapped_instead():
    """Basalt Monolith untapped is offered for its {3} alone (tr-r17 ia-fresh-01 played on, row 1271)."""
    c = {"id": "p53", "name": "Basalt Monolith", "action": "activate", "playable_abilities": ["{3}: Untap {this}."]}
    offered = [{"index": 0, "description": "{T}: Add {C}{C}{C}."}, {"index": 1, "description": "{3}: Untap Basalt Monolith."}]
    ask = "Choose spell or ability to play: Basalt Monolith"
    for chosen, want in (("p53", "0"), ("p9", None)):
        ctx = context("priority", "Play spells and abilities", [c, {"id": "p9", "name": "Sol Ring", "action": "activate"}])
        N.for_mana(ctx, c)
        N.note(ctx, {"choice": chosen})
        got = N.answer(context("choose_ability", ask, offered, ctx.memory), rec)
        assert [r.action["choice"] for r in got] == ([want] if want else [])
        N.note(ctx, {"choice": "p53"})                                            # the next time its {3} is meant
        assert [r.action["choice"] for r in N.answer(context("choose_ability", ask, offered, ctx.memory), rec)] == ["1"]


@pytest.mark.parametrize("change", [{"playable_abilities": ["+1: Draw.", "-3: Return ..."]}, {"playable_abilities": ["{4}: Scry 1"]}, {"playable_abilities": []}])
def test_nothing_is_picked_that_was_not_named(change):
    assert asked({"id": "p1", "name": VAULT, "action": "activate", **change}, "p1", OFFERED) is None


def test_only_the_same_source_in_the_same_turn():
    c = {"id": "p1", "name": VAULT, "action": "activate", "playable_abilities": [TOKENS]}
    assert asked(c, "p1", OFFERED, message="Choose spell or ability to play: Delighted Halfling") is None
    assert asked(c, "p1", OFFERED, turn=4) is None
    assert asked(c, "mana:p1", OFFERED) is None                                   # its mana was meant


def test_the_vault_is_not_given_up_without_a_plan():
    (name, d), = replayed(ROWS["vault"])
    assert name != VAULT
    ctx = context("priority", "", [{"id": "p1", "name": VAULT, "action": "activate", "playable_abilities": [TOKENS]},
                                   {"id": "p2", "name": "Thrasios, Triton Hero", "action": "activate", "playable_abilities": ["{4}: Scry 1, then ..."]},
                                   {"id": "p3", "name": "Wan Shi Tong, Librarian", "action": "cast"}])
    assert [r.action["choice"] for r in N.vetoes(ctx, rec)] == ["p1"]
