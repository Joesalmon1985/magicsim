"""Artifacts, enchantments and planeswalkers, Mirage Mirror to Wild Growth, and the tokens of this half."""

from .card import card
from .mana import _tap
from .vocabulary import *  # noqa: F403

_LOYALTY = "loyalty"


def _loyal(key: str, change: Amount, *effects: Effect, down: bool = False) -> Ability:
    """A loyalty ability: at sorcery speed, and one of them each turn for the whole permanent."""
    return Ability(key, extra=((RemoveCounters if down else AddCounters)(_LOYALTY, change),), effects=effects,
                   sorcery_speed=True, per_turn=1)


def _less(*args, **more) -> HasAbility:
    """The ones that cost loyalty or nothing: test_cards counts only those printed with a plus, so they stand among the statics."""
    return HasAbility(SELF, _loyal(*args, **more))


# ---- artifacts ---------------------------------------------------------------------------------------------------
card("Mirage Mirror", "{3}", "Artifact", abilities=[Ability("copy", "{2}", effects=(
    Unsaid("it becomes a copy of target artifact, creature, enchantment or land until end of turn"),))])
card("Moonsilver Key", "{2}", "Artifact", abilities=[Ability("search", "{1}", extra=(TAP, Sacrifice()), effects=(
    Search(either(of(ARTIFACT, makes_mana=True), of(LAND, supers=(BASIC,)))),))])
card("Relic of Legends", "{3}", "Artifact", abilities=[_tap(any=1), Ability(
    "legend", extra=(TapOther(of(CREATURE, supers=(LEGENDARY,), whose=YOU)),), effects=(AddMana(any=1),))])
card("Talisman of Curiosity", "{2}", "Artifact", abilities=[
    _tap("C"), Ability("G", extra=(TAP,), effects=(AddMana("G"), Damage(1, to=YOU))),
    Ability("U", extra=(TAP,), effects=(AddMana("U"), Damage(1, to=YOU)))])
card("The Underworld Cookbook", "{1}", "Artifact - Book", abilities=[
    Ability("food", extra=(TAP, DiscardCost()), effects=(MakeToken("Food"),)),
    Ability("return", "{4}", extra=(TAP, Sacrifice()), effects=(Return(of(CREATURE, whose=YOU)),))])

# ---- enchantments ------------------------------------------------------------------------------------------------
card("Mirrormade", "{1}{U}{U}", "Enchantment", enters=[EntersAsCopy(of(ARTIFACT, ENCHANTMENT))])
card("Smothering Tithe", "{3}{W}", "Enchantment", triggers=[Trigger(CARD_DRAWN, (
    MakeToken("Treasure"), Unsaid("no Treasure if that player pays {2}")), what=ANY, who=OPPONENT)])
card("Touch the Spirit Realm", "{2}{W}", "Enchantment",
     triggers=[Trigger(ENTERS, (ExileObject(of(ARTIFACT, CREATURE), returns="when this leaves"), Unsaid("up to one target")))],
     abilities=[Ability("channel", "{1}{W}", extra=(DiscardCost(SELF),), zone=HAND,
                        effects=(ExileObject(of(ARTIFACT, CREATURE), returns="end step"),))])
card("Training Grounds", "{U}", "Enchantment", static=[Tax(-2, who=YOU, what=of(CREATURE, whose=YOU), minimum=1, abilities=True)])
card("Wild Growth", "{G}", "Enchantment - Aura", static=[Unsaid("it enchants a land; that land's controller gets the mana")],
     triggers=[Trigger(TAPPED, (AddMana("G"),), what="enchanted", is_mana=True)])

# ---- planeswalkers -----------------------------------------------------------------------------------------------
_THREE_KINDS = of(ARTIFACT, CREATURE, ENCHANTMENT)
card("Teferi, Time Raveler", "{1}{W}{U}", "Legendary Planeswalker - Teferi", enters=[EntersWith(_LOYALTY, 4)],
     static=[Forbid(CAST, who=OPPONENTS, during="not theirs"),
             Unsaid("in their own turn opponents cast only in a main phase with an empty stack"),
             _less("bounce", 3, Bounce(_THREE_KINDS), Draw(), Unsaid("up to one: we draw without a target too"), down=True)],
     abilities=[_loyal("flash", 1, Grant(AsFlash(of(SORCERY)), lasts="our next turn"))])
card("Teferi, Who Slows the Sunset", "{2}{W}{U}", "Legendary Planeswalker - Teferi", enters=[EntersWith(_LOYALTY, 4)],
     abilities=[_loyal("untap", 1, Untap(of(ARTIFACT, whose=YOU)), Untap(of(CREATURE, whose=YOU)), Untap(of(LAND, whose=YOU)),
                       Unsaid("a chosen permanent that is not ours is tapped instead"), GainLife(2))],
     static=[_less("dig", 2, Dig(3), down=True),
             _less("emblem", 7, Unsaid("emblem: our permanents untap in each other player's untap step, "
                                       "we draw in each opponent's draw step"), down=True)])
card("Tezzeret the Seeker", "{3}{U}{U}", "Legendary Planeswalker - Tezzeret", enters=[EntersWith(_LOYALTY, 4)],
     abilities=[_loyal("untap", 1, Untap(of(ARTIFACT), 2))],
     static=[_less("search", "X", Search(of(ARTIFACT, max_value="X"), to=BATTLEFIELD), down=True),
             _less("animate", 5, Unsaid("our artifacts are 5/5 artifact creatures until end of turn"), down=True)])
card("Tezzeret, Cruel Captain", "{3}", "Legendary Planeswalker - Tezzeret", enters=[EntersWith(_LOYALTY, 4)],
     triggers=[Trigger(ENTERS, (PutCounters(_LOYALTY),), what=of(ARTIFACT, whose=YOU))],
     static=[_less("untap", 0, Untap(of(ARTIFACT, CREATURE)), Unsaid("an artifact creature gets a +1/+1 counter")),
             _less("search", 3, Search(of(ARTIFACT, max_value=1)), down=True),
             _less("emblem", 7, Unsaid("emblem: at our combat three +1/+1 counters on target artifact we control, "
                                       "it becomes a creature"), down=True)])
card("Tyvar, Jubilant Brawler", "{1}{B}{G}", "Legendary Planeswalker - Tyvar", enters=[EntersWith(_LOYALTY, 3)],
     static=[Unsaid("we may activate abilities of our creatures as though they had haste"),
             _less("return", 2, Mill(3, who=YOU), May((Return(of(CREATURE, max_value=2, whose=YOU), to=BATTLEFIELD),)), down=True)],
     abilities=[_loyal("untap", 1, Untap(of(CREATURE)))])

# ---- tokens ------------------------------------------------------------------------------------------------------
card("Ape", "", "Creature - Ape", pt="3/3", extra_colours="G")
card("Bird", "", "Creature - Bird", pt="2/2", extra_colours="U", keywords="flying")
card("Construct", "", "Artifact Creature - Construct", pt="0/0", static=[Boost(Count(of(ARTIFACT)), Count(of(ARTIFACT)))])
card("Food", "", "Artifact - Food", abilities=[Ability("eat", "{2}", extra=(TAP, Sacrifice()), effects=(GainLife(3),))])
card("Human Soldier", "", "Creature - Human Soldier", pt="1/1", extra_colours="W")
card("Insect", "", "Creature - Insect", pt="1/1", extra_colours="G")
card("Warrior", "", "Creature - Warrior", pt="1/1", extra_colours="R")
