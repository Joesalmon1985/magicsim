"""Creatures, Marwyn to Wan Shi Tong."""

from .card import card
from .mana import _tap
from .vocabulary import *  # noqa: F403

_ITSELF = Filter(name=SELF)
_OURS = of(CREATURE, whose=YOU)
_PLUS = "+1/+1"

# ---- mana --------------------------------------------------------------------------------------------------------
card("Noble Hierarch", "{G}", "Creature - Human Druid", pt="0/1", keywords="exalted",
     abilities=[_tap("G"), _tap("W"), _tap("U")])
card("Nyxbloom Ancient", "{4}{G}{G}{G}", "Enchantment Creature - Elemental", pt="5/5", keywords="trample",
     static=[MoreMana(Filter(whose=YOU), times=3)])
card("Selvala, Heart of the Wilds", "{1}{G}{G}", "Legendary Creature - Elf Scout", pt="2/3",
     triggers=[Trigger(ENTERS, (If(AtLeast(Value("power", of=IT), Value("power", of=of(CREATURE, other=True), plus=1)),
                                   (Draw(who=CONTROLLER, may=True),)),), what=of(CREATURE, other=True), who=EACH)],
     abilities=[_tap(any=Value("power", of=of(CREATURE, whose=YOU)), split=True, cost="{G}")])
card("Shang-Chi, Master of Kung Fu", "{1}{G}", "Legendary Creature - Human Warrior Hero", pt="2/2",
     static=[ActsAsHasty(of(CREATURE, whose=YOU))],
     abilities=[_tap(any=2, only=of(CREATURE), only_abilities=True)])
card("The Cabbage Merchant", "{2}{G}", "Legendary Creature - Human Citizen", pt="2/2",
     triggers=[Trigger(SPELL_CAST, (MakeToken("Food"),), what=NONCREATURE, who=OPPONENT),
               Trigger("hits us", (MakeSacrifice(Filter(subtypes=("Food",), token=True), who=YOU),), what=of(CREATURE), who=EACH)],
     abilities=[Ability("any", extra=(TapOther(Filter(subtypes=("Food",), whose=YOU), 2),), effects=(AddMana(any=1),))])
card("Oboro Breezecaller", "{1}{U}", "Creature - Moonfolk Wizard", pt="1/1", keywords="flying",
     abilities=[Ability("untap", "{2}", extra=(ReturnCost(of(LAND)),), effects=(Untap(of(LAND), exactly=True),))])
card("Seedborn Muse", "{3}{G}{G}", "Creature - Spirit", pt="2/4",
     triggers=[Trigger("untap step", (Untap(Filter(whose=YOU), each=True),), who=OPPONENT)])
card("Marwyn, the Preserver", "{1}{G}", "Legendary Creature - Elf Druid", pt="3/2", static=[Protection(what=of(LAND, whose=YOU))],
     abilities=[Ability("return", "{2}", effects=(Return(of(LAND, whose=YOU)),))])

# ---- search ------------------------------------------------------------------------------------------------------
_OTHER_LEGENDS = Colours(Filter(supers=(LEGENDARY,), other=True))
card("Sisay, Weatherlight Captain", "{2}{W}", "Legendary Creature - Human Soldier", pt="2/2",
     static=[Boost(_OTHER_LEGENDS, _OTHER_LEGENDS)],
     abilities=[Ability("search", "{W}{U}{B}{R}{G}", effects=(
         Search(Filter(supers=(LEGENDARY,), without=(INSTANT, SORCERY), max_value=Value("power", plus=-1)), to=BATTLEFIELD),))])
card("Spellseeker", "{2}{U}", "Creature - Human Wizard", pt="1/1",
     triggers=[Trigger(ENTERS, (Search(of(INSTANT, SORCERY, max_value=2)),), may=True)])
card("Trophy Mage", "{2}{U}", "Creature - Human Wizard", pt="2/2",
     triggers=[Trigger(ENTERS, (Search(of(ARTIFACT, value=3)),), may=True)])
