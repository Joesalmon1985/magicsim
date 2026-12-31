"""Sentence patterns of loops: each read on real cards, each with a near sentence that must not be read that way."""

from __future__ import annotations

import re

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.nouns import things, token, token_card
from commander_lab.pilot.cards.phrases import ability, effects, read, trigger


def words(name: str) -> list:
    """Everything said of a card, flat."""
    c, out, stack = find(name), [], []
    stack += [*c.abilities, *c.triggers, *c.static, *c.ways, *c.enters, *c.cast]
    while stack:
        x = stack.pop()
        out.append(x)
        for part in ("effects", "then", "modes"):
            stack += getattr(x, part, ())
    return out


def unread(name: str) -> list[str]:
    return [x.text for x in words(name) if isinstance(x, v.Unsaid) and not x.trifle]


def has(name: str, kind: type, **want: object) -> bool:
    return any(isinstance(x, kind) and all(getattr(x, k) == w for k, w in want.items()) for x in words(name))


def line(text: str) -> dict[str, list] | None:
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return parts if read(text, parts, False) else None


@pytest.mark.parametrize("name, to, tapped", [("Reassembling Skeleton", "battlefield", True), ("Cauldron Familiar", "battlefield", False), ("Crown of Skemfar", "hand", False)])
def test_an_ability_of_the_graveyard(name: str, to: str, tapped: bool) -> None:
    a = next(a for a in find(name).abilities if a.zone == "graveyard")
    assert a.effects == (v.Return(v.Filter(name=v.SELF), to=to, but=v.But(tapped=tapped)),)


def test_a_return_with_more_to_it_is_not_read() -> None:
    assert line("{3}{W}: Return this card from your graveyard to the battlefield attached to target creature.") is None
    assert line("Whenever a creature enters, you may return this card from your graveyard to the battlefield.") is None     # nobody watches from there


@pytest.mark.parametrize("name, condition", [("Gravecrawler", True), ("Their Number Is Legion", False)])
def test_a_cast_from_the_graveyard(name: str, condition: bool) -> None:
    way = find(name).way("graveyard")
    assert way is not None and way.zone == "graveyard" and way.cost is None and (way.condition is not None) == condition


@pytest.mark.parametrize("text", ["You may cast this card from your graveyard using its mutate ability.", "You may cast this card from your graveyard or from exile."])
def test_a_cast_from_the_graveyard_on_other_terms_is_not_read(text: str) -> None:
    assert line(text) is None


@pytest.mark.parametrize("name", ["Priest of Titania", "Elvish Archdruid", "Circle of Dreams Druid", "Cabal Coffers"])
def test_mana_for_each(name: str) -> None:
    assert any(isinstance(x, v.AddMana) and isinstance(x.times, v.Count) for x in words(name))


def test_mana_for_each_of_what_cannot_be_counted_is_not_read() -> None:
    assert effects("add {G} for each card you've drawn this turn") is None
    assert effects("add an amount of {R} equal to the greatest power among creatures you control that entered this turn") is None


@pytest.mark.parametrize("name", ["Displacer Kitten", "Ghostly Flicker", "Cloudshift"])
def test_exile_and_return_at_once(name: str) -> None:
    assert has(name, v.ExileObject, returns="at once")


def test_a_later_return_is_no_blink() -> None:
    assert effects("Exile target creature, then return it to the battlefield under its owner's control at the beginning of the next end step") is None


@pytest.mark.parametrize("name", ["Pawn of Ulamog", "Bastion of Remembrance", "Scrap Trawler"])
def test_what_watches_for_death(name: str) -> None:
    assert any(t.when == v.DIES and t.what.whose == v.YOU for t in find(name).triggers)


def test_the_words_of_a_death_trigger_are_kept() -> None:
    t, = find("Sifter of Skulls").triggers
    assert t.what.other and t.what.token is False and t.what.whose == v.YOU
    assert trigger("Whenever a creature an opponent controls dies, put a +1/+1 counter on {this}.") is None


@pytest.mark.parametrize("name, when", [("Exquisite Blood", v.LIFE_LOST), ("Bloodthirsty Conqueror", v.LIFE_LOST), ("Marauding Blight-Priest", v.LIFE_GAINED),
                                        ("Enduring Tenacity", v.LIFE_GAINED)])
def test_life_triggers(name: str, when: str) -> None:
    assert any(t.when == when for t in find(name).triggers)


def test_how_much_is_said_only_of_life() -> None:
    assert trigger("Whenever you discard a card, you gain that much life.") is None
    assert line("{1}: You gain that much life.") is None
    assert trigger("Whenever an opponent loses life for the first time during each of their turns, draw a card.") is None


