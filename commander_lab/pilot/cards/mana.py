"""Lands, rocks and rituals."""

from .card import card
from .vocabulary import *  # noqa: F403 - the vocabulary is the language of this file
from .vocabulary import Ability as _A


def _tap(mana: str = "", key: str = "", extra: tuple = (), cost: str = "", **more) -> _A:
    """{T}: add mana. The key is what it makes."""
    return _A(key or mana or "any", cost=cost, extra=(TAP, *extra), effects=(AddMana(mana, **more),))


def _dual(name: str, line: str, a: str, b: str, *enters) -> None:
    card(name, "", f"Land - {line}", abilities=[_tap(a), _tap(b)], enters=list(enters))


_SHOCK = EntersTapped(unless=PayLife(2))
_dual("Badlands", "Swamp Mountain", "B", "R")
_dual("Underground Sea", "Island Swamp", "U", "B")
_dual("Volcanic Island", "Island Mountain", "U", "R")
_dual("Tropical Island", "Forest Island", "G", "U")
_dual("Blood Crypt", "Swamp Mountain", "B", "R", _SHOCK)
_dual("Steam Vents", "Island Mountain", "U", "R", _SHOCK)
_dual("Watery Grave", "Island Swamp", "U", "B", _SHOCK)
card("Rejuvenating Springs", "", "Land", abilities=[_tap("G"), _tap("U")],
     enters=[EntersTapped(unless=AtLeast(Count(zone="players", whose=OPPONENT), 2))])


def _fetch(name: str, a: str, b: str) -> None:
    card(name, "", "Land", abilities=[Ability("fetch", extra=(TAP, PayLife(1), Sacrifice()),
                                              effects=(Search(of(LAND, subtypes=(a, b)), to=BATTLEFIELD),))])


_fetch("Arid Mesa", "Mountain", "Plains")
_fetch("Bloodstained Mire", "Swamp", "Mountain")
_fetch("Marsh Flats", "Plains", "Swamp")
_fetch("Misty Rainforest", "Forest", "Island")
_fetch("Polluted Delta", "Island", "Swamp")
_fetch("Scalding Tarn", "Island", "Mountain")
_fetch("Verdant Catacombs", "Swamp", "Forest")
_fetch("Wooded Foothills", "Mountain", "Forest")

card("Ancient Tomb", "", "Land", abilities=[Ability("CC", extra=(TAP,), effects=(AddMana("CC"), Damage(2, to=YOU)))])
card("City of Brass", "", "Land", abilities=[_tap(any=1)], triggers=[Trigger(TAPPED, (Damage(1, to=YOU),))])
card("City of Traitors", "", "Land", abilities=[_tap("CC")],
     triggers=[Trigger(LAND_PLAYED, (MakeSacrifice(Filter(name=SELF), who=YOU),), what=Filter(other=True))])
card("Command Tower", "", "Land", abilities=[_tap(any=1, among="identity")])
card("Gemstone Caverns", "", "Legendary Land",
     abilities=[Ability("mana", extra=(TAP,),
                        effects=(If(AtLeast(Counters("luck"), 1), (AddMana(any=1),), (AddMana("C"),)),))])
card("Mana Confluence", "", "Land", abilities=[_tap(any=1, extra=(PayLife(1),))])
card("Starting Town", "", "Land - Town", abilities=[_tap("C"), _tap(any=1, extra=(PayLife(1),))],
     enters=[EntersTapped(unless=TurnIs(YOU, first=3))])
card("Phyrexian Tower", "", "Legendary Land", abilities=[_tap("C"), _tap("BB", extra=(Sacrifice(of(CREATURE)),))])
card("Otawara, Soaring City", "", "Legendary Land", abilities=[_tap("U"), Ability(
    "channel", "{3}{U}", extra=(DiscardCost(SELF),), zone=HAND, cheaper_by=Count(of(CREATURE, supers=(LEGENDARY,))),
    effects=(Bounce(of(ARTIFACT, CREATURE, ENCHANTMENT, PLANESWALKER)),))])

# ---- artifacts ---------------------------------------------------------------------------------------------------
card("Lotus Petal", "{0}", "Artifact", abilities=[_tap(any=1, extra=(Sacrifice(),))])
card("Lion's Eye Diamond", "{0}", "Artifact",
     abilities=[Ability("any", extra=(DiscardCost("hand"), Sacrifice()), effects=(AddMana(any=3),))])