card("Ranger-Captain of Eos", "{1}{W}{W}", "Creature - Human Soldier Ranger", pt="3/3",
     triggers=[Trigger(ENTERS, (Search(of(CREATURE, max_value=1)),), may=True)],
     abilities=[Ability("silence", extra=(Sacrifice(),), effects=(Grant(Forbid(CAST, who=OPPONENTS, what=NONCREATURE)),))])
card("Pia, Aether Ascetic", "{2}{G}", "Legendary Creature - Human Druid", pt="2/2",
     triggers=[Trigger(ENTERS, (May((Search(of(ENCHANTMENT)),), giving=(DiscardCost(),)),))])
card("Sowing Mycospawn", "{3}{G}", "Creature - Eldrazi Fungus", pt="3/3", keywords="devoid",
     optional=[Way("kicked", "{4}{G}{C}")],
     triggers=[Trigger(SPELL_CAST, (ExileObject(of(LAND)),), condition=Was("kicked")),
               Trigger(SPELL_CAST, (Search(of(LAND), to=BATTLEFIELD),))])
card("Vibrance", "{3}{R/G}{R/G}", "Creature - Elemental Incarnation", pt="4/4",
     triggers=[Trigger(ENTERS, (Damage(3),), condition=Was("{R}{R} spent")),
               Trigger(ENTERS, (Search(of(LAND)), GainLife(2)), condition=Was("{G}{G} spent"))],
     ways=[Way("evoke", "{R/G}{R/G}", then=(MakeSacrifice(_ITSELF, who=YOU),))])

# ---- cards -------------------------------------------------------------------------------------------------------
card("Thrasios, Triton Hero", "{G}{U}", "Legendary Creature - Merfolk Wizard", pt="1/3", keywords="partner",
     abilities=[Ability("dig", "{4}", effects=(Scry(1), Dig(1, of(LAND), to=BATTLEFIELD, tapped=True, rest=HAND)))])
card("Tymna the Weaver", "{1}{W}{B}", "Legendary Creature - Human Cleric", pt="2/2", keywords="lifelink partner",
     triggers=[Trigger("second main phase", (
         Unsaid("we may pay X life and draw X cards, X the opponents dealt combat damage this turn"),))])
card("Prophet of Distortion", "{U}", "Creature - Eldrazi Drone", pt="1/2", keywords="devoid",
     abilities=[Ability("draw", "{3}{C}", effects=(Draw(),))])
card("Tataru Taru", "{1}{W}", "Legendary Creature - Dwarf Advisor", pt="0/3",
     triggers=[Trigger(ENTERS, (Draw(), Draw(who=OPPONENT, may=True))),
               Trigger(CARD_DRAWN, (MakeToken("Treasure", but=But(tapped=True)), Unsaid("once each turn", trifle=True)), what=ANY,
                       who=OPPONENT, condition=Was("not in their own turn"))])
card("The Queen of Dale", "{1}{W}", "Legendary Creature - Human Noble", pt="2/1",
     triggers=[Trigger(SPELL_CAST, (Draw(), Discard(), Unsaid("a Human Soldier token if the discarded card was no land", trifle=True)),
                       what=NONCREATURE, who=OPPONENT, first_only=True)])
card("Wan Shi Tong, Librarian", "{X}{U}{U}", "Legendary Creature - Bird Spirit", pt="1/1", keywords="flash flying vigilance",
     triggers=[Trigger(ENTERS, (PutCounters(_PLUS, "X"), Draw(Value("X", half=True)))),
               Trigger(SEARCHED, (PutCounters(_PLUS), Draw()), what=ANY, who=OPPONENT)])
card("Professional Face-Breaker", "{2}{R}", "Creature - Human Warrior", pt="2/3", keywords="menace",
     triggers=[Trigger(HITS_PLAYER, (MakeToken("Treasure"), Unsaid("one for each player hit, not for each creature", trifle=True)), what=_OURS)],
     abilities=[Ability("exile", extra=(Sacrifice(Filter(subtypes=("Treasure",))),), effects=(ExileTopToPlay(),))])
