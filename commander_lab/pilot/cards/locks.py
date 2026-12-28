"""Permanents that change what players may do or what it costs."""

from .card import card
from .vocabulary import *  # noqa: F403

card("Drannith Magistrate", "{1}{W}", "Creature - Human Wizard", pt="1/3", static=[Forbid(CAST_FROM_ELSEWHERE, who=OPPONENTS)])
card("Rule of Law", "{2}{W}", "Enchantment", static=[Forbid(CAST, per_turn=1)])
card("Archon of Emeria", "{2}{W}", "Creature - Archon", pt="2/3", keywords="flying",
     static=[Forbid(CAST, per_turn=1), EnterTapped(of(LAND, without=(BASIC,)))])
card("Deafening Silence", "{W}", "Enchantment", static=[Forbid(CAST, what=NONCREATURE, per_turn=1)])
card("Ethersworn Canonist", "{1}{W}", "Artifact Creature - Human Cleric", pt="2/2",
     static=[Forbid(CAST, what=Filter(without=(ARTIFACT,)), per_turn=1)])
card("Null Rod", "{2}", "Artifact", static=[Forbid(ACTIVATE, what=of(ARTIFACT), mana_abilities_too=True)])
card("Stony Silence", "{1}{W}", "Enchantment", static=[Forbid(ACTIVATE, what=of(ARTIFACT), mana_abilities_too=True)])
card("Collector Ouphe", "{1}{G}", "Creature - Ouphe", pt="2/2",
     static=[Forbid(ACTIVATE, what=of(ARTIFACT), mana_abilities_too=True)])
card("Opposition Agent", "{2}{B}", "Creature - Human Rogue", pt="3/2", keywords="flash", static=[TakesSearches()])
card("Damping Sphere", "{2}", "Artifact",
     static=[PayLessMana("C", only_if_more_than=1), Tax(1, per_earlier_spell=True)])
card("Defense Grid", "{2}", "Artifact", static=[Tax(3, during="not theirs")])
card("Vexing Bauble", "{1}", "Artifact", static=[CountersFree()],
     abilities=[Ability("draw", "{1}", extra=(TAP, Sacrifice()), effects=(Draw(),))])
card("Grand Abolisher", "{W}{W}", "Creature - Human Cleric", pt="2/2",
     static=[Forbid(CAST, who=OPPONENTS, during=YOU),
             Forbid(ACTIVATE, who=OPPONENTS, what=of(ARTIFACT, CREATURE, ENCHANTMENT), during=YOU, mana_abilities_too=True)])
card("Thalia, Guardian of Thraben", "{1}{W}", "Legendary Creature - Human Soldier", pt="2/1", keywords="first_strike",
     static=[Tax(1, what=NONCREATURE)])
card("Sphere of Resistance", "{2}", "Artifact", static=[Tax(1)])
card("Trinisphere", "{3}", "Artifact", static=[Tax(0, minimum=3)])
card("Orcish Bowmasters", "{1}{B}", "Creature - Orc Archer", pt="1/1", keywords="flash",
     triggers=[Trigger(ENTERS, (Damage(1), Amass("Orc Army"))),
               Trigger(CARD_DRAWN, (Damage(1), Amass("Orc Army")), what=ANY, who=OPPONENT,
                       condition=Was("not the first in the draw step"))])
card("Orc Army", "", "Creature - Orc Army", pt="0/0", extra_colours="B")
card("Torpor Orb", "{2}", "Artifact", static=[NoTriggers(of(CREATURE))])
card("Hushbringer", "{1}{W}", "Creature - Faerie", pt="1/2", keywords="flying lifelink", static=[NoTriggers(of(CREATURE), when=(ENTERS, DIES))])
card("Grafdigger's Cage", "{1}", "Artifact", static=[StaysOut(of(CREATURE), zones=(GRAVEYARD, LIBRARY)), Forbid(CAST_FROM_GRAVE)])
card("Containment Priest", "{1}{W}", "Creature - Human Cleric", pt="2/2", keywords="flash", static=[StaysOut(of(CREATURE), exiled=True)])
card("Rest in Peace", "{1}{W}", "Enchantment", static=[ExiledInstead()],
     triggers=[Trigger(ENTERS, (Unsaid("all graveyards are exiled", trifle=True),))])
card("Leyline of the Void", "{2}{B}{B}", "Enchantment", static=[ExiledInstead(OPPONENTS)])
