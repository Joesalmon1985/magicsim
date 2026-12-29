"""What is given up for mana and what is given up as a price are two things, whichever cards they are and in whatever order they are named.
Every card and ability of the table that asks for a card or a creature besides mana, paid with every kind of source that gives itself or
another up."""

from collections import Counter
from itertools import permutations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.effects import Scene
from commander_lab.pilot.model.legal import given_from, refused
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import Action, Item, Kind, Payment, Ref, Side, State, Tap, Thing, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

PRICES = (v.Sacrifice, v.TapOther, v.ReturnCost, v.DiscardCost)
MAKERS = ("Lotus Petal", "Treasure", "Springleaf Drum")
VICTIMS = ("Kinnan, Bonder Prodigy", "Ragavan, Nimble Pilferer", "Sol Ring", "Mox Amber", "Island", "Simic Signet")


def extras(name: str) -> list[tuple]:
    c = find(name)
    return [c.extra, *(w.extra for w in c.ways), *(a.extra for a in c.abilities if not a.is_mana)]


ASKS = [n for n in TABLE if any(isinstance(p, PRICES) and p.what not in (v.SELF, "hand") for e in extras(n) for p in e)]


def position(name: str, maker: str, colour: str = "") -> State:
    """The card with little else to pay it: some of its mana floats, so that a source which gives something up is needed at times."""
    card = find(name)
    field = [Thing(f"b{k}", find(n)) for k, n in enumerate(VICTIMS)] + [Thing("m1", find(maker)), Thing("m2", find(maker))]
    hand = (Thing("h1", find("Force of Will")), Thing("h2", find("Gamble")))
    if card.is_permanent:
        field.append(Thing("p", card))
    else:
        hand = (Thing("p", card), *hand)
    me = Side("me", 40, len(hand), 60, tuple(field), (), id="me")
    return State(me, hand, tuple(Side(f"o{k}", 40, 0, 90, id=f"o{k}") for k in range(3)), round=4, active="me", pool=colour, colours="WUBRG",
                 unseen=frozenset({"Basalt Monolith", "Grim Monolith", "Swamp", "Thrasios, Triton Hero"}))


def plays(s: State, name: str) -> list[Action]:
    return [a for a in actions(s, Wishes(wants=s.unseen, payments=12, victims=8, only=frozenset({name}))) if a.source and a.source.id == "p" and a.kind is not Kind.MANA]


def mana_gives(p: Payment) -> Counter:
    out: Counter = Counter()
    todo = list(p.steps)
    while todo:
        if isinstance(s := todo.pop(), Tap):
            out.update([s.source] * s.gone + [s.partner] * (s.partner is not None))
            todo += s.feeds
    return out


@pytest.mark.parametrize("maker", MAKERS)
@pytest.mark.parametrize("name", ASKS)
def test_price_and_mana_are_told_apart(name: str, maker: str) -> None:
    met = 0
    for pool in ("", "B", "UU", "G", "RR"):
        s = position(name, maker, pool)
        for a in plays(s, name)[:80]:
            p = a.payment
            assert refused(s, a) == "", (a, p)
            assert Counter((*p.sacrificed, *p.tapped)) - Counter((*p.price.sacrificed, *p.price.tapped)) == mana_gives(p)
            for field in ("sacrificed", "tapped"):
                for order in permutations(getattr(p, field)):
                    assert refused(s, replace(a, payment=replace(p, **{field: order}))) == "", order
            if not mana_gives(p) or not (p.price.sacrificed or p.price.tapped):
                continue
            met += 1
            without = replace(p, sacrificed=tuple((Counter(p.sacrificed) - Counter(p.price.sacrificed)).elements()),
                              tapped=tuple((Counter(p.tapped) - Counter(p.price.tapped)).elements()))
            assert refused(s, replace(a, payment=without)), "its price is not paid by what made the mana"
            for r in mana_gives(p):                                      # nor by the same thing named for both
                twice = replace(p, sacrificed=tuple(r if x in p.price.sacrificed else x for x in p.sacrificed) if p.price.sacrificed else (),
                                tapped=tuple(r if x in p.price.tapped else x for x in p.tapped) if p.price.tapped else p.tapped)
                source = s.thing(r.id)
                if source is not None and (source.card.name in ("Lotus Petal", "Treasure") or p.price.tapped):
                    assert refused(s, replace(a, payment=twice)), "one thing is not given up twice"
    MET[maker] += met


MET: Counter = Counter()


def test_the_pairs_were_met() -> None:
    assert min(MET[m] for m in MAKERS) >= 5, MET


@pytest.mark.parametrize("maker", ["Lotus Petal", "Treasure"])
def test_the_question_for_the_price_is_answered_with_the_price(maker: str) -> None:
    """The engine lists the Petal too when it asks what is sacrificed for Reshape."""
    s = position("Reshape", maker, "U")
    found = [a for a in plays(s, "Reshape") if mana_gives(a.payment)]
    assert found
    for a in found:
        listed = tuple(Option(t.id, t.card.name) for t in given_from(s, s.thing("p"), v.Sacrifice(v.of(v.ARTIFACT))))
        said = reply(Prompt(Ask.ONE_OF, Topic.SACRIFICE, listed), a, s, 0)
        assert said is not None and said["choice"] == a.payment.price.sacrificed[0].id


def test_what_looks_at_the_sacrificed_card_sees_the_price() -> None:
    """"With the mana value of the sacrificed creature": not that of the Petal that paid for it."""
    s = position("Reshape", "Lotus Petal", "U")
    found = [a for a in plays(s, "Reshape") if mana_gives(a.payment)]
    assert found and all(Scene(Item("s", find("Reshape"), True, "me", action=a)).gone == a.payment.price.sacrificed[0] for a in found)


def test_a_payment_built_by_hand() -> None:
    petal, signet = Ref("m1", "Lotus Petal"), Ref("b5", "Simic Signet")
    p = Payment((Tap(petal, 0, "U", gone=True),), sacrificed=(petal, signet))
    assert p.price.sacrificed == (signet,) and p.price.steps == ()


@pytest.mark.parametrize("wanted", ["Birds of Paradise", "Sisay, Weatherlight Captain", "Samut, Hazoret's Champion"])
def test_a_source_takes_another_partner_if_its_own_is_wanted(wanted: str) -> None:
    """Relic of Legends taps any legendary creature: the cheapest, unless that one is given up or used for the play itself."""
    field = tuple(Thing(f"b{k}", find(n)) for k, n in enumerate(("Relic of Legends", "Birds of Paradise", "Sisay, Weatherlight Captain", "Samut, Hazoret's Champion")))
    state = State(me=Side("me", 40, 0, 50, field, id="me"), hand=(), others=(), round=4, active="me", colours="WUBRG")
    out = next(t.id for t in field if t.card.name == wanted)
    found = [s.partner for s in sources(state, frozenset({out})) if s.partner is not None]
    assert len(found) == 1 and found[0].id != out and found[0].name != "Birds of Paradise"
    legends = frozenset(t.id for t in field if "Legendary" in t.card.supers and t.card.is_creature)
    assert legends and not [s for s in sources(state, legends) if s.partner is not None]
