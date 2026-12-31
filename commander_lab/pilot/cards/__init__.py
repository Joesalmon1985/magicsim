"""Cards as data. ``find(name)`` gives the description; an undescribed card is read from its rules text (``generic``)."""

from . import (a_creatures, a_lands, a_permanents, a_spells, answers, b_creatures, b_lands, b_permanents, b_spells,  # noqa: F401
               common, common_more, draw, locks, mana, search, wins)  # each fills the table
from .card import Card, Cost, FREE, TABLE, cost_of
from .generic import called, find, in_plain_letters

NO_CARD = "Shapeshifter"                              # a name none of our cards has: Demonic Consultation then takes the whole library

__all__ = ["Card", "Cost", "FREE", "NO_CARD", "TABLE", "called", "cost_of", "find", "in_plain_letters"]
