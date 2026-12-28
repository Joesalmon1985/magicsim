"""Cards as data. ``find(name)`` gives the description; an undescribed card is read from its rules text (``generic``)."""

from . import a_creatures, a_lands, a_permanents, a_spells, answers, draw, locks, mana, search, wins  # noqa: F401 - each fills the table
from .card import Card, Cost, FREE, TABLE, cost_of
from .generic import find

__all__ = ["Card", "Cost", "FREE", "TABLE", "cost_of", "find"]
