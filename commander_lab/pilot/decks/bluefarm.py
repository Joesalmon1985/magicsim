"""Kraum and Tymna: the Oracle with an empty library, Underworld Breach, or cards until one of them is there."""

from .recipe import DRAW, Deck, Do, Recipe, WIN

ORACLE, BREACH, LED, FREEZE, STATION = "Thassa's Oracle", "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Grinding Station"
PETAL, PHOTO, RECLAMATION, OPAL = "Lotus Petal", "Flash Photography", "Sevinne's Reclamation", "Mox Opal"
MOXEN = ("Chrome Mox", "Mox Diamond", OPAL)                         # free to cast again, whether or not they make mana
EMPTIES = ("Demonic Consultation", "Tainted Pact")                  # the whole library: no card is in the deck twice

DECK = Deck(
    name="Blue Farm",
    commanders=frozenset({"Kraum, Ludevic's Opus", "Tymna the Weaver"}),
    recipes=(
        Recipe("empty library, then Oracle", WIN, (EMPTIES, (ORACLE,))),
        Recipe("empty library, then a second Oracle", WIN, ((ORACLE,), EMPTIES, (PHOTO,)), weight=0.6),
        Recipe("the same out of the graveyard", WIN, ((BREACH,), EMPTIES, (ORACLE,)), weight=0.6),
        Recipe("empty library, Oracle returns", WIN, (EMPTIES, (RECLAMATION,)), also=(ORACLE,), weight=0.5),
        Recipe("Breach, Diamond, Freeze", WIN, ((BREACH,), (LED,), (FREEZE,)),
               loop=(Do("cast", LED), Do("tap", LED, "U"), Do("cast", FREEZE, at="me")), until="empty library",
               finish=(Do("cast", LED), Do("tap", LED, "U"), Do("cast", ORACLE)), also=(ORACLE,)),
        Recipe("Breach, Station, Petal", WIN, ((BREACH,), (STATION,), (PETAL,)),
               loop=(Do("cast", PETAL), Do("use", STATION, key="mill", at="me")), loop_needs=(BREACH, STATION),
               until="empty library", finish=(Do("cast", ORACLE),), also=(ORACLE,), weight=0.8),
        Recipe("Breach, Station, Diamond", WIN, ((BREACH,), (STATION,), (LED,)),
               loop=(Do("cast", LED), Do("use", STATION, key="mill", at="me")), loop_needs=(BREACH, STATION),
               until="empty library", finish=(Do("cast", LED), Do("tap", LED, "U"), Do("cast", ORACLE)), also=(ORACLE,), weight=0.8),
        Recipe("Breach, Station, Opal", WIN, ((BREACH,), (STATION,), (OPAL,)),
               loop=(Do("cast", OPAL), Do("tap", OPAL, "U"), Do("use", STATION, key="mill", at="me")), loop_needs=(BREACH, STATION),
               until="empty library", finish=(Do("cast", ORACLE),), also=(ORACLE,), weight=0.8),
        Recipe("Breach, Station, any Mox", WIN, ((BREACH,), (STATION,), MOXEN),
               loop=(Do("cast", MOXEN), Do("use", STATION, key="mill", at="me")), loop_needs=(BREACH, STATION),
               until="empty library", finish=(Do("cast", ORACLE),), also=(ORACLE,), weight=0.7),
        Recipe("Ad Nauseam", DRAW, (("Ad Nauseam",),), weight=1.0),
        Recipe("Necropotence", DRAW, (("Necropotence",),), weight=0.8),
        Recipe("Wheel of Fortune", DRAW, (("Wheel of Fortune",),), weight=0.4),
        Recipe("cards from what the others do", DRAW, (("Rhystic Study", "Mystic Remora"),), weight=0.4),
    ),
    keep_lands=(1, 5), keep_mana=3)
