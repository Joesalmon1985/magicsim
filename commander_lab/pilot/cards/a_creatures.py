"""Creatures, Avacyn's Pilgrim to Marvin."""

from .card import card
from .mana import _tap
from .vocabulary import *  # noqa: F403

_SECOND = Was("their second this turn")              # the second card drawn, or spell cast, by that player this turn
_ITSELF = Filter(name=SELF)
_TAP_OR_UNTAP = (Choose(((Untap(ANY, exactly=True),), (Tap(ANY),))),)

# ---- mana --------------------------------------------------------------------------------------------------------
card("Avacyn's Pilgrim", "{G}", "Creature - Human Monk", pt="1/1", abilities=[_tap("W")])
card("Birds of Paradise", "{G}", "Creature - Bird", pt="0/1", keywords="flying", abilities=[_tap(any=1)])
card("Elvish Mystic", "{G}", "Creature - Elf Druid", pt="1/1", abilities=[_tap("G")])
card("Fyndhorn Elves", "{G}", "Creature - Elf Druid", pt="1/1", abilities=[_tap("G")])
card("Llanowar Elves", "{G}", "Creature - Elf Druid", pt="1/1", abilities=[_tap("G")])
card("Ignoble Hierarch", "{G}", "Creature - Goblin Shaman", pt="0/1", keywords="exalted",
     abilities=[_tap("B"), _tap("R"), _tap("G")])
card("Delighted Halfling", "{G}", "Creature - Halfling Citizen", pt="1/2",
     abilities=[_tap("C"), _tap(any=1, only=Filter(supers=(LEGENDARY,)), only_spells=True)],
     static=[Unsaid("a legendary spell paid with the coloured mana cannot be countered", trifle=True)])
card("Bloom Tender", "{1}{G}", "Creature - Elf Druid", pt="1/1", abilities=[_tap(any=1, among="own permanents", each=True)])
card("Elvish Spirit Guide", "{2}{G}", "Creature - Elf Spirit", pt="2/2",
     abilities=[Ability("G", extra=(ExileCost(SELF),), zone=HAND, effects=(AddMana("G"),))])
card("Deathrite Shaman", "{B/G}", "Creature - Elf Shaman", pt="1/2", abilities=[
    Ability("mana", extra=(TAP,), effects=(ExileObject(of(LAND), zone=GRAVEYARD), AddMana(any=1))),
    Ability("drain", "{B}", extra=(TAP,), effects=(ExileObject(INSTANT_OR_SORCERY, zone=GRAVEYARD), LoseLife(2, who=OPPONENTS))),
    Ability("gain", "{G}", extra=(TAP,), effects=(ExileObject(of(CREATURE), zone=GRAVEYARD), GainLife(2)))])
card("Badgermole Cub", "{1}{G}", "Creature - Badger Mole", pt="2/2", static=[MoreMana(of(CREATURE, whose=YOU), "G")],
     triggers=[Trigger(ENTERS, (Unsaid("earthbend 1: target land we control becomes a 0/0 creature with haste and a +1/+1 counter, "
                                       "still a land; if it dies or is exiled it returns tapped", trifle=True),))])
card("Enduring Vitality", "{1}{G}{G}", "Enchantment Creature - Elk Glimmer", pt="3/3", keywords="vigilance",
     static=[HasAbility(of(CREATURE, whose=YOU), _tap(any=1))],
     triggers=[Trigger(DIES, (Return(_ITSELF, to=BATTLEFIELD),
                              Unsaid("only if it was a creature; it comes back as an enchantment and no creature", trifle=True)))])
card("Biomancer's Familiar", "{G}{U}", "Creature - Mutant", pt="2/2",
     static=[Tax(-2, who=YOU, what=of(CREATURE, whose=YOU), minimum=1, abilities=True)],
     abilities=[Ability("adapt", extra=(TAP,), effects=(Unsaid("target creature adapts once as though it had no counters", trifle=True),))])

# ---- untap and blink ---------------------------------------------------------------------------------------------
card("Cloud of Faeries", "{1}{U}", "Creature - Faerie", pt="1/1", keywords="flying",
     triggers=[Trigger(ENTERS, (Untap(of(LAND), 2),))],
     abilities=[Ability("cycling", "{2}", extra=(DiscardCost(SELF),), zone=HAND, effects=(Draw(),))])
card("Derevi, Empyrial Tactician", "{G}{W}{U}", "Legendary Creature - Bird Wizard", pt="2/3", keywords="flying",
     triggers=[Trigger(ENTERS, _TAP_OR_UNTAP, may=True), Trigger(HITS_PLAYER, _TAP_OR_UNTAP, what=of(CREATURE, whose=YOU), may=True)],
     abilities=[Ability("derevi", "{1}{G}{W}{U}", zone=COMMAND,
                        effects=(Return(_ITSELF, zone=COMMAND, to=BATTLEFIELD),))])
