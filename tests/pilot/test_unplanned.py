"""What nobody planned is answered by the position it leaves: laws, each with a near counter-example."""

from types import SimpleNamespace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import CREATURE, OPPONENT, Destroy, Draw, EntersAsCopy, LoseLife, Untap, of
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.execute.unplanned import unplanned, weighed
from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref, State, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic, parse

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
    s = at("", "Island").with_me(library_size=40)
    assert weighed(MAY, asked(s, Draw(1)), DECK, 0) == {"choice": "yes"}
    empty = s.with_me(library_size=1)
    assert weighed(MAY, asked(empty, Draw(1)), DECK, 0) == {"choice": "no"}
    assert weighed(MAY, asked(s.with_me(life=3), LoseLife(3), Draw(1)), DECK, 0) == {"choice": "no"}


def test_the_last_turns_are_not_drawn_away() -> None:
    """Two cards are left and nothing we have shows how the game ends: a card more is a turn less."""
    assert weighed(MAY, asked(at("", "Island").with_me(library_size=2), Draw(1)), DECK, 0) == {"choice": "no"}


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
    s = at("", "Island").with_me(library_size=40)
    assert weighed(MAY, replace(s, stack=(low, top)), DECK, 0) == {"choice": "no"}
    assert weighed(MAY, replace(s, stack=(top, low)), DECK, 0) == {"choice": "yes"}


PRICES = ("Pay 1 life and look at the next 5 cards?", "Pay 1 life?", "You may pay 2 life. If you do, draw a card.", "Pay 5 life or {2}?",
          "Pay 2 life instead of {U} (phyrexian cost)?", "Pay 2 life? (otherwise Watery Grave becomes tapped)", "Lose 3 life and draw a card?")


def question(text: str, *seen: str) -> Prompt:
    """The question as the engine puts it."""
    legal = SimpleNamespace(choices=[], can_pass=False, min=None, max=None, items=[], total_min=None, response_type="boolean", combat_phase=None)
    return parse(SimpleNamespace(message=text, legal=legal, action_type="GAME_ASK", step="PRECOMBAT_MAIN", observation={"looked_at": [{"name": n} for n in seen]}))


@pytest.mark.parametrize("life", [1, 2, 3, 10, 40])
@pytest.mark.parametrize("text", PRICES)
@pytest.mark.parametrize("spell", ["Lim-Dûl's Vault", "Sol Ring"])
def test_no_question_asked_again_and_again_takes_our_last_life(text: str, life: int, spell: str) -> None:
    deck = deck_of(("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    s = asked(at("Island", "Swamp", unseen="Ad Nauseam|Sol Ring|Island|Swamp|Dark Ritual|Gamble|Snap|Mox Amber|Chrome Mox|Culling the Weak"), spell=spell)
    p = question(text, "Island", "Swamp", "Snap", "Gamble", "Mox Amber")
    for _ in range(60):
        said = weighed(p, s.with_me(life=life), deck, 0) or unplanned(p, s.with_me(life=life), deck)
        if said == {"choice": "no"}:
            break
        life -= p.life
        assert p.life and life > 0
    else:
        raise AssertionError("it never ends")


def test_what_has_a_price_and_no_meaning_for_us_is_declined() -> None:
    s = at("", "Island")
    for text in ("Pay 1 life?", "Sacrifice a creature?", "Discard a card?"):
        assert unplanned(question(text), s, DECK) == {"choice": "no"}
    assert unplanned(question("Look at the top card of your library?"), s, DECK) == {"choice": "yes"}


@pytest.mark.parametrize("seen, again", [("Ad Nauseam", False), ("Island", True)])
def test_life_buys_other_cards_only_while_they_are_likely_better(seen: str, again: bool) -> None:
    deck = deck_of(("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    s = asked(at("Swamp", "Swamp|Swamp|Swamp|Island|Sol Ring", unseen="Ad Nauseam|Necropotence|Rhystic Study|Island"), spell="Lim-Dûl's Vault")
    p = question(PRICES[0], seen)
    assert unplanned(p, s, deck) == {"choice": "yes" if again else "no"}
