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


def test_nothing_waits_without_a_search_or_a_permanent_of_ours(held):
    r = row("crop42")
    r["observation"]["stack"] = [{"owner": "RogThras", "name": "Sol Ring"}]
    assert held(r)[0] == {SHI}                                          # F-163: the Ring pays for a larger X
    r["observation"]["stack"] = [{"owner": "RogThras", "name": "Dark Ritual"}]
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


def test_a_search_that_shuffles_goes_before_a_tutor_to_the_top(held):
    """tr-r17 ia-seen-04 (Sisay): Eladamri's Call after Vampiric Tutor would shuffle the tutored card away."""
    r = offer(row("crop42"), "Eladamri's Call", "{G}{W}")
    assert held(r)[0] == {SHI, "Eladamri's Call"}                        # over a search that puts its card into play or hand it waits
    r["observation"]["stack"] = [{"owner": "RogThras", "name": "Vampiric Tutor"}]
    assert held(r)[0] == {SHI}


def test_the_rule_is_switched_per_deck(held, monkeypatch):
    assert held(row("crop42"), csi_mana_waits=0)[0] == set()
    assert waiting.ON == {"rogthras", "kinnan", "sisay", "bluefarm", "rogsi", "hashaton"}
    monkeypatch.setattr(waiting, "ON", frozenset({"kinnan"}))
    assert held(row("crop42"))[0] == set()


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


def test_a_card_that_comes_in_the_end_step_is_not_waited_for():
    class C:
        catalogue = {}
    look = {"name": "Necropotence", "ability_text": "Pay 1 life: Exile the top card of your library face down. Put that card into your hand at the "
                                                    "beginning of your next end step."}
    assert not waiting.finds(C, look)
    assert waiting.finds(C, {"name": "The One Ring", "ability_text": "{T}: Put a burden counter on {this}, then draw a card for each burden "
                                                                     "counter on {this}."})


def test_a_draw_that_sets_a_trigger_off_is_no_draw_of_ours():
    class C:
        catalogue = {"Orcish Bowmasters": {"types": ["Creature"], "rules": [
            "Flash", "When {this} enters and whenever an opponent draws a card except the first one they draw in each of their draw steps, "
            "{this} deals 1 damage to any target. Then amass Orcs 1."]}}
    text = C.catalogue["Orcish Bowmasters"]["rules"][1]
    assert not waiting.finds(C, {"name": "Orcish Bowmasters", "ability_text": text}) and not waiting.finds(C, {"name": "Orcish Bowmasters"})
    assert waiting.finds(C, {"name": "Aetherflux", "ability_text": "Whenever you cast an artifact spell, draw a card."})


SELVALA = {"name": "Selvala, Heart of the Wilds", "targets": [{"id": "p94"}], "ability_text":
           "Whenever another creature enters, its controller may draw a card if its power is greater than each other creature's power."}


@pytest.mark.parametrize("power, other, drawn", [(2, 7, False), (7, 7, False), (8, 7, True)])
def test_a_draw_on_a_condition_counts_only_when_the_board_meets_it(power, other, drawn):
    """tr s4-492 (Sisay): Selvala's trigger over a 2/2 Lavinia, beside a 7/7, brings nothing."""
    from types import SimpleNamespace as N

    def side(i, n):
        return N(battlefield=[N(id=i, power=n, is_creature=True)])
    ctx = N(catalogue={}, view=N(me=side("p94", power), opponents=[side("p517", other)]))
    assert waiting.finds(ctx, SELVALA) == drawn
    assert not waiting.finds(ctx, {"name": "Rhystic Study", "ability_text": "Whenever an opponent casts a spell, you may draw a card unless "
                                                                            "that player pays {1}."})
    assert not waiting.finds(ctx, {"name": "Veil of Summer", "ability_text": "Draw a card if an opponent has cast a blue or black spell this "
                                                                             "turn."})
    assert waiting.finds(ctx, {"name": "Transmute Artifact", "ability_text": "Sacrifice an artifact. If you do, search your library for an "
                                                                             "artifact card."})


def test_a_step_of_a_win_goes_before_the_wait(monkeypatch):
    seen, guard = [], waiting.guard

    def with_win(player, ctx, kind):
        out = guard(player, ctx, kind)
        seen.extend(out)
        shi = next(c for c in ctx.choices if c["name"] == SHI)
        return out + [player.csi.rec({"choice": waiting.choice_key(shi)}, 100.0, "a step of a verified win", csi_level=3)]
    monkeypatch.setattr(waiting, "guard", with_win)
    r = row("crop42")
    d = pilot().decide(_request(r))
    assert seen and d.params["choice"] == next(str(c["id"]) for c in r["legal"]["choices"] if c["name"] == SHI)