card("Emiel the Blessed", "{2}{W}{W}", "Legendary Creature - Unicorn", pt="4/4",
     abilities=[Ability("blink", "{3}", effects=(ExileObject(of(CREATURE, whose=YOU, other=True), returns="at once"),))],
     triggers=[Trigger(ENTERS, (May((PutCounters("+1/+1", on=IT), Unsaid("two counters on a Unicorn", trifle=True)), cost="{G/W}"),),
                       what=of(CREATURE, whose=YOU, other=True))])
card("Formidable Speaker", "{2}{G}", "Creature - Elf Druid", pt="2/4",
     triggers=[Trigger(ENTERS, (May((Search(of(CREATURE)),), giving=(DiscardCost(),)),))],
     abilities=[Ability("untap", "{1}", extra=(TAP,), effects=(Untap(Filter(other=True), exactly=True),))])
card("Ioreth of the Healing House", "{2}{U}", "Legendary Creature - Human Cleric", pt="1/4", abilities=[
    Ability("untap", extra=(TAP,), effects=(Untap(Filter(other=True), exactly=True),)),
    Ability("untap legends", extra=(TAP,), effects=(Untap(of(CREATURE, supers=(LEGENDARY,), other=True), 2, exactly=True),))])
card("Magus of the Candelabra", "{G}", "Creature - Human Wizard", pt="1/2",
     abilities=[Ability("untap", "{X}", extra=(TAP,), effects=(Untap(of(LAND), "X"),))])

# ---- cards -------------------------------------------------------------------------------------------------------
card("Consecrated Sphinx", "{4}{U}{U}", "Creature - Sphinx", pt="4/6", keywords="flying",
     triggers=[Trigger(CARD_DRAWN, (Draw(2, may=True),), what=ANY, who=OPPONENT)])
card("Drift of Phantasms", "{2}{U}", "Creature - Spirit", pt="0/5", keywords="defender flying",
     abilities=[Ability("transmute", "{1}{U}{U}", extra=(DiscardCost(SELF),), zone=HAND, sorcery_speed=True,
                        effects=(Search(Filter(value="same")),))])
card("Esper Sentinel", "{W}", "Artifact Creature - Human Soldier", pt="1/1",
     triggers=[Trigger(SPELL_CAST, (Draw(unless_paid="{1}"),), what=NONCREATURE, who=OPPONENT, first_only=True)],
     static=[Unsaid("the payment is its power, 1 as long as nothing changes that", trifle=True)])
card("Eternal Witness", "{1}{G}{G}", "Creature - Human Shaman", pt="2/1",
     triggers=[Trigger(ENTERS, (Return(Filter(whose=YOU)),), may=True)])
card("Faerie Mastermind", "{1}{U}", "Creature - Faerie Rogue", pt="2/1", keywords="flash flying",
     triggers=[Trigger(CARD_DRAWN, (Draw(),), what=ANY, who=OPPONENT, condition=_SECOND)],
     abilities=[Ability("draw", "{3}{U}", effects=(Draw(who=EACH),))])
card("Gran-Gran", "{U}", "Legendary Creature - Human Peasant Ally", pt="1/2",
     triggers=[Trigger(TAPPED, (Draw(), Discard()))],
     static=[Unsaid("our noncreature spells cost {1} less with three Lessons in our graveyard", trifle=True)])
card("Kraum, Ludevic's Opus", "{3}{U}{R}", "Legendary Creature - Zombie Horror", pt="4/4", keywords="flying haste partner",
     triggers=[Trigger(SPELL_CAST, (Draw(),), what=ANY, who=OPPONENT, condition=_SECOND)])
card("Lotho, Corrupt Shirriff", "{W}{B}", "Legendary Creature - Halfling Rogue", pt="2/1",
     triggers=[Trigger(SPELL_CAST, (LoseLife(1), MakeToken("Treasure")), what=ANY, who=EACH, condition=_SECOND)])
card("Magda, Brazen Outlaw", "{1}{R}", "Legendary Creature - Dwarf Berserker", pt="2/1",
     static=[Boost(1, 0, what=Filter(subtypes=("Dwarf",), whose=YOU, other=True))],
     triggers=[Trigger(TAPPED, (MakeToken("Treasure"),), what=Filter(subtypes=("Dwarf",), whose=YOU))],
     abilities=[Ability("search", extra=(Sacrifice(Filter(subtypes=("Treasure",)), 5),),
                        effects=(Search(either(of(ARTIFACT), Filter(subtypes=("Dragon",))), to=BATTLEFIELD),))])
