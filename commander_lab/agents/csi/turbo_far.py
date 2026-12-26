"""The turns after the next one for a kit state (turbo.py).

``bf_far.Far`` plays the next turns with the cards we know. Two things it misses decide the first turns of a deck built on
speed; they are read here, for kit states alone:

* its list of development turns is cut at a fixed length and a tutor's targets fill it before the land drop is made, so the
  land in hand was never played in the look: the land comes first here;
* the cards Necropotence draws this turn are unknown, so a turn's delay cost nothing: a play that keeps Necropotence for next
  turn is never worth more, for what Necropotence wins, than the play that casts it now.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from . import bf_dig, turbo
from .bf_far import TARGETS, Far
from .bf_model import actions, apply
from .model import AState, Act, card_cost, lasting, pending

NECRO = "Necropotence"
LANDS = 4                       # land drops a development turn is tried with
FULL = 7                        # cards Necropotence must have life for: what the cleanup leaves us


def land_drops(s: AState, cat: Any) -> list[tuple[Any, AState]]:
    """Each land drop with the position it leaves. No fetch while a card we put on top waits to be drawn."""
    if not s.land_drop:
        return []
    out: dict[tuple, tuple[Any, AState]] = {}
    for a in actions(s, cat, TARGETS):
        if a.kind == "land" and not (s.top and a.target):
            n = apply(s, a, cat)
            if n is not None:
                out.setdefault(n.key(), (a, n))
    return list(out.values())


BIG = ("ad_nauseam", "necro", "wheel")      # a turn that resolves one of these is an attempt: its cards win the turn after
MANA = ("land", "fetch", "rock", "petal", "mox_opal", "mox_diamond", "mox_chrome", "ritual", "ritual_cabal", "ritual_culling", "t_treasure", "t_amber", "t_drum", "t_jeska")
WIDER = 3                       # nodes of a comparison, against Blue Farm's: a third of them ran out, and then nothing after the next turn was seen
PAYING = 90                     # positions one draw's mana is looked for in


def cast_for_cards(s: AState, card: str, cat: Any) -> AState | None:
    """`s` once this draw has resolved, its cards counted and not known; None when it cannot be paid."""
    if card != bf_dig.AD_NAUSEAM:
        return apply(s, Act("cast", card), cat)
    x = bf_dig.on_the_stack(s, (Act("cast", card),), cat, apply)
    each = max(0.5, sum(card_cost(c, cat).total for c in sorted(s.library)) / max(1, len(s.library)))
    n = min(int((s.life - turbo.LIFE_LEFT) / each), s.library_size) if x is not None else 0
    return replace(x, dug=x.dug + n, life=turbo.LIFE_LEFT, library_size=x.library_size - n) if n >= FULL else None


def engines(s: AState, cat: Any, spend: Any = lambda n: None) -> list[AState]:
    """Where this turn can end with one of the big draws of our hand resolved, by the fewest cards its mana takes: the list of ends (bf_far)
    is cut at a fixed length, and a ritual, a second one and the draw lie too deep in it."""
    out = []
    for card in sorted({h for h in s.hand if (k := turbo.entry(h)) is not None and k.fx in BIG}):
        queue, seen, n = [s], {s.key()}, 0
        while queue and n < PAYING:
            cur = queue.pop(0)
            end = cast_for_cards(cur, card, cat)
            if end is not None and not end.won:
                out.append(end)
                break
            for a in actions(cur, cat, frozenset()):
                k = turbo.entry(a.card)
                if a.card == card or a.target == card or k is None or k.fx not in MANA or n >= PAYING:
                    continue
                nxt = apply(cur, a, cat)
                n += 1
                if nxt is not None and not nxt.won and nxt.key() not in seen:
                    seen.add(nxt.key())
                    queue.append(nxt)
        spend(n)
    return out


class Look(Far):
    """The same look with the land drop made first: a land before the spells costs nothing. And with the big draws in it: the turn that casts
    Ad Nauseam, Necropotence or a wheel ends with cards we do not know, worth what such hands win (turbo.FRESH)."""

    def chance(self, end: AState) -> float:
        p = super().chance(end)
        return max(p, (self.V._dig(end) or 0.0) * (1.0 - end.risk)) if end.dug else p

    def worth(self, s: AState, p_next: float) -> float:
        out = super().worth(s, p_next)
        n = s.dug + draws(self.V, s)
        if n and not pending(s):
            out = max(out, turbo.fresh(n, sum(x.amount for x in lasting(s) if not x.one_shot), NECRO in s.battlefield)[1] * (1.0 - s.risk))
        return out

    def _spend(self, n: int) -> None:
        self.left -= n

    def ends(self, s: AState, limit: int) -> list[AState]:
        lands = [n for _a, n in land_drops(s, self.V.catalogue)]
        self.left -= len(lands)
        big = engines(s, self.V.catalogue, self._spend)
        if not lands:
            return big + super().ends(s, limit)
        lands = sorted(lands, key=lambda n: -self.V.progress(n))[:LANDS]
        out = {e.key(): e for e in [*big, s]}
        for n in lands:
            for e in super().ends(n, max(4, limit // len(lands))):
                out.setdefault(e.key(), e)
        return list(out.values())


def outlook(V: Any, s: AState) -> float:
    """What a position in our main phase is worth with the turns after the next one, a big draw it can pay for this turn included."""
    val, out = V.value(s), []
    if val.win_now.won or val.p_next >= 0.5:
        return val.value
    look = Look(V)
    for x, v in [(s, val), *((e, V.value(e)) for e in engines(s, V.catalogue))]:
        out.append(v.value + (0.0 if v.win_now.won else look.worth(x, v.p_next)))
    return max(out) if look.fair else val.value


def draws(V: Any, s: AState) -> int:
    """The cards Necropotence in play pays for before our next turn, with the owner's limits on life and hand."""
    return max(0, min(s.life - V.p.necro_life_floor, V.p.necro_hand - len(s.hand), s.library_size)) if NECRO in s.battlefield else 0


def delayed(look: Far, valued: list, out: list[float]) -> list[float]:
    """The values of the plays ((position, valuation) pairs), where Necropotence cast now is worth at least what it wins a turn later."""
    V = look.V
    now = [i for i, (s, val) in enumerate(valued) if not val.win_now.won and not pending(s) and draws(V, s) >= FULL]
    later = [i for i, (s, val) in enumerate(valued) if not val.win_now.won and NECRO in s.hand and out[i] > val.value]
    if not now or not later:
        return out
    # tr-r16 gf-fresh-04 rows 23 and 35: Culling the Weak would have cast it on turn 2, and Vampiric Tutor took the {B}, then
    # passing kept it in hand, each for Necropotence a turn later
    i = max(later, key=lambda k: out[k] - valued[k][1].value)
    s, val = valued[i]
    hand = list(s.hand)
    hand.remove(NECRO)
    gain = out[i] - val.value - look.worth(replace(s, hand=tuple(hand)), val.p_next)
    return [max(v, valued[k][1].value + gain) if k in now else v for k, v in enumerate(out)]


__all__ = ["Look", "delayed", "draws", "cast_for_cards", "engines", "land_drops", "outlook"]
