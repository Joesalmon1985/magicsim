"""Lines of commanders: each read as it is written, a near sentence not, and what the model then does."""

from __future__ import annotations

import pytest
from test_model import at, names, plays
from test_read_more import line, unread, words

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards import words_more as w
from commander_lab.pilot.cards.nouns import things
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.rules import holds, power, spell_cost, ways
from commander_lab.pilot.model.state import Thing, replace
from commander_lab.pilot.tactics.combat import strike

# name of the card, a word it must now have
ON_A_CARD = [
    ("Arcades, the Strategist", w.ToughnessInCombat), ("Arcades, the Strategist", w.DefendersAttack), ("Felothar the Steadfast", w.DefendersAttack),
    ("Doran, the Siege Tower", w.ToughnessInCombat), ("Animar, Soul of Elements", w.CheaperByCounters), ("Zimone, Infinite Analyst", w.CheaperByCounters),
    ("Zimone, Infinite Analyst", w.FirstOf), ("The Ur-Dragon", w.FromCommandToo), ("Edgar Markov", w.EminenceTrigger), ("Tuvasa the Sunlit", w.FirstOf),
    ("Vial Smasher the Fierce", w.DamageOne), ("Giada, Font of Hope", w.ComesWith), ("Renata, Called to the Hunt", w.ComesWith),
    ("Tayam, Luminous Enigma", w.ComesWith), ("Pir, Imaginative Rascal", w.OneMoreCounter), ("Prismari, the Inspiration", w.GivesStorm),
    ("Karador, Ghost Chieftain", w.OnceEachTurn), ("Kess, Dissident Mage", w.OnceEachTurn), ("Gisa and Geralf", w.OnceEachTurn),
    ("Muldrotha, the Gravetide", w.SomeLandsFromGraveyard), ("Hazezon, Shaper of Sand", w.SomeLandsFromGraveyard), ("Omnath, Locus of Creation", w.NthThisTurn),
    ("Tifa Lockhart", w.DoubleOwnPower), ("Light-Paws, Emperor's Voice", w.SearchToSelf), ("Isshin, Two Heavens as One", v.ExtraTrigger),
]


@pytest.mark.parametrize("name, kind", ON_A_CARD)
def test_read_on_the_commander(name: str, kind: type) -> None:
    card = find(name)
    said = [*words(name), *(t.condition for t in card.triggers)]
    assert any(isinstance(x, kind) for x in said)


@pytest.mark.parametrize("name", [
    "Wilhelt, the Rotcleaver", "Meren of Clan Nel Toth", "Crystal, Inhuman Princess", "Ovika, Enigma Goliath", "Prossh, Skyraider of Kher", "Helga, Skittish Seer",
    "Y'shtola, Night's Blessed", "Trostani, Selesnya's Voice", "Miirym, Sentinel Wyrm", "Riku of Two Reflections", "Liesa, Shroud of Dusk", "The Necrobloom",
    "Doctor Doom, King of Latveria", "Kozilek, the Great Distortion", "Reyhan, Last of the Abzan", "Flubs, the Fool", "Baral, Chief of Compliance",
    "Atraxa, Grand Unifier", "Anti-Venom, Horrifying Healer", "Wernog, Rider's Chaplain", "Rocco, Cabaretti Caterer", "Brigid, Clachan's Heart"])
def test_the_commander_sets_something_off(name: str) -> None:
    assert find(name).triggers


@pytest.mark.parametrize("text", [
    "Each creature you control with flying assigns combat damage equal to its toughness rather than its power.",
    "Creatures your opponents control can attack as though they didn't have defender.",
    "Creature spells you cast cost {1} less to cast for each +1/+1 counter on creatures you control.",
    "The second spell you cast with {X} in its mana cost each turn costs {1} less to cast for each +1/+1 counter on {this}.",
    "Each other Angel your opponents control enters with an additional +1/+1 counter on it.",
    "Once during each of your turns, you may cast a creature spell from an opponent's graveyard.",
    "Whenever you cast another Vampire spell, if {this} is in your graveyard, create a 1/1 black Vampire creature token.",
    "Whenever you cast your third spell each turn, draw a card.",
    "Whenever a player casts a spell, that player draws a card.",
    "When you cast this spell, if you have two or fewer cards in hand, draw cards equal to the difference.",
    "Whenever a land an opponent controls enters, double {this}'s power until end of turn.",
    "Whenever another creature an opponent controls enters, you gain life equal to that creature's toughness.",
    "Land cards in your graveyard have dredge 2.",
])
def test_the_near_sentence_is_not_read(text: str) -> None:
    assert unread(text)


def test_a_noun_with_defender_and_no_other_keyword() -> None:
    assert things("creature you control with defender").keyword == "defender"
    assert things("artifact, enchantment, or creature with defender") is None


def test_the_condition_follows_a_copying_trigger() -> None:
    got = line("Whenever you cast your first instant or sorcery spell each turn, copy that spell. You may choose new targets for the copy.")
    assert isinstance(got["triggers"][0].condition, w.FirstOf)


