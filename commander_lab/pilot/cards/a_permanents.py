"""Artifacts, enchantments and a battle, Agatha's Soul Cauldron to Loki's Scepter, and the tokens of this half."""

from .card import card
from .mana import _tap
from .vocabulary import *  # noqa: F403

card("Agatha's Soul Cauldron", "{2}", "Legendary Artifact",
     static=[Unsaid("mana of any colour pays for activated abilities of our creatures"),
             Unsaid("our creatures with a +1/+1 counter have the activated abilities of all creature cards exiled with this")],
     abilities=[Ability("exile", extra=(TAP,), effects=(
         ExileObject(ANY, zone=GRAVEYARD),
         Unsaid("if it was a creature card: a +1/+1 counter on target creature we control")))])
card("Black Market Connections", "{2}{B}", "Enchantment", triggers=[Trigger("first main phase", (
    May((MakeToken("Treasure"), LoseLife(1))), May((Draw(), LoseLife(2))), May((MakeToken("Shapeshifter"), LoseLife(3))),
    Unsaid("at least one of the three must be chosen")))])
card("Candelabra of Tawnos", "{1}", "Artifact",
     abilities=[Ability("untap", "{X}", extra=(TAP,), effects=(Untap(of(LAND), "X"),))])
card("Copy Enchantment", "{2}{U}", "Enchantment", enters=[EntersAsCopy(of(ENCHANTMENT))])
card("Cryptolith Rite", "{1}{G}", "Enchantment", static=[HasAbility(of(CREATURE, whose=YOU), _tap(any=1))])
card("Cursed Totem", "{2}", "Artifact", static=[Forbid(ACTIVATE, what=of(CREATURE), mana_abilities_too=True)])
card("Earthcraft", "{1}{G}", "Enchantment", abilities=[
    Ability("untap", extra=(TapOther(of(CREATURE)),), effects=(Untap(of(LAND, supers=(BASIC,))),))])
card("Fellwar Stone", "{2}", "Artifact", abilities=[_tap(any=1, among="opponents' lands")])
card("Gleaming Splendor", "{1}{W}", "Enchantment",
     triggers=[Trigger(CARD_DRAWN, (MakeToken("Treasure"),), what=ANY, who=OPPONENT, condition=Was("their second this turn"))],
     abilities=[Ability("draw", "{2}{W}", effects=(Draw(), Unsaid("a second target player draws a card too")))])
card("Grinding Station", "{2}", "Artifact",
     abilities=[Ability("mill", extra=(TAP, Sacrifice(of(ARTIFACT))), effects=(Mill(3),))],
     triggers=[Trigger(ENTERS, (Untap(Filter(name=SELF)),), what=of(ARTIFACT), may=True)])
card("Imposter Mech", "{1}{U}", "Artifact - Vehicle", pt="3/1", enters=[EntersAsCopy(of(CREATURE, whose=OPPONENT))],
     static=[Unsaid("the copy is a Vehicle artifact with crew 3 and no creature until crewed"),
             Unsaid("crew 3: tap creatures of total power 3, it is a creature until end of turn")])
card("Invasion of Ikoria", "{X}{G}{G}", "Battle - Siege",
     triggers=[Trigger(ENTERS, (Search(of(CREATURE, without=("Human",), max_value="X"), to=BATTLEFIELD),
                                Unsaid("the card may come from our graveyard instead")))],
     static=[Unsaid("an opponent protects it; when it is defeated we cast its other side for nothing")])
card("Loki's Scepter", "{2}{R}", "Legendary Artifact", abilities=[_tap(any=1)],
     triggers=[Trigger(ENTERS, (Unsaid("we control target creature until end of turn, it has haste and is a Villain"),
                                Untap(of(CREATURE))))])

# ---- tokens ------------------------------------------------------------------------------------------------------
card("Fish", "", "Creature - Fish", pt="1/1", extra_colours="U")
card("Shapeshifter", "", "Creature - Shapeshifter", pt="3/2", keywords="changeling")
card("Spirit", "", "Creature - Spirit", pt="1/1")
card("Squirrel", "", "Creature - Squirrel", pt="1/1", extra_colours="G")
