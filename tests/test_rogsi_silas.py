"""Owner's ruling of 26 Dec 2026: RogSi never casts Silas Renn. He is there for blue and black; three mana for him is a wheel, a tutor or a ritual less.
In 18 of its 32 seats of round tr-v9 he was cast, with Wheel of Fortune, Windfall or Ad Nauseam in hand."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import decks, specialist

SILAS = decks.SILAS


def ctx(*choices, kind="priority"):
    return NS(kind=kind, choices=list(choices))


def rec(action, score, why, **more):
    return NS(action=action, score=score, reason=why, **more)


def commander(name, i="c1"):
    return {"id": i, "name": name, "action": "commander", "playable_abilities": [f"Cast {name}"]}


def test_silas_renn_is_vetoed_from_the_command_zone_and_from_the_hand():
    for c in (commander(SILAS), {"id": "h1", "name": SILAS, "action": "cast"}):
        got = specialist.colours_alone(ctx(c), rec)
        assert [r.action for r in got] == [{"choice": c["id"]}] and got[0].score <= -1000 and got[0].csi_level == 2


@pytest.mark.parametrize("name", ["Rograkh, Son of Rohgahh", "Tymna the Weaver", "Kraum, Ludevic's Opus", "Thrasios, Triton Hero", "Kinnan, Bonder Prodigy",
                                  "Hashaton, Scarab's Fist"])
def test_every_other_commander_may_be_cast(name):
    assert specialist.colours_alone(ctx(commander(name)), rec) == []


def test_his_trigger_or_a_target_question_is_no_cast():
    assert specialist.colours_alone(ctx({"id": "p1", "name": SILAS, "action": "activate", "playable_abilities": ["{T}: tap"]}), rec) == []
    assert specialist.colours_alone(ctx(commander(SILAS), kind="target"), rec) == []