# ---- the model ---------------------------------------------------------------------------------------------------
def test_a_defender_enters_and_we_draw() -> None:
    s = at("Wall of Omens", "Arcades, the Strategist", pool="WC")
    s = settle(apply(s, plays(s, "Wall of Omens")[0]))
    assert s.held == 2                                                          # the wall draws one, and Arcades another


def test_defenders_strike_with_their_toughness() -> None:
    s = at("", "Arcades, the Strategist|Wall of Omens")
    s = replace(s, others=(replace(s.others[0], life=4),))
    assert strike(s)
    assert not strike(s.with_me(battlefield=tuple(t for t in s.me.battlefield if t.card.name == "Wall of Omens")))


def test_the_first_enchantment_only() -> None:
    first = w.FirstOf(v.of(v.ENCHANTMENT))
    aura, rock = find("Rhystic Study"), find("Sol Ring")
    s = at("")
    assert holds(replace(s, casts=2, our_casts=(rock, aura)), first)
    assert not holds(replace(s, casts=2, our_casts=(aura, aura)), first)
    assert not holds(replace(s, casts=2, our_casts=(aura,)), first)            # one of our casts we did not see
    assert not holds(replace(s, casts=2, our_casts=(aura, rock)), first)       # this one is no enchantment


def test_counters_make_creatures_cheaper() -> None:
    s = at("Wall of Omens", "Animar, Soul of Elements")
    assert spell_cost(s, s.hand[0]).value == 2
    s = s.with_me(battlefield=(replace(s.me.battlefield[0], counters=(("+1/+1", 3),)),))
    assert spell_cost(s, s.hand[0]).value == 1                                  # the white mana stays


def test_the_dragon_in_the_command_zone_helps_the_others_only() -> None:
    s = at("Utvara Hellkite", command="The Ur-Dragon")
    assert spell_cost(s, s.hand[0]).value == find("Utvara Hellkite").value - 1
    assert spell_cost(s, s.me.command[0]).value == find("The Ur-Dragon").value


def test_a_vampire_cast_makes_another_from_the_command_zone() -> None:
    s = at("Vampire Nighthawk", command="Edgar Markov", pool="BBC")
    s = settle(apply(s, plays(s, "Vampire Nighthawk")[0]))
    assert sorted(names(s.me.battlefield)) == ["Vampire", "Vampire Nighthawk"]


def test_one_creature_a_turn_out_of_the_graveyard() -> None:
    s = at("", "Karador, Ghost Chieftain", grave="Birds of Paradise|Llanowar Elves", pool="GG")
    s = settle(apply(s, plays(s, "Birds of Paradise")[0]))
    assert "Birds of Paradise" in names(s.me.battlefield) and not ways(s, s.thing("Llanowar Elves"))
    assert ways(replace(s, used=()), s.thing("Llanowar Elves"))


def test_new_creatures_come_with_a_counter_more() -> None:
    s = at("Llanowar Elves", "Renata, Called to the Hunt", pool="G")
    s = settle(apply(s, plays(s, "Llanowar Elves")[0]))
    elf = next(t for t in s.me.battlefield if t.card.name == "Llanowar Elves")
    assert elf.counter("+1/+1") == 1 and power(s, elf) == 2


def test_other_outlaws_do_not_speak_of_the_speaker() -> None:
    s = at("", "Vihaan, Goldwaker")
    s = s.with_me(battlefield=(replace(s.me.battlefield[0], sick=True),))
    from commander_lab.pilot.model.rules import hasty
    assert not hasty(s, s.me.battlefield[0])


def test_spent_mana_counts_the_kobolds() -> None:
    name = "Prossh, Skyraider of Kher"
    s = at("", command=name, pool="BRGCCC")
    s = settle(apply(s, plays(s, name)[0]))
    assert names(s.me.battlefield).count("Kobolds of Kher Keep") == 6


def test_the_first_spell_burns() -> None:
    s = at("Sol Ring", "Vial Smasher the Fierce", pool="C")
    s = settle(apply(s, plays(s, "Sol Ring")[0]))
    assert s.others[0].life == 39
    t = at("Sol Ring", "Vial Smasher the Fierce", pool="C", casts=1)
    assert settle(apply(t, plays(t, "Sol Ring")[0])).others[0].life == 40


def test_an_aura_brings_another_and_none_is_no_stop() -> None:
    unseen = "Island|Ponder|Rancor"
    s = at("Ethereal Armor", "Light-Paws, Emperor's Voice", pool="WW", unseen=unseen)
    s_out = settle(apply(s, next(a for a in plays(s, "Ethereal Armor") if a.pick("search"))))
    assert sorted(names(s_out.me.battlefield)) == ["Ethereal Armor", "Light-Paws, Emperor's Voice", "Rancor"]
    none = at("Ethereal Armor", "Light-Paws, Emperor's Voice", pool="WW", unseen="Island|Ponder")
    assert not settle(apply(none, plays(none, "Ethereal Armor")[0])).stopped


