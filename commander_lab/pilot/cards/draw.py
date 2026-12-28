"""Card advantage: big draws, engines and wheels."""

from .card import card
from .vocabulary import *  # noqa: F403

card("Ad Nauseam", "{3}{B}{B}", "Instant", cast=[DrawForLife()])
card("Necropotence", "{B}{B}{B}", "Enchantment", static=[SkipDraw()],
     abilities=[Ability("draw", extra=(PayLife(1),), effects=(ExileThenHand(),))],
     triggers=[Trigger(DISCARDED, (ExileObject(Filter(name=IT), zone=GRAVEYARD),), what=ANY)])
card("Rhystic Study", "{2}{U}", "Enchantment",
     triggers=[Trigger(SPELL_CAST, (Draw(may=True, unless_paid="{1}"),), what=ANY, who=OPPONENT)])
card("Mystic Remora", "{U}", "Enchantment",
     triggers=[Trigger(SPELL_CAST, (Draw(may=True, unless_paid="{4}"),), what=NONCREATURE, who=OPPONENT),
               Trigger("cumulative upkeep", (
                   PutCounters("age"), May((), cost="{1}", times=Counters("age"), otherwise=(MakeSacrifice(Filter(name=SELF), who=YOU),))))])
card("Gitaxian Probe", "{U/P}", "Sorcery", cast=[Unsaid("we see target player's hand", trifle=True), Draw()])
card("Wheel of Fortune", "{2}{R}", "Sorcery", cast=[NewHands(7)])
card("Windfall", "{2}{U}", "Sorcery", cast=[NewHands("most")])
card("Timetwister", "{2}{U}", "Sorcery", cast=[NewHands(7, shuffle=True)])
card("The One Ring", "{4}", "Legendary Artifact", keywords="indestructible",
     triggers=[Trigger(ENTERS, (Grant(Protection(), lasts="our next turn"),), condition=Was("cast")),
               Trigger(UPKEEP, (LoseLife(Counters("burden")),))],
     abilities=[Ability("draw", extra=(TAP,), effects=(PutCounters("burden"), Draw(Counters("burden"))))])
