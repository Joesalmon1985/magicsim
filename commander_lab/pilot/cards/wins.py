"""Pieces that end the game, and what carries them."""

from .card import card
from .vocabulary import *  # noqa: F403

card("Thassa's Oracle", "{U}{U}", "Creature - Merfolk Wizard", pt="1/3", triggers=[Trigger(ENTERS, (
    If(AtLeast(Devotion("U"), Count(zone=LIBRARY)), (WinGame(),), (Dig(Devotion("U"), to=TOP),)),))])
card("Demonic Consultation", "{B}", "Instant", cast=[ExileUntilNamed(first=6)])
card("Tainted Pact", "{1}{B}", "Instant", cast=[ExileUntilRepeat()])
card("Underworld Breach", "{1}{R}", "Enchantment", static=[CastFromGraveyard(exile=3)],
     triggers=[Trigger(END_STEP, (MakeSacrifice(Filter(name=SELF), who=YOU),), who=EACH)])
card("Brain Freeze", "{1}{U}", "Instant", keywords="storm", cast=[Mill(3)])
card("Final Fortune", "{R}{R}", "Instant", cast=[ExtraTurn(lose_after=True)])
card("Borne Upon a Wind", "{1}{U}", "Instant", cast=[Grant(AsFlash()), Draw()])
card("Valley Floodcaller", "{2}{U}", "Creature - Otter Wizard", pt="2/2", keywords="flash", static=[AsFlash(NONCREATURE)],
     triggers=[Trigger(SPELL_CAST, (Boost(1, 1, what=Filter(subtypes=("Bird", "Frog", "Otter", "Rat"), whose=YOU)),
                                    Untap(Filter(subtypes=("Bird", "Frog", "Otter", "Rat"), whose=YOU), each=True)),
                       what=NONCREATURE)])
card("Birgi, God of Storytelling", "{2}{R}", "Legendary Creature - God", pt="3/3",
     triggers=[Trigger(SPELL_CAST, (AddMana("R"),), what=ANY)])
card("Harnfel, Horn of Bounty", "{4}{R}", "Legendary Artifact",                  # the other side of the one before
     static=[Unsaid("discard a card: exile the top two cards of our library, we may play them this turn")])
card("Rograkh, Son of Rohgahh", "{0}", "Legendary Creature - Kobold Warrior", pt="0/1", extra_colours="R",
     keywords="first_strike menace trample")
card("Silas Renn, Seeker Adept", "{1}{U}{B}", "Legendary Artifact Creature - Human", pt="2/2", keywords="deathtouch",
     triggers=[Trigger(HITS_PLAYER, (Unsaid("we may cast an artifact from our graveyard this turn", trifle=True),))])
card("Kinnan, Bonder Prodigy", "{G}{U}", "Legendary Creature - Human Druid", pt="2/2",
     static=[MoreMana(Filter(without=(LAND,), whose=YOU))],
     abilities=[Ability("dig", "{5}{G}{U}",
                        effects=(Dig(5, of(CREATURE, without=("Human",)), to=BATTLEFIELD, rest=BOTTOM),))])
card("Stonework Packbeast", "{2}", "Artifact Creature - Beast Cleric Rogue Warrior Wizard", pt="2/1",
     abilities=[Ability("any", "{2}", effects=(AddMana(any=1),))])