card("Chrome Mox", "{0}", "Artifact", enters=[Imprint(Filter(without=(ARTIFACT, LAND)))],
     abilities=[_tap(any=1, among="imprint")])
card("Mox Diamond", "{0}", "Artifact", enters=[EntersOnlyIf(DiscardCost(of(LAND)))], abilities=[_tap(any=1)])
card("Mox Amber", "{0}", "Legendary Artifact", abilities=[_tap(any=1, among="legends")])
card("Mox Opal", "{0}", "Legendary Artifact", abilities=[
    Ability("any", extra=(TAP,), effects=(AddMana(any=1),), condition=AtLeast(Count(of(ARTIFACT)), 3))])
card("Sol Ring", "{1}", "Artifact", abilities=[_tap("CC")])
card("Mana Vault", "{1}", "Artifact", static=[StaysTapped()], abilities=[_tap("CCC")],
     triggers=[Trigger(UPKEEP, (May((Untap(ANY),), cost="{4}"),)),
               Trigger(DRAW_STEP, (Damage(1, to=YOU),), condition=Was("tapped"))])
card("Grim Monolith", "{2}", "Artifact", static=[StaysTapped()],
     abilities=[_tap("CCC"), Ability("untap", "{4}", effects=(Untap(Filter(name=SELF)),))])
card("Basalt Monolith", "{3}", "Artifact", static=[StaysTapped()],
     abilities=[_tap("CCC"), Ability("untap", "{3}", effects=(Untap(Filter(name=SELF)),))])
card("Arcane Signet", "{2}", "Artifact", abilities=[_tap(any=1, among="identity")])
card("Simic Signet", "{2}", "Artifact", abilities=[_tap("GU", cost="{1}")])
card("Springleaf Drum", "{1}", "Artifact", abilities=[_tap(any=1, extra=(TapOther(of(CREATURE)),))])
card("Paradise Mantle", "{0}", "Artifact - Equipment",
     static=[HasAbility("equipped", _tap(any=1))],
     abilities=[Ability("equip", "{1}", sorcery_speed=True, effects=(Unsaid("attached to target creature we control"),))])

# ---- rituals -----------------------------------------------------------------------------------------------------
card("Dark Ritual", "{B}", "Instant", cast=[AddMana("BBB")])
card("Cabal Ritual", "{1}{B}", "Instant",
     cast=[If(AtLeast(Count(zone=GRAVEYARD), 7), (AddMana("BBBBB"),), (AddMana("BBB"),))])
card("Culling the Weak", "{B}", "Instant", extra=[Sacrifice(of(CREATURE))], cast=[AddMana("BBBB")])
card("Infernal Plunge", "{R}", "Sorcery", extra=[Sacrifice(of(CREATURE))], cast=[AddMana("RRR")])
card("Rite of Flame", "{R}", "Sorcery", cast=[AddMana("RR")])        # one copy a deck: no second Rite in our graveyard
card("Rain of Filth", "{B}", "Instant",
     cast=[Grant(Ability("filth", extra=(Sacrifice(),), effects=(AddMana("B"),)), what=of(LAND, whose=YOU))])
card("Strike It Rich", "{R}", "Sorcery", cast=[MakeToken("Treasure")], ways=[Way("flashback", "{2}{R}", zone=GRAVEYARD)])
card("Jeska's Will", "{2}{R}", "Sorcery", choose_all_if=AtLeast(Count(Filter(name="our commander")), 1),
     modes=[[AddMana("R", times=Count(zone=HAND, whose="target"))], [ExileTopToPlay(3)]])
card("Simian Spirit Guide", "{2}{R}", "Creature - Ape Spirit", pt="2/2",
     abilities=[Ability("R", extra=(ExileCost(SELF),), zone=HAND, effects=(AddMana("R"),))])
card("Dramatic Reversal", "{1}{U}", "Instant", cast=[Untap(Filter(without=(LAND,), whose=YOU), each=True)])

card("Treasure", "", "Artifact - Treasure", abilities=[_tap(any=1, extra=(Sacrifice(),))])
