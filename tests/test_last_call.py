"""Removal at the end of the turn before ours (csi/interact/moment.py, last_call): the mana comes back, the card does not."""

import pytest

from tests.test_aim import LANDS, SISAY, position

NEAR = {"Sisay": [(SISAY, 5, 5), *LANDS[:5]], "Kinnan": ["Island"]}


def end_step(boards, hand, **change):
    part, ctx = position(boards, kind="priority", hand=[(h, "cast") for h in hand], goldfish=change.pop("goldfish", False))
    for k, x in ({"step": "END_TURN", "active_player": "Kinnan"} | change).items():
        setattr(ctx.view, k, x)
    return part, ctx


def shot(part, ctx):
    r = part.last_call(ctx)
    return r[0].features["target"] if r else None


def test_the_end_of_the_turn_before_ours_takes_what_brings_them_nearest():
    part, ctx = end_step(NEAR, ["Snap"])
    assert shot(part, ctx) == SISAY
    assert ctx.memory.__dict__["csi_moment"][1] == "Snap"           # the target prompt follows it


@pytest.mark.parametrize("change", [{"step": "POSTCOMBAT_MAIN"}, {"active_player": "Us"}, {"goldfish": True}, {"stack": [{"name": "Dispel", "owner": "Sisay"}]}],
                         ids=["not the last moment", "our own turn", "goldfish", "something on the stack"])
def test_only_there(change):
    assert shot(*end_step(NEAR, ["Snap"], **change)) is None


def test_not_when_another_one_plays_before_us():
    part, ctx = end_step(NEAR, ["Snap"])
    part.ledger.after["Kinnan"] = "Sisay"
    assert shot(part, ctx) is None


def test_what_is_worth_less_than_the_card_is_left():
    assert shot(*end_step({"Sisay": ["Sol Ring", *LANDS[:2]], "Kinnan": ["Birds of Paradise"]}, ["Snap"])) is None
    assert shot(*end_step(NEAR, ["Dispel"])) is None
