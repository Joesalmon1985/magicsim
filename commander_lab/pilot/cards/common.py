"""Cards that many decks of the pool hold and whose text the reader does not take: described by hand."""

from .card import card
from .vocabulary import *  # noqa: F403

# ---- answers -----------------------------------------------------------------------------------------------------
card("Chaos Warp", "{2}{R}", "Instant", cast=[ExileObject(Filter()), Unsaid("its owner may get a permanent for it", trifle=True)])
card("Feed the Swarm", "{1}{B}", "Sorcery", cast=[
    Destroy(either(of(CREATURE, whose=OPPONENT), of(ENCHANTMENT, whose=OPPONENT))), LoseLife(Value("mana value", of="target"))])
card("Dispatch", "{W}", "Instant", cast=[If(AtLeast(Count(of(ARTIFACT)), 3), (ExileObject(of(CREATURE)),), (Unsaid("only taps it", trifle=True),))])
card("Return to Dust", "{2}{W}{W}", "Instant", cast=[
    ExileObject(of(ARTIFACT, ENCHANTMENT)), Unsaid("in our main phase a second one", trifle=True)])
card("Culling Ritual", "{2}{B}{G}", "Sorcery", cast=[
    Destroy(Filter(without=(LAND,), max_value=2), each=True), Unsaid("a mana for each that was destroyed", trifle=True)])
card("All Is Dust", "{7}", "Kindred Sorcery - Eldrazi", cast=[Destroy(Filter(colours="WUBRG"), each=True)])

# ---- out of the graveyard ----------------------------------------------------------------------------------------
card("Victimize", "{2}{B}", "Sorcery", extra=[Sacrifice(of(CREATURE))], cast=[                # in truth given up as it resolves
    Return(of(CREATURE, whose=YOU), to=BATTLEFIELD, count=2, but=But(tapped=True))])
card("Persist", "{1}{B}", "Sorcery", cast=[
    Return(of(CREATURE, without=("Legendary",), whose=YOU), to=BATTLEFIELD), Unsaid("with a -1/-1 counter", trifle=True)])
card("Stitch Together", "{B}{B}", "Sorcery", cast=[If(AtLeast(Count(ANY, zone=GRAVEYARD), 7), (
    Return(of(CREATURE, whose=YOU), to=BATTLEFIELD),), (Return(of(CREATURE, whose=YOU)),))])
card("Beacon of Unrest", "{3}{B}{B}", "Sorcery", cast=[Return(of(ARTIFACT, CREATURE), to=BATTLEFIELD, theirs=True), ShuffleItself()])
card("Dread Return", "{2}{B}{B}", "Sorcery", cast=[Return(of(CREATURE, whose=YOU), to=BATTLEFIELD)],
     ways=[Way("flashback", "", extra=(Sacrifice(of(CREATURE), 3),), zone=GRAVEYARD)])
card("Past in Flames", "{3}{R}", "Sorcery", cast=[
    Grant(CastFromGraveyard(INSTANT_OR_SORCERY, exiled_after=True)), Unsaid("only what is there when this resolves", trifle=True)],
     ways=[Way("flashback", "{4}{R}", zone=GRAVEYARD)])
for _name, _cost in (("Animate Dead", "{1}{B}"), ("Necromancy", "{2}{B}"), ("Dance of the Dead", "{1}{B}")):
    card(_name, _cost, "Enchantment - Aura", triggers=[Trigger(ENTERS, (Return(of(CREATURE), to=BATTLEFIELD, theirs=True),))],
         static=[Unsaid("the creature goes with it, and is a little smaller or stays tapped", trifle=True)])

# ---- cards and mana ----------------------------------------------------------------------------------------------
card("Eldritch Evolution", "{1}{G}{G}", "Sorcery", extra=[Sacrifice(of(CREATURE))],
     cast=[Search(of(CREATURE, max_value=Value("mana value", of="sacrificed", plus=2)), to=BATTLEFIELD), Unsaid("exiled afterwards", trifle=True)])
card("Neoform", "{G}{U}", "Sorcery", extra=[Sacrifice(of(CREATURE))], cast=[
    Search(of(CREATURE, max_value=Value("mana value", of="sacrificed", plus=1), min_value=Value("mana value", of="sacrificed", plus=1)), to=BATTLEFIELD)])
card("Mana Geyser", "{3}{R}{R}", "Sorcery", cast=[AddMana("R", times=Count(of(LAND, tapped=True), whose=OPPONENT))])
card("Shamanic Revelation", "{3}{G}{G}", "Sorcery", cast=[Draw(Count(of(CREATURE))), GainLife(Count(of(CREATURE, min_power=4), times=4))])
card("Fact or Fiction", "{3}{U}", "Instant", cast=[Dig(5, take=2, rest=GRAVEYARD)])
card("Infectious Inquiry", "{2}{B}", "Sorcery", cast=[Draw(2), LoseLife(2), Unsaid("each opponent gets a poison counter", trifle=True)])
card("Valakut Awakening", "{2}{R}", "Instant", back="Valakut Stoneforge", cast=[
    Unsaid("any number of cards go under the library first, and as many come", trifle=True), Draw(1)])
