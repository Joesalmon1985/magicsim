"""The model: what plays cost, whether they are allowed, and what they lead to. One worked example for each effect used."""

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import ANY, AtLeast, Count, Filter, OPPONENT, Value
from commander_lab.pilot.execute.send import entries
from commander_lab.pilot.model import Wishes, actions, apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.pay import pay, payments
from commander_lab.pilot.model.rules import ability_cost, amount, holds, matches, spell_cost
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace


def at(hand: str = "", field: str = "", grave: str = "", command: str = "", unseen: str = "Island|Ponder", other: str = "", pool: str = "",
       **more) -> State:
    """Cards by name, separated by "|"; "*" behind a name: tapped. Ids are their names."""
    def zone(text: str, whose: str = "") -> tuple[Thing, ...]:
        return tuple(Thing(whose + n.strip("*"), find(n.strip("*")), tapped=n.endswith("*")) for n in text.split("|") if n)
    me = Side("me", 40, battlefield=zone(field), graveyard=zone(grave), library_size=len(unseen.split("|")),
              command=tuple(replace(t, commander=True) for t in zone(command)), id="me")
    return State(me, zone(hand), (Side("you", 40, 5, 90, zone(other, "their "), id="you"),), pool=pool, active="me", colours="UBR",
                 unseen=frozenset(unseen.split("|")), **more)


def plays(state: State, name: str, *wants: str) -> list:
    return [a for a in actions(state, Wishes(wants=frozenset(wants))) if a.source and a.source.name == name]


def do(state: State, name: str, *wants: str) -> State:
    """The first play of this card, resolved."""
    return settle(apply(state, plays(state, name, *wants)[0]))


def names(zone) -> list[str]:
    return sorted(t.card.name for t in zone)


# ---- effects -----------------------------------------------------------------------------------------------------
def test_a_ritual() -> None:
    s = do(at("Dark Ritual", "Swamp"), "Dark Ritual")
    assert s.pool == "BBB" and names(s.me.graveyard) == ["Dark Ritual"] and s.me.battlefield[0].tapped and s.casts == 1


def test_a_search_goes_to_hand_and_out_of_the_library() -> None:
    s = do(at("Demonic Tutor", pool="BB"), "Demonic Tutor", "Ponder")
    assert names(s.hand) == ["Ponder"] and s.unseen == {"Island"} and s.me.library_size == 1


def test_a_search_to_the_top_is_drawn_next() -> None:
    s = do(at("Vampiric Tutor", pool="B"), "Vampiric Tutor", "Ponder")
    assert s.top == ("Ponder",) and s.me.life == 38 and s.me.library_size == 2


def test_a_sacrificed_commander_goes_home() -> None:
    s = at("Diabolic Intent", "Rograkh, Son of Rohgahh", pool="BB")
    s = s.with_me(battlefield=tuple(replace(t, commander=True) for t in s.me.battlefield))
    s = do(s, "Diabolic Intent", "Ponder")
    assert names(s.me.command) == ["Rograkh, Son of Rohgahh"] and names(s.hand) == ["Ponder"]


def test_the_diamond_takes_the_hand() -> None:
    s = at("Ponder", "Lion's Eye Diamond")
    a = next(a for a in plays(s, "Lion's Eye Diamond") if a.picks[0].word == "U")
    s = apply(s, a)
    assert s.pool == "UUU" and not s.hand and names(s.me.graveyard) == ["Lion's Eye Diamond", "Ponder"]


def test_storm_copies_and_unknown_cards() -> None:
    s = at("Brain Freeze", pool="UU", unseen="|".join(f"Card {k}" for k in range(20)), casts=2, table_casts=2)
    s = settle(apply(s, next(a for a in plays(s, "Brain Freeze") if a.targets[0].name == "me")))
    assert s.milled == 9 and s.me.library_size == 11 and names(s.me.graveyard) == ["Brain Freeze"]


def test_the_library_emptied_shows_every_card() -> None:
    s = do(at("Demonic Consultation", pool="B"), "Demonic Consultation")
    assert s.me.library_size == 0 and not s.unseen


def test_the_oracle_wins_with_no_library() -> None:
    s = replace(at("Thassa's Oracle", pool="UU", unseen="Ponder"), unseen=frozenset()).with_me(library_size=0)
    assert do(s, "Thassa's Oracle").won


def test_a_draw_ends_what_can_be_known() -> None:
    s = do(at("Ad Nauseam", pool="BBCCC"), "Ad Nauseam")
    assert s.stopped and s.fresh > 0


# ---- payment -----------------------------------------------------------------------------------------------------
def test_generic_costs_leave_the_colours() -> None:
    s = at("Diabolic Intent", "Blood Crypt|Ancient Tomb|Rograkh, Son of Rohgahh")
    a = plays(s, "Diabolic Intent", "Ponder")[0]
    assert {step.source.name for step in a.payment.steps if hasattr(step, "source")} == {"Blood Crypt", "Ancient Tomb"}


