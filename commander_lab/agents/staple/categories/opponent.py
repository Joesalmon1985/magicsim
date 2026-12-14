"""Opponent recognition: how opposing public cards should change OUR choices (brief section 9).

Owner: Agent F (with threat.py). Card advisers grade their own card when an opponent controls it (``threat``
hook, returning a Threat with ``restricts``); this module turns those restrictions into advice on our choices:

* ``search``     Opposition Agent: our searches give them control and the card: avoid tutoring unless it wins.
* ``draw``       Orcish Bowmasters: extra draws outside our draw step ping us and grow their army.
* ``commander``  Drannith Magistrate: we cannot cast spells from the command zone.
* ``cast``       Rhystic Study / Mystic Remora: each spell taxes us or draws them a card.
* ``noncreature``, ``activated``, ``artifact_mana`` and so on, as advisers declare them.

Never acts on unseen cards; grades come from threat.py.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, Threat

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


def restriction_advice(s: "StapleState", choice: dict[str, Any], threats: list[Threat]) -> list[Advice]:
    """Advice on one of our priority choices given the opposing restrictions in play. Filled in by Agent F."""
    return []
