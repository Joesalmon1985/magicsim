"""What holds while a card is there, and a few spells that ask something of the whole board: each wording with a near sentence that must
not be read that way, and what the model does with it."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.phrases import effects, read
from commander_lab.pilot.cards.words_standing import NoCreatureWhile, While
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.effects import resolve
from commander_lab.pilot.model.making import grow
from commander_lab.pilot.model.read import levelled
from commander_lab.pilot.model.rules import ability_cost, hasty, matches, power, spell_cost
from commander_lab.pilot.model.scene import Scene
from commander_lab.pilot.model.standing import dormant
from commander_lab.pilot.model.state import Action, Item, Kind, Side, State, Thing, replace


def parts(text: str) -> dict[str, list] | None:
    got: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return got if read(text, got, False) else None


def unread(text: str) -> bool:
    got = parts(text)
    return got is None or any(isinstance(s, v.Unsaid) and not s.trifle for s in got["static"])


PAIRS = [
    ("If one or more +1/+1 counters would be put on a creature you control, that many plus one +1/+1 counters are put on it instead.",
     "If one or more +1/+1 counters would be put on a creature an opponent controls, that many plus one +1/+1 counters are put on it instead."),
    ("If one or more +1/+1 counters would be put on a creature you control, twice that many +1/+1 counters are put on that creature instead.",
     "If one or more +1/+1 counters would be removed from a creature you control, twice that many are removed instead."),
    ("If an effect would put one or more counters on a permanent you control, it puts twice that many of those counters on that permanent instead.",
     "If an effect would put one or more counters on a permanent an opponent controls, it puts half that many instead."),
    ("If you would create one or more Treasure tokens, instead create those tokens plus an additional Treasure token.",
     "If you would create one or more Treasure tokens, instead create nothing."),
    ("If a source you control would deal damage to a permanent or player, it deals triple that damage instead.",
     "If a source you control would deal damage to a permanent or player, prevent that damage."),
    ("If a source you control would deal noncombat damage to an opponent or a permanent an opponent controls, it deals double that damage to that player or permanent instead.",
     "If a source you control would deal noncombat damage to a creature you control, it deals double that damage instead."),
    ("If you would draw a card except the first one you draw in each of your draw steps, draw two cards instead.",
     "If you would draw a card, you may skip that draw instead."),
    ("If you would gain life, you gain that much life plus 1 instead.", "If you would gain life, draw that many cards instead."),
    ("As long as you have 30 or more life, {this} gets +5/+5 and has flying.", "As long as you have 5 or less life, {this} gets +5/+5 and has flying."),
    ("As long as {this} has seven or more quest counters on it, creatures you control get +5/+5.",
     "As long as {this} has seven or more quest counters on it, creatures your opponents control get +5/+5."),
    ("As long as your devotion to red is less than five, {this} isn't a creature.", "As long as it's not your turn, {this} isn't a creature."),
    ("This spell costs {X} less to cast, where X is the greatest power among creatures you control.",
     "This spell costs {X} less to cast, where X is the number of cards an opponent has drawn."),
    ("Evoke-Exile a white card from your hand.", "Evoke-Exile two white cards from your graveyard."),
    ("You may sacrifice a nontoken black creature rather than pay this spell's mana cost.", "You may sacrifice a creature an opponent controls rather than pay this spell's mana cost."),
    ("Players can cast spells only during their own turns.", "Players can cast spells only during combat."),
    ("You can't lose the game and your opponents can't win the game.", "You can't win the game."),
    ("Enchanted creature gets +1/+1 for each enchantment you control and has first strike.", "Enchanted creature gets +1/+1 for each card in an opponent's hand."),
]


@pytest.mark.parametrize("yes, no", PAIRS, ids=[p[0][:50] for p in PAIRS])
def test_read_and_its_neighbour_not(yes: str, no: str) -> None:
    assert not unread(yes)
    assert unread(no)


SPELLS = [
    ("Choose a creature type. Draw a card for each permanent you control of that type", "Choose a creature type. Draw a card for each permanent an opponent controls of that type"),
    ("Target player takes two extra turns after this one", "Target player takes two extra combat phases after this one"),
    ("Each player discards their hand, then draws cards equal to the greatest number of cards a player discarded this way",
     "Each player discards their hand, then draws cards equal to the smallest number of cards a player discarded this way"),
    ("Target creature you control deals damage equal to its power to each other creature and each opponent", "Target creature you control deals damage equal to its power to each other creature"),
    ("For each token you control, create a token that's a copy of that permanent", "For each token an opponent controls, create a token that's a copy of that permanent"),
    ("Mill three cards. You may put a land card from among them into your hand", "Mill three cards. You may put a land card from among them into an opponent's hand"),
    ("Each opponent mills fourteen cards", "Each opponent mills cards until they reveal a land"),
    ("Target creature becomes red and gains haste until end of turn", "Target creature becomes red and loses haste until end of turn"),
]


@pytest.mark.parametrize("yes, no", SPELLS, ids=[p[0][:50] for p in SPELLS])
def test_a_spell_is_read_and_its_neighbour_not(yes: str, no: str) -> None:
    assert effects(yes) is not None
    assert effects(no) is None


def test_what_a_class_says_comes_with_its_level() -> None:
    card = find("Caretaker's Talent")
    (anthem,) = [s for s in card.static if isinstance(s, While)]
    assert anthem.condition == v.AtLeast(v.Counters("level"), 2) and [a.cost for a in card.abilities] == ["{W}", "{3}{W}"]
    assert any(isinstance(s, NoCreatureWhile) for s in find("Purphoros, God of the Forge").static)


# ---- the model -------------------------------------------------------------------------------------------------------------
def at(field: str = "", grave: str = "", hand: str = "", life: int = 40) -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, 40, 4, 80, id=n) for n in "abc")
    return State(Side("me", life, 0, 60, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="WUBRG", pool="WUBRGWUBRG")


def run(state: State, effects_: tuple, source: str = "Lightning Bolt") -> State:
    me = Thing("x", find(source))
    item = Item("x", me.card, True, "me", effects_, False, Action(Kind.ACTIVATE, me.ref), source=me.id, thing=me)
    return resolve(state, effects_, Scene(item))


def test_counters_are_added_before_they_are_doubled() -> None:
    s = at("Llanowar Elves|Hardened Scales|Branching Evolution")
    assert grow(s, s.me.battlefield[0], "+1/+1", 1).me.battlefield[0].counter("+1/+1") == 4
    d = at("Llanowar Elves|Doubling Season")
    assert grow(d, d.me.battlefield[0], "+1/+1", 1).me.battlefield[0].counter("+1/+1") == 2
    assert grow(d, d.me.battlefield[0], "+1/+1", 1, cost=True).me.battlefield[0].counter("+1/+1") == 1      # a cost is no effect
    assert grow(d, d.me.battlefield[0], "level", 1).me.battlefield[0].counter("level") == 1


def test_one_more_treasure_however_many() -> None:
    s = run(at("Xorn"), (v.MakeToken("Treasure", 3),))
    assert sum(t.card.name == "Treasure" for t in s.me.battlefield) == 4


def test_damage_draws_and_life_are_made_larger() -> None:
    assert run(at("Fiery Emancipation"), (v.Damage(2, to="each opponent"),)).others[0].life == 34
    assert run(at(), (v.Damage(2, to="each opponent"),)).others[0].life == 38
    assert run(at("Cleric Class"), (v.GainLife(3),)).me.life == 44
    assert run(at("Teferi's Ageless Insight"), (v.Draw(2),)).drawn == 4


def test_an_anthem_waits_for_its_condition() -> None:
    low, high = at("Serra Ascendant", life=20), at("Serra Ascendant", life=40)
    assert power(low, low.me.battlefield[0]) == 1 and power(high, high.me.battlefield[0]) == 6
    s = at("Beastmaster Ascension|Llanowar Elves")
    quest, elf = s.me.battlefield
    assert power(s, elf) == 1
    full = s.with_me(battlefield=(replace(quest, counters=(("quest", 7),)), elf))
    assert power(full, elf) == 6


def test_haste_from_the_graveyard_needs_its_land() -> None:
    bare, lit = at("Llanowar Elves", grave="Anger"), at("Llanowar Elves|Mountain", grave="Anger")
    sick = replace(bare.me.battlefield[0], sick=True)
    assert not hasty(bare, sick) and hasty(lit, sick)


def test_a_god_without_devotion_does_not_attack() -> None:
    s = at("Purphoros, God of the Forge")
    assert dormant(s, s.me.battlefield[0])


def test_cheaper_by_what_we_have() -> None:
    s = at("Ancient Silverback", hand="The Great Henge")
    assert spell_cost(s, s.hand[0]).value == find("The Great Henge").value - 6
    assert spell_cost(at(hand="The Great Henge"), s.hand[0]).value == find("The Great Henge").value


def test_equip_is_free_with_three_artifacts() -> None:
    def cost(field: str) -> int:
        s = at(field)
        boots = s.me.battlefield[0]
        return ability_cost(s, boots, next(a for a in boots.card.abilities if a.key == "equip")).value
    assert cost("Swiftfoot Boots|Puresteel Paladin") == 1 and cost("Swiftfoot Boots|Puresteel Paladin|Sol Ring|Mana Vault") == 0


def test_a_card_for_each_of_one_type() -> None:
    s = at("Llanowar Elves|Elvish Mystic|Ancient Silverback")
    (said,) = effects("Choose a creature type. Draw a card for each permanent you control of that type")
    assert run(s, (said,)).drawn == 2
    (gone,) = effects("Choose a creature type. Destroy all creatures that aren't of the chosen type")
    theirs = replace(s.others[0], battlefield=(Thing("t0", find("Ancient Silverback")),))
    s = s.with_me(battlefield=s.me.battlefield[:2])
    done = run(replace(s, others=(theirs, *s.others[1:])), (gone,))
    assert len(done.me.battlefield) == 2 and not done.others[0].battlefield


def test_the_blow_of_one_creature_to_all() -> None:
    s = at("Ancient Silverback|Llanowar Elves")
    (said,) = effects("Target creature you control deals damage equal to its power to each other creature and each opponent")
    wurm = s.me.battlefield[0]
    item = Item("x", find("Chandra's Ignition"), True, "me", (said,), False, Action(Kind.CAST, wurm.ref), (wurm.ref,))
    done = resolve(s, (said,), Scene(item, aim=wurm))
    assert [t.card.name for t in done.me.battlefield] == ["Ancient Silverback"] and done.others[0].life == 34


def test_the_anthem_filter_names_the_card_itself() -> None:
    s = at("Serra Ascendant|Llanowar Elves")
    ascendant, elf = s.me.battlefield
    assert any(isinstance(x, v.Boost) and matches(x.what, ascendant.card) and not matches(x.what, elf.card) for x, _ in s.statics)


SPELLS_MORE = [
    ("Create X 1/1 white Soldier creature tokens. If X is 5 or more, destroy all other creatures",
     "Create X 1/1 white Soldier creature tokens. If X is 5 or more, destroy all other lands"),
    ("Search your library for up to two land cards, put them onto the battlefield tapped, then shuffle. Then if you control three or more Deserts, create two 2/2 black Zombie creature tokens",
     "Search your library for up to two land cards, put them onto the battlefield tapped, then shuffle. Then if you control three or more Gates, create two 2/2 black Zombie creature tokens"),
    ("Search your library for an instant card or a card with flash, reveal it, put it into your hand, then shuffle",
     "Search your library for an instant card or a card with an unusual watermark, reveal it, put it into your hand, then shuffle"),
    ("You gain X life. Create X 1/1 colorless Phyrexian Mite artifact creature tokens with toxic 1 and \"This creature can't block.\" If X is 5 or more, destroy all other creatures",
     "You gain X life. Create X 1/1 colorless Phyrexian Mite artifact creature tokens with toxic 1 and \"This creature can't block.\" If X is 5 or more, you lose the game"),
]


@pytest.mark.parametrize("yes, no", SPELLS_MORE, ids=[p[0][:50] for p in SPELLS_MORE])
def test_more_spells_are_read(yes: str, no: str) -> None:
    assert effects(yes) is not None
    assert effects(no) is None


def test_all_others_go_and_the_new_tokens_stay() -> None:
    (first, second) = effects("Create X 1/1 white Soldier creature tokens. If X is 5 or more, destroy all other creatures")
    s = at("Llanowar Elves")
    coup = Thing("y", find("Martial Coup"))
    item = Item("y", coup.card, True, "me", (first, second), False, Action(Kind.CAST, coup.ref, x=5), thing=coup)
    done = resolve(s, (first, second), Scene(item))
    assert sorted(t.card.name for t in done.me.battlefield) == ["Soldier"] * 5


def test_a_class_keeps_the_level_we_bought() -> None:
    """The engine does not show it: who bought it has to remember."""
    memory = Memory.new("me", ["Caretaker's Talent"], [])
    price = next(a for a in find("Caretaker's Talent").abilities if any(isinstance(e, v.PutCounters) for e in a.effects))
    talent = Thing("p1", find("Caretaker's Talent"))
    assert levelled(talent, memory.known.levels) == talent
    for n in (1, 2):
        memory._worn(Item("p1", talent.card, True, "me", price.effects, False, None))
        assert dict(levelled(talent, memory.known.levels).counters) == {"level": n}
    assert levelled(Thing("p2", talent.card), memory.known.levels).counters == ()