card("Sea Gate Restoration", "{4}{U}{U}{U}", "Sorcery", back="Sea Gate, Reborn", cast=[Draw(Count(ANY, zone=HAND, plus=1))])
card("Malakir Rebirth", "{B}", "Instant", back="Malakir Mire", cast=[
    LoseLife(2), Unsaid("our creature comes back if it dies this turn")])
card("Yawgmoth's Will", "{2}{B}", "Sorcery", cast=[
    Grant(CastFromGraveyard(exiled_after=True)), Grant(LandsFromGraveyard()), Grant(ExiledInstead(who=EACH))])
card("Inspiring Call", "{2}{G}", "Instant", cast=[
    Draw(Count(of(CREATURE, counter="+1/+1"))), Boost(0, 0, of(CREATURE, counter="+1/+1", whose=YOU), keywords=("indestructible",))])
card("Entish Restoration", "{2}{G}", "Instant", extra=[Sacrifice(of(LAND))], cast=[                # in truth given up as it resolves
    Search(of(LAND, supers=(BASIC,)), to=BATTLEFIELD, count=2, tapped=True), Unsaid("three with a creature of power four", trifle=True)])
card("Finale of Revelation", "{X}{U}{U}", "Sorcery", cast=[Draw("X"), Unsaid("more from X = 10 on", trifle=True)])
card("Tempt with Discovery", "{3}{G}", "Sorcery", cast=[Search(of(LAND), to=BATTLEFIELD), Unsaid("another for every opponent who takes one", trifle=True)])
card("Noxious Revival", "{G/P}", "Instant", cast=[Return(Filter(whose=YOU), to=TOP)])
card("Dusk // Dawn", "{2}{W}{W}", "Sorcery", cast=[
    Destroy(of(CREATURE, min_power=3), each=True), Unsaid("the other half, cast from the graveyard, brings small creatures back", trifle=True)])
card("Genesis Wave", "{X}{G}{G}{G}", "Sorcery", cast=[Dig("X", Filter(without=(INSTANT, SORCERY)), to=BATTLEFIELD, take="X", rest=GRAVEYARD)])
card("Animist's Awakening", "{X}{G}", "Sorcery", cast=[Dig("X", of(LAND), to=BATTLEFIELD, take="X", tapped=True)])
card("Teferi's Protection", "{2}{W}", "Instant", cast=[
    Grant(Protection(), lasts="our next turn"), Unsaid("all we have phases out until then", trifle=True)])
card("Inkshield", "{3}{W}{B}", "Instant", cast=[Grant(Protection()), Unsaid("an Inkling for each damage prevented", trifle=True)])
card("Comeuppance", "{3}{W}", "Instant", cast=[Grant(Protection()), Unsaid("it goes back to where it came from", trifle=True)])
card("Riot Control", "{2}{W}", "Instant", cast=[GainLife(Count(of(CREATURE), whose=OPPONENT)), Grant(Protection())])
card("Moonmist", "{1}{G}", "Instant", cast=[Grant(Protection(who=EACH)), Unsaid("Wolves and Werewolves still deal it", trifle=True)])

# ---- mana, copies, answers whose sentence is read by nobody else ---------------------------------------------------
card("High Tide", "{U}", "Instant", cast=[Grant(MoreMana(Filter(subtypes=("Island",), whose=YOU), "U")), Unsaid("for the opponents too", trifle=True)])
card("Sacrifice", "{B}", "Instant", extra=[Sacrifice(of(CREATURE))], cast=[AddMana("B", times=Value("mana value", of="sacrificed"))])
card("Harvest Season", "{2}{G}", "Sorcery", cast=[
    Search(of(LAND, supers=(BASIC,)), to=BATTLEFIELD, count=Count(of(CREATURE, tapped=True)), tapped=True)])
card("Rishkar's Expertise", "{4}{G}{G}", "Sorcery", cast=[
    Draw(Value("power", of=of(CREATURE, whose=YOU))), Unsaid("a spell of value five or less for nothing", trifle=True)])
card("Grisly Salvage", "{B}{G}", "Instant", cast=[Dig(5, either(of(CREATURE), of(LAND)), rest=GRAVEYARD)])
for _name, _what in (("Molten Duplication", of(ARTIFACT, CREATURE, whose=YOU)), ("Twinflame", of(CREATURE, whose=YOU))):
    card(_name, "{1}{R}", "Sorcery", cast=[MakeToken(copy_of=_what, but=But(keywords=("haste",), until="end step"))])
card("Soul Partition", "{1}{W}", "Instant", cast=[ExileObject(Filter(without=(LAND,))), Unsaid("its owner may still play it, for two more", trifle=True)])
card("Vraska's Fall", "{2}{B}", "Instant", cast=[
    MakeSacrifice(of(CREATURE, PLANESWALKER), OPPONENTS), Unsaid("and a poison counter", trifle=True)])
card("Sylvan Library", "{1}{G}", "Enchantment", triggers=[Trigger(DRAW_STEP, (May((
    Draw(), Unsaid("two cards; those we do not pay four life for go back on top", trifle=True))),))])
card("Aetherize", "{3}{U}", "Instant", cast=[Grant(Protection()), Unsaid("the attackers go back to their owners' hands", trifle=True)])
card("Artifact Mutation", "{R}{G}", "Instant", cast=[Destroy(of(ARTIFACT)), Unsaid("Saprolings, as many as it cost", trifle=True)])
