"""What is held against the next position: all but the names of cards drawn; the card of the turn and the draw step after our last
trigger of the upkeep; and what our own trigger will ask, decided before it asks."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import UPKEEP, May
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.unplanned import decided, unplanned
from commander_lab.pilot.model.compare import differences, draw_step
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Item, PASS, State, Thing, replace
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic

DECK = next(d for d in DECKS if d.name == "RogSi")


def upkeep(name: str, field: str, **counters: int) -> State:
    """Our upkeep, its trigger on the stack."""
    s = at("", field, step="UPKEEP", unseen="Ponder|Gamble|Snap|Island")
    thing = Thing("u", find(name), tapped=name == "Mana Vault", counters=tuple(counters.items()))
    x = next(t for t in find(name).triggers if t.when in (UPKEEP, "cumulative upkeep"))
    return replace(s, me=replace(s.me, battlefield=(*s.me.battlefield, thing)), stack=(Item("t", find(name), True, "me", x.effects, False, thing=thing, trigger=True),))


@pytest.mark.parametrize("name, field, counters, topic, cost", [
    ("Mana Vault", "Island|Swamp|Sol Ring|Island*", {}, Topic.PAY_UPKEEP, "{4}"), ("Mystic Remora", "Island|Swamp", {}, Topic.PAY_TAX, "{1}"),
    ("Mystic Remora", "Island|Swamp|Sol Ring", {"age": 3}, Topic.PAY_TAX, "{1}{1}{1}{1}"), ("Mystic Remora", "", {}, Topic.PAY_TAX, "{1}")])
def test_what_our_trigger_asks_is_foreseen_as_it_will_be_answered(name: str, field: str, counters: dict, topic: Topic, cost: str) -> None:
    s = upkeep(name, field, **counters)
    a = decided(s, s.stack[0], DECK)
    said = unplanned(Prompt(Ask.YES_NO, topic, names=frozenset({name}), cost=cost), s, DECK) == {"choice": "yes"}
    assert a is None or any(k.word == "yes" for k in a.picks) == said
    if a is not None:
        after = apply(replace(s, stack=(replace(s.stack[0], action=a),)), PASS)
        assert not after.stopped, after.stopped
    assert any(isinstance(e, May) for e in s.stack[0].effects)


@pytest.mark.parametrize("step", ["DRAW", "PRECOMBAT_MAIN"])
def test_the_card_of_the_turn_belongs_to_what_we_foresee(step: str) -> None:
    before = replace(at("Ponder", "Island", step="UPKEEP", unseen="Gamble|Snap|Island"), stack=(Item("t", find("Sol Ring"), True, "me", (), False),))
    foreseen = replace(before, stack=())
    real = replace(foreseen, step=step, hand=(*foreseen.hand, Thing("new", find("Snap")))).with_me(library_size=2)
    assert differences(foreseen, real) and not differences(draw_step(foreseen, before, real), real)
    two = replace(real, hand=(*real.hand, Thing("more", find("Gamble"))))
    assert differences(draw_step(foreseen, before, two), two), "a second card nobody foresaw is a difference"
    known = replace(foreseen, top=("Gamble",))
    assert differences(draw_step(known, before, real), real), "a card known to lie on top is foreseen by name"
    assert draw_step(foreseen, before, replace(real, step="UPKEEP")) is foreseen
