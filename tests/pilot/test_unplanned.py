"""What nobody planned is answered by the position it leaves: laws, each with a near counter-example."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import CREATURE, OPPONENT, Destroy, Draw, EntersAsCopy, LoseLife, Untap, of
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.execute.unplanned import unplanned, weighed
from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref, State, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

DECK = deck_of(("Kinnan, Bonder Prodigy",))
MINE, THEIRS = "Birds of Paradise", "their Birds of Paradise"


def asked(state: State, *effects, spell: str = "") -> State:
    """The position while an object of ours with these effects waits for its answer."""
    card = find(spell or "Sol Ring")
    return replace(state, stack=(Item("t", card, True, "me", effects, bool(spell)),))


def target(*keys: str) -> Prompt:
    return Prompt(Ask.ONE_OF, Topic.TARGET, tuple(Option(k, k.replace("their ", ""), whose="other" if k.startswith("their") else "") for k in keys))


MAY = Prompt(Ask.YES_NO, Topic.MAY)


@pytest.mark.parametrize("effect, key", [(Untap(of(CREATURE), exactly=True), MINE), (Destroy(of(CREATURE)), THEIRS)])
@pytest.mark.parametrize("order", [1, -1])
def test_help_goes_to_ours_and_harm_to_theirs_in_any_order(effect, key: str, order: int) -> None:
    s = asked(at("", MINE, other=MINE), effect)
    s = s.with_me(battlefield=tuple(replace(t, tapped=True) for t in s.me.battlefield))
    assert weighed(target(*(MINE, THEIRS)[::order]), s, DECK, 0) == {"choice": key}


def test_a_card_is_drawn_unless_it_kills() -> None:
    s = at("", "Island")
    assert weighed(MAY, asked(s, Draw(1)), DECK, 0) == {"choice": "yes"}
    empty = s.with_me(library_size=1)
    assert weighed(MAY, asked(empty, Draw(1)), DECK, 0) == {"choice": "no"}
    assert weighed(MAY, asked(s.with_me(life=3), LoseLife(3), Draw(1)), DECK, 0) == {"choice": "no"}


def test_a_copy_is_no_second_legend() -> None:
    s = asked(at("", f"{MINE}|Kinnan, Bonder Prodigy"), spell="Flesh Duplicate")
    p = Prompt(Ask.ONE_OF, Topic.TARGET, (Option("Kinnan, Bonder Prodigy", "Kinnan, Bonder Prodigy"), Option(MINE, MINE)))
    assert any(isinstance(e, EntersAsCopy) for e in find("Flesh Duplicate").enters)
    assert weighed(p, s, DECK, 0) == {"choice": MINE}


def test_what_the_model_cannot_read_harms_others() -> None:
    s = at("", MINE, other=MINE)
    assert weighed(target(MINE, THEIRS), s, DECK, 0) is None
    assert unplanned(target(MINE, THEIRS), s, DECK) == {"choice": THEIRS}


@pytest.mark.parametrize("effect, whom", [(Draw(1), "me"), (LoseLife(3, who=OPPONENT), "you")])
@pytest.mark.parametrize("order", [1, -1])
def test_which_player_hangs_on_what_it_does(effect, whom: str, order: int) -> None:
    s = asked(at("", "Island"), effect)
    seats = (Option("p1", "me", you=True, is_player=True), Option("p2", "you", is_player=True))
    p = Prompt(Ask.ONE_OF, Topic.TARGET, seats[::order], may_decline=True)
    said = weighed(p, s, DECK, 0) or unplanned(p, s, DECK)
    assert said == {"choice": {"me": "p1", "you": "p2"}[whom]}


def test_what_lies_below_does_not_speak_for_what_asks(monkeypatch) -> None:
    """Two triggers wait, neither is planned. The one that asks has no answer to choose from; the "no" of the other is none to its question."""
    top, low = Item("t2", find("Sol Ring"), True, "me", (Draw(1),), False), Item("t1", find("Emiel the Blessed"), True, "me", (), False)
    no = Action(Kind.ANSWER, Ref("t1", low.card.name), picks=(Pick("may", (), "no"),))
    monkeypatch.setattr("commander_lab.pilot.execute.unplanned.decide", lambda state, item, deck, fits: no if item is low and fits(no) else None)
    s = at("", "Island")
    assert weighed(MAY, replace(s, stack=(low, top)), DECK, 0) == {"choice": "no"}
    assert weighed(MAY, replace(s, stack=(top, low)), DECK, 0) == {"choice": "yes"}