@pytest.mark.parametrize("name", ["Teshar, Ancestor's Apostle", "Jhoira, Weatherlight Captain"])
def test_a_historic_spell(name: str) -> None:
    t, = [t for t in find(name).triggers if t.when == v.SPELL_CAST]
    assert t.what == things("historic spell") and len(t.what.either) == 3


@pytest.mark.parametrize("name", ["Aftermath Analyst", "Lumra, Bellow of the Woods", "Resurgent Belief"])
def test_all_return(name: str) -> None:
    assert has(name, v.Return, each=True)
    assert effects("Return all creature cards with flying from your graveyard to your hand") is None


@pytest.mark.parametrize("name", ["Dualcaster Mage", "Reiterate", "Reverberate"])
def test_a_spell_is_copied(name: str) -> None:
    assert has(name, v.NewTargets, copy=True)
    assert effects("Copy target instant or sorcery spell with mana value 4 or less") is None


@pytest.mark.parametrize("name", ["Kiki-Jiki, Mirror Breaker", "Electroduplicate"])
def test_a_hasty_copy_that_goes_again(name: str) -> None:
    assert any(isinstance(x, v.MakeToken) and "haste" in x.but.keywords and x.but.until for x in words(name))
    assert effects("Create a token that's a copy of target creature you control") != effects(
        "Create a token that's a copy of target creature you control, except it has haste. Sacrifice it at the beginning of the next end step")


@pytest.mark.parametrize("name", ["Krenko, Mob Boss", "Deploy to the Front"])
def test_as_many_tokens_as_something(name: str) -> None:
    assert any(isinstance(x, v.MakeToken) and isinstance(x.count, v.Count) for x in words(name))
    assert effects("Create X 1/1 white Soldier creature tokens, where X is your life total") is None


@pytest.mark.parametrize("name", ["Glaring Fleshraker", "Pawn of Ulamog", "Sifter of Skulls"])
def test_a_token_that_gives_itself_up_for_mana(name: str) -> None:
    made = next(x for x in words(name) if isinstance(x, v.MakeToken))
    ability_, = token_card(made.token).abilities
    assert ability_.extra == (v.Sacrifice(),) and ability_.effects == (v.AddMana("C"),)
    assert token('0/1 green Plant creature token with "Sacrifice this token: You gain 1 life."') is None


@pytest.mark.parametrize("name", ["Jaheira, Friend of the Forest", "Chromatic Lantern", "Goldspan Dragon"])
def test_an_ability_given_in_quotes(name: str) -> None:
    assert any(isinstance(x, v.HasAbility) and x.ability.is_mana for x in words(name))
    assert line('Elves you control have "Whenever this creature becomes tapped, untap it."') is None


def test_an_outlet_mills_by_power() -> None:
    for name in ("Altar of Dementia",):
        assert has(name, v.Mill, n=v.Value("power", of="sacrificed"))
    assert effects("Target player mills cards equal to the sacrificed creature's toughness") is None


@pytest.mark.parametrize("name, way", [("Traumatize", "down"), ("Kitsune's Technique", "up"), ("Cut Your Losses", "down")])
def test_half_a_library(name: str, way: str) -> None:
    assert has(name, v.Mill, half=way)
    assert effects("Target player mills a third of their library, rounded down") is None


@pytest.mark.parametrize("name", ["Masterwork of Ingenuity", "Clone"])
def test_entering_as_a_copy(name: str) -> None:
    c = find(name)
    assert c.known or any(isinstance(e, v.EntersAsCopy) for e in c.enters)
    assert line("You may have {this} enter as a copy of any creature card in a graveyard.") is None
    assert line("You may have {this} enter as a copy of any creature on the battlefield, except it has haste.") is None


@pytest.mark.parametrize("name", ["Parallel Lives", "Anointed Procession", "Doubling Season"])
def test_twice_the_tokens(name: str) -> None:
    assert has(name, v.MoreTokens)
    assert line("If one or more tokens would be created, twice that many of those tokens are created instead.") is None


@pytest.mark.parametrize("name", ["Crucible of Worlds", "Ramunap Excavator"])
def test_lands_from_the_graveyard(name: str) -> None:
    assert has(name, v.LandsFromGraveyard)
    assert line("You may play lands from the top of your library.") is None


@pytest.mark.parametrize("name", ["Laboratory Maniac", "Jace, Wielder of Mysteries"])
def test_an_empty_draw_wins(name: str) -> None:
    assert has(name, v.WinsOnEmptyDraw)
    assert line("If you would draw a card while your library has no cards in it, you lose the game instead.") is None


