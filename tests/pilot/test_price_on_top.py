"""An additional cost that may be paid (bargain, kicker, gift) is a way to cast like every other: offered, legal, paid, and what it brings happens."""

import pytest
from test_proof import cards_of

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.unplanned import weighed
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.state import Action, Item, Side, State, Thing, replace
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic

DECK = {d.name: d for d in DECKS}
BESEECH, BREACH, NECRO = "Beseech the Mirror", "Underworld Breach", "Necropotence"
LANDS = ("Badlands", "Underground Sea", "Command Tower", "Volcanic Island")


def at(hand: tuple[str, ...], field: tuple[str, ...], grave: tuple[str, ...] = (), deck: str = "RogSi", theirs: tuple[str, ...] = ()) -> State:
    d = DECK[deck]

    def things(where: str, names: tuple[str, ...]) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n)) for k, n in enumerate(names))
    unseen = frozenset(cards_of(d)) - {*hand, *field, *grave} - d.commanders
    me = Side("me", 40, len(hand), len(unseen), things("b", field), things("g", grave), id="me",
              command=tuple(Thing(f"c{k}", find(n), commander=True) for k, n in enumerate(sorted(d.commanders - set(field)))))
    others = tuple(Side(f"o{k}", 40, 0, 90, things(f"o{k}", theirs if k == 0 else ()), id=f"o{k}") for k in range(3))
    return State(me, things("h", hand), others, round=4, active="me", unseen=unseen, colours="WUBRG")


def casts(s: State, name: str, *wants: str) -> list[Action]:
    return [a for a in actions(s, Wishes(wants=frozenset(wants), only=frozenset({name}))) if a.source is not None and a.source.name == name]


def in_play(s: State) -> set[str]:
    return {t.card.name for t in s.me.battlefield}


# ---- offered, legal, paid -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("found", [NECRO, BREACH, "Wheel of Fortune", "Sol Ring"])
@pytest.mark.parametrize("given", ["Lotus Petal", "Mox Opal", "Mystic Remora", "Treasure"])
def test_what_beseech_finds_is_cast_for_an_artifact_an_enchantment_or_a_token(found: str, given: str) -> None:
    s = at((BESEECH,), (*LANDS, given))
    paid = [a for a in casts(s, BESEECH, found) if a.ability == "bargained"]
    assert paid
    for a in paid:
        assert not refused(s, a) and [r.name for r in a.payment.price.sacrificed] == [given]
        after = settle(apply(s, a))
        assert given not in in_play(after)
        assert (found in in_play(after)) if find(found).is_permanent else after.fresh or after.stopped


def test_without_the_price_it_comes_to_the_hand() -> None:
    s = at((BESEECH,), (*LANDS, "Lotus Petal"))
    plain = [a for a in casts(s, BESEECH, NECRO) if not a.ability]
    assert plain and all(NECRO in {t.card.name for t in settle(apply(s, a)).hand} for a in plain)


@pytest.mark.parametrize("field", [LANDS, (*LANDS, "Rograkh, Son of Rohgahh")])
def test_with_nothing_to_give_up_the_price_is_not_offered(field: tuple[str, ...]) -> None:
    assert {a.ability for a in casts(at((BESEECH,), field), BESEECH, NECRO)} == {""}


@pytest.mark.parametrize("found", ["Ad Nauseam", "Badlands", "Force of Will"])
def test_what_is_too_dear_or_no_spell_is_not_cast(found: str) -> None:
    assert find(found).is_land or find(found).value > 4
    s = at((BESEECH,), ("Underground Sea", "Command Tower", "Volcanic Island", "Watery Grave", "Lotus Petal"))
    assert {a.ability for a in casts(s, BESEECH, found)} <= {""}


def test_what_makes_the_mana_is_not_given_up_too() -> None:
    s = at((BESEECH,), (*LANDS[:3], "Lotus Petal"))
    assert not [a for a in casts(s, BESEECH, NECRO) if a.ability]


def test_a_forged_price_is_refused() -> None:
    s = at((BESEECH,), (*LANDS, "Lotus Petal", "Rograkh, Son of Rohgahh"))
    a = next(a for a in casts(s, BESEECH, NECRO) if a.ability)
    creature = next(t.ref for t in s.me.battlefield if t.card.is_creature)
    for wrong in ((), (creature,), (*a.payment.sacrificed, creature)):
        assert refused(s, replace(a, payment=replace(a.payment, sacrificed=wrong)))


