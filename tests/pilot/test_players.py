"""Who is who on a board as the engine shows it: it gives no id of a player."""

from types import SimpleNamespace

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.read import Knowledge, read
from commander_lab.pilot.model.state import Kind, PASS, State, replace


def shown(card: str) -> State:
    def side(name: str, **more: object) -> dict:
        return {"name": name, "life": 40, "library_size": 60, "hand_size": 3, "battlefield": [], "graveyard": [], **more}
    creature = {"id": "p2", "name": "Gravecrawler", "tapped": False, "summoning_sick": False, "power": "2", "toughness": "1", "rules": []}
    board = [side("me", is_you=True, hand=[], battlefield=[{"id": "p1", "name": card, "tapped": False, "rules": []}, creature]), side("a"), side("b"), side("c")]
    return read(SimpleNamespace(observation={"board": board}, turn=3, active_player="me", step="PRECOMBAT_MAIN", player_name="me", message=""), Knowledge())


def test_every_player_is_another() -> None:
    s = shown("Blasting Station")
    assert len({s.me.id, *(o.id for o in s.others)}) == 4


@pytest.mark.parametrize("card,what", [("Blasting Station", "life"), ("Altar of Dementia", "library_size")])
@pytest.mark.parametrize("whom", ["a", "b", "c", "me"])
def test_what_is_aimed_at_one_player_meets_that_one(card: str, what: str, whom: str) -> None:
    """XMage, combo-e4: all four had the id "", so that each point of damage was thought to hit us."""
    assert find(card).abilities
    s = shown(card)
    s = replace(s, others=tuple(replace(o, life=o.life - k) for k, o in enumerate(s.others)))         # else one stands for all
    a = next((a for a in actions(s) if a.kind is Kind.ACTIVATE and [r.name for r in a.targets] == [whom]), None)
    if a is None and whom == "me":
        return                                                    # nobody is asked to hurt themselves
    assert a is not None
    after = apply(apply(s, a), PASS)
    changed = [p.name for p, q in zip((after.me, *after.others), (s.me, *s.others)) if getattr(p, what) != getattr(q, what)]
    assert changed == [whom]
