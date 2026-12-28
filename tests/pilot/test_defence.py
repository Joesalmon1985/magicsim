"""A full table: answers, blocks and attacks are plans like all others. Laws, each with a near counter-example."""

from time import process_time

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import Draw, WinGame
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model import Wishes, actions, apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.rules import best_type
from commander_lab.pilot.model.state import Assault, Item, Kind, Ref, Side, State, Thing, replace
from commander_lab.pilot.strategy import choose
from commander_lab.pilot.tactics import Aim, Plan, plans
from commander_lab.pilot.tactics.defence import attacks, blocks, fought
from commander_lab.pilot.tactics.value import value
from commander_lab.pilot.weights import WEIGHTS

DECK = deck_of(("Kinnan, Bonder Prodigy",))
BIG, SMALL = "Leveler", "Birds of Paradise"                    # 10/10, and 0/1 that flies


def attacked(ours: str, by: str, life: int = 40) -> State:
    s = at("", ours, other=by).with_me(life=life)
    who = s.others[0]
    return replace(s, mine=False, step="DECLARE_BLOCKERS", combat=tuple(Assault(t.ref, s.me.name) for t in who.battlefield))


def under(card: str, hand: str, field: str = "Island|Tundra|Volcanic Island", *effects) -> State:
    """An opponent's spell, or an ability of it with these effects, on the stack."""
    s = at(hand, field, other=card if effects else "")
    return replace(s, mine=False, stack=(Item("x", find(card), False, s.others[0].name, effects, not effects),))


def picks(offered: tuple[Plan, ...]) -> set[str]:
    """What is chosen, whatever the taste."""
    return {offered[choose(offered, WEIGHTS.plan, r / 10, None)].aim.value for r in range(10)}


def able(s: State) -> frozenset[str]:
    return frozenset(t.id for t in s.me.battlefield)


# ---- blocks ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("life, always", [(10, True), (40, False)])
def test_a_deadly_attack_is_survived(life: int, always: bool) -> None:
    offered = blocks(s := attacked(SMALL, BIG, life), DECK, able(s))
    assert (picks(offered) == {Aim.BLOCK.value}) is always
    assert all(not p.after.lost for p in offered if p.aim is Aim.BLOCK)


def test_the_attacker_that_kills_is_blocked_first() -> None:
    s = attacked(SMALL, f"{BIG}|Grand Abolisher", 9)
    best = blocks(s, DECK, able(s))
    k = choose(best, WEIGHTS.plan, 0.5, None)
    assert [r.id for r in best[k].steps[0].targets] == [SMALL, f"their {BIG}"] and not best[k].after.lost


def test_nothing_is_thrown_in_front_of_what_does_no_harm() -> None:
    s = attacked("Kinnan, Bonder Prodigy", BIG, 40)
    assert blocks(s, DECK, able(s))[0].aim is Aim.HOLD
    assert choose(blocks(s, DECK, able(s)), WEIGHTS.plan, 0.0, None) == 0


# ---- attacks -----------------------------------------------------------------------------------------------------
def test_an_attack_does_not_open_us_to_a_deadly_one() -> None:
    s = at("", "Leveler", other="Leveler|Birds of Paradise").with_me(life=10)
    assert all(p.aim is not Aim.ATTACK or p.features.exposed for p in attacks(s, DECK)) and picks(attacks(s, DECK)) == {Aim.HOLD.value}
    free = at("", "Leveler", other="Birds of Paradise|Birds of Paradise").with_me(life=10)
    assert not any(p.features.exposed for p in attacks(free, DECK))


def test_the_last_opponent_at_the_end_of_their_life_is_attacked() -> None:
    s = at("", BIG)
    s = replace(s, others=(replace(s.others[0], life=10),))
    assert picks(attacks(s, DECK)) == {Aim.WIN.value}


def test_whom_the_damage_reached_is_known() -> None:
    s = at("", BIG)
    fight = (Assault(Ref(BIG), s.others[0].name),)
    assert fought(s, fight).hit == {s.others[0].name}