def test_pir_and_renata_add_up() -> None:
    s = at("Llanowar Elves", "Pir, Imaginative Rascal|Renata, Called to the Hunt", pool="G")
    s = settle(apply(s, plays(s, "Llanowar Elves")[0]))
    assert next(t for t in s.me.battlefield if t.card.name == "Llanowar Elves").counter("+1/+1") == 2


def test_a_desert_comes_back_and_an_island_does_not() -> None:
    s = at("", "Hazezon, Shaper of Sand", grave="Desert of the Indomitable|Island")
    assert plays(s, "Desert of the Indomitable") and not plays(s, "Island")


def test_the_landfall_gains_life_once() -> None:
    s = at("Island", "Omnath, Locus of Creation")
    assert settle(apply(s, plays(s, "Island")[0])).me.life == 44


def test_the_storm_is_given() -> None:
    s = at("Dark Ritual", "Prismari, the Inspiration", pool="B", casts=1, table_casts=1)
    assert len(settle(apply(s, plays(s, "Dark Ritual")[0])).pool) == 6


@pytest.mark.parametrize("field, n", [("Ashaya, Soul of the Wild|Tatyova, Benthic Druid", 1), ("Tatyova, Benthic Druid", 0)])
def test_a_creature_that_is_a_land_too_enters_as_one(field: str, n: int) -> None:
    state = at(field="Forest|" + field, hand="Llanowar Elves")
    state = apply(state, plays(state, "Llanowar Elves")[0])
    assert state.me.life == 40 and len(state.stack) == 1
    after = settle(state)
    assert after.me.life == 40 + n and not any(t.card.is_land for t in after.me.battlefield if t.card.name == "Llanowar Elves")


def test_a_named_token_has_its_name() -> None:
    made = [e.token.split("|")[1] for t in find("Prossh, Skyraider of Kher").triggers for e in t.effects if isinstance(e, v.MakeToken)]
    assert made == ["Kobolds of Kher Keep"]


def test_mana_of_a_trigger_is_of_one_of_our_colours() -> None:
    """Nobody chose it beforehand: the model takes what we would answer, not the first of the five."""
    state = replace(at(field="Lotus Cobra", hand="Forest"), colours="GU")
    assert set(settle(apply(state, plays(state, "Forest")[0])).pool) <= set("GU")


@pytest.mark.parametrize("n, there", [(1, False), (2, True)])
def test_who_takes_its_last_counter_dies(n: int, there: bool) -> None:
    state = at(field="Walking Ballista")
    state = state.with_me(battlefield=tuple(replace(t, counters=(("+1/+1", n),)) for t in state.me.battlefield))
    shot = next(a for a in plays(state, "Walking Ballista") if "remove" in a.ability.lower() or not a.payment.steps)
    after = apply(state, shot)
    assert any(t.card.name == "Walking Ballista" for t in after.me.battlefield) is there


@pytest.mark.parametrize("field, theirs, tapped", [("Crypt Ghast|Swamp|Island", 39, 1), ("Crypt Ghast|Swamp*", 40, 1)])
def test_extort_is_foreseen_and_paid_if_it_can_be(field: str, theirs: int, tapped: int) -> None:
    state = at(field=field, hand="Ornithopter")
    casts = [apply(state, a) for a in plays(state, "Ornithopter")]
    assert all([i.card.name for i in c.stack] == ["Crypt Ghast", "Ornithopter"] for c in casts)
    best = min((settle(c) for c in casts), key=lambda s: s.others[0].life)
    assert best.others[0].life == theirs and best.me.life == 80 - theirs
    assert sum(t.tapped for t in best.me.battlefield) == tapped


@pytest.mark.parametrize("where", ["field", "other"])
def test_cheaper_for_everyone_is_cheaper_for_us_whoever_has_it(where: str) -> None:
    helm = {"field": "Helm of Awakening|Plains", "other": ""} if where == "field" else {"field": "Plains", "other": "Helm of Awakening"}
    state = at(hand="Drannith Magistrate", **helm)
    assert [len(a.payment.steps) > 0 for a in plays(state, "Drannith Magistrate")][:1] == [True]
    assert not plays(at(hand="Drannith Magistrate", field="Plains"), "Drannith Magistrate")


@pytest.mark.parametrize("field, can", [("Heritage Druid|Llanowar Elves|Fyndhorn Elves", True), ("Heritage Druid|Llanowar Elves", False),
                                        ("Heritage Druid|Llanowar Elves*|Fyndhorn Elves", False)])
def test_three_elves_are_tapped_for_three_mana(field: str, can: bool) -> None:
    """All three, itself among them if need be; it was once paid for with one."""
    state = at(field=field, hand="Ponder")
    ways = [apply(state, a) for a in plays(state, "Heritage Druid")]
    assert bool(ways) is can
    assert all(s.pool == "GGG" and all(t.tapped for t in s.me.battlefield) for s in ways)
