"""Cards that untap lands and use the graveyard again, as a storm turn needs them, and whom a drawing spell is aimed at."""

import pytest
from test_from_grave import at as placed

from commander_lab.pilot.cards import find, vocabulary as v
from commander_lab.pilot.cards.text import gives_to_its_target
from commander_lab.pilot.execute.reply import untapping
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, State, replace
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

ISLANDS = "|".join(["Island"] * 7)


def at(hand: str, field: str) -> State:
    return placed("", field, hand)


def cast(s: State, name: str, target: str = "") -> State:
    a = next(a for a in actions(s, Wishes(victims=9)) if a.kind is Kind.CAST and a.source is not None and a.source.name == name and (not target or any(r.name == target for r in a.targets)))
    return settle(apply(s, a))



def untapped(s: State) -> int:
    return sum(not t.tapped for t in s.me.battlefield)


def test_turnabout_untaps_all_our_lands() -> None:
    s = cast(at("Turnabout", ISLANDS), "Turnabout")
    assert not s.stopped and untapped(s) == 7


def test_high_tide_twice_and_an_untap() -> None:
    """High Tide, again from the graveyard with Mission Briefing, and Turnabout: seven Islands for three mana each."""
    s = cast(cast(at("High Tide|Mission Briefing|Turnabout", ISLANDS), "High Tide"), "Mission Briefing", "High Tide")
    assert not s.stopped
    s = cast(cast(s, "High Tide"), "Turnabout")
    assert not s.stopped and untapped(s) == 7 and not any(t.card.name == "High Tide" for t in s.me.graveyard)
    s = replace(s, hand=at("Time Stretch", "").hand)                                          # ten mana from four Islands
    assert untapped(cast(s, "Time Stretch")) >= 3


@pytest.mark.parametrize("name,ours", [("Overflowing Insight", True), ("Blue Sun's Zenith", True), ("Turnabout", True), ("Brain Freeze", False), ("Windfall", False)])
def test_whom_a_spell_is_for(name: str, ours: bool) -> None:
    assert gives_to_its_target(name) is ours


def test_what_is_untapped() -> None:
    kinds = tuple(Option(str(k), n) for k, n in enumerate(("Artifact", "Creature", "Land")))
    assert untapping(Prompt(Ask.ONE_OF, Topic.WHICH_TO_UNTAP, kinds)) == w.choose("2") and untapping(Prompt(Ask.YES_NO, Topic.TAP_OR_UNTAP)) == w.NO


def test_a_free_spell_behind_an_effect_does_not_hide_the_effect() -> None:
    """Baral's Expertise: what it returns is known, and the spell for nothing can only help us."""
    for name in ("Baral's Expertise", "Kari Zev's Expertise", "Electrodominance"):
        said = find(name).cast
        assert said and all(not isinstance(e, v.Unsaid) or e.trifle for e in said), name
    assert isinstance(find("Baral's Expertise").cast[0], v.Bounce) and find("Baral's Expertise").cast[0].count == 3
