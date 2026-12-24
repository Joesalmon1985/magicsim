"""Mana waits while a draw or search of ours is on the stack (tests/fixtures/waiting.json: two of RogThras's rows of training round 18)."""
import copy
import json

import pytest

from commander_lab.agents.csi import waiting
from tests.test_pact_debt import ROOT, _me, _request
from tests.test_rog_round17 import pilot

ROWS = json.loads((ROOT / "tests/fixtures/waiting.json").read_text(encoding="utf-8"))
SHI, FLARE, TALON = "Wan Shi Tong, Librarian", "Flare of Duplication", "Talon Gates of Madara"


@pytest.fixture
def held(monkeypatch):
    """The names the rule holds back for a request."""
    def run(r, **param):
        got, real = [], waiting.guard
        p = pilot()
        p.config.params.update(param)

        def spy(player, ctx, kind):
            out = real(player, ctx, kind)
            names = {str(c.get("id")): c["name"] for c in ctx.choices or []}
            got.extend(names[str(x.action["choice"])] for x in out)
            return out
        monkeypatch.setattr(waiting, "guard", spy)
        d = p.decide(_request(r))
        monkeypatch.setattr(waiting, "guard", real)
        return set(got), str(d.params.get("choice"))
    return run


def row(name):
    return copy.deepcopy(ROWS[name])


def offer(r, name, cost, i="p900", **more):
    r["legal"]["choices"].append(dict({"name": name, "id": i, "index": 9, "action": "cast", "mana_cost": cost}, **more))
    _me(r)["hand"] = list(_me(r)["hand"]) + [{"name": name, "id": i, "mana_cost": cost}]
    return r


def test_mana_waits_for_the_land_and_for_the_card(held):
    names, choice = held(row("crop42"))
    assert names == {SHI} and choice == "no"                            # a copy of the search is worth something only now
    names, choice = held(row("look134"))
    assert TALON in names and choice == "no"


def test_nothing_waits_without_a_search_of_ours(held):
    r = row("crop42")
    r["observation"]["stack"] = [{"owner": "RogThras", "name": "Sol Ring"}]
    assert held(r)[0] == set()
    r["observation"]["stack"] = [{"owner": "Kinnan", "name": "Crop Rotation"}]
    assert held(r)[0] == set()
    r = row("crop42")
    r["step"] = "END_TURN"                                              # the phase may end
    assert held(r)[0] == set()


def test_what_costs_no_mana_goes_on(held):
    r = offer(row("crop42"), "Lion's Eye Diamond", "{0}", action="activate",
              playable_abilities=["Discard your hand, Sacrifice {this}: Add three mana of any one color."])
    r = offer(r, "Windswept Heath", "", "p901", action="activate",
              playable_abilities=["{T}, Pay 1 life, Sacrifice {this}: Search your library for a Forest or Plains card."])
    assert held(r)[0] == {SHI}


def test_an_answer_to_what_an_opponent_put_on_the_stack_goes_on(held):
    r = offer(row("crop42"), "Swan Song", "{U}")
    assert "Swan Song" in held(r)[0]
    r["observation"]["stack"].insert(0, {"owner": "Kinnan", "name": "Force of Negation"})
    assert "Swan Song" not in held(r)[0]


def test_other_decks_only_when_switched_on(held):
    assert held(row("crop42"), csi_mana_waits=0)[0] == set()
    assert waiting.ON == {"rogthras"}


def test_the_look_of_a_winning_creature_is_no_search():
    class C:
        catalogue = {"Thassa's Oracle": {"types": ["Creature"], "rules": [
            "When {this} enters, look at the top X cards of your library, where X is your devotion to blue. If X is greater than or equal to "
            "the number of cards in your library, you win the game."]},
            "Spellseeker": {"types": ["Creature"], "rules": ["When {this} enters, you may search your library for an instant or sorcery card."]},
            "Thrasios, Triton Hero": {"types": ["Creature"], "rules": ["{4}: Scry 1, then draw a card."]}}
    assert not waiting.finds(C, {"name": "Thassa's Oracle"})
    assert waiting.finds(C, {"name": "Spellseeker"})
    assert not waiting.finds(C, {"name": "Thrasios, Triton Hero"})       # only once he is in play and asked to
