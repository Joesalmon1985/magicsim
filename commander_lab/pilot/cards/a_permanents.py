"""Artifacts, enchantments and a battle, Agatha's Soul Cauldron to Loki's Scepter, and the tokens of this half."""

from .card import card
from .mana import _tap
from .vocabulary import *  # noqa: F403

card("Agatha's Soul Cauldron", "{2}", "Legendary Artifact",
     static=[AnyColour(of(CREATURE, whose=YOU)),
             AbilitiesOf(of(CREATURE), zone="exiled with this", given_to=of(CREATURE, whose=YOU, counter="+1/+1"))],
     abilities=[Ability("exile", extra=(TAP,), effects=(
         ExileObject(ANY, zone=GRAVEYARD), If(IsA(of(CREATURE), "target"), (PutCounters("+1/+1", on=of(CREATURE, whose=YOU)),))))])
card("Black Market Connections", "{2}{B}", "Enchantment", triggers=[Trigger("first main phase", (
    Choose(((MakeToken("Treasure"), LoseLife(1)), (Draw(), LoseLife(2)), (MakeToken("Shapeshifter"), LoseLife(3))), most=3),))])
card("Candelabra of Tawnos", "{1}", "Artifact",
     abilities=[Ability("untap", "{X}", extra=(TAP,), effects=(Untap(of(LAND), "X"),))])
card("Copy Enchantment", "{2}{U}", "Enchantment", enters=[EntersAsCopy(of(ENCHANTMENT))])
card("Cryptolith Rite", "{1}{G}", "Enchantment", static=[HasAbility(of(CREATURE, whose=YOU), _tap(any=1))])
card("Cursed Totem", "{2}", "Artifact", static=[Forbid(ACTIVATE, what=of(CREATURE), mana_abilities_too=True)])
card("Earthcraft", "{1}{G}", "Enchantment", abilities=[
    Ability("untap", extra=(TapOther(of(CREATURE)),), effects=(Untap(of(LAND, supers=(BASIC,)), exactly=True),))])
card("Fellwar Stone", "{2}", "Artifact", abilities=[_tap(any=1, among="opponents' lands")])
card("Gleaming Splendor", "{1}{W}", "Enchantment",
     triggers=[Trigger(CARD_DRAWN, (MakeToken("Treasure"),), what=ANY, who=OPPONENT, condition=Was("their second this turn"))],
     abilities=[Ability("draw", "{2}{W}", effects=(Draw(), Unsaid("a second target player draws a card too", trifle=True)))])
card("Grinding Station", "{2}", "Artifact",
     abilities=[Ability("mill", extra=(TAP, Sacrifice(of(ARTIFACT))), effects=(Mill(3),))],
     triggers=[Trigger(ENTERS, (Untap(Filter(name=SELF)),), what=of(ARTIFACT), may=True)])
card("Imposter Mech", "{1}{U}", "Artifact - Vehicle", pt="3/1", 
     enters=[EntersAsCopy(of(CREATURE, whose=OPPONENT), But(types=(ARTIFACT, "Vehicle"), no_creature=True))],
     static=[Unsaid("crew 3: tap creatures of total power 3, it is a creature until end of turn", trifle=True)])
card("Invasion of Ikoria", "{X}{G}{G}", "Battle - Siege",
     triggers=[Trigger(ENTERS, (Search(of(CREATURE, without=("Human",), max_value="X"), to=BATTLEFIELD,
                                       zones=(LIBRARY, GRAVEYARD)),))],
     static=[Unsaid("an opponent protects it; when it is defeated we cast its other side for nothing", trifle=True)])
card("Zilortha, Apex of Ikoria", "", "Legendary Creature - Dinosaur", pt="8/8", keywords="reach", extra_colours="G",         # that other side
     static=[Unsaid("our creatures that are no Humans may deal their damage as though they were not blocked")])
card("Loki's Scepter", "{2}{R}", "Legendary Artifact", abilities=[_tap(any=1)],
     triggers=[Trigger(ENTERS, (GainControl(of(CREATURE), lasts=TURN, but=But(types=("Villain",), keywords=("haste",))), Untap(of(CREATURE))))])

# ---- tokens ------------------------------------------------------------------------------------------------------
card("Fish", "", "Creature - Fish", pt="1/1", extra_colours="U")
card("Shapeshifter", "", "Creature - Shapeshifter", pt="3/2", keywords="changeling")
card("Spirit", "", "Creature - Spirit", pt="1/1")
card("Squirrel", "", "Creature - Squirrel", pt="1/1", extra_colours="G")