card("Ragavan, Nimble Pilferer", "{R}", "Legendary Creature - Monkey Pirate", pt="2/1",
     triggers=[Trigger(HITS_PLAYER, (MakeToken("Treasure"), Unsaid("exile that player's top card: we may cast it this turn", trifle=True)))],
     ways=[Way("dash", "{1}{R}", then=(Unsaid("it has haste and returns to its owner's hand at the next end step", trifle=True),))])

# ---- answers and locks -------------------------------------------------------------------------------------------
card("Spellskite", "{2}", "Artifact Creature - Phyrexian Horror", pt="0/4",
     abilities=[Ability("redirect", "{U/P}", effects=(
         NewTargets(either(ANY, Filter(ability=True))), Unsaid("one target of it becomes this creature, nothing else", trifle=True)))])
card("Subtlety", "{2}{U}{U}", "Creature - Elemental Incarnation", pt="3/3", keywords="flash flying",
     triggers=[Trigger(ENTERS, (Bounce(of(CREATURE, PLANESWALKER), to=TOP, zones=(STACK,), up_to=True),))],
     ways=[Way("evoke", extra=(ExileCost(Filter(colours="U", other=True)),), then=(MakeSacrifice(_ITSELF, who=YOU),))])
card("Voice of Victory", "{1}{W}", "Creature - Human Bard", pt="1/3", static=[Forbid(CAST, who=OPPONENTS, during=YOU)],
     triggers=[Trigger(ATTACKS, (MakeToken("Warrior", 2, but=But(tapped=True, until="end step")),))])
card("Spider-Woman, Stunning Savior", "{1}{W/U}", "Legendary Creature - Spider Human Hero", pt="2/2", keywords="flying",
     static=[EnterTapped(of(ARTIFACT, CREATURE))])
card("Samut, Tyrant of Naktamun", "{1}{U}", "Legendary Creature - Human Wizard", pt="2/1",
     static=[Unsaid("our instants and sorceries have split second")])

# ---- copies and the rest -----------------------------------------------------------------------------------------
card("Mockingbird", "{X}{U}", "Creature - Bird Bard", pt="1/1", keywords="flying",
     enters=[EntersAsCopy(of(CREATURE, max_value=Value("X", plus=1)), But(types=("Bird",), keywords=("flying",)))])
card("Phantasmal Image", "{1}{U}", "Creature - Illusion", pt="0/0", 
     enters=[EntersAsCopy(of(CREATURE), But(types=("Illusion",)))],
     static=[Unsaid("the copy is sacrificed when it becomes a target", trifle=True)])
card("Phyrexian Metamorph", "{3}{U/P}", "Artifact Creature - Phyrexian Shapeshifter", pt="0/0",
     enters=[EntersAsCopy(of(ARTIFACT, CREATURE), But(types=(ARTIFACT,)))])
card("Springheart Nantuko", "{1}{G}", "Enchantment Creature - Insect Monk", pt="1/1", static=[Boost(1, 1, what="attached")],
     ways=[Way("bestow", "{1}{G}", then=(Attach(of(CREATURE)),))],
     triggers=[Trigger(ENTERS, (If(Was("attached"), (May((MakeToken(copy_of="attached"),), cost="{1}{G}", otherwise=(MakeToken("Insect"),)),),
                                   (MakeToken("Insect"),)),), what=of(LAND, whose=YOU))])
card("Samut, Hazoret's Champion", "{1}{R}", "Legendary Creature - Human Warrior Cleric", pt="2/2",
     static=[Boost(0, 0, what=_OURS, keywords=("haste",))])
card("Mayhem Devil", "{1}{B}{R}", "Creature - Devil", pt="3/3",
     triggers=[Trigger("sacrificed", (Damage(1),), what=ANY, who=EACH)])
card("The Unbeatable Squirrel Girl", "{1}{G}{G}{G}", "Legendary Creature - Squirrel Human Hero", pt="4/4",
     triggers=[Trigger(ENTERS, (MakeToken("Squirrel"),)), Trigger(ATTACKS, (MakeToken("Squirrel"),))],
     abilities=[Ability("squirrels", "{1}{G}{G}{G}", effects=(MakeToken("Squirrel", Count(Filter(subtypes=("Squirrel",)))),))])