@pytest.mark.parametrize("name", ["Concordant Crossroads", "Mass Hysteria"])
def test_all_have_haste(name: str) -> None:
    assert has(name, v.Boost, keywords=("haste",))
    assert line("All creatures have flying.") is None


@pytest.mark.parametrize("name", ["Heartbeat of Spring", "Mana Flare", "Mirari's Wake", "Mana Reflection"])
def test_more_mana(name: str) -> None:
    assert has(name, v.MoreMana)
    (swamps,) = line("Whenever you tap a Swamp for mana, add an additional {B}.")["static"]
    assert swamps == v.MoreMana(v.Filter(subtypes=("Swamp",), whose=v.YOU), "B"), "for Swamps, not for every land"
    assert line("Whenever an opponent taps a Swamp for mana, add an additional {B}.") is None


def test_taxes_that_fall() -> None:
    assert has("Forensic Gadgeteer", v.Tax, abilities=True, minimum=1)
    assert any(isinstance(x, v.Tax) and isinstance(x.n, v.Count) and x.n.times == -1 for x in words("Witherbloom, the Balancer"))
    assert line("Activated abilities of creatures you control cost {1} less to activate.") is None           # without the floor: another card


def test_once_each_turn_is_kept() -> None:
    t, = find("Elvish Warmaster").triggers[:1]
    assert t.once
    assert not find("Bastion of Remembrance").triggers[-1].once


@pytest.mark.parametrize("name", ["Traxos, Scourge of Kroog", "Merrow Reejerey"])
def test_untapping_from_a_trigger(name: str) -> None:
    assert has(name, v.Untap)


def test_untap_what_is_meant() -> None:
    assert effects("Untap that land") == (v.Untap(v.Filter(name=v.IT)),)
    assert effects("Untap enchanted creature") == (v.Untap(v.Filter(name="attached")),)
    assert effects("Untap all attacking creatures") is None


def test_the_top_comes_back_on_top() -> None:
    assert has("Sensei's Divining Top", v.Bounce, to=v.TOP) and not unread("Sensei's Divining Top")
    assert effects("Put {this} on the bottom of its owner's library") is None


def test_a_card_to_be_cast_once_from_the_graveyard() -> None:
    assert any(isinstance(x, v.Grant) and x.gives.per_turn == 1 for x in words("Emry, Lurker of the Loch"))
    assert effects("Choose target permanent card in your graveyard that was put there from the battlefield this turn. You may cast that card this turn") is None


def test_an_ability_that_keeps_its_timing() -> None:
    a = ability("{1}{B}: Return this card from your graveyard to your hand. Activate only as a sorcery.", 1)
    assert a is not None and a.sorcery_speed and a.zone == "graveyard"


PARTS = ("extra", "cast", "abilities", "triggers", "enters", "ways", "modes", "choose", "optional")


def said(name: str, rules: tuple[str, ...] = ()) -> list:
    return [s for s in find(name, rules).static if not isinstance(s, v.Unsaid)]


def test_a_card_reads_the_same_in_a_game() -> None:
    """The engine shows a line break as ": ". So no additional cost and no list of modes was ever read in a game, and every test passed: the
    pilot cast Deadly Dispute thirteen times in one game and said "no" when asked for the sacrifice (tr-w01d, deal 43)."""
    broken = {n: tuple(re.sub(r"<br ?/?>", ": ", r) for r in row["rules"]) for n, row in catalogue().items() if "<br" in "".join(row.get("rules") or ()) and n not in TABLE}
    assert len(broken) > 100
    other = [n for n, rules in broken.items() if any(getattr(find(n, rules), k) != getattr(find(n), k) for k in PARTS) or said(n, rules) != said(n)]
    assert other == []


@pytest.mark.parametrize("name, line, cost", [
    ("Deadly Dispute", "As an additional cost to cast this spell, sacrifice an artifact or creature.: ", v.Sacrifice),
    ("Big Score", "As an additional cost to cast this spell, discard a card.: ", v.DiscardCost)])
def test_the_added_cost_as_the_prompt_shows_it(name: str, line: str, cost: type) -> None:
    assert [type(c) for c in find(name, (line, "Draw two cards.")).extra] == [cost]


def test_what_the_engine_counted_is_no_rule() -> None:
    rules = catalogue()["Return of the Wildspeaker"]["rules"]
    assert find("Return of the Wildspeaker", (*rules, ":", "Greatest power among non-Human creatures you control: 5")).static == find("Return of the Wildspeaker").static
