"""A tutor for the mana that is missing (Blue Farm), or for the draw engine as well (a kit deck: RogSi).

Where no card on offer wins within the turns the planner looks at, the count of route pieces decides, and it always names a piece:
Thassa's Oracle on two lands with no third in hand (tr-r19 gf-seen-01 row 13: the next land came on turn 5). So with that little mana
the best pieces and the best mana are played out against each other over the same draws, dealt from the names left in the library, and
mana is taken where it wins clearly sooner.

RogSi holds the fast mana, and what it lacks is cards: Imperial Seal took Thassa's Oracle with Grim Monolith and City of Traitors in hand,
where Ad Nauseam wins three turns sooner over sixteen draw orders (F-122: tr-r20 ia-seen-01 s3 row 9). The engines are played out with it."""
from __future__ import annotations

from typing import Any

from .knowledge import knowledge
from .model import AState, card_types, land_cost_rank, lasting, next_turn, replace, source_for_permanent

SHORT = 2                       # mana a turn, the land in hand counted: below what Thassa's Oracle and a partner cost together
SOON = 0.1                      # a card that wins next turn this often needs no comparison
PIECES = 3                      # the planner's best targets, against the best of each kind of mana
LOOK, DEALS, TURNS = 8, 32, 7   # draw orders of the first look and of the second, and the turns each is played for
ENGINES = ("Ad Nauseam", "Necropotence", "Dark Ritual")      # and the ritual that pays for them
SOONER = 0.75                   # turns by which mana must win earlier on average


def makes(s: AState, catalogue: Any) -> int:
    """The mana we make a turn from the next one on, a land in hand played."""
    lands = [h for h in s.hand if "Land" in card_types(h, catalogue)]
    return sum(x.amount for x in lasting(s)) + len(s.fetches) + len(lands[:1])


def kinds(names: Any, catalogue: Any) -> list[str]:
    """The best of each kind of mana among ``names``: a fetch, a land for most colours, one for two mana, a rock that pays for itself."""
    best: dict[str, tuple] = {}
    for n in sorted(names):
        k = knowledge(n)
        src = source_for_permanent(n, None, "", catalogue)
        if "Land" in card_types(n, catalogue):
            kind = "fetch" if k is not None and k.fx == "fetch" else "two" if src is not None and src.amount > 1 else "colours"
            worth = (len(src.colours) if src is not None else 0, -land_cost_rank(n, catalogue))
        elif k is not None and k.fx == "rock" and src is not None and src.amount > 1:
            kind, worth = "rock", (src.amount, 0)
        else:
            continue
        if kind not in best or worth > best[kind][0]:
            best[kind] = (worth, n)
    return [n for _w, n in best.values()]


def sooner(V: Any, after: dict[str, AState], ranked: list[str]) -> str | None:
    """The mana to take instead of ``ranked[0]``, or None. ``after``: the position each target leaves."""
    from .planner import rollout_turns
    cat = V.catalogue
    mana = [n for n in kinds(after, cat) + [n for n in ENGINES if n in after and after[n].kit] if n not in ranked[:PIECES]]
    if not mana or makes(after[ranked[0]], cat) > SHORT:
        return None
    library = sorted(after[ranked[0]].library | {ranked[0]})

    def turn(n: str, deals: int) -> float:
        s = next_turn(V._end_of_turn(after[n]))
        if n not in s.hand and n not in s.battlefield and n not in s.graveyard and n not in s.exile:
            s = replace(s, hand=(*s.hand, n), library=s.library - {n}, top=tuple(x for x in s.top if x != n))
        firsts = rollout_turns(V, s, library, deals, TURNS, seed=len(library))
        return sum(f or TURNS + 1 for f in firsts) / deals
    # a first look at all of them, then the best of each side over more draws
    first = {n: turn(n, LOOK) for n in ranked[:PIECES] + mana}
    piece, best = (min(names, key=lambda n: (first[n], n)) for names in (ranked[:PIECES], mana))
    return best if first[best] < first[piece] and turn(best, DEALS) + SOONER <= turn(piece, DEALS) else None


__all__ = ["kinds", "makes", "sooner"]
