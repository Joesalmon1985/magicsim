"""A law of carrying out: a plan was made for the position it began in. Once an engine stands or the last piece of a win is held that was
not there then, the rest of the plan is thought over before anything more is spent. Every engine of the six decks is completed in the
middle of a plan, by each of its pieces, in different surroundings; with any other card the plan goes on as it was."""

import pytest
from test_deck_hashaton import list_of, made

from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.decks.recipe import ENGINE, WIN
from commander_lab.pilot.cards import find
from commander_lab.pilot.execute import pilot as carrying
from commander_lab.pilot.execute.pilot import Phase, Pilot, Progress
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, PASS, State, Thing, replace
from commander_lab.pilot.tactics import Aim, Plan, complete
from commander_lab.pilot.wire.prompts import Option

LISTS = {"BlueFarm": "cedh-pod-v1/bluefarm.txt", "RogSi": "cedh-six-v1/rogsi.txt", "Hashaton": "cedh-six-v1/hashaton.txt",
         "Kinnan": "cedh-pod-v1/kinnan.txt", "RogThras": "cedh-pod-v1/rogthras.txt", "Sisay": "cedh-pod-v1/sisay.txt"}
LANDS = ("Tropical Island", "Savannah", "Underground Sea", "Volcanic Island", "Tundra", "Bayou", "Plateau", "Scrubland", "Taiga")
SPENDER = "Arcane Signet"                                 # what the rest of the old plan would pay for
SURROUNDINGS = ((), ("Sol Ring", "Birds of Paradise"), ("Mystic Remora",))


def cases() -> list[tuple]:
    out = []
    for deck in DECKS:
        for r in deck.recipes if deck.name in LISTS else ():
            pieces = [next((n for n in g if n in cards(deck.name) or n in deck.commanders), g[0]) for g in r.pieces]
            out += [(deck, r.name, pieces, last) for last in pieces if r.aim == ENGINE and len(pieces) > 1 and find(last).is_permanent and not find(last).is_land
                    and not returned(r, last)]
    return out


def returned(r, last: str) -> bool:
    """One of two that return each other: the engine is ready with it in hand (test_return_each_other), so it comes to stand with something else."""
    casts = [d.cards for d in r.loop if d.how == "cast"]
    return len(casts) == 2 and casts[0] == casts[1] and last in casts[0]


def cards(deck: str) -> list[str]:
    """The list, and what the made positions need besides."""
    names = list_of(LISTS[deck])
    return [*names, *(n for n in (*LANDS, SPENDER, "Sol Ring", "Mana Vault", *(n for x in SURROUNDINGS for n in x)) if n not in names)]


@pytest.fixture(autouse=True)
def quick(monkeypatch) -> None:
    """Whether it thinks is asked here, not what comes of it."""
    monkeypatch.setattr(carrying, "plans", lambda s, d, avoid=frozenset(), *_: (Plan(Aim.HOLD, "wait", (PASS,), s),))


def after(state: State, name: str) -> tuple[list, State]:
    """This card cast and all that comes of it resolved."""
    a = next(a for a in actions(state, Wishes(only=frozenset({name}))) if a.kind is Kind.CAST)
    now, steps = apply(state, a), [a]
    while now.stack and not now.stopped:
        now = apply(now, PASS)
        steps.append(PASS)
    return steps, replace(now, stopped="", drawn=0)                      # what a card drew on the way is no matter here


def goes_on(state: State, deck, first: str) -> str:
    """A plan casts ``first`` and then the spender. ``first`` is there, as foreseen: "step" if the plan goes on, "plan" if it is thought over."""
    steps, there = after(state, first)
    rest, end = after(there, SPENDER)
    pilot = Pilot(state.me.name, cards(deck.name), deck.commanders, "a seed")
    pilot.offered = {t.id: Option(t.id, t.card.name) for t in (*there.hand, *there.me.battlefield, *there.me.command)}
    pilot.progress = Progress(Phase.ACTIVE, Plan(Aim.DEVELOP, "a good turn", (*steps, *rest), end, True), len(steps), there, complete(state, deck))
    pilot._priority(there)
    return pilot.record.kind


@pytest.mark.parametrize("around", SURROUNDINGS, ids=["alone", "with mana", "with an enchantment"])
@pytest.mark.parametrize("deck, name, pieces, last", cases(), ids=lambda x: x if isinstance(x, str) else getattr(x, "name", ""))
def test_an_engine_that_came_to_stand_is_thought_about(deck, name: str, pieces: list[str], last: str, around: tuple[str, ...]) -> None:
    held = [n for n in pieces if n != last and find(n).is_permanent]
    state = made(cards(deck.name), hand=(last, SPENDER, *(n for n in pieces if not find(n).is_permanent)), field=(*held, *LANDS, *around))
    assert name not in complete(state, deck) and name in complete(after(state, last)[1], deck)
    assert goes_on(state, deck, last) == "plan"


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_the_last_piece_of_a_win_is_thought_about(deck) -> None:
    """Found by a plan that was after something else."""
    for r in deck.recipes:
        if r.aim != WIN or deck.name not in LISTS:
            continue
        pieces = [next(n for n in g if n in cards(deck.name)) for g in r.pieces]
        for last in (n for n in pieces if n not in deck.commanders):          # a commander is always within reach
            state = made(cards(deck.name), hand=(SPENDER, *(n for n in pieces if n != last and n not in deck.commanders)), field=LANDS)
            _, end = after(state, SPENDER)
            pilot = Pilot(state.me.name, cards(deck.name), deck.commanders, "a seed")
            pilot.offered = {t.id: Option(t.id, t.card.name) for t in state.hand}
            there = replace(state, hand=(*state.hand, Thing("found", find(last))), unseen=state.unseen - {last})
            steps = after(there, SPENDER)[0]
            pilot.offered["found"] = Option("found", last)
            pilot.progress = Progress(Phase.ACTIVE, Plan(Aim.DEVELOP, "a good turn", (PASS, *steps), end, True), 1, there, complete(state, deck))
            pilot._priority(there)
            assert pilot.record.kind == "plan", (r.name, last)


@pytest.mark.parametrize("card", ["Sol Ring", "Mana Vault", "Mystic Remora"])
@pytest.mark.parametrize("deck", [d for d in DECKS if d.name in LISTS], ids=lambda d: d.name)
def test_any_other_card_leaves_the_plan_as_it_was(deck, card: str) -> None:
    if any(card in g for r in deck.recipes for g in r.pieces if len(r.pieces) == 1):
        return
    assert goes_on(made(cards(deck.name), hand=(card, SPENDER), field=LANDS), deck, card) == "step"


def test_a_win_is_carried_out_whatever_stands() -> None:
    """A plan that wins is not thought over: it holds its own engine."""
    deck = next(d for d in DECKS if d.name == "Kinnan")
    state = made(cards("Kinnan"), hand=("Basalt Monolith", SPENDER), field=("Kinnan, Bonder Prodigy", *LANDS))
    steps, there = after(state, "Basalt Monolith")
    rest, end = after(there, SPENDER)
    pilot = Pilot("Me", cards("Kinnan"), deck.commanders, "a seed")
    pilot.offered = {t.id: Option(t.id, t.card.name) for t in there.hand}
    pilot.progress = Progress(Phase.ACTIVE, Plan(Aim.WIN, "a win", (*steps, *rest), replace(end, won=True), True), len(steps), there, complete(state, deck))
    pilot._priority(there)
    assert pilot.record.kind == "step"