def test_the_reserve_decides_between_equal_payments() -> None:
    s = at("", "Underground Sea|Badlands")
    red = find("Pyroblast").cost
    p = pay(s, find("Dark Ritual").cost, (red,))
    assert [step.source.name for step in p.steps if hasattr(step, "source")] == ["Underground Sea"]


def test_a_filter_names_what_feeds_it() -> None:
    s = at("", "Simic Signet|Sol Ring")
    p = pay(s, find("Mana Drain").cost)
    assert p is None                                                      # G and U: one blue only
    p = pay(replace(s, pool="U"), find("Mana Drain").cost)
    assert entries(p)[0] == "BLUE" and entries(p)[1:3] == ("Simic Signet", "Sol Ring")


def test_the_extra_mana_of_kinnan() -> None:
    s = at("", "Kinnan, Bonder Prodigy|Basalt Monolith")
    assert max(len(a.payment.steps[0].makes) for a in plays(s, "Basalt Monolith")) == 4
    assert settle(apply(s, plays(s, "Basalt Monolith")[0])).pool == "C"


def test_mana_only_for_abilities_of_creatures() -> None:
    s = at("Birds of Paradise", "Shang-Chi, Master of Kung Fu")
    assert not payments(s, find("Birds of Paradise").cost, spell=find("Birds of Paradise"))
    assert payments(s, find("Birds of Paradise").cost, ability_of=find("Birds of Paradise"))
    assert not payments(s, find("Birds of Paradise").cost, ability_of=find("Sol Ring"))


# ---- locks, taxes, conditions ------------------------------------------------------------------------------------
def test_locks() -> None:
    assert plays(at("Ponder", pool="U"), "Ponder")
    assert not plays(at("Ponder", pool="U", other="Rule of Law", casts=1), "Ponder")
    assert not plays(at("", grave="Lion's Eye Diamond|Island|Swamp|Badlands", field="Underworld Breach", other="Drannith Magistrate"), "Lion's Eye Diamond")


def test_the_commander_tax() -> None:
    name = "Rograkh, Son of Rohgahh"
    s = at(command=name, commander_casts=((name, 1),))
    assert spell_cost(s, s.me.command[0]).value == 2


def test_a_reduction_raises_nothing() -> None:
    """A minimum of one belongs to the reduction: what costs {0} stays free."""
    s = at("", "Training Grounds|Memnite")
    free = replace(find("Kinnan, Bonder Prodigy").abilities[-1], cost="")
    assert ability_cost(s, s.me.battlefield[1], free).value == 0


def test_a_card_is_not_its_own_target() -> None:
    card = find("Demonic Tutor")
    assert not matches(Filter(other=True), card, asker=card) and matches(Filter(other=True), find("Ponder"), asker=card)


def test_devoid_cards_have_no_colour() -> None:
    assert not find("Prophet of Distortion").colours


def test_which_spells_were_cast_is_known() -> None:
    blue = AtLeast(Count(Filter(colours="UB"), zone="cast this turn", whose=OPPONENT), 1)
    assert not holds(at(other_casts=(find("Llanowar Elves"),)), blue)
    assert holds(at(other_casts=(find("Llanowar Elves"), find("Brain Freeze"))), blue)
    assert holds(at(other_casts=(find("Llanowar Elves"),)), AtLeast(Count(ANY, zone="cast this turn", whose=OPPONENT), 1))


def test_reanimation_costs_the_life_of_its_target() -> None:
    s = at("Reanimate", grave="Orcish Bowmasters|Griselbrand", pool="B")
    a = next(a for a in plays(s, "Reanimate") if a.targets[0].name == "Griselbrand")
    s = settle(apply(s, a))
    assert s.me.life == 40 - find("Griselbrand").value and names(s.me.battlefield) == ["Griselbrand"]


def test_the_power_of_a_target_is_not_the_power_of_the_asker() -> None:
    target = replace(Thing("t", find("Llanowar Elves")), power=7)
    assert amount(at(), Value("power", of="target"), me=Thing("me", find("Kinnan, Bonder Prodigy")), aim=target) == 7


def test_transmute_finds_the_same_value() -> None:
    s = at("Drift of Phantasms", unseen="Ponder|Rhystic Study", pool="CUU")
    found = [a for a in plays(s, "Drift of Phantasms", "Ponder", "Rhystic Study") if a.kind is Kind.ACTIVATE]
    assert [a.picks[0].refs[0].name for a in found] == ["Rhystic Study"]
    s = settle(apply(s, found[0]))
    assert names(s.hand) == ["Rhystic Study"] and names(s.me.graveyard) == ["Drift of Phantasms"]


@pytest.mark.parametrize("known, escapes", [("Island|Swamp|Badlands", True), ("Island|Swamp", False)])
def test_escape_needs_three_others(known: str, escapes: bool) -> None:
    s = at("", "Underworld Breach", grave="Lotus Petal|" + known)
    assert bool(plays(s, "Lotus Petal")) is escapes


def test_escape_may_take_cards_not_seen_yet() -> None:
    s = at("", "Underworld Breach", grave="Lotus Petal", milled=3)
    assert do(s, "Lotus Petal").milled == 0
