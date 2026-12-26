"""A copy is what the board shows, not all that the catalogue says of the name it took.

The engine names a copy by what it copies, and the view then reads that card's page. The page knows neither the "except" of the card that copied
nor that a permanent is no creature now. Each of these was read wrongly:

* Imposter Mech as Birds of Paradise is an artifact and no creature: Transmute Artifact had nothing to sacrifice, and a proved win of the next
  turn was given up for a Badgermole Cub (tr-r16 ia-fresh-01 seat 1 row 69). Its crew cost shows it to every seat;
* Phyrexian Metamorph as a creature is an artifact as well, Mockingbird is a Bird as well (Valley Floodcaller untaps it): the seat that controls a copy sees the card
  it was (``original_card``), and the "except" is read from that card;
* a bestowed Springheart Nantuko, or Enduring Vitality after its death, is no creature while the engine shows no power for it;
* a token that copies a card is a token, and a copy of our commander is not our commander: neither makes Fierce Guardianship free;
* a commander cast again says "Commander 2 times played", and the view looks for "1 time played": from his second cast on Kinnan was no commander,
  no set-up turn was searched for (tr-r22 ia-seen-09 s2 row 263, ia-seen-12 s0 row 101) and Fierce Guardianship cost mana.
"""

from __future__ import annotations

import re
from typing import Any

AS_WELL = re.compile(r"except it's an? (\w+) in addition to its other types", re.I)
CARD_TYPES = frozenset({"Artifact", "Creature", "Enchantment", "Land", "Planeswalker", "Battle"})
PLAYED = re.compile(r"commander \d+ times? played", re.I)


def _put_right(p: Any, raw: dict, catalogue: Any) -> None:
    rules = [str(r) for r in p.rules or ()]
    if raw.get("token"):
        p.is_token = True
    played = any(PLAYED.search(r) for r in rules)
    if raw.get("copy") and p.is_commander and not played:
        p.is_commander = False
    elif played:
        p.is_commander = True
    if not p.card:
        return
    types, kinds = list(p.card.get("types") or ()), list(p.card.get("subtypes") or ())
    if not p.is_creature and "Creature" in types:
        if any(r.lower().startswith("crew ") for r in rules):
            types, kinds = ["Artifact"], ["Vehicle"]
        elif len(types) > 1:
            types.remove("Creature")
    was = raw.get("original_card")
    if raw.get("copy") and was and was != p.name and catalogue is not None:
        text = " ".join(str(r) for r in (catalogue.get(str(was)) or {}).get("rules") or ())
        for word in (m[1].capitalize() for m in AS_WELL.finditer(text)):
            to = types if word in CARD_TYPES else kinds
            if word not in to:
                to.append(word)
    if types != list(p.card.get("types") or ()) or kinds != list(p.card.get("subtypes") or ()):
        p.card = dict(p.card, types=types, subtypes=kinds)          # the catalogue's own page stays as it is
        p.subtypes = set(kinds)


def put_right(view: Any, req: Any, catalogue: Any) -> None:
    """Every permanent in play, ours and theirs."""
    board = (req.observation if isinstance(req.observation, dict) else {}).get("board") or []
    raws = {str(c.get("id")): c for pl in board if isinstance(pl, dict) for c in pl.get("battlefield") or [] if isinstance(c, dict)}
    for pl in [view.me, *view.opponents]:
        for p in pl.battlefield:
            _put_right(p, raws.get(str(p.id)) or {}, catalogue)


def arrivals(memory: Any, view: Any, req: Any) -> None:
    """The engine shows summoning sickness for creatures only, and what is none yet may become one: Mirage Mirror, cast this turn, became Bloom Tender, whose {T}
    could not be used, where Arcane Signet gave the colour (F-247, tr-r22 ia-fresh-11 s1 rows 107 to 125). So every permanent of ours that was not there as our
    latest turn began is marked; nobody asks that of a permanent that is no creature. Unknown before a turn of ours was seen: nothing is marked."""
    now, here = (req.turn, req.active_player), frozenset(str(p.id) for p in view.me.battlefield)
    began = memory.__dict__.get("csi_turn_began")
    if view.my_turn and (began is None or began[0] != now):
        began = memory.__dict__["csi_turn_began"] = (now, here)
    if began is None:
        return
    for p in view.me.battlefield:
        if not p.is_creature and str(p.id) not in began[1]:
            p.summoning_sick = True


__all__ = ["arrivals", "put_right"]