# ---- answers -----------------------------------------------------------------------------------------------------
def test_the_only_answer_to_a_win_is_used() -> None:
    assert picks(plans(under("Thassa's Oracle", "Pyroblast"), DECK)) == {Aim.ANSWER.value}
    assert picks(plans(under("Ponder", "Pyroblast"), DECK)) == {Aim.HOLD.value}


def test_an_ability_is_answered_by_what_reaches_abilities() -> None:
    won = under("Thassa's Oracle", "Trickbind|Pyroblast", "Island|Tundra", WinGame())
    assert [p.steps[0].source.name for p in plans(won, DECK) if p.aim is Aim.ANSWER] == ["Trickbind"]
    assert picks(plans(won, DECK)) == {Aim.ANSWER.value}
    small = under("Llanowar Elves", "Trickbind", "Island|Tundra", Draw(1))
    assert picks(plans(small, DECK)) == {Aim.HOLD.value}


# ---- what a card in play says ------------------------------------------------------------------------------------
def test_nothing_is_cast_over_split_second_and_mana_is_still_made() -> None:
    s = replace(under("Angel's Grace", "Pyroblast"), pool="R")
    assert all(p.aim is Aim.HOLD for p in plans(s, DECK)) and sources(s)


def test_the_land_names_the_type_most_of_ours_have() -> None:
    s = at("Cavern of Souls|Birds of Paradise|Thassa's Oracle|Spellseeker", "", unseen="Island|Leveler")
    s = settle(apply(s, next(a for a in actions(s, Wishes()) if a.kind is Kind.LAND)))
    land = s.thing("Cavern of Souls")
    assert land.of_type == best_type(s) == "Wizard"
    any_colour = next(x for x in sources(s) if x.only_spells)
    assert any_colour.allows(find("Thassa's Oracle")) is ("Wizard" in find("Thassa's Oracle").subtypes) and any_colour.allows(find("Spellseeker"))
    assert not any_colour.allows(find("Birds of Paradise"))


def test_an_opponent_who_is_dead_weighs_nothing() -> None:
    s = at("", BIG)
    dead = replace(s, others=(*s.others, replace(s.others[0], name="gone", life=-5000, battlefield=())))
    assert value(dead, DECK) == value(s, DECK)


def test_an_answer_thrown_away_is_not_one_spent() -> None:
    s = at("Pyroblast|Ponder", "Volcanic Island", other="Leveler")
    assert all(p.features.answers_used == 0 for p in plans(s, DECK))
    used = [p for p in plans(under("Thassa's Oracle", "Pyroblast"), DECK) if p.aim is Aim.ANSWER]
    assert [p.features.answers_used for p in used] == [1]


@pytest.mark.parametrize("army", [5, 70])
def test_an_army_of_equal_tokens_attacks_in_time(army: int) -> None:
    """Which of several equal ones attacks or is blocked is no question: seventy take no longer than a few."""
    squirrel = replace(find("Llanowar Elves"), abilities=())
    ours = (Thing("w", find("Eternal Witness")), Thing("d", find("Spellseeker")), *(Thing(f"t{k}", squirrel, token=True, power=1) for k in range(army)))
    walls = tuple(Thing(f"x{k}", find(n)) for k, n in enumerate(("Kraum, Ludevic's Opus", "Tymna the Weaver", "Esper Sentinel", "Mayhem Devil")))
    me = Side("me", 40, 0, 50, ours, id="me")
    s = State(me, (), tuple(Side(f"o{k}", life, 3, 60, walls, id=f"o{k}") for k, life in enumerate((27, 35, 12))), active="me",
              step="DECLARE_ATTACKERS", colours="GU")
    start = process_time()
    found = attacks(s, DECK)
    assert found and process_time() - start < 10
    assert army < 10 or any(len(p.steps[0].targets) // 2 >= 12 for p in found)