card("Hashaton, Scarab's Fist", "{W}{B}", "Legendary Creature - Zombie Wizard", pt="1/3", triggers=[Trigger(
    DISCARDED, (May((MakeToken(copy_of=IT, but=But(pt="4/4", types=("Zombie",), colours="B", tapped=True)),), cost="{2}{U}"),),
    what=of(CREATURE))])
card("Deadpool, Trading Card", "{2}{B}{R}", "Legendary Creature - Mutant Mercenary Hero", pt="5/3",
     static=[Unsaid("as it enters we may exchange its text box and another creature's")],
     triggers=[Trigger(UPKEEP, (LoseLife(3),))],
     abilities=[Ability("draw", "{3}", extra=(Sacrifice(),), effects=(Draw(who=OPPONENTS),))])

# ---- answers and locks -------------------------------------------------------------------------------------------
card("Colossal Skyturtle", "{4}{G}{G}{U}", "Enchantment Creature - Turtle", pt="6/5", keywords="flying",
     static=[Unsaid("ward {2}", trifle=True)], abilities=[
         Ability("regrowth", "{2}{G}", extra=(DiscardCost(SELF),), zone=HAND, effects=(Return(Filter(whose=YOU)),)),
         Ability("bounce", "{1}{U}", extra=(DiscardCost(SELF),), zone=HAND, effects=(Bounce(of(CREATURE)),))])
card("Endurance", "{1}{G}{G}", "Creature - Elemental Incarnation", pt="3/4", keywords="flash reach",
     triggers=[Trigger(ENTERS, (Unsaid("up to one target player puts their whole graveyard on the bottom of their library", trifle=True),))],
     ways=[Way("evoke", extra=(ExileCost(Filter(colours="G", other=True)),), then=(MakeSacrifice(_ITSELF, who=YOU),))])
card("Ertai Resurrected", "{2}{U}{B}", "Legendary Creature - Phyrexian Human Wizard", pt="3/2", keywords="flash",
     triggers=[Trigger(ENTERS, (Choose((
         (Counter(either(ANY, Filter(ability=True))), Draw(who=CONTROLLER)),
         (Destroy(of(CREATURE, PLANESWALKER, other=True)), Draw(who=CONTROLLER))), least=0),))])
card("Gilded Drake", "{1}{U}", "Creature - Drake", pt="3/3", keywords="flying", triggers=[Trigger(ENTERS, (
    GainControl(of(CREATURE, whose=OPPONENT), giving=True),))])
card("Hexing Squelcher", "{1}{R}", "Creature - Goblin Sorcerer", pt="2/2", keywords="uncounterable",
     static=[NoCounter(), Unsaid("ward, pay 2 life: this and our other creatures", trifle=True)])
card("Hullbreaker Horror", "{5}{U}{U}", "Creature - Kraken Horror", pt="7/8", keywords="flash uncounterable",
     triggers=[Trigger(SPELL_CAST, (Choose(((Bounce(Filter(whose=OPPONENT), zones=(STACK,)),), (Bounce(NONLAND),)), least=0),), what=ANY)])
card("Lavinia, Azorius Renegade", "{W}{U}", "Legendary Creature - Human Soldier", pt="2/2",
     static=[Forbid(CAST, who=OPPONENTS, what=Filter(without=(CREATURE,), min_value=Count(of(LAND), plus=1))), CountersFree(who=OPPONENTS)])

# ---- copies and the rest -----------------------------------------------------------------------------------------
card("Clever Impersonator", "{2}{U}{U}", "Creature - Shapeshifter", pt="0/0", enters=[EntersAsCopy(NONLAND)])
card("Flesh Duplicate", "{U}{U}", "Creature - Shapeshifter Rebel", pt="0/0", enters=[EntersAsCopy(of(CREATURE))],
     static=[Unsaid("the copy has vanishing 3 unless the creature had vanishing", trifle=True)])
card("Marvin, Murderous Mimic", "{2}", "Legendary Artifact Creature - Toy", pt="2/2",
     static=[AbilitiesOf(of(CREATURE, whose=YOU))])
card("Leveler", "{5}", "Artifact Creature - Juggernaut", pt="10/10",
     triggers=[Trigger(ENTERS, (ExileObject(ANY, zone=LIBRARY, each=True),))])
card("Dack Fayden, Helping Hand", "{4}{W}{W}", "Legendary Creature - Human Advisor", pt="4/6", triggers=[Trigger(ENTERS, (
    RevealUntil(of(CREATURE), Count(zone="players", whose=OPPONENT), given_away=True), Unsaid("they are goaded for good", trifle=True)))])
card("Delney, Streetwise Lookout", "{2}{W}", "Legendary Creature - Human Scout", pt="2/2",
     static=[Unsaid("our creatures of power 2 or less cannot be blocked by power 3 or more", trifle=True),
             ExtraTrigger(of(CREATURE, max_power=2, whose=YOU))])
