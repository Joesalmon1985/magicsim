"""A law for every win we prove: carried out as the link sends it, it is still a win.

The model pays by itself and knows its own names for what it finds. The engine knows only what is sent: a card that was found has a new
id, and a price nobody told it about it pays with what comes first. Two wins called certain were lost over the bridge by that."""

import pytest
from sent import as_sent
from test_deck_bluefarm import LINES as BLUEFARM
from test_deck_bluefarm import RECORDED, bluefarm, seat
from test_deck_hashaton import CARDS, DACK, HASHATON, LANDS, made
from test_deck_hashaton import DECK as HASHATON_DECK
from test_deck_hashaton import LINES as HASHATON_LINES
from test_deck_rogthras import FINALE, GIRL, KILL, rogthras, squirrels
from test_deck_rogthras import LANDS as THRAS_LANDS
from test_deck_sisay import CARDS as SISAY_CARDS
from test_deck_sisay import DECK as SISAY_DECK
from test_deck_sisay import LINES as SISAY
from test_proof import cards_of, position
from test_riches import ENGINE
from test_riches import LANDS as KINNAN_LANDS
from test_riches import position as kinnan

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS, Deck
from commander_lab.pilot.model.state import Action, Kind, Side, State, Thing
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.combat import growth, strike


ROGSI = next(d for d in DECKS if d.name == "RogSi")


def rogsi(hand: str, field: str, grave: str = "") -> State:
    """Our main phase with these cards; the library holds the rest of the list."""
    held, board, buried = (tuple(Thing(f"{where}{k}", find(n)) for k, n in enumerate(filter(None, text.split("|"))))
                           for where, text in (("h", hand), ("b", field), ("g", grave)))
    names = {t.card.name for t in (*held, *board, *buried)}
    assert names <= set(cards_of(ROGSI)), names - set(cards_of(ROGSI))
    unseen = frozenset(cards_of(ROGSI)) - names - ROGSI.commanders
    boss = tuple(Thing(f"c{k}", find(n), commander=True) for k, n in enumerate(sorted(ROGSI.commanders)))
    me = Side("me", 40, len(held), len(unseen), board, buried, command=boss, id="me")
    return State(me, held, tuple(Side(f"o{k}", 40, 0, 90, id=f"o{k}") for k in range(3)), round=4, active="me", unseen=unseen, colours="UBR")


def won(start: State, steps: tuple[Action, ...], after: State) -> bool:
    """At once, or by the attack that follows, with what the last spell lets the creatures grow."""
    grown = next(((start.thing(a.source.id), a.x) for a in reversed(steps) if a.kind is Kind.CAST and a.x and a.source), None)
    return after.won or bool(strike(after)) or grown is not None and grown[0] is not None and bool(strike(after, growth(after, *grown)))


FOUND_THEN_DISCARDED = {                                 # the card that is fetched is the one the trigger speaks of
    f"{tutor}, then the {outlet}": dict(hand=(tutor,), field=(HASHATON, outlet, *LANDS, "Sol Ring", "Ancient Tomb"))
    for tutor in ("Demonic Tutor", "Grim Tutor", "Wishclaw Talisman") for outlet in ("Lion's Eye Diamond", "The Underworld Cookbook")}
SPARE = {                                                # more lands than the price needs, and the rest of them needed afterwards
    f"{line}, and {spare}": dict(where, field=(*where["field"], spare))
    for line, (_, where) in HASHATON_LINES.items() for spare in ("Tolaria West", "Command Tower") if spare not in str(where)}
CASES = {
    **{f"Hashaton: {n}": (made(CARDS, **where), HASHATON_DECK)
       for n, where in {**{n: w for n, (_, w) in HASHATON_LINES.items()}, **FOUND_THEN_DISCARDED, **SPARE}.items()},
    **{f"Blue Farm: {n}": (seat("bluefarm", *where, **more), bluefarm.DECK) for n, (where, more) in {**BLUEFARM, **RECORDED}.items()},
    **{f"Sisay: {n}": (made(SISAY_CARDS, **where), SISAY_DECK) for n, where in SISAY.items()},
    **{f"RogThras: {n}": (seat("rogthras", *where, theirs=theirs), rogthras.DECK) for n, (where, theirs) in {
        "an army with haste": (("", f"{GIRL}|Samut, Hazoret's Champion|{squirrels(24, '~')}"), 8),
        "the Finale": ((FINALE, KILL), 10),
        "Squirrels with haste": (("", f"{GIRL}|Enduring Vitality|Samut, Hazoret's Champion|{THRAS_LANDS}|{squirrels(4)}"), 40),
        "the Finale beside a Witness": ((FINALE, KILL.replace("Spellseeker", "Eternal Witness")), 10)}.items()},
    **{f"Kinnan: {' and '.join(bodies)}": kinnan(("Finale of Devastation",), (*ENGINE, *KINNAN_LANDS, *bodies))
       for bodies in (("Thrasios, Triton Hero", "Elvish Mystic"), ("Elvish Mystic", "Birds of Paradise", "Fyndhorn Elves"))},
    **{f"RogSi: {n}": (rogsi(*where), ROGSI) for n, where in {
        "Consultation, Oracle": ("Thassa's Oracle|Demonic Consultation", "Underground Sea|Volcanic Island|Badlands|Watery Grave"),
        "Pact, Oracle": ("Thassa's Oracle|Tainted Pact", "Underground Sea|Volcanic Island|Badlands|Watery Grave"),
        "Breach, Diamond, Freeze": ("Underworld Breach|Lion's Eye Diamond|Brain Freeze", "Volcanic Island|Badlands", "Dark Ritual|Gamble|Snap|Daze")}.items()},
}


@pytest.mark.parametrize("case", CASES)
def test_a_proven_win_is_won_as_it_is_sent(case: str) -> None:
    state, deck = CASES[case]
    found = [p for p in plans(state, deck) if p.certain and p.after.won]
    assert found
    for p in found:
        after, _ = as_sent(state, p.steps)
        assert won(state, p.steps, after), (p.name, after.stopped)


@pytest.mark.parametrize("seed", range(104, 110))
@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_and_what_is_proved_from_mixed_hands(deck: Deck, seed: int) -> None:
    """Positions nobody thought of, some with a lock and creatures that came this turn. Many hold no win."""
    state = position(deck, seed)
    for p in plans(state, deck):
        if p.certain and p.after.won:
            after, _ = as_sent(state, p.steps)
            assert won(state, p.steps, after), p.name


def test_prices_are_among_them() -> None:
    state = made(CARDS, hand=(DACK,), field=(HASHATON, "The Underworld Cookbook", *LANDS[:3]))
    plan = next(p for p in plans(state, HASHATON_DECK) if p.certain and p.after.won)
    assert as_sent(state, plan.steps)[1] == 1
