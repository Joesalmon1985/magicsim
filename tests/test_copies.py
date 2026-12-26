"""A copy is what the board shows (csi/copies.py): the types and kinds the copying card adds or takes, tokens, and whose commander it is."""

import copy
import json

import pytest

from commander_lab.agents.csi import copies
from commander_lab.agents.generalist.view import build_view
from tests import test_answer_mode as mode
from tests.test_competitive import _replay
from tests.test_csi import _catalogue

ROWS = json.loads((mode.ROOT / "tests/fixtures/copies.json").read_text(encoding="utf-8"))
mode.COMMANDERS.setdefault("kinnan", ("Kinnan, Bonder Prodigy",))
BIRDS, CREW = "Birds of Paradise", "Crew 3 (Tap any number of creatures you control with total power 3 or more: This Vehicle becomes an artifact creature until end of turn.)"


def seen(whose=None, **raw):
    """The one permanent, on our board or on an opponent's, as the pilot reads it."""
    row = copy.deepcopy(ROWS["then"])
    board = row["observation"]["board"]
    seat = next(q for q in board if bool(q.get("is_you")) is (whose is None))
    seat["battlefield"].append({"id": "x1", "tapped": False, "rules": []} | raw)
    req = _replay(row)
    req.player_name = row["player"]
    view = build_view(req, _catalogue())
    copies.put_right(view, req, _catalogue())
    return next(p for pl in [view.me, *view.opponents] for p in pl.battlefield if p.id == "x1")


BODY = {"power": "1", "toughness": "1"}


def test_the_set_up_goes_on_with_the_step_it_proved():
    """tr-r16 ia-fresh-01 seat 1 rows 65 and 69: Imposter Mech was cast to be sacrificed to Transmute Artifact for Basalt Monolith, a win of
    the next turn. As "Birds of Paradise" it was no artifact, the route was gone, and Badgermole Cub took the mana."""
    p = mode.pilot("kinnan")
    assert mode.ask(p, ROWS["mech"]) == "Imposter Mech"
    assert mode.ask(p, ROWS["then"]) == "Transmute Artifact"


@pytest.mark.parametrize("whose", [None, "an opponent"])
def test_a_mech_that_copies_a_creature_is_an_artifact_and_no_creature(whose):
    """An opponent sees no original card, but the crew cost."""
    p = seen(whose, name=BIRDS, copy=True, rules=["Flying", "{T}: Add one mana of any color.", CREW])
    assert p.card["types"] == ["Artifact"] and "Vehicle" in p.subtypes and _catalogue().get(BIRDS)["types"] == ["Creature"]


def test_a_crewed_mech_is_a_creature():
    assert "Creature" in seen(name=BIRDS, copy=True, rules=[CREW], **BODY).card["types"]


def test_what_the_copying_card_adds():
    assert seen(name="Thrasios, Triton Hero", copy=True, original_card="Phyrexian Metamorph", **BODY).card["types"] == ["Creature", "Artifact"]
    bird = seen(name="Elvish Mystic", copy=True, original_card="Mockingbird", **BODY)
    assert {"Elf", "Druid", "Bird"} <= bird.subtypes and bird.card["types"] == ["Creature"]


@pytest.mark.parametrize("name, was", [("Sol Ring", "Mirrormade"), ("Sol Ring", "Clever Impersonator"), ("Mana Vault", "Phyrexian Metamorph")])
def test_an_exact_copy_is_what_its_name_says(name, was):
    assert seen(name=name, copy=True, original_card=was).card is _catalogue().get(name)


def test_the_card_itself_is_left_alone():
    for name in (BIRDS, "Mockingbird", "Phyrexian Metamorph"):
        assert seen(name=name, **BODY).card is _catalogue().get(name)


def test_without_power_an_enchantment_creature_is_an_enchantment():
    assert seen(name="Springheart Nantuko").card["types"] == ["Enchantment"]
    assert "Creature" in seen(name="Springheart Nantuko", **BODY).card["types"]


def test_a_token_that_copies_a_card_is_a_token():
    assert seen(name="Valley Floodcaller", copy=True, token=True, **BODY).is_token
    assert not seen(name="Valley Floodcaller", copy=True, original_card="Clever Impersonator", **BODY).is_token


def test_a_copy_of_our_commander_is_not_our_commander():
    kinnan = "Kinnan, Bonder Prodigy"
    assert not seen(name=kinnan, copy=True, original_card="Phantasmal Image", **BODY).is_commander
    assert seen(name=kinnan, rules=["Commander 1 time played from the command zone."], **BODY).is_commander
    assert seen(name=kinnan, rules=["Commander 2 times played from the command zone."], **BODY).is_commander       # cast again
