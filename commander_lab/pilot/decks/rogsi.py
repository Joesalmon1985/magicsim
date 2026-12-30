"""Rograkh and Silas Renn: a turbo deck. Fast mana into a big draw, or straight into a win."""

from .recipe import DRAW, Deck, Do, Recipe, WIN

ORACLE, LED, FREEZE, BREACH = "Thassa's Oracle", "Lion's Eye Diamond", "Brain Freeze", "Underworld Breach"

DECK = Deck(
    name="RogSi",
    commanders=frozenset({"Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"}),
    recipes=(
        Recipe("empty library, then Oracle", WIN, (("Demonic Consultation", "Tainted Pact"), (ORACLE,))),
        Recipe("Breach, Diamond, Freeze", WIN, ((BREACH,), (LED,), (FREEZE,)),
               loop=(Do("cast", LED), Do("tap", LED, "U"), Do("cast", FREEZE, at="me")), until="empty library",
               finish=(Do("cast", LED), Do("tap", LED, "U"), Do("cast", ORACLE)), also=(ORACLE,)),
        Recipe("Ad Nauseam", DRAW, (("Ad Nauseam",),), weight=1.0),
        Recipe("Necropotence", DRAW, (("Necropotence",),), weight=0.8),
    ),
    style="turbo", not_wanted=frozenset({"Silas Renn, Seeker Adept"}), never_cast=frozenset({"Silas Renn, Seeker Adept"}),
    keep_lands=(1, 4), keep_mana=3)
