"""A card of ours as the price of an effect: the engine's list also holds cards that are not ours to give.

Chrome Mox asks for a card of our hand, and the engine offers cards of the library with them, named "Unknown (0a4ea961)". They are no
choice: the Mox that took one stayed without mana, and with one in the list no rule for giving up a card knew the prompt for what it is
(competitive/combo.hand_cost_prompt wants every choice in the hand). Every pilot is asked without them, so one rule holds for all decks.
"""

from __future__ import annotations

from dataclasses import replace

from ...decisions import DecisionRequest

HIDDEN = "Unknown ("


def ours_only(req: DecisionRequest) -> DecisionRequest:
    """The same prompt without the hidden cards, when it asks for a card and the rest of the list is in our hand."""
    if req.action_type != "GAME_TARGET" or not any(str(c.get("name") or "").startswith(HIDDEN) for c in req.legal.choices or ()):
        return req
    me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
    hand = {str(h.get("id")) for h in me.get("hand") or [] if isinstance(h, dict)}
    named = [c for c in req.legal.choices if not str(c.get("name") or "").startswith(HIDDEN)]
    if not named or not all(str(c.get("id")) in hand for c in named):
        return req
    return replace(req, legal=replace(req.legal, choices=named))
