"""The answers the RogSi and Hashaton lists bring (cardfacts, csi/interact/answers.py): what each can be aimed at, what it costs us, and
what a tax is worth while its target's caster has mana open."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.goldfish import interaction_cards
from commander_lab.agents.csi.interact.aim import card_effect, may_hit
from commander_lab.agents.csi.interact.answers import LAND, PRICE, answer_options, held_answers, mana_answers, price, tax_share
from tests.test_aim import CAT, LANDS, SISAY, position

SPELL = {"owner": "Sisay", "controller": "Sisay", "name": "Underworld Breach"}


def options(card, spell=SPELL, mine=(), pays=False, theirs=LANDS):
    _part, ctx = position({"Sisay": theirs}, stack=[], mine=mine, hand=[(card, "cast")], kind="priority")
    ctx.cedh = NS(mana=NS(can_pay=lambda cost: pays), statuses=[])
    return ctx, [(cn, how) for _c, cn, how in answer_options(ctx, spell, False)]


@pytest.mark.parametrize("mine, pays, how", [
    (["Underground Sea"], False, "land"), (["Watery Grave"], True, "land"), (["Swamp"], False, None), (["Swamp"], True, "mana"), ([], False, None)])
def test_daze_is_paid_with_an_island_or_with_mana(mine, pays, how):
    _ctx, out = options("Daze", mine=mine, pays=pays)
    assert out == ([("Daze", how)] if how else [])


def test_the_returned_island_is_part_of_the_price():
    assert price("Daze", "land") == PRICE + LAND > price("Daze", "mana") == PRICE


def test_daze_does_less_against_open_mana():
    ctx, _out = options("Daze", theirs=LANDS)
    assert tax_share(ctx, "Daze", SPELL) < 0.2
    ctx, _out = options("Daze", theirs=[])
    assert tax_share(ctx, "Daze", SPELL) == 1.0


@pytest.mark.parametrize("card, spell, hits", [
    ("Spell Snare", "Underworld Breach", True), ("Spell Snare", "Necropotence", False), ("Pyroblast", "Mystic Remora", True),
    ("Pyroblast", "Underworld Breach", False), ("Strix Serenade", SISAY, True), ("Strix Serenade", "Lion's Eye Diamond", True),
    ("Strix Serenade", "Underworld Breach", False), ("Trickbind", "Underworld Breach", False)])
def test_a_card_answers_only_what_it_can_hit(card, spell, hits):
    _ctx, out = options(card, dict(SPELL, name=spell), pays=True)
    assert out == ([(card, "mana")] if hits else [])


@pytest.mark.parametrize("card, hits", [("Trickbind", True), ("Spell Snare", False), ("Daze", False), ("Strix Serenade", False)])
def test_an_ability_is_stopped_only_by_a_card_that_says_so(card, hits):
    _ctx, out = options(card, dict(SPELL, name=SISAY, ability_text="Search your library for a legendary permanent card"), pays=True)
    assert bool(out) is hits


def test_the_two_new_removal_spells_and_what_they_miss():
    _part, ctx = position({"Sisay": [SISAY, "Opposition Agent", "Mana Vault"]}, kind="priority")
    sisay, agent, vault = ctx.view.opponents[0].battlefield
    snuff, rollick = card_effect("Snuff Out", CAT, hand=True), card_effect("Deadly Rollick", CAT, hand=True)
    assert may_hit(snuff, sisay) and may_hit(rollick, sisay)
    assert not may_hit(snuff, agent) and may_hit(rollick, agent)          # black
    assert not may_hit(snuff, vault) and not may_hit(rollick, vault)


def test_what_needs_mana_kept():
    def view(hand, mine):
        _part, ctx = position({"Sisay": []}, mine=mine, kind="priority")
        ctx.view.hand[:] = [NS(name=n, mana_cost=CAT.get(n)["mana_cost"], card=CAT.get(n), is_land=False) for n in hand]
        return ctx.view
    assert mana_answers(view(["Daze", "Dispel"], ["Island"])) == ["Dispel"]
    assert mana_answers(view(["Daze"], ["Swamp"])) == ["Daze"]
    assert held_answers(view(["Trickbind", "Angel's Grace"], [])) == ["Trickbind"]


def test_a_goldfish_game_casts_none_of_them():
    assert {"Daze", "Pyroblast", "Spell Snare", "Strix Serenade", "Trickbind", "Extirpate", "Snuff Out", "Deadly Rollick"} <= interaction_cards()
