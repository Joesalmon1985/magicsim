"""Instants and sorceries, Abrupt Decay to Louisoix's Sacrifice."""

from .card import card
from .vocabulary import *  # noqa: F403

_THEIR_NONLAND = Filter(without=(LAND,), whose=OPPONENT)

# ---- search and draw ---------------------------------------------------------------------------------------------
card("Brainstorm", "{U}", "Instant", cast=[Draw(3), PutFromHand(ANY, to=TOP, count=2)])
card("Careful Study", "{U}", "Sorcery", cast=[Draw(2), Discard(2)])
card("Crop Rotation", "{G}", "Instant", extra=[Sacrifice(of(LAND))], cast=[Search(of(LAND), to=BATTLEFIELD)])
card("Eladamri's Call", "{G}{W}", "Instant", cast=[Search(of(CREATURE))])
card("Enlightened Tutor", "{W}", "Instant", cast=[Search(of(ARTIFACT, ENCHANTMENT), to=TOP)])
card("Entomb", "{B}", "Instant", cast=[Search(to=GRAVEYARD)])
card("Fabricate", "{2}{U}", "Sorcery", cast=[Search(of(ARTIFACT))])
card("Finale of Devastation", "{X}{G}{G}", "Sorcery", cast=[
    Search(of(CREATURE, max_value="X"), to=BATTLEFIELD), Unsaid("the card may come from our graveyard instead"),
    If(AtLeast("X", 10), (Boost("X", "X", what=of(CREATURE, whose=YOU), keywords=("haste",)),))])
card("Gifts Ungiven", "{3}{U}", "Instant", cast=[Unsaid(
    "find up to four cards of different names: target opponent puts two into our graveyard, the rest come to hand; "
    "with two or fewer found all go to the graveyard")])
card("Green Sun's Zenith", "{X}{G}", "Sorcery", cast=[
    Search(of(CREATURE, colours="G", max_value="X"), to=BATTLEFIELD), Unsaid("this card is shuffled into the library")])
card("Grim Tutor", "{1}{B}{B}", "Sorcery", cast=[Search(), LoseLife(3)])
card("Intuition", "{2}{U}", "Instant", cast=[Unsaid(
    "find three cards: target opponent chooses the one that comes to hand, the others go to our graveyard")])
card("Lim-Dûl's Vault", "{U}{B}", "Instant", cast=[Unsaid(
    "look at the top five; for 1 life each time put them on the bottom and see the next five; shuffle, the last five on top")])

# ---- answers -----------------------------------------------------------------------------------------------------
card("Abrupt Decay", "{B}{G}", "Instant", keywords="uncounterable", cast=[Destroy(Filter(without=(LAND,), max_value=3))])
card("Angel's Grace", "{W}", "Instant", keywords="split_second", cast=[
    Unsaid("this turn we cannot lose and opponents cannot win"),
    Unsaid("this turn damage does not bring us below 1 life; loss of life does")])
card("Cyclonic Rift", "{1}{U}", "Instant", ways=[Way("overload", "{6}{U}")],
     cast=[If(Was("overload"), (Bounce(_THEIR_NONLAND, each=True),), (Bounce(_THEIR_NONLAND),))])
card("Dismember", "{1}{B/P}{B/P}", "Instant", cast=[Boost(-5, -5, what=of(CREATURE)), Unsaid("one target creature, not all")])
card("Dispel", "{U}", "Instant", cast=[Counter(of(INSTANT))])
card("Extirpate", "{B}", "Instant", keywords="split_second", cast=[
    ExileObject(Filter(without=(BASIC,)), zone=GRAVEYARD),
    Unsaid("and every card of that name in its owner's graveyard, hand and library")])
card("Flare of Denial", "{1}{U}{U}", "Instant", cast=[Counter()],
     ways=[Way("sacrifice", extra=(Sacrifice(of(CREATURE, colours="U", token=False)),))])
card("Force of Negation", "{1}{U}{U}", "Instant",
     cast=[Counter(NONCREATURE), Unsaid("the countered spell is exiled")],
     ways=[Way("pitch", extra=(ExileCost(Filter(colours="U", other=True)),), condition=TurnIs(OPPONENT))])
card("Into the Flood Maw", "{U}", "Instant",
     optional=[Way("gift", cost=None, then=(MakeToken("Fish", who=OPPONENT), Unsaid("the Fish is tapped")))],
     cast=[If(Was("gift"), (Bounce(_THEIR_NONLAND),), (Bounce(of(CREATURE, whose=OPPONENT)),))])
card("Louisoix's Sacrifice", "{U}", "Instant", extra=[Sacrifice(of(CREATURE, supers=(LEGENDARY,)))],
     cast=[Counter(either(NONCREATURE, Filter(ability=True)))], ways=[Way("pay", "{2}{U}")],
     static=[Unsaid("way pay: the {2} replaces the sacrifice")])

# ---- copies and the rest -----------------------------------------------------------------------------------------
card("Chatterstorm", "{1}{G}", "Sorcery", keywords="storm", cast=[MakeToken("Squirrel")])
card("Flare of Duplication", "{1}{R}{R}", "Instant", cast=[NewTargets(INSTANT_OR_SORCERY, copy=True)],
     ways=[Way("sacrifice", extra=(Sacrifice(of(CREATURE, colours="R", token=False)),))])
card("Flash Photography", "{2}{U}{U}", "Sorcery", cast=[MakeToken("", copy_of=ANY)],
     ways=[Way("flashback", "{4}{U}{U}", zone=GRAVEYARD)],
     static=[Unsaid("it may be cast as though it had flash if it targets a permanent we control")])
card("Flashback", "{R}", "Instant", cast=[Grant(CastFromGraveyard(INSTANT_OR_SORCERY, exiled_after=True, per_turn=1)),
                                          Unsaid("only the one card targeted on casting")])
card("Legolas's Quick Reflexes", "{G}", "Instant", keywords="split_second", cast=[
    Untap(of(CREATURE)), Unsaid("until end of turn it has hexproof, reach, and whenever it becomes tapped it deals damage "
                                "equal to its power to up to one target creature")])
