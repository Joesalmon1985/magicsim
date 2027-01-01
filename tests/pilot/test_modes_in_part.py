"""A card of which one mode is not read can still be used for the others, and never for that one."""

from collections import Counter
from types import SimpleNamespace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import unread
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.state import Action, Kind, Ref, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

IN_PART = ["Rakdos Charm", "Untimely Malfunction", "Golgari Charm"]


@pytest.mark.parametrize("name", IN_PART)
def test_only_the_modes_we_read_are_chosen(name: str) -> None:
    card = find(name)
    dark = {k for k, m in enumerate(card.modes) if unread(m)}
    assert dark and len(dark) < len(card.modes)
    s = replace(at(name, "Llanowar Elves", other="Sol Ring|Llanowar Elves"), pool="WUBRGCC")
    chosen = {k for a in actions(s) if a.kind is Kind.CAST for k in a.mode}
    assert chosen and not chosen & dark


def modes_of(name: str) -> set[tuple[int, ...]]:
    s = replace(at(name, "Llanowar Elves", other="Sol Ring|Llanowar Elves"), pool="WUBRGCCCC")
    return {a.mode for a in actions(s) if a.kind is Kind.CAST}


def test_as_many_modes_are_chosen_as_the_card_says() -> None:
    assert find("Prismari Command").choose_least == find("Prismari Command").choose == 2
    assert modes_of("Prismari Command") and all(len(m) == 2 for m in modes_of("Prismari Command"))
    assert {len(m) for m in modes_of("Warping Wail")} == {1}


def cancels(topic: Topic, ask: Ask, kind: Kind | None, already: int = 0) -> bool:
    begun = Action(kind, Ref("h0", "Doom Blade")) if kind is not None else None
    pilot = SimpleNamespace(memory=SimpleNamespace(begun=begun), asked=Counter({topic: already}))
    return Pilot._cancels(pilot, Prompt(ask, topic, (Option("b0", "Llanowar Elves"),)))        # type: ignore[arg-type]


@pytest.mark.parametrize("kind", [Kind.CAST, Kind.ACTIVATE])
@pytest.mark.parametrize("topic", [Topic.TARGET, Topic.SACRIFICE, Topic.DISCARD, Topic.EXILE_COST, Topic.TAP_COST, Topic.FIND])
def test_no_to_a_choice_while_a_play_is_announced_takes_it_back(kind: Kind, topic: Topic) -> None:
    assert cancels(topic, Ask.ONE_OF, kind)


def test_no_is_an_answer_everywhere_else() -> None:
    assert not cancels(Topic.TARGET, Ask.ONE_OF, None), "a trigger asks, nothing is being announced"
    assert not cancels(Topic.TARGET, Ask.ONE_OF, Kind.CAST, already=1), "a further target may be left out"
    assert not cancels(Topic.MAY, Ask.YES_NO, Kind.CAST), "you may"
    assert not cancels(Topic.FIND, Ask.ONE_OF, Kind.LAND), "a land is not announced"
