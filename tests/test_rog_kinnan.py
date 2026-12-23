"""Kinnan as mana for RogThras: from the hand, or Mockingbird as a Kinnan in view, once two permanents that are no lands make mana."""
from __future__ import annotations

import pytest

from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_rounds import play
from tests.test_rog_setup import base, position
from commander_lab.agents.csi import rog_setup as S

KIN = "Kinnan, Bonder Prodigy"


@pytest.mark.parametrize("key,card", [("dev-copy-kinnan", "Mockingbird"), ("dev-own-kinnan", KIN)])
def test_kinnan_comes_before_the_draws(key, card):
    name, d = play(key)[-1]
    assert name == card and "[mana: Kinnan]" in d.rationale, d.rationale


def _gain(bf, tapped=()):
    p = position(bf, tapped=tapped)
    return rog.kinnan_gain(S.board_of(p, base(p)))


def test_what_kinnan_adds():
    assert _gain(["Forest", "Birds of Paradise", "Sol Ring"]) == 2
    assert _gain(["Forest", "Birds of Paradise", "Sol Ring"], tapped=["Sol Ring"]) == 2         # it untaps
    assert _gain(["Forest", "Island", "Rograkh, Son of Rohgahh", "Candelabra of Tawnos"]) == 0
    assert _gain(["Forest", "Rograkh, Son of Rohgahh", rog.RITE]) == 2                            # Rograkh, and Kinnan himself


@pytest.mark.parametrize("bf,hand", [
    (["Forest", "Island", "Birds of Paradise"], [KIN]),                                 # one more mana only
    (["Forest", "Island", "Birds of Paradise", "Sol Ring", KIN], ["Mockingbird"]),      # he is here
    (["Forest", "Island", "Birds of Paradise", "Sol Ring"], ["Mockingbird"]),           # none in view to copy
    (["Forest", "Island", "Birds of Paradise", "Sol Ring"], ["Gilded Drake", "Phantasmal Image"]),
    (["Sol Ring", "Birds of Paradise"], []),
])
def test_no_kinnan_where_he_adds_nothing_or_is_not_to_be_had(bf, hand, monkeypatch):
    from types import SimpleNamespace
    p = position(bf, hand)
    monkeypatch.setattr(S.W, "position", lambda *a, **k: p)
    b = S.board_of(p, base(p))
    b.choices = [{"id": h, "name": h, "action": "cast"} for h in hand]
    assert S.kinnan(SimpleNamespace(p=lambda k, d=0: d), b, {}, [], (), None) is None


def test_kinnan_from_the_hand_is_a_step(monkeypatch):
    from types import SimpleNamespace
    p = position(["Forest", "Island", "Birds of Paradise", "Sol Ring"], [KIN])
    monkeypatch.setattr(S.W, "position", lambda *a, **k: p)
    b = S.board_of(p, base(p))
    b.choices = [{"id": "k", "name": KIN, "action": "cast"}]
    mem = {}
    step = S.kinnan(SimpleNamespace(p=lambda k, d=0: d), b, mem, [], (), None)
    assert step is not None and step.choice["name"] == KIN
    for _ in range(9):                      # refused by the engine: each payment is tried once
        step = S.kinnan(SimpleNamespace(p=lambda k, d=0: d), b, mem, [], (), None)
    assert step is None
