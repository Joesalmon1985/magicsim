"""The discard down to seven cards at the end of the turn as a win: each card discarded hurts the opponents, and that draws more to discard.

First missed by a pilot that put the enchantment which draws on the wrong one of two creatures (docs/pool/MISSED-WINS.md, 5)."""

import pytest

from commander_lab.pilot.budget import purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace
from commander_lab.pilot.tactics import overflow
from commander_lab.pilot.tactics.planner import plans

BRALLIN, SHABRAZ = "Brallin, Skyshark Rider", "Shabraz, the Skyshark"
LANDS = "Command Tower|Plains|Training Center|Steam Vents|Hallowed Fountain"
FILL = "Angel of the Ruins|Austere Command|Farewell|Cleansing Nova|Hour of Revelation|Rise of the Eldrazi|Apex of Power"


def table(hand: str, field: str, library: int = 88, worn: dict[str, str] | None = None, lives: tuple[int, ...] = (34, 33, 45)) -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    things = zone(field, "f")
    ids = {t.card.name: t.id for t in things}
    things = tuple(replace(t, attached=ids[(worn or {})[t.card.name]]) if t.card.name in (worn or {}) else t for t in things)
    others = tuple(Side(n, life, 4, 80, id=n) for n, life in zip("abc", lives))
    return State(Side("me", 34, 0, library, things, (), id="me"), zone(hand, "h"), others, round=5, active="me", step="PRECOMBAT_MAIN", colours="WUR")


def won(s: State) -> tuple:
    """The plan that wins, if there is one."""
    names = {t.card.name for t in (*s.hand, *s.me.battlefield)}
    with purse(300_000):
        return next((p.steps for p in plans(s, deck_from((BRALLIN, SHABRAZ), names)) if p.after.won), ())


@pytest.mark.parametrize("aura", ["Ophidian Eye", "Curiosity"])
@pytest.mark.parametrize("creature", [BRALLIN, "Glint-Horn Buccaneer"])
def test_the_enchantment_goes_on_the_one_that_hurts(aura: str, creature: str) -> None:
    steps = won(table(f"{aura}|{FILL}", f"{LANDS}|{SHABRAZ}|{creature}"))
    cast = next(a for a in steps if a.kind is Kind.CAST and a.source.name == aura)
    assert [r.name for r in cast.targets] == [creature] and steps[-1].kind is Kind.PASS


def test_a_cycled_card_fills_the_hand() -> None:
    """Seven cards, one of them the enchantment: without the cycling there would be six at the end of the turn."""
    hand = "Ophidian Eye|Angel of the Ruins|Austere Command|Farewell|Cleansing Nova|Hour of Revelation|Apex of Power"
    steps = won(table(hand, f"{LANDS}|{SHABRAZ}|{BRALLIN}"))
    assert [a.source.name for a in steps if a.source is not None][:2] == ["Ophidian Eye", "Angel of the Ruins"]


def test_it_is_not_disturbed_once_it_stands() -> None:
    s = table(FILL + "|Mana Geyser", f"{LANDS}|{BRALLIN}|Curiosity", worn={"Curiosity": BRALLIN})
    assert overflow.wins(s) and won(s)[0].kind is Kind.PASS


@pytest.mark.parametrize("hand,field,more", [
    (FILL + "|Mana Geyser", f"{LANDS}|{SHABRAZ}|{BRALLIN}|Curiosity", {"worn": {"Curiosity": SHABRAZ}}),                  # on the other one
    (FILL, f"{LANDS}|{BRALLIN}|Curiosity", {"worn": {"Curiosity": BRALLIN}}),                                             # seven cards: none is discarded
    (FILL + "|Mana Geyser", f"{LANDS}|{BRALLIN}|Curiosity", {"worn": {"Curiosity": BRALLIN}, "library": 20}),              # too few cards to go on with
    (FILL + "|Mana Geyser", f"{LANDS}|{BRALLIN}|Curiosity|Reliquary Tower", {"worn": {"Curiosity": BRALLIN}}),             # no maximum hand size
    (FILL + "|Mana Geyser", f"{LANDS}|{BRALLIN}", {})])                                                                   # nothing draws
def test_when_it_does_not_win(hand: str, field: str, more: dict) -> None:
    assert not overflow.wins(table(hand, field, **more))


def test_an_ability_that_hurts_draws_too() -> None:
    """Damage that is no combat damage counts for Curiosity: once for each opponent."""
    from commander_lab.pilot.model.enter import happened
    s = table("", f"{BRALLIN}|Curiosity", worn={"Curiosity": BRALLIN})
    assert overflow._once(s).drawn == 3 and happened(s, "discarded", (overflow.ONE,), None).stack
