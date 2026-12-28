"""Counterspells, redirection and removal."""

from .card import card
from .vocabulary import *  # noqa: F403

_COMMANDER = AtLeast(Count(Filter(name="our commander")), 1)
_BLUE_CARD = Filter(colours="U", other=True)

card("Force of Will", "{3}{U}{U}", "Instant", cast=[Counter()],
     ways=[Way("pitch", extra=(PayLife(1), ExileCost(_BLUE_CARD)))])
card("Fierce Guardianship", "{2}{U}", "Instant", cast=[Counter(NONCREATURE)], ways=[Way("free", condition=_COMMANDER)])
card("Pact of Negation", "{0}", "Instant", cast=[Counter(), NextUpkeep((LoseGame(unless_paid="{3}{U}{U}"),))])
card("Mental Misstep", "{U/P}", "Instant", cast=[Counter(Filter(value=1))])
card("Flusterstorm", "{U}", "Instant", keywords="storm", cast=[Counter(INSTANT_OR_SORCERY, unless="{1}")])
card("An Offer You Can't Refuse", "{U}", "Instant",
     cast=[Counter(NONCREATURE), MakeToken("Treasure", 2, who=CONTROLLER)])
card("Daze", "{1}{U}", "Instant", cast=[Counter(unless="{1}")],
     ways=[Way("return", extra=(ReturnCost(of(LAND, subtypes=("Island",))),))])
card("Pyroblast", "{R}", "Instant", modes=[[Counter(Filter(colours="U"))], [Destroy(Filter(colours="U"))]])
card("Red Elemental Blast", "{R}", "Instant", modes=[[Counter(Filter(colours="U"))], [Destroy(Filter(colours="U"))]])
card("Mindbreak Trap", "{2}{U}{U}", "Instant - Trap", cast=[ExileObject(ANY, count="any", zone=STACK)],
     ways=[Way("trap", condition=AtLeast(Count(zone="cast this turn", whose=OPPONENT), 3))])
card("Commandeer", "{5}{U}{U}", "Instant", cast=[NewTargets(NONCREATURE, control=True)],
     ways=[Way("pitch", extra=(ExileCost(_BLUE_CARD, count=2),))])
card("Misdirection", "{3}{U}{U}", "Instant", cast=[NewTargets(Filter(single_target=True))],
     ways=[Way("pitch", extra=(ExileCost(_BLUE_CARD),))])
card("Deflecting Swat", "{2}{R}", "Instant", cast=[NewTargets(either(ANY, Filter(ability=True)))],
     ways=[Way("free", condition=_COMMANDER)])
card("Deadly Rollick", "{3}{B}", "Instant", cast=[ExileObject(of(CREATURE))], ways=[Way("free", condition=_COMMANDER)])
card("Snap", "{1}{U}", "Instant", cast=[Bounce(of(CREATURE)), Untap(of(LAND), 2)])
card("Chain of Vapor", "{U}", "Instant",
     cast=[Bounce(NONLAND), Unsaid("its controller may sacrifice a land to copy this", trifle=True)])
