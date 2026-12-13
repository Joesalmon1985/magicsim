"""Player implementations behind one interface (see base.Player)."""

from .base import Player, SeatInfo
from .heuristic import HeuristicPlayer
from .random_legal import RandomLegalPlayer

__all__ = ["Player", "SeatInfo", "RandomLegalPlayer", "HeuristicPlayer"]
