"""The turns in which we may cast no spell (or no noncreature spell), whoever plays our deck.

Two kinds. A spell or ability that holds for the turn it resolves in (Silence, Orim's Chant aimed at us, Ranger-Captain of Eos
sacrificed): nothing on the board shows it afterwards, so ``note`` watches the stack at every prompt and remembers it for that turn. And
a permanent that holds in certain turns (Grand Abolisher and Voice of Victory in their controller's, Teferi, Time Raveler outside ours):
``board`` reads it off the table. All from rules texts.

What stood on the stack and is gone has resolved, unless an answer stood against it when we last saw it. The engine has the last word: a
spell of ours that it offers lifts what we believed.

tr-r17 ia-fresh-01: Orim's Chant resolved over Kinnan's running engine at row 193. Finale of Devastation was drawn at row 337 and never
offered, and the win that ends in it was proved and begun 26 times more that turn, over a thousand decisions.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from .stackread import handled
from .unpayable import FROM_HAND

MEM = "csi_silenced"            # {"in": (turn, whose), "seen": {key: (what, card, answered)}, "on": {what: card}}
ALL, NONCREATURE = "all", "noncreature"

_THIS_TURN = re.compile(r"(your opponents|each opponent|target (?:player|opponent)|players|each player) can't cast (noncreature )?spells this turn")
_THEIR_TURN = re.compile(r"during your turn, your opponents can't cast (?:noncreature )?spells|opponents can't cast (?:noncreature )?spells during your turn")
_ABILITIES = re.compile(r"during your turn, your opponents can't [^.]*activate abilities of artifacts, creatures, or enchantments")
_OWN_TURN_ONLY = re.compile(r"(?:players|each player|your opponents|each opponent) can cast spells only during their own turns?")
_SORCERY_SPEED = re.compile(r"each opponent can cast spells only any time they could cast a sorcery")
_TAGS = re.compile(r"<[^>]+>")


class Ban(NamedTuple):
    what: str = ""              # "", ALL or NONCREATURE: spells we cannot cast now
    by: str = ""                # the card that says so
    abilities: bool = False     # and no abilities of our artifacts, creatures and enchantments
    turn: bool = False          # it ends with this turn, and the board does not show it


NONE = Ban()


def _clean(rule: Any) -> str:
    return _TAGS.sub("", str(rule)).replace("\u2019", "'").strip().lower()


def reaches(item: dict, me: str, catalogue: Any) -> str:
    """What an opponent's object on the stack will forbid us as it resolves."""
    said = item.get("ability_text")
    rules = [said] if said else [r for r in ((catalogue.get(item.get("name")) if catalogue is not None else None) or {}).get("rules") or ()
                                 if not _clean(r).startswith("sacrifice")]                  # an ability of the permanent, not of the cast
    for r in rules:
        m = _THIS_TURN.search(_clean(r))
        if m and (not m[1].startswith("target") or any(str(t.get("name")) in (me, f"{me} (you)") for t in item.get("targets") or () if isinstance(t, dict))):
            return NONCREATURE if m[2] else ALL
    return ""


def _offered(choices: list[dict], catalogue: Any) -> set[str]:
    """What the engine lets us cast at this prompt: {"creature", "noncreature"}. A card that can be used from the hand in another way is
    offered under the same word, and so is the front of a card whose land face can be played: neither says anything."""
    out: dict[str, int] = {}
    for c in choices:
        card = (catalogue.get(c.get("name")) if catalogue is not None else None) or {}
        if c.get("action") != "cast" or not card or any(FROM_HAND.search(_clean(r)) for r in card.get("rules") or ()):
            continue
        k = "creature" if "Creature" in (card.get("types") or ()) else NONCREATURE
        out[k] = out.get(k, 0) + 1
    faces = sum(1 for c in choices if c.get("action") != "cast" and any(str(a).startswith("Play ") for a in c.get("playable_abilities") or ()))
    if out.get(NONCREATURE, 0) <= faces:
        out.pop(NONCREATURE, None)
    return set(out)


def note(memory: Any, req: Any, catalogue: Any) -> None:
    """Read at every prompt the seat gets, the ones no decision sees included: with nothing to play, a Chant over our spell is passed at
    once (tr-r17 ia-seen-06 row 47)."""
    mem, me = memory.__dict__, req.player_name
    where, st = (req.turn, str(req.active_player or "")), mem.get(MEM)
    if st is None or st["in"] != where:
        st = {"in": where, "seen": {}, "on": {}}
    stack = list(reversed((req.observation or {}).get("stack") or ()))          # the bottom first, as ``stackread`` counts
    now, here = {}, set()
    for i, it in enumerate(stack):
        who = it.get("controller") or it.get("owner")
        key = str(it.get("id") or f"{who}:{it.get('name')}:{bool(it.get('ability_text'))}")
        here.add(key)
        what = reaches(it, me, catalogue) if who not in (None, me) else ""
        if what:
            now[key] = (what, str(it.get("name")), bool(handled(i, stack)))
    for key, (what, card, answered) in st["seen"].items():
        if key not in here and not answered:
            st["on"].setdefault(what, card)
    st["seen"] = now
    if st["on"] and req.action_type == "GAME_SELECT":
        offered = _offered(req.legal.choices or [], catalogue)
        if offered:
            st["on"].pop(ALL, None)
        if NONCREATURE in offered:
            st["on"].pop(NONCREATURE, None)
    if st["on"] or now:
        mem[MEM] = st
    else:
        mem.pop(MEM, None)


def held(memory: Any, view: Any) -> Ban:
    """What resolved this turn and still holds: the pilot leaves it on the view (``view.hushed``) for everything that reads locks."""
    st = memory.__dict__.get(MEM)
    if st is None or st["in"] != (view.turn, str(view.active_player or "")):
        return NONE
    what = ALL if ALL in st["on"] else NONCREATURE if NONCREATURE in st["on"] else ""
    return Ban(what, st["on"][what], turn=True) if what else NONE


def board(view: Any) -> Ban:
    """What the opponents' permanents (and a rule for everybody) forbid us in the turn under way. A view without a turn has none."""
    active = getattr(view, "active_player", None)
    if not active:
        return NONE
    ours = active == view.me.name
    for owner in [view.me, *view.opponents]:
        for p in owner.battlefield:
            for r in p.rules or (p.card or {}).get("rules") or ():
                low = _clean(r)
                if "cast" not in low:
                    continue
                if owner is not view.me and active == owner.name and _THEIR_TURN.search(low):
                    return Ban(NONCREATURE if "noncreature" in low else ALL, p.name, bool(_ABILITIES.search(low)))
                if not ours and (_OWN_TURN_ONLY.search(low) and (owner is not view.me or not low.startswith(("your opp", "each opp")))
                                 or owner is not view.me and _SORCERY_SPEED.search(low)):
                    return Ban(ALL, p.name)
    return NONE


def sorcery_speed(view: Any) -> bool:
    """No spell of ours over anything on the stack, our own turn included (Teferi, Time Raveler)."""
    return any(_SORCERY_SPEED.search(_clean(r)) for o in view.opponents for p in o.battlefield for r in p.rules or (p.card or {}).get("rules") or ())


def ban(view: Any) -> Ban:
    """What we cannot cast now, by both kinds: the stricter one."""
    now, seen = getattr(view, "hushed", None) or NONE, board(view)
    if not now.what or not seen.what:
        return now if now.what else seen
    return (now if now.what == ALL else seen)._replace(abilities=seen.abilities)


__all__ = ["ALL", "NONCREATURE", "Ban", "NONE", "ban", "board", "held", "note", "reaches", "sorcery_speed"]