# ---- from the graveyard: both costs --------------------------------------------------------------------------------
def test_beseech_escapes_and_is_bargained() -> None:
    s = at((), (*LANDS, BREACH, "Lotus Petal"), (BESEECH, "Gitaxian Probe", "Dark Ritual", "Brain Freeze", "Mystical Tutor"))
    both = [a for a in casts(s, BESEECH, NECRO) if a.ability == "escape+bargained"]
    assert both
    for a in both:
        assert not refused(s, a) and len(a.payment.exiled) == 3 and len(a.payment.price.sacrificed) == 1
        assert NECRO in in_play(settle(apply(s, a)))


# ---- kicker and gift ------------------------------------------------------------------------------------------------
def test_mycospawn_exiles_a_land_for_its_kicker() -> None:
    s = at(("Sowing Mycospawn",), ("Taiga", "Tropical Island", "Breeding Pool", "Forest", "Ancient Tomb"), deck="RogThras", theirs=("Badlands", "Sol Ring"))
    kicked = [a for a in casts(s, "Sowing Mycospawn", "Gaea's Cradle") if a.ability == "kicked"]
    assert kicked and not refused(s, kicked[0])
    after = settle(apply(s, kicked[0]))
    assert {t.card.name for t in after.others[0].battlefield} == {"Sol Ring"} and "Gaea's Cradle" in in_play(after)
    plain = next(a for a in casts(s, "Sowing Mycospawn", "Gaea's Cradle") if not a.ability)
    assert len(settle(apply(s, plain)).others[0].battlefield) == 2


def test_mycospawn_is_not_kicked_without_a_colourless_mana() -> None:
    s = at(("Sowing Mycospawn",), ("Taiga", "Tropical Island", "Breeding Pool", "Forest", "Volcanic Island", "Birds of Paradise"), deck="RogThras", theirs=("Badlands",))
    assert {a.ability for a in casts(s, "Sowing Mycospawn", "Gaea's Cradle")} == {""}


def test_flood_maw_returns_more_than_a_creature_for_a_fish() -> None:
    s = at(("Into the Flood Maw",), ("Tropical Island",), deck="Kinnan", theirs=("Rhystic Study", "Esper Sentinel", "Badlands"))
    aims = {(a.ability, t.name) for a in casts(s, "Into the Flood Maw") for t in a.targets}
    assert aims == {("", "Esper Sentinel"), ("gift", "Esper Sentinel"), ("gift", "Rhystic Study")}
    a = next(a for a in casts(s, "Into the Flood Maw") if a.targets[0].name == "Rhystic Study")
    after = settle(apply(s, a))
    assert not refused(s, a) and "Rhystic Study" not in {t.card.name for t in after.others[0].battlefield}


def test_orims_chant_is_kicked_with_two_more_lands() -> None:
    of = {n: {a.ability for a in casts(at(("Orim's Chant",), ("Tundra", "Command Tower")[:n], deck="Hashaton"), "Orim's Chant")} for n in (1, 2)}
    assert of == {1: {""}, 2: {"", "kicked"}}


# ---- what is chosen ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("spare", ["Treasure", "Clue", "Lotus Petal"])
def test_the_least_worth_is_given_up(spare: str) -> None:
    """By what the position is worth afterwards, not by a rule: the win's piece stays."""
    s = at((BESEECH,), (*LANDS, "Rhystic Study", "Mana Vault", spare))
    best = next(p for p in plans(s, DECK["RogSi"]) if any(a.ability == "bargained" for a in p.steps))
    a = next(a for a in best.steps if a.ability == "bargained")
    assert [r.name for r in a.payment.price.sacrificed] == [spare]


def test_beseech_for_breach_wins_with_what_lies_in_the_graveyard() -> None:
    s = at((BESEECH, "Dark Ritual", "Lion's Eye Diamond"), ("Badlands", "Underground Sea", "Mox Opal"), ("Brain Freeze", "Gitaxian Probe", "Lotus Petal"))
    won = [p for p in plans(s, DECK["RogSi"]) if p.certain and p.after.won]
    assert won and any(a.ability == "bargained" for a in won[0].steps)


# ---- asked with nothing planned ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("field, wanted", [((*LANDS, "Lotus Petal"), "yes"), ((*LANDS, "Treasure"), "yes"), ((*LANDS[:3], "Sol Ring", "Mox Opal"), "yes"), (LANDS, "no")])
def test_the_question_is_answered_by_what_the_price_brings(field: tuple[str, ...], wanted: str) -> None:
    """A cast that nobody planned was never bargained, though a spent artifact buys a free card."""
    s = at((BESEECH, "Ad Nauseam"), field)
    here = replace(s, hand=s.hand[1:], stack=(Item("h0", find(BESEECH), True, "me", thing=s.hand[0], zone="hand"),))
    asked = Prompt(Ask.YES_NO, Topic.ADDED_COST, names=frozenset({BESEECH}))
    assert weighed(asked, here, DECK["RogSi"], 0) == {"choice": wanted}
