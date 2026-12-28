"""Cards that look for others."""

from .card import card
from .vocabulary import *  # noqa: F403

card("Demonic Tutor", "{1}{B}", "Sorcery", cast=[Search()])
card("Diabolic Intent", "{1}{B}", "Sorcery", extra=[Sacrifice(of(CREATURE))], cast=[Search()])
card("Vampiric Tutor", "{B}", "Instant", cast=[Search(to=TOP), LoseLife(2)])
card("Imperial Seal", "{B}", "Sorcery", cast=[Search(to=TOP), LoseLife(2)])
card("Mystical Tutor", "{U}", "Instant", cast=[Search(INSTANT_OR_SORCERY, to=TOP)])
card("Gamble", "{R}", "Sorcery", cast=[Search(), Discard(random=True)])
card("Beseech the Mirror", "{1}{B}{B}{B}", "Sorcery",
     optional=[Way("bargained", cost=None, extra=(Sacrifice(either(of(ARTIFACT), of(ENCHANTMENT), Filter(token=True))),))],
     cast=[Search(cast_free=Filter(max_value=4), cast_if=Was("bargained"))])
card("Demonic Counsel", "{1}{B}", "Sorcery",
     cast=[If(AtLeast(CardTypes(), 4), (Search(),), (Search(Filter(subtypes=("Demon",))),))])
card("Wishclaw Talisman", "{1}{B}", "Artifact", enters=[EntersWith("wish", 3)], abilities=[
    Ability("search", "{1}", extra=(TAP, RemoveCounters("wish")), condition=TurnIs(YOU),
            effects=(Search(), Unsaid("an opponent gains control of it")))])
card("Chord of Calling", "{X}{G}{G}{G}", "Instant", keywords="convoke",
     cast=[Search(of(CREATURE, max_value="X"), to=BATTLEFIELD)])
