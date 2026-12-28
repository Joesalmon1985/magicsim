"""Lands, Minamo to Yavimaya Coast, and the land on the other side of Sink into Stupor."""

from .card import card
from .mana import _dual, _fetch, _tap
from .vocabulary import *  # noqa: F403

_LEGEND = of(CREATURE, supers=(LEGENDARY,))
_TWO_OPPONENTS = EntersTapped(unless=AtLeast(Count(zone="players", whose=OPPONENT), 2))
_HURTS = Damage(1, to=YOU)


def _pain(mana: str) -> Ability:
    return Ability(mana, extra=(TAP,), effects=(AddMana(mana), _HURTS))


_dual("Plateau", "Mountain Plains", "R", "W")
_dual("Savannah", "Forest Plains", "G", "W")
_dual("Scrubland", "Plains Swamp", "W", "B")
_dual("Taiga", "Forest Mountain", "G", "R")
_dual("Tundra", "Plains Island", "W", "U")
_fetch("Windswept Heath", "Forest", "Plains")
card("Morphic Pool", "", "Land", abilities=[_tap("U"), _tap("B")], enters=[_TWO_OPPONENTS])
card("Sea of Clouds", "", "Land", abilities=[_tap("U"), _tap("W")], enters=[_TWO_OPPONENTS])
card("Vault of Champions", "", "Land", abilities=[_tap("W"), _tap("B")], enters=[_TWO_OPPONENTS])
card("Yavimaya Coast", "", "Land", abilities=[_tap("C"), _pain("G"), _pain("U")])
card("Tarnished Citadel", "", "Land",
     abilities=[_tap("C"), Ability("any", extra=(TAP,), effects=(AddMana(any=1), Damage(3, to=YOU)))])
card("Waterlogged Grove", "", "Land", abilities=[
    _tap("G", extra=(PayLife(1),)), _tap("U", extra=(PayLife(1),)),
    Ability("draw", "{1}", extra=(TAP, Sacrifice()), effects=(Draw(),))])
card("Soporific Springs", "", "Land", abilities=[_tap("U")], enters=[EntersTapped(unless=PayLife(3))])

card("Minamo, School at Water's Edge", "", "Legendary Land", abilities=[
    _tap("U"), Ability("untap", "{U}", extra=(TAP,), effects=(Untap(Filter(supers=(LEGENDARY,)), exactly=True),))])
card("Mistrise Village", "", "Land", enters=[EntersTapped(unless=AtLeast(Count(Filter(subtypes=("Mountain", "Forest"))), 1))],
     abilities=[_tap("U"), Ability("protect", "{U}", extra=(TAP,), effects=(
         Grant(NoCounter(), YOU, lasts="next spell"),))])
card("Mount Doom", "", "Legendary Land", abilities=[
    _tap("B", extra=(PayLife(1),)), _tap("R", extra=(PayLife(1),)),
    Ability("ping", "{1}{B}{R}", extra=(TAP,), effects=(Damage(1, to="each opponent"),)),
    Ability("destroy", "{5}{B}{R}", extra=(TAP, Sacrifice(), Sacrifice(of(ARTIFACT, supers=(LEGENDARY,)))), sorcery_speed=True,
            effects=(Destroy(of(CREATURE), each=True), Unsaid("up to two creatures we choose are spared", trifle=True)))])
card("Shifting Woodland", "", "Land", enters=[EntersTapped(unless=AtLeast(Count(Filter(subtypes=("Forest",))), 1))],
     abilities=[_tap("G"), Ability("copy", "{2}{G}{G}", condition=AtLeast(CardTypes(), 4), effects=(
         BecomeCopy(Filter(without=(INSTANT, SORCERY)), zone=GRAVEYARD),))])
card("Sokenzan, Crucible of Defiance", "", "Legendary Land", abilities=[_tap("R"), Ability(
    "channel", "{3}{R}", extra=(DiscardCost(SELF),), zone=HAND, cheaper_by=Count(_LEGEND),
    effects=(MakeToken("Spirit", 2), Unsaid("the Spirits have haste until end of turn", trifle=True)))])
card("Talon Gates of Madara", "", "Land - Gate",
     triggers=[Trigger(ENTERS, (Unsaid("up to one target creature phases out", trifle=True),))],
     abilities=[_tap("C"), _tap(any=1, cost="{1}"),
                Ability("put", "{4}", zone=HAND, effects=(PutFromHand(Filter(name=SELF)),))])
card("Tolaria West", "", "Land", enters=[EntersTapped()], abilities=[_tap("U"),
             Ability("transmute", "{1}{U}{U}", extra=(DiscardCost(SELF),), zone=HAND, sorcery_speed=True,
                        effects=(Search(Filter(value="same")),))])
card("Treasure Vault", "", "Artifact Land", abilities=[
    _tap("C"), Ability("treasures", "{X}{X}", extra=(TAP, Sacrifice()), effects=(MakeToken("Treasure", "X"),))])
card("Urza's Saga", "", "Enchantment Land - Urza's Saga", enters=[EntersWith("lore")], triggers=[
    Trigger("chapter 1", (Unsaid("it gains the first ability below", trifle=True),)),
    Trigger("chapter 2", (Unsaid("it gains the second ability below", trifle=True),)),
    Trigger("chapter 3", (Search(of(ARTIFACT, max_value=1, without=tuple(COLOURS)), to=BATTLEFIELD), MakeSacrifice(Filter(name=SELF), who=YOU)))],
     static=[HasAbility(SELF, Ability("C", extra=(TAP,), effects=(AddMana("C"),), condition=AtLeast(Counters("lore"), 1))),
             HasAbility(SELF, Ability("construct", "{2}", extra=(TAP,), effects=(MakeToken("Construct"),),
                                      condition=AtLeast(Counters("lore"), 2))),
             Unsaid("a lore counter as it enters and after each of our draw steps; sacrificed once chapter 3 is done", trifle=True)])
