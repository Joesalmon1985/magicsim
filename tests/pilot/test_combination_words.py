"""Wordings that known combinations hang on, each with a near sentence that must not be read that way."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.phrases import read
from commander_lab.pilot.cards.statics_more import across
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.execute.unplanned import weighed
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.choices import Asker, death_set_off, targets_of
from commander_lab.pilot.model.effects import resolve
from commander_lab.pilot.model.events import buried, left_graveyard
from commander_lab.pilot.model.rules import ability_cost, matches, spell_cost
from commander_lab.pilot.model.scene import Scene
from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref, Side, State, Thing, replace
from commander_lab.pilot.tactics.value import untapped
from commander_lab.pilot.wire.answers import choose
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic


def parts_of_line(text: str, spell: bool = False) -> dict[str, list] | None:
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return parts if read(text, parts, spell) else None


def unread(text: str) -> bool:
    got = parts_of_line(text)
    return got is None or any(isinstance(s, v.Unsaid) and not s.trifle for s in got["static"])


PAIRS = [
    ("Whenever a nontoken creature is put into your graveyard from the battlefield, you may pay {4}. If you do, return that card to the battlefield and attach {this} to it.",
     "When {this} enters, create a 1/1 white Soldier creature token, then attach {this} to it."),
    ("Whenever a creature you control without flying dies, return it to the battlefield under its owner's control with a flying counter on it.",
     "Whenever a creature you control without shadow dies, return it to the battlefield under its owner's control with a flying counter on it."),
    ("Sacrifice {this}: When target creature is put into your graveyard from the battlefield this turn, return that card to the battlefield.",
     "Sacrifice {this}: When target creature is put into your graveyard from the battlefield this turn, return that card to the battlefield at the next end step."),
    ("Whenever another nontoken creature you control dies, if it was enchanted or equipped, return it to its owner's hand.",
     "Whenever another nontoken creature you control dies, if it was kicked or cursed, return it to its owner's hand."),
    ("Whenever an Egg you control dies, reveal cards from the top of your library until you reveal a creature card. Put that card onto the battlefield and the rest on the bottom of your library in a random order.",
     "Whenever an Egg you control dies, reveal cards from the top of your library until you reveal a creature card. Put that card into your hand and the rest on the bottom of your library in a random order."),
    ("Abilities you activate that aren't mana abilities cost {2} less to activate. This effect can't reduce the mana in that cost to less than one mana.",
     "Abilities you activate that target you cost {2} less to activate. This effect can't reduce the mana in that cost to less than one mana."),
    ("Enchanted artifact's activated abilities cost {2} less to activate. This effect can't reduce the mana in that cost to less than one mana.",
     "Enchanted artifact's activated abilities cost {2} more to activate."),
    ("You may pay {0} rather than pay the mana cost for Zombie creature spells you cast.",
     "You may pay {1} rather than pay the mana cost for Zombie creature spells you cast."),
    ("Any player may cast creature cards with mana value 3 or less without paying their mana cost and as though they had flash.",
     "Any player may cast creature cards with mana value 3 or less as though they had flash if they pay {2} more."),
    ("Whenever you cast a red spell, if {this} has fewer than three +1/+1 counters on it, put a +1/+1 counter on {this}.",
     "Whenever you cast a red spell, if {this} has fewer than three friends, put a +1/+1 counter on {this}."),
    ("If one or more creature tokens would be created under your control, that many 4/4 white Angel creature tokens with flying and vigilance are created instead.",
     "If one or more creature tokens would be created under an opponent's control, that many 4/4 white Angel creature tokens with flying and vigilance are created instead."),
    ("Whenever one or more artifact cards leave your graveyard, create a Treasure token.", "Whenever one or more artifact cards leave your library, create a Treasure token."),
    ("Whenever you lose life, draw that many cards.", "Whenever you attack, draw that many cards."),
    ("Whenever a source you control deals noncombat damage to an opponent, you draw that many cards.",
     "Whenever a source you control deals noncombat damage to a creature, you draw that many cards."),
    ("Whenever you discard one or more cards, {this} deals that much damage to each opponent.", "Whenever you discard one or more cards, create a Treasure token."),
    ("Whenever another nontoken artifact you control enters, you may pay {2}. If you do, create a token that's a copy of it. If the token isn't a creature, it becomes a 2/2 Robot Villain creature in addition to its other types.",
     "Whenever another nontoken artifact you control enters, you may pay {2}. If you do, create a token that's a copy of it. If the token is a creature, it gets +2/+2."),
    ("Creatures don't untap during their controllers' untap steps.", "Creatures don't untap during their controllers' untap steps unless they attacked."),
    ("If an opponent would mill one or more cards, they mill twice that many cards instead.", "If you would mill one or more cards, you mill twice that many cards instead."),
    ("{T}, Sacrifice {this}: Put up to one target card from your graveyard on the bottom of your library. Draw a card.",
     "{T}, Sacrifice {this}: Put up to one target card from your graveyard on the top or bottom of your library. Draw a card."),
    ("Sacrifice {this}: Choose target permanent card in your graveyard that was put there from the battlefield this turn. Return it to your hand.",
     "Sacrifice {this}: Choose target permanent card in your graveyard that was put there from your library this turn. Return it to your hand."),
    ("{T}, Pay 1 life: Exile the top card of your library.", "{T}, Pay 1 life: Exile the top card of your library face down."),
    ("{1}, {T}: Any number of target players each mill two cards.", "{1}, {T}: Any number of target players each draw two cards."),
]


@pytest.mark.parametrize("yes, no", PAIRS, ids=[p[0][:50] for p in PAIRS])
def test_read_and_its_neighbour_not(yes: str, no: str) -> None:
    assert not unread(yes)
    assert unread(no)


def test_exiled_until_it_leaves_needs_the_exiling() -> None:
    line = "When {this} leaves the battlefield, return the exiled card to the battlefield under its owner's control."
    for name in ("Fiend Hunter", "Leonin Relic-Warder"):
        (t,) = find(name).triggers
        assert t.effects[0].returns == "when this leaves" and not any(isinstance(s, v.Unsaid) for s in find(name).static)
    assert not across(line, {"triggers": [v.Trigger(v.ENTERS, (v.Draw(),))], "abilities": []})


def test_a_cycling_line_needs_cycling() -> None:
    assert not across("When you cycle this card, it deals 1 damage to each opponent.", {"triggers": [], "abilities": []})


def at(field: str = "", grave: str = "", hand: str = "", library: int = 60) -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, 40, 4, 80, id=n) for n in "abc")
    return State(Side("me", 40, 0, library, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="WUBRG", pool="WUBRGWUBRG")


def run(state: State, source: Thing, effects: tuple, targets: tuple = (), picks: tuple = ()) -> State:
    action = Action(Kind.ACTIVATE, source.ref, picks=picks)
    item = Item("x", source.card, True, "me", effects, False, action, targets, source=source.id, thing=source)
    return resolve(state, effects, Scene(item))


def test_what_returns_with_a_flying_counter_returns_once() -> None:
    s = at("Luminous Broodmoth|Llanowar Elves")
    s = settle(buried(s, (s.me.battlefield[1].ref,), Action(Kind.PASS)))
    back = s.thing("f1")
    assert back is not None and s.zone_of("f1") == "battlefield" and back.counter("flying") == 1
    s = settle(buried(s, (back.ref,), Action(Kind.PASS)))
    assert s.zone_of("f1") == "graveyard"


def test_promised_to_a_creature_until_it_dies_once() -> None:
    s = at("Saffi Eriksdotter|Llanowar Elves")
    saffi, bears = s.me.battlefield
    (ability,) = saffi.card.abilities
    assert targets_of(s, ability.effects[0], Asker(saffi)) == [(bears.ref,)]
    s = run(s, saffi, ability.effects, (bears.ref,))
    s = settle(buried(s, (bears.ref,), Action(Kind.PASS)))
    assert s.zone_of(bears.id) == "battlefield" and not s.grants
    s = settle(buried(s, (bears.ref,), Action(Kind.PASS)))
    assert s.zone_of(bears.id) == "graveyard"
    assert death_set_off(s, (), Asker(saffi)) == [()]


def test_a_cheaper_ability_costs_at_least_one_and_only_of_what_it_is_on() -> None:
    s = at("Basalt Monolith|Grim Monolith|Power Artifact")
    one, two, aura = s.me.battlefield
    s = s.with_me(battlefield=(one, two, replace(aura, attached=one.id)))
    untap = lambda t: next(a for a in t.card.abilities if a.key == "untap")
    assert ability_cost(s, one, untap(one)).value == 1 and ability_cost(s, two, untap(two)).value == 4
    z = at("Zirda, the Dawnwaker|Basalt Monolith")
    assert ability_cost(z, z.me.battlefield[1], untap(z.me.battlefield[1])).value == 1


def test_cast_for_nothing_only_what_matches() -> None:
    s = at("Rooftop Storm", hand="Carrion Feeder|Llanowar Elves")
    ghoul, bears = s.hand
    assert spell_cost(s, ghoul).value == 0 and spell_cost(s, bears).value == 1


def test_angels_instead_of_creature_tokens_only() -> None:
    s = at("Divine Visitation")
    source = s.me.battlefield[0]
    s = run(s, source, (v.MakeToken("token|Soldier|1/1|W|Soldier|creature|"), v.MakeToken("Treasure")))
    assert sorted(t.card.name for t in s.me.battlefield if t.token) == ["Angel", "Treasure"]


def test_leaving_the_graveyard_once_for_all() -> None:
    s = at("Imotekh the Stormlord", grave="Sol Ring|Mana Vault|Llanowar Elves")
    for gone, tokens in (({"g0", "g1"}, 2), ({"g2"}, 0)):
        after = s.with_me(graveyard=tuple(t for t in s.me.graveyard if t.id not in gone))
        done = settle(left_graveyard(s, after, None))
        assert sum(t.token for t in done.me.battlefield) == tokens


def test_life_we_lose_and_damage_we_deal_are_drawn() -> None:
    s = at("Vilis, Broker of Blood")
    assert len(run(s, s.me.battlefield[0], (v.LoseLife(3),)).stack) == 1
    assert not run(s, s.me.battlefield[0], (v.LoseLife(3, who=v.OPPONENTS),)).stack
    n = at("Niv-Mizzet, Visionary")
    assert len(run(n, n.me.battlefield[0], (v.Damage(2, to="each opponent"),)).stack) == 3
    assert not run(n, n.me.battlefield[0], (v.Damage(2, to=v.YOU),)).stack


def test_only_what_fell_this_turn_comes_back() -> None:
    s = at("Llanowar Elves", grave="Sol Ring")
    s = buried(s, (s.me.battlefield[0].ref,), Action(Kind.PASS))
    what = find("Salvager of Ruin").abilities[0].effects[0].what
    assert [t.card.name for t in s.me.graveyard if matches(what, t.card, thing=t)] == ["Llanowar Elves"]


def test_to_the_bottom_of_the_library_and_on_top_when_it_is_alone() -> None:
    for library, top in ((0, ("Sol Ring",)), (5, ())):
        s = at("Conjurer's Bauble", grave="Sol Ring", library=library)
        s = run(s, s.me.battlefield[0], (find("Conjurer's Bauble").abilities[0].effects[0],), (s.me.graveyard[0].ref,))
        assert not s.me.graveyard and s.me.library_size == library + 1 and s.top == top


def test_mills_twice_for_them_and_not_for_us() -> None:
    s = at("Bruvac the Grandiloquent")
    them = run(s, s.me.battlefield[0], (v.Mill(2),), (Ref("a", "a"),))
    us = run(s, s.me.battlefield[0], (v.Mill(2),), (Ref("me", "me"),))
    assert them.others[0].library_size == 76 and us.me.library_size == 58


def test_creatures_stay_tapped_but_not_other_things() -> None:
    s = at("Intruder Alarm|Llanowar Elves|Sol Ring")
    s = s.with_me(battlefield=tuple(replace(t, tapped=True) for t in s.me.battlefield))
    assert {t.card.name for t in untapped(s).me.battlefield if t.tapped} == {"Llanowar Elves"}


def test_the_card_type_named_for_cloud_key() -> None:
    from commander_lab.pilot.model.enter import enter
    s = at(hand="Sol Ring|Mana Vault|Llanowar Elves")
    s = enter(s, Thing("k", find("Cloud Key")), Action(Kind.CAST, Ref("k", "Cloud Key")), was=frozenset({"cast"}))
    ring, _, bears = s.hand
    assert spell_cost(s, ring).value == 0 and spell_cost(s, bears).value == 1


def test_nim_returns_and_takes_hold() -> None:
    s = at("Nim Deathmantle|Llanowar Elves")
    mantle, bears = s.me.battlefield
    (t,) = mantle.card.triggers
    action = Action(Kind.ACTIVATE, Ref("z", "the play that killed"), picks=(Pick("may", (bears.ref,), "yes", mantle.card.name),))
    s = settle(buried(s, (bears.ref,), action))
    assert s.zone_of(bears.id) == "battlefield" and s.thing(mantle.id).attached == bears.id


def test_the_card_type_most_of_our_hand_has_is_named() -> None:
    state = at(hand="Ponder|Demonic Tutor|Sol Ring|Island|Plains")
    asked = Prompt(Ask.ONE_OF, Topic.CARD_TYPE, tuple(Option(str(k), n) for k, n in enumerate(("Artifact", "Creature", "Land", "Sorcery"))))
    assert weighed(asked, state, Deck("plain", frozenset(), ()), 0) == choose("3")
