"""Instants and sorceries, Mnemonic Betrayal to Worldly Tutor."""

from .card import card
from .vocabulary import *  # noqa: F403

_BLUE_CARD = Filter(colours="U", other=True)
_NO_REGENERATION = Unsaid("it cannot be regenerated", trifle=True)

# ---- search ------------------------------------------------------------------------------------------------------
card("Sylvan Scrying", "{1}{G}", "Sorcery", cast=[Search(of(LAND))])
card("Worldly Tutor", "{G}", "Instant", cast=[Search(of(CREATURE), to=TOP)])
card("Reshape", "{X}{U}{U}", "Sorcery", extra=[Sacrifice(of(ARTIFACT))],
     cast=[Search(of(ARTIFACT, max_value="X"), to=BATTLEFIELD)])
card("Transmute Artifact", "{U}{U}", "Sorcery", cast=[
    MakeSacrifice(of(ARTIFACT), who=YOU), Search(of(ARTIFACT), to=BATTLEFIELD, pay_above=Value("mana value", of="sacrificed"))])
card("Nature's Rhythm", "{X}{G}{G}", "Sorcery", cast=[Search(of(CREATURE, max_value="X"), to=BATTLEFIELD)],
     ways=[Way("harmonize", "{X}{G}{G}{G}{G}", zone=GRAVEYARD, then=(
         Unsaid("we may tap one creature: its power pays that much of the generic mana", trifle=True),))])
card("Scheming Symmetry", "{B}", "Sorcery", cast=[
    Search(to=TOP), Search(to=TOP, who=OPPONENT), Unsaid("two opponents may be chosen instead of us and one", trifle=True)])
card("Praetor's Grasp", "{1}{B}{B}", "Sorcery", cast=[Unsaid(
    "find a card in target opponent's library, exiled face down: we may look at it and play it, for its cost, while it is exiled")])

# ---- answers -----------------------------------------------------------------------------------------------------
card("Spell Snare", "{U}", "Instant", cast=[Counter(Filter(value=2))])
card("Swan Song", "{U}", "Instant", cast=[Counter(of(ENCHANTMENT, INSTANT, SORCERY)), MakeToken("Bird", who=CONTROLLER)])
card("Strix Serenade", "{U}", "Instant", cast=[Counter(of(ARTIFACT, CREATURE, PLANESWALKER)), MakeToken("Bird", who=CONTROLLER)])
card("Trickbind", "{1}{U}", "Instant", keywords="split_second", cast=[
    Counter(Filter(ability=True)),
    Unsaid("if it came from a permanent, that permanent's activated abilities cannot be activated this turn", trifle=True)])
card("Redirect Lightning", "{R}", "Instant - Lesson", extra=[PayLife(5)], ways=[Way("pay", "{2}{R}", instead=True)],
     cast=[NewTargets(either(Filter(single_target=True), Filter(ability=True, single_target=True)))])
card("Sink into Stupor", "{1}{U}{U}", "Instant", back="Soporific Springs",
     cast=[Bounce(Filter(without=(LAND,), whose=OPPONENT), zones=(BATTLEFIELD, STACK))])
card("Snapback", "{1}{U}", "Instant", cast=[Bounce(of(CREATURE))], ways=[Way("pitch", extra=(ExileCost(_BLUE_CARD),))])
card("This Town Ain't Big Enough", "{4}{U}", "Instant",
     cast=[Bounce(NONLAND, 2, up_to=True)],
     ways=[Way("own target", "{1}{U}", condition=Was("a target is ours"))])
card("Snuff Out", "{3}{B}", "Instant", cast=[Destroy(of(CREATURE, without=("B",))), _NO_REGENERATION],
     ways=[Way("life", extra=(PayLife(4),), condition=AtLeast(Count(Filter(subtypes=("Swamp",))), 1))])
card("Pongify", "{U}", "Instant", cast=[Destroy(of(CREATURE)), _NO_REGENERATION, MakeToken("Ape", who=CONTROLLER)])
card("Swords to Plowshares", "{W}", "Instant",
     cast=[ExileObject(of(CREATURE)), GainLife(Value("power", of="target"), who=CONTROLLER)])
card("Toxic Deluge", "{2}{B}", "Sorcery", extra=[PayLife("X")], cast=[Boost(Value("X", times=-1), Value("X", times=-1), what=of(CREATURE))])

# ---- a turn without answers --------------------------------------------------------------------------------------
card("Silence", "{W}", "Instant", cast=[Grant(Forbid(CAST, who=OPPONENTS))])
card("Orim's Chant", "{W}", "Instant", optional=[Way("kicked", "{W}{W}")], cast=[
    Grant(Forbid(CAST, who="target")), If(Was("kicked"), (Grant(Forbid(ATTACK_WITH, what=of(CREATURE))),))])
card("Veil of Summer", "{G}", "Instant", cast=[
    If(AtLeast(Count(Filter(colours="UB"), zone="cast this turn", whose=OPPONENT), 1), (Draw(),)), Grant(NoCounter()),
    Grant(Protection(what=ANY, colours="UB"))])

# ---- graveyards, copies and the rest -----------------------------------------------------------------------------
card("Reanimate", "{B}", "Sorcery", cast=[
    Return(of(CREATURE), to=BATTLEFIELD, theirs=True), LoseLife(Value("mana value", of="target"))])
card("Shallow Grave", "{1}{B}", "Instant", cast=[
    Return(of(CREATURE), to=BATTLEFIELD, top=True, but=But(keywords=("haste",), until="end step"))])
card("Sevinne's Reclamation", "{2}{W}", "Sorcery", ways=[Way("flashback", "{4}{W}", zone=GRAVEYARD)], cast=[
    Return(Filter(without=(INSTANT, SORCERY), max_value=3, whose=YOU), to=BATTLEFIELD),
    If(Was("cast from a graveyard"), (NewTargets(SELF, copy=True),))])
card("Mnemonic Betrayal", "{1}{U}{B}", "Sorcery", cast=[
    ExileObject(Filter(whose=OPPONENT), zone=GRAVEYARD, each=True),
    Unsaid("this turn we may cast spells from among those cards, with mana of any type"),
    Unsaid("at the next end step the cards still exiled return to their graveyards; this spell is exiled", trifle=True)])
card("Will of the Jeskai", "{3}{R}", "Sorcery", choose_all_if=AtLeast(Count(Filter(name="our commander")), 1),
     modes=[[NewHands(5, may=True)], [Grant(CastFromGraveyard(INSTANT_OR_SORCERY, exiled_after=True)),
                                      Unsaid("only cards that are in our graveyard when this resolves, none that come later", trifle=True)]])
card("Twincast", "{U}{U}", "Instant", cast=[NewTargets(INSTANT_OR_SORCERY, copy=True)])
