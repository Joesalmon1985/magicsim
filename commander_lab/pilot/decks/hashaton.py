"""Hashaton: a creature that is discarded comes back as a token. Dack brings Leveler and Thassa's Oracle; or he is raised, or cast."""

from .recipe import DRAW, Deck, Recipe, WIN

HASHATON, DACK, LEVELER, ORACLE = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand", "Leveler", "Thassa's Oracle"
OUTLETS = ("Lion's Eye Diamond", "The Underworld Cookbook", "Careful Study")
EXILERS = ("Demonic Consultation", "Tainted Pact")
RAISERS = ("Reanimate", "Shallow Grave")

DECK = Deck(
    name="Hashaton",
    commanders=frozenset({HASHATON}),
    recipes=(
        Recipe("Dack discarded", WIN, ((HASHATON,), (DACK,), OUTLETS), also=(LEVELER, ORACLE)),
        Recipe("empty library by a discard, then Oracle", WIN, ((HASHATON,), (DACK, LEVELER, *EXILERS), OUTLETS, (ORACLE,)), also=(LEVELER,)),
        Recipe("Dack buried and raised", WIN, ((DACK,), RAISERS), also=(LEVELER, ORACLE)),
        Recipe("raised from the graveyard", WIN, (RAISERS,), also=(DACK, LEVELER, ORACLE)),
        Recipe("Dack cast", WIN, ((DACK,),), also=(LEVELER, ORACLE)),
        Recipe("empty library, then Oracle", WIN, ((*EXILERS, LEVELER), (ORACLE,))),
        Recipe("Necropotence", DRAW, (("Necropotence",),), weight=0.8),
    ),
    not_wanted=frozenset({DACK, LEVELER, ORACLE}),
    keep_lands=(1, 4), keep_mana=3)
