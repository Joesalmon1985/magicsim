"""Of two ways to pay that end alike the plan takes the one that uses up less at first."""

from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.tactics.planner import plans


def position() -> tuple[State, object]:
    state, _, _ = fixture("rogsi_turn3")
    deck = next(d for d in DECKS if d.name == "Sisay")
    field = ("Forbidden Orchard", "Tarnished Citadel", "Tropical Island", "Treasure", "Treasure", "Lotho, Corrupt Shirriff")
    me = replace(state.me, battlefield=tuple(Thing(f"b{k}", find(n), token=n == "Treasure") for k, n in enumerate(field)), graveyard=(), hand_size=1,
                 command=(Thing("sisay", find("Sisay, Weatherlight Captain"), commander=True),))
    return replace(state, me=me, hand=(Thing("relic", find("Relic of Legends")),), stack=(), pool="", commander_casts=()), deck


def test_what_stays_pays_first() -> None:
    state, deck = position()
    relic = [a for p in plans(state, deck) for a in p.steps[:1] if a.source is not None and a.source.id == "relic"]
    assert relic and all(not a.payment.sacrificed for a in relic)
