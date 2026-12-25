"""A redirect as the answer to an ability that is a step of a line (csi/interact/redirects.py): when it is cast, and where the ability
goes, each with its near miss. From round 19: Sisay's loop of Derevi, Emiel and Bloom Tender with Deflecting Swat free in our hand."""

import pytest

from commander_lab.agents.csi.interact.redirects import turns_abilities
from tests.test_aim import CAT, DEREVI, EMIEL, LANDS, SISAY
from tests.test_answer_ability import ability, cast, table
from tests.test_one_answer import item

TENDER, SWAT = "Bloom Tender", "Deflecting Swat"
BLINK = "{3}: Exile another target creature you control, then return it to the battlefield under its owner's control."
UNTAP = f"Whenever {DEREVI} enters or a creature you control deals combat damage to a player, you may tap or untap target permanent."


def loop(source, text, at, hand=(SWAT,), board=(SISAY, DEREVI, EMIEL, TENDER, *LANDS), twice=False, kind="priority", stack=(), goldfish=False):
    part, ctx = table("Sisay", list(board), [], list(hand), active="Sisay", kind=kind, goldfish=goldfish)
    theirs = {p.name: p for p in ctx.view.opponents[0].battlefield}
    for p in ctx.view.opponents[0].battlefield:
        p.tapped = p.name == TENDER or p.is_land
    it = dict(ability("Sisay", source, text), targets=[{"name": n, "id": theirs[n].id} for n in at])
    ctx.view.stack = [it] * (1 + twice) + list(stack)
    ctx.view.hand = []
    return part, ctx, theirs


@pytest.fixture(autouse=True)
def free(monkeypatch):
    """Deflecting Swat is castable: our commander is in play."""
    from commander_lab.agents.competitive import specialists
    monkeypatch.setattr(specialists, "counter_castable", lambda ctx, st, name: (True, "commander" if name == SWAT else "mana"))


@pytest.mark.parametrize("source, text, at", [(EMIEL, BLINK, [DEREVI]), (DEREVI, UNTAP, [TENDER])])
def test_the_step_of_the_loop_is_turned_away(source, text, at):
    part, ctx, _theirs = loop(source, text, at)
    yes, out = cast(part, ctx)
    assert yes == [SWAT]
    assert out[0].features["csi_level"] == 2                         # it stops a win


@pytest.mark.parametrize("why, change", [
    ("the line is not complete", dict(board=(SISAY, DEREVI, TENDER, "Birds of Paradise", *LANDS), source=DEREVI, text=UNTAP, at=[TENDER])),
    ("two of the same source: the prompt does not tell them apart", dict(twice=True)),
    ("it turns spells only", dict(hand=["Misdirection"])),
    ("a goldfish game", dict(goldfish=True)),
])
def test_when_the_redirect_stays_in_the_hand(why, change):
    part, ctx, _theirs = loop(**({"source": EMIEL, "text": BLINK, "at": [DEREVI]} | change))
    assert cast(part, ctx)[0] == [], why


def test_without_another_target_it_turns_nothing_away():
    part, ctx, _theirs = loop(EMIEL, BLINK, [DEREVI], board=(DEREVI, EMIEL, "Sol Ring", *LANDS))
    assert not part.turns_away(ctx, ctx.view.stack[0])
    part, ctx, _theirs = loop(EMIEL, BLINK, [DEREVI])
    assert part.turns_away(ctx, ctx.view.stack[0])


def test_which_redirects_reach_an_ability():
    assert turns_abilities(SWAT, CAT) and turns_abilities("Redirect Lightning", CAT)
    assert not turns_abilities("Misdirection", CAT) and not turns_abilities("Trickbind", CAT)


@pytest.mark.parametrize("source, text, at, best", [(EMIEL, BLINK, DEREVI, TENDER), (DEREVI, UNTAP, TENDER, "Command Tower")])
def test_where_the_ability_goes(source, text, at, best):
    """The mana creature that is blinked cannot be tapped this turn; what is untapped already gains nothing from being untapped."""
    part, ctx, theirs = loop(source, text, [at], kind="target", stack=[item("Us", SWAT, (source, "a1"))])
    theirs["Command Tower"].tapped = False
    ctx.memory.csi_answer_intent = {"turn": ctx.view.turn, "card": SWAT, "target": source, "redirect": True, "copy": False, "picked": True}
    ctx.choices = [{"id": p.id, "name": n, "target_type": "permanent"} for n, p in theirs.items() if n != at and n in (TENDER, "Command Tower", SISAY)
                   and (n != "Command Tower" or source == DEREVI)]
    names = {c["id"]: c["name"] for c in ctx.choices}
    got = [names[r.action["choice"]] for r in part.answer_target(ctx)]
    assert got == [best] if source == EMIEL else theirs[got[0]].tapped is False


def test_a_blinked_mana_creature_that_can_tap_at_once_is_no_place_for_it():
    part, ctx, _theirs = loop(EMIEL, BLINK, [DEREVI], board=(DEREVI, EMIEL, TENDER, "Samut, Hazoret's Champion", *LANDS))
    places = {n: use for use, _i, n in part.elsewhere(ctx, ctx.view.stack[0])}
    assert places[TENDER] == 1.0


def test_the_redirect_is_aimed_at_the_ability():
    part, ctx, _theirs = loop(EMIEL, BLINK, [DEREVI], kind="target", stack=[item("Us", SWAT)])
    ctx.memory.csi_answer_intent = {"turn": ctx.view.turn, "card": SWAT, "target": EMIEL, "redirect": True, "copy": False, "picked": False}
    ctx.choices = [{"id": "a1", "name": EMIEL, "target_type": "card"}, {"id": "a2", "name": "Rhystic Study", "target_type": "card"}]
    assert [r.action["choice"] for r in part.answer_target(ctx)] == ["a1"]
