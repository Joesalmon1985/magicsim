"""A law for every win we prove: carried out as the link sends it, it is still a win.

The model pays by itself and knows its own names for what it finds. The engine knows only what is sent: a card that was found has a new
id, and a price nobody told it about it pays with what comes first. Two wins called certain were lost over the bridge by that."""

import pytest
from sent import as_sent
from test_deck_bluefarm import LINES as BLUEFARM
from test_deck_bluefarm import RECORDED, bluefarm, seat
from test_deck_hashaton import CARDS, DACK, HASHATON, LANDS, made
from test_chance import FULL
from test_deck_hashaton import DECK as HASHATON_DECK
from test_deck_hashaton import LINES as HASHATON_LINES
from test_deck_rogthras import ENGINES, FINALE, GIRL, KILL, rogthras, squirrels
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
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Action, Kind, PASS, Side, State, Thing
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
    grown = next(((Thing(a.source.id, find(a.source.name)), a.x) for a in reversed(steps) if a.kind is Kind.CAST and a.x and a.source), None)      # it may have been drawn on the way
    return after.won or bool(strike(after)) or grown is not None and bool(strike(after, growth(after, *grown)))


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
        "the Finale beside a Witness": ((FINALE, KILL.replace("Spellseeker", "Eternal Witness")), 10),
        **{n: (where, 40) for n, where in ENGINES.items()}}.items()},
    **{f"Kinnan: {' and '.join(bodies)}": kinnan(("Finale of Devastation",), (*ENGINE, *KINNAN_LANDS, *bodies))
       for bodies in (("Thrasios, Triton Hero", "Elvish Mystic"), ("Elvish Mystic", "Birds of Paradise", "Fyndhorn Elves"),
                      ("Thrasios, Triton Hero", "Birds of Paradise", "Elvish Mystic"), ("Elvish Mystic", "Fyndhorn Elves", "Delighted Halfling", "Bloom Tender"))},
    **{f"Kinnan: {n}": kinnan(hand, (*ENGINE, *KINNAN_LANDS, *more)) for n, (hand, more) in {
        "Thrasios draws the Finale": ((), ("Thrasios, Triton Hero", "Elvish Mystic")),
        "a tutor for the Finale": (("Mystical Tutor",), ("Thrasios, Triton Hero", "Elvish Mystic", "Birds of Paradise"))}.items()},
    **{f"RogSi: {n}": (rogsi(*where), ROGSI) for n, where in {
        "Consultation, Oracle": ("Thassa's Oracle|Demonic Consultation", "Underground Sea|Volcanic Island|Badlands|Watery Grave"),
        "Pact, Oracle": ("Thassa's Oracle|Tainted Pact", "Underground Sea|Volcanic Island|Badlands|Watery Grave"),
        "Breach, Diamond, Freeze": ("Underworld Breach|Lion's Eye Diamond|Brain Freeze", "Volcanic Island|Badlands", "Dark Ritual|Gamble|Snap|Daze"),
        "Pact, then Consultation": ("|".join(FULL["Pact, then Consultation"][0]), "|".join(FULL["Pact, then Consultation"][1])),
        "a tutor for Consultation": ("Thassa's Oracle|Demonic Tutor", "Underground Sea|Volcanic Island|Badlands|Watery Grave|Sol Ring|Lotus Petal"),
        "a tutor for the Oracle": ("Demonic Consultation|Vampiric Tutor|Gitaxian Probe", "Underground Sea|Volcanic Island|Badlands|Watery Grave|City of Brass"),
        "Breach, a tutor for the Diamond": ("Underworld Breach|Demonic Tutor|Brain Freeze", "Volcanic Island|Badlands|Sol Ring|Watery Grave|City of Brass", "Dark Ritual|Gamble|Snap|Daze|Gitaxian Probe")}.items()},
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


def test_the_trigger_of_a_creature_that_was_fetched_is_answered_as_planned() -> None:
    """r24:gf-seen-16:3:339: Finale for Pia, who discards and finds Cryptolith Rite. Her "you may" was answered with no."""
    state, found = finale_for_pia()
    as_sent(state, (next(a for a in found if a.pick("discard").refs[0].name == "Snap"), PASS, PASS))


def test_a_spell_is_not_discarded_for_its_own_creature() -> None:
    state, found = finale_for_pia()
    for a in found:
        after = apply(apply(apply(state, a), PASS), PASS)
        assert len(after.hand) == 1 or after.stopped, str(a)                    # Snap for Cryptolith Rite, not both


def finale_for_pia() -> tuple[State, list[Action]]:
    state = seat("rogthras", f"{FINALE}|Snap", "Forest|Taiga|Tropical Island|Breeding Pool|Gaea's Cradle|Elvish Mystic|Volcanic Island")
    wanted = Wishes(wants=frozenset({"Pia, Aether Ascetic", "Cryptolith Rite"}), only=frozenset({FINALE}))
    return state, [a for a in actions(state, wanted) if (k := a.pick("may", "Pia, Aether Ascetic")) and k.word == "yes" and a.pick("discard")]


def test_prices_are_among_them() -> None:
    state = made(CARDS, hand=(DACK,), field=(HASHATON, "The Underworld Cookbook", *LANDS[:3]))
    plan = next(p for p in plans(state, HASHATON_DECK) if p.certain and p.after.won)
    assert as_sent(state, plan.steps)[1] == 1


@pytest.mark.parametrize("whom", ["o1", "o2"])
def test_what_a_mana_ability_sets_off_is_aimed_as_planned(whom: str) -> None:
    """Lion's Eye Diamond given up for mana, and Mayhem Devil that hurts whom the plan says, not whom a guess would."""
    others = tuple(Side(o, 40, 0, 60, id=o) for o in ("o1", "o2"))
    state = State(Side("me", 40, 0, 60, (Thing("d", find("Mayhem Devil")), Thing("l", find("Lion's Eye Diamond"))), id="me"), (), others, round=5, active="me", step="PRECOMBAT_MAIN")
    a = next(a for a in actions(state) if a.kind is Kind.MANA and (t := a.pick("target")) is not None and t.refs[0].id == whom)
    after, _ = as_sent(state, (a, PASS))
    assert {o.name: o.life for o in after.others} == {"o1": 40, "o2": 40} | {whom: 39}
