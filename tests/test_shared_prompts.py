"""Prompts whose rule every deck shares, for the decks without the card model too (Sisay, RogThras): they returned before the rules were
asked, and in round 16 a bounced commander went to the command zone 7 times of 7 (the other decks: 0 of 5)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_pay_legal_mana import _agent, _decide

ROWS = json.loads((Path(__file__).parent / "fixtures" / "shared-prompts.json").read_text(encoding="utf-8"))
DECKS = [("sisay", "csi-001-basic"), ("sisay", "csi-001-basic-goldfish"), ("rogthras", "csi-001-basic"), ("rogthras", "csi-001-basic-goldfish")]


def _ask(key, cfg="csi-001-basic", **change):
    row = json.loads(json.dumps(ROWS[key]))
    if "message" in change:
        row["message"] = change["message"](row["message"])
    if "only" in change:
        me = next(p for p in row["observation"]["board"] if p.get("is_you"))
        me["battlefield"] = me["battlefield"][:change["only"]]
    if "lands" in change:
        me = next(p for p in row["observation"]["board"] if p.get("is_you"))
        me["battlefield"] += [{"name": "Plains", "id": f"p99{i}", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W}."]}
                              for i in range(change["lands"])]
    return _decide(_agent(row, cfg), row)


@pytest.mark.parametrize("key,cfg", DECKS)
def test_a_bounced_commander_stays_in_hand(key, cfg):
    got = _ask(key, cfg)
    assert got.params["choice"] == "no" and "a cast from hand pays no commander tax" in got.rationale


@pytest.mark.parametrize("key", ["sisay", "rogthras"])
@pytest.mark.parametrize("zone", ["GRAVEYARD", "EXILED"])
def test_from_the_graveyard_or_exile_she_goes_to_the_command_zone(key, zone):
    got = _ask(key, message=lambda m: m.replace("to command zone instead of your hand?", f"to the command zone or leave it in current zone ({zone})?"))
    assert got.params["choice"] == "yes"


@pytest.mark.parametrize("key", ["sisay", "rogthras"])
def test_a_loop_is_no_draw(key):
    got = _ask(key, message=lambda _m: "Draw game because of infinite looping?")
    assert got.params["choice"] == "no" and "refuse the loop draw" in got.rationale


def test_our_only_black_source_is_not_given_for_a_copy():
    """Chain of Vapor's copy cost Sisay Mana Confluence on four lands."""
    got = _ask("land")
    assert got.params["choice"] == "no" and "keep our lands" in got.rationale
    assert "keep our lands" not in _ask("land", lands=2).rationale                                          # near misses: six lands
    assert "keep our lands" not in _ask("land", message=lambda _m: "Select a land (to sacrifice)").rationale     # not an option


# ---- a borrowed card that exiles our library ------------------------------------------------------------------------------------------

def _put(name):
    return lambda _m: f"Put {name} into your hand?"


def test_a_borrowed_pact_is_not_cast_without_a_card_it_is_for():
    """Blue Farm's Tainted Pact, exiled by Ragavan: Sisay cast it because it could and lost its library."""
    assert _ask("pact-cast").params["choice"] == "no"


def test_a_borrowed_pact_takes_the_first_card_of_use():
    got = _ask("pact-cauldron")
    assert got.params["choice"] == "yes" and "is not our deck's" in got.rationale
    assert _ask("pact-land").params["choice"] == "no"                       # a sixth land is passed
    # near misses: an answer is of use where opponents play, and in goldfish it is not; a card far too dear is passed
    assert _ask("pact-cauldron", message=_put("Swan Song")).params["choice"] == "yes"
    assert _ask("pact-cauldron", "csi-001-basic-goldfish", message=_put("Swan Song")).params["choice"] == "no"
    assert _ask("pact-cauldron", message=_put("Apex Altisaur"), only=4).params["choice"] == "no"


def test_a_deck_that_plays_the_pact_keeps_its_own_plan():
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi import borrowed_dig
    ctx = NS(catalogue=_agent(ROWS["pact-cast"]).catalogue, view=NS(stack=[], me=NS(name="Sisay"), hand=[]),
             choices=[{"name": "Tainted Pact", "action": "cast", "id": "p1"}], req=NS(legal=NS(choices=[])))
    rec = lambda action, score, why, **_k: (score, why)                      # noqa: E731
    assert borrowed_dig.guard(ctx, NS(deck_cards=("Sol Ring",), rec=rec))
    assert not borrowed_dig.guard(ctx, NS(deck_cards=("Tainted Pact",), rec=rec))
    ctx.view.stack = [{"name": "Thassa's Oracle", "controller": "Sisay", "ability_text": "look at the top X cards"}]
    assert not borrowed_dig.guard(ctx, NS(deck_cards=("Sol Ring",), rec=rec))        # our Oracle wins with an empty library
