"""Conservative deterministic decision layer.

Resolves a pending decision without asking the player only when there is provably
no strategic content. Anything else, even if it looks simple, goes to the player:
casting the only playable spell, optional triggers, mulligans, attacks and blocks
are all real choices.
"""

from __future__ import annotations

from .decisions import AMOUNT, BOOLEAN, INDEX, MULTI_AMOUNT, SELECT, Decision, DecisionRequest


def try_resolve(req: DecisionRequest) -> Decision | None:
    legal = req.legal
    rt = legal.response_type

    # Priority with nothing playable. The bridge builds `choices` from the engine's
    # full list of playable objects (spells, lands, activated abilities); when that
    # list is empty it offers only confirm/pass, and passing is the only real action.
    if (req.action_type == "GAME_SELECT" and rt == BOOLEAN and not legal.choices
            and legal.combat_phase is None and not _anything_playable(req.observation)):
        return Decision(params={"choice": "no"}, source="deterministic",
                        rationale="pass: engine lists no playable spells, lands or abilities")

    play = _play_land_or_channel(req)
    if play is not None:
        return Decision(params={"choice": play}, source="deterministic",
                        rationale="play the land: this prompt follows our land-drop choice, and Channel is chosen as "
                                  "an activation (a channel land is offered as 'activate' once no land can be played)")

    if rt in (SELECT, INDEX) and legal.combat_phase is None:
        # a name prompt that takes free text is not forced by its one listed name (tr-r03 g05-20cc: a stolen Demonic
        # Consultation, the one listed name 'Shapeshifter' was chosen here and Kinnan's 86-card library was exiled)
        free_text = "text=" in str(legal.respond_with or "")
        if len(legal.choices) == 1 and not legal.can_pass and not free_text:
            only = legal.choices[0]
            key = only.get("id", only.get("index"))
            if key is not None:
                return Decision(
                    params={"choice": str(key)},
                    source="deterministic",
                    rationale="forced: exactly one legal option and declining is not allowed",
                )

    if rt == AMOUNT and legal.min is not None and legal.min == legal.max:
        return Decision(
            params={"amount": legal.min},
            source="deterministic",
            rationale="forced: min equals max",
        )

    if (
        rt == MULTI_AMOUNT
        and len(legal.items) == 1
        and legal.total_min is not None
        and legal.total_min == legal.total_max
    ):
        return Decision(
            params={"amounts": [legal.total_min]},
            source="deterministic",
            rationale="forced: single item with fixed total",
        )

    return None


def _anything_playable(obs: dict) -> bool:
    for p in obs.get("board") or []:
        if isinstance(p, dict) and p.get("is_you"):
            for zone in ("hand", "battlefield", "graveyard", "exile", "command"):
                for c in p.get(zone) or []:
                    if isinstance(c, dict) and c.get("playable"):
                        return True
    for c in obs.get("your_hand") or []:
        if isinstance(c, dict) and c.get("playable"):
            return True
    return False


def _play_land_or_channel(req: DecisionRequest) -> str | None:
    """'Choose spell or ability to play: X' offering "Play X" next to "Channel ...": the engine asks it when a land
    drop is open and we chose the card as a land. tr-r01 answered Channel 12 times in 13 (Boseiju, Otawara, Sokenzan
    discarded on turn 1-2 by the generic mode scorer). Returns the index of "Play X", else None."""
    if req.action_type != "GAME_CHOOSE_ABILITY" or "to play:" not in (req.message or "").lower():
        return None
    descs = [(c, str(c.get("description") or "").strip()) for c in req.legal.choices]
    if not any(d.lower().startswith("channel") for _, d in descs):
        return None
    name = req.message.split(":", 1)[1].strip()
    for c, d in descs:
        if d == f"Play {name}" and c.get("index") is not None:
            return str(c["index"])
    return None
