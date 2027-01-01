"""More cards that many decks of the pool hold and whose text the reader does not take."""

from .card import card
from .vocabulary import *  # noqa: F403

# ---- spells ------------------------------------------------------------------------------------------------------
card("Dark Deal", "{2}{B}", "Sorcery", cast=[NewHands(Count(ANY, zone=HAND, plus=-1)), Unsaid("each draws one less than it held", trifle=True)])
card("Shatterskull Smashing", "{X}{R}{R}", "Sorcery", back="Shatterskull, the Hammer Pass", cast=[
    Damage("X", to=of(CREATURE, PLANESWALKER)), Unsaid("divided between two; twice as much from X = 6", trifle=True)])
card("Torment of Hailfire", "{X}{B}{B}", "Sorcery", cast=[
    MakeSacrifice(NONLAND, OPPONENTS, "X"), Unsaid("or a card, or three life: they choose", trifle=True)])
card("Wear // Tear", "{1}{R}", "Instant", cast=[Destroy(of(ARTIFACT)), Unsaid("the other half destroys an enchantment", trifle=True)])
card("Approach of the Second Sun", "{6}{W}", "Sorcery", cast=[
    GainLife(7), Draw(), Unsaid("it goes under six cards of the library, and cast a second time it wins", trifle=True)])
card("Winds of Rath", "{3}{W}{W}", "Sorcery", cast=[Destroy(of(CREATURE), each=True), Unsaid("not the enchanted ones", trifle=True)])
card("Slaughter the Strong", "{1}{W}{W}", "Sorcery", cast=[
    Destroy(of(CREATURE, min_power=5), each=True), Unsaid("each keeps creatures with power four in all", trifle=True)])
card("Selective Obliteration", "{3}{C}{C}", "Sorcery", cast=[
    ExileObject(Filter(colours="WUBRG"), each=True), Unsaid("each keeps what has only the colour chosen", trifle=True)])
card("Kozilek's Command", "{X}{C}{C}", "Kindred Instant - Eldrazi", cast=[Choose((
    (MakeToken("Eldrazi Spawn", "X"),), (Scry("X"), Draw()), (ExileObject(of(CREATURE, max_value="X")),)), least=2, most=2)])
card("Devastating Onslaught", "{X}{X}{R}", "Sorcery", cast=[
    MakeToken(count="X", copy_of=of(ARTIFACT, CREATURE, whose=YOU), but=But(keywords=("haste",), until="end step"))])
card("Drown in the Loch", "{U}{B}", "Instant", cast=[Choose((
    (Counter(Filter(max_value=Count(ANY, zone=GRAVEYARD, whose=OPPONENT))),),
    (Destroy(of(CREATURE, max_value=Count(ANY, zone=GRAVEYARD, whose=OPPONENT))),))), Unsaid("counted for the one it hits only", trifle=True)])
card("Fire Covenant", "{1}{B}{R}", "Instant", extra=[PayLife("X")], cast=[
    Damage("X", to=of(CREATURE)), Unsaid("divided among any number", trifle=True)])
card("Living Death", "{3}{B}{B}", "Sorcery", cast=[ChangePlaces(of(CREATURE))])
card("Living End", None, "Sorcery", cast=[ChangePlaces(of(CREATURE))])

# ---- permanents --------------------------------------------------------------------------------------------------
card("War Room", None, "Land", abilities=[
    Ability("C", extra=(TAP,), effects=(AddMana("C"),)),
    Ability("draw", "{3}", (TAP, PayLife(2)), (Draw(), Unsaid("one life for each colour of our commanders", trifle=True)))])
card("Mystic Sanctuary", None, "Land - Island", enters=[EntersTapped(unless=AtLeast(Count(Filter(subtypes=("Island",))), 3))],
     abilities=[Ability("U", extra=(TAP,), effects=(AddMana("U"),))],
     triggers=[Trigger(ENTERS, (May((Return(INSTANT_OR_SORCERY, to=TOP),)),), condition=AtLeast(Count(Filter(subtypes=("Island",))), 4))])
card("Field of the Dead", None, "Land", enters=[EntersTapped()], abilities=[Ability("C", extra=(TAP,), effects=(AddMana("C"),))],
     triggers=[Trigger(ENTERS, (MakeToken("Zombie"),), what=of(LAND, whose=YOU), condition=AtLeast(Count(of(LAND)), 7))],
     static=[Unsaid("only lands of different names count", trifle=True)])
card("Land Tax", "{W}", "Enchantment", triggers=[Trigger(UPKEEP, (May((Search(of(LAND, supers=(BASIC,)), count=3),)),),
                                                         condition=AtLeast(Count(of(LAND), whose=OPPONENT), Count(of(LAND), times=3, plus=1)))],
     static=[Unsaid("if one opponent has more lands than we", trifle=True)])

# ---- two halves --------------------------------------------------------------------------------------------------
# By the half that is worth casting from the hand; the other one is a remark. The second half is a way of its own, so that the
# engine's question which half is answered with its name. Of a room: the first door, which its casting opens.
_HALF = "the other half"
for _name, _cost, _type, _does in (
        ("Farm // Market", "{2}{W}", "Instant", (Unsaid("destroys an attacking or blocking creature"),)),
        ("Commit // Memory", "{3}{U}", "Instant", (Bounce(of(NONLAND)),)),
        ("Dead // Gone", "{R}", "Instant", (Damage(2, to=of(CREATURE)),)),
        ("Expansion // Explosion", "{U/R}{U/R}", "Instant", (Unsaid("copies an instant or sorcery of mana value four or less"),))):
    card(_name, _cost, _type, cast=[*_does, Unsaid(_HALF, trifle=True)])
card("Invert // Invent", None, "Instant", cast=[Search(of(INSTANT)), Search(of(SORCERY)), Unsaid(_HALF, trifle=True)], ways=[Way("invent", "{4}{U}{R}")])
card("Boom // Bust", None, "Sorcery", cast=[Destroy(of(LAND), each=True), Unsaid(_HALF, trifle=True)], ways=[Way("bust", "{5}{R}")])
card("Walk-In Closet // Forgotten Cellar", "{2}{G}", "Enchantment - Room", static=[LandsFromGraveyard(), Unsaid(_HALF, trifle=True)])
card("Dazzling Theater // Prop Room", "{3}{W}", "Enchantment - Room", static=[Unsaid("our creature spells have convoke"), Unsaid(_HALF, trifle=True)])
card("Charred Foyer // Warped Space", "{3}{R}", "Enchantment - Room", triggers=[Trigger(UPKEEP, (ExileTopToPlay(1),))], static=[Unsaid(_HALF, trifle=True)])
card("Bottomless Pool // Locker Room", "{U}", "Enchantment - Room", triggers=[Trigger(ENTERS, (Bounce(of(CREATURE), up_to=True),))],
     static=[Unsaid(_HALF, trifle=True)])
card("Cramped Vents // Access Maze", "{3}{B}", "Enchantment - Room", triggers=[Trigger(ENTERS, (Damage(6, to=of(CREATURE, whose=OPPONENT)),))],
     static=[Unsaid("we gain the excess", trifle=True), Unsaid(_HALF, trifle=True)])
card("Secret Arcade // Dusty Parlor", "{4}{W}", "Enchantment - Room", static=[Unsaid("our permanents are enchantments too", trifle=True), Unsaid(_HALF, trifle=True)])
