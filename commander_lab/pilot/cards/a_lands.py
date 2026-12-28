"""Lands, Bayou to Island."""

from .card import card
from .mana import _SHOCK, _dual, _fetch, _tap
from .vocabulary import *  # noqa: F403

_dual("Bayou", "Swamp Forest", "B", "G")
_dual("Breeding Pool", "Forest Island", "G", "U", _SHOCK)
_dual("Godless Shrine", "Plains Swamp", "W", "B", _SHOCK)
_dual("Hallowed Fountain", "Plains Island", "W", "U", _SHOCK)
card("Hedge Maze", "", "Land - Forest Island", abilities=[_tap("G"), _tap("U")], enters=[EntersTapped()],
     triggers=[Trigger(ENTERS, (Unsaid("surveil 1", trifle=True),))])
_fetch("Flooded Strand", "Plains", "Island")
card("Forest", "", "Basic Land - Forest", abilities=[_tap("G")])
card("Island", "", "Basic Land - Island", abilities=[_tap("U")])
card("Dryad Arbor", "", "Land Creature - Forest Dryad", pt="1/1", extra_colours="G", abilities=[_tap("G")])

card("Exotic Orchard", "", "Land", abilities=[_tap(any=1, among="opponents' lands")])
card("Forbidden Orchard", "", "Land", abilities=[_tap(any=1)],
     triggers=[Trigger(TAPPED, (MakeToken("Spirit", who=OPPONENT),))],
     static=[Unsaid("the Spirit comes only when it is tapped for mana", trifle=True)])
card("Cavern of Souls", "", "Land", abilities=[_tap("C"), _tap(any=1, only=of(CREATURE), only_spells=True)],
     static=[Unsaid("a creature type is chosen on entering: the coloured mana is for creature spells of that type only"),
             Unsaid("a spell paid with the coloured mana cannot be countered", trifle=True)])
card("Gaea's Cradle", "", "Legendary Land", abilities=[_tap("G", times=Count(of(CREATURE)))])
card("Deserted Temple", "", "Land",
     abilities=[_tap("C"), Ability("untap", "{1}", extra=(TAP,), effects=(Untap(of(LAND), exactly=True),))])
card("Emergence Zone", "", "Land",
     abilities=[_tap("C"), Ability("flash", "{1}", extra=(TAP, Sacrifice()), effects=(Grant(AsFlash()),))])
card("Boseiju, Who Endures", "", "Legendary Land", abilities=[_tap("G"), Ability(
    "channel", "{1}{G}", extra=(DiscardCost(SELF),), zone=HAND, cheaper_by=Count(of(CREATURE, supers=(LEGENDARY,))),
    effects=(Destroy(either(of(ARTIFACT, ENCHANTMENT, whose=OPPONENT), of(LAND, without=(BASIC,), whose=OPPONENT))),
             Search(of(LAND, subtypes=("Plains", "Island", "Swamp", "Mountain", "Forest")), to=BATTLEFIELD, who=CONTROLLER)))],
     static=[Unsaid("channel: the opponent may decline the search", trifle=True)])
