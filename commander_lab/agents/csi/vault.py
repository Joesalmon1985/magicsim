"""Lim-Dul's Vault, for every deck that holds it: the next five cards of the library for 1 life, or these stay.

The engine asks "Pay 1 life and look at the next 5 cards?" and, from patch 0022 on, names the five the player is looking at
(``looked_at`` in the observation, for the asked seat alone). The deck says what a card is worth to it; the rule is shared.
Without the names no life is paid for a pile nobody sees. The question comes at 1 life too, where paying loses the game.
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any, Callable, Iterable

QUESTION = "pay 1 life and look at the next"
PILE = 5
FLOOR = 10                      # life is not paid below this
LIFE = 1.5                      # what the first life paid must bring, in the card model's value: 1.5% to win next turn
LOOK = 1600                     # search nodes for next turn with one card of a pile drawn: a named card is looked at once, not as one of ninety draws
LIKELY = 0.5                    # the least chance that the life we can spare finds the piece


ON_TOP = re.compile(r"shuffles? and puts? (?:that|the) (?:last )?cards?[^.]* on top", re.I)
DRAWS = re.compile(r"\bdraws? (?:a|two|three|x) cards?", re.I)


def shuffled_away(ctx: Any, c: dict) -> str:
    """Why a card that we would put on top of the library now is not there when we draw, or '': a search of ours waits on the stack and
    shuffles after it (tr-r17 ia-seen-02 row 56: Lim-Dul's Vault over Urza's Saga's search, 8 life and a card for nothing). A draw at
    instant speed in hand may take the card before that."""
    if c.get("action") != "cast":
        return ""
    cat = ctx.catalogue

    def text(name: str) -> str:
        return " ".join(re.sub(r"<[^>]+>", "", str(r)) for r in (cat.get(name) or {}).get("rules") or [])
    name = str(c.get("name") or "")
    if not ON_TOP.search(text(name)):
        return ""
    for it in reversed(ctx.view.stack or []):                                # the top of the stack is last, and first to resolve
        if (it.get("controller") or it.get("owner")) not in (None, ctx.view.me.name):
            continue
        said = re.sub(r"<[^>]+>", "", str(it.get("ability_text") or "")) or text(str(it.get("name") or ""))
        if DRAWS.search(said):
            return ""                                                       # that draw takes the card first
        if "search your library" in said.lower() and not any(
                h.name != name and "Instant" in ((cat.get(h.name) or {}).get("types") or []) and DRAWS.search(text(h.name)) for h in ctx.view.hand):
            return f"{it.get('source_card') or it.get('name')} shuffles our library after it"
    return ""


def asks(ctx: Any) -> bool:
    return str(getattr(getattr(ctx, "req", None), "message", "") or "").lower().startswith(QUESTION)


def looked_at(ctx: Any) -> list[str]:
    got = (getattr(ctx.req, "observation", None) or {}).get("looked_at") or []
    return [str(c.get("name")) for c in got if isinstance(c, dict) and c.get("name")]


def chance(library: Iterable[str], seen: Iterable[str], good: Callable[[str], bool], piles: int = 1) -> float:
    """That one of the next ``piles`` holds a ``good`` card, from our own list less what we have seen: the order is not known."""
    left = [n for n in library if n not in set(seen)]
    hits = sum(1 for n in left if good(n))
    miss = 1.0
    for i in range(min(PILE * piles, len(left))):
        miss *= max(0, len(left) - hits - i) / (len(left) - i)
    return 1.0 - miss


def answer(ctx: Any, library: Iterable[str], good: Callable[[str], bool], floor: int = FLOOR) -> tuple[dict, str]:
    """(action, why): the pile that holds a ``good`` card stays; another is paid for while life and the odds allow it."""
    names, life = looked_at(ctx), int(ctx.view.me.life)
    stay = {"choice": "no"}
    if not names:
        return stay, "these cards stay: the question does not show them"
    before = ctx.memory.__dict__.setdefault("csi_vault", {"turn": None, "seen": set()})
    if before["turn"] != ctx.view.turn:
        before.update(turn=ctx.view.turn, seen=set())
    before["seen"] |= set(names)            # the piles we passed lie at the bottom
    piece = next((n for n in names if good(n)), None)
    if piece:
        return stay, f"{piece} is in this pile"
    if life - 1 < max(1, floor):
        return stay, f"life {life}: no further"
    p = chance(library, before["seen"], good, life - max(1, floor))
    if p < LIKELY:
        return stay, f"a piece is found with {p:.0%} at best: not worth the life"
    return {"choice": "yes"}, f"none of {', '.join(names)} is the piece; the life we can spare finds one with {p:.0%}"


def draw_waits(ctx: Any) -> bool:
    """Our own draw waits on the stack under the spell that arranges the library: the card on top is in our hand before anybody plays on."""
    for it in reversed((ctx.view.stack or [])[:-1]):
        if (it.get("controller") or it.get("owner")) not in (None, ctx.view.me.name):
            continue
        said = re.sub(r"<[^>]+>", "", str(it.get("ability_text") or "")).lower()
        if DRAWS.search(said) or re.search(r"\bdraws? an additional card", said):
            return True
        if not said or "search your library" in said:           # another spell of ours resolves first: it may shuffle
            return False
    return False


NAUSEAM = 20.0                  # what the card is worth that makes Ad Nauseam in hand payable: less than a likely win, more than any card without one


def put(ctx: Any, s: Any, V: Any, n: str) -> float:
    """What `n` is worth on top of our library: in hand now if a draw of ours waits (tr-r23 gf-seen-03 row 53: Demonic Tutor won with The One Ring's
    draw on the stack, was worth 7, and went to the bottom); else drawn next turn, where it may be the mana that Ad Nauseam in hand lacks (tr-r23
    ia-seen-06 row 183: Rite of Flame and Phyrexian Tower went under Beseech the Mirror)."""
    from . import nauseam
    from .bf_model import actions, apply
    from .model import card_cost, pay
    from .planner import next_turn
    from .specialist import _after_pick, _after_resolution
    if draw_waits(ctx):
        return V.value(_after_pick(_after_resolution(ctx, s), n, "hand")).value
    x = _after_pick(s, n, "top")
    worth = V.value(x).value
    adn = "Ad Nauseam"
    if worth < NAUSEAM and adn in s.hand and nauseam.brings(ctx, s) >= nauseam.GAIN:
        cost, there = card_cost(adn, ctx.catalogue), next_turn(x)
        if pay(there, cost) is None and any(a.card == n and (y := apply(there, a, ctx.catalogue)) is not None and pay(y, cost) is not None
                                            for a in actions(there, ctx.catalogue, set())):
            return NAUSEAM
    return worth


def next_five(spec: Any, ctx: Any, s: Any, V: Any) -> list:
    """The answer of a deck with the card model: whether these five stay, or a life buys the next. A pile is worth its best
    card on top of the library. Paying loses it, so it is paid while the next pile, dealt from the cards we have not seen, is
    better by more than the life; a life is worth more the fewer are left, and so a lesser pile stays as they go."""
    from .model import relevant_cards, replace
    names, life = looked_at(ctx), int(ctx.view.me.life)
    if not names:
        return [spec.rec({"choice": "no"}, 400.0, "these cards stay: the question does not show them", csi_level=2)]
    mem = ctx.memory.__dict__.setdefault("csi_piles", {})
    if mem.get("turn") != ctx.view.turn or mem.get("mana") != (s.hand, len(s.sources), s.pool):
        s = replace(s, top=(), library=s.library | set(s.top))
        plain = V.value(replace(s, top=())).value
        rel = relevant_cards(s, V.catalogue) | set(names)
        order = [*dict.fromkeys(names), *sorted(n for n in s.library if n in rel and n not in names)]       # these five first: the search has its limit
        usual, V.p = V.p, dataclasses.replace(V.p, draw_budget=max(V.p.draw_budget, LOOK))
        try:
            mem.update(turn=ctx.view.turn, mana=(s.hand, len(s.sources), s.pool), seen=set(), plain=plain,
                       worth={n: put(ctx, s, V, n) for n in order})
        finally:
            V.p = usual
    worth, plain = mem["worth"], mem["plain"]
    mem["seen"] |= set(names)
    here = max(worth.get(n, plain) for n in names)
    best = max(names, key=lambda n: worth.get(n, plain))
    left = sorted((worth.get(n, plain) for n in s.library | set(s.top) if n not in mem["seen"]), reverse=True)
    gain, miss = 0.0, 1.0                   # the mean of what the next five's best card is worth above this pile's
    for i, v in enumerate(left):
        if v <= here:
            break
        hit = min(1.0, PILE / (len(left) - i))
        gain += miss * hit * (v - here)
        miss *= 1.0 - hit
    price = LIFE * max(1.0, 20.0 / max(1, life - FLOOR))
    if life - 1 < FLOOR or gain <= price:
        return [spec.rec({"choice": "no"}, 400.0, f"{best} is worth {here:.0f}: the next pile adds {gain:.0f}, not worth a life of {life}", csi_level=2)]
    return [spec.rec({"choice": "yes"}, 400.0, f"{best} is worth {here:.0f}: the next pile adds {gain:.0f} on average ({life} life)", csi_level=2)]


__all__ = ["answer", "asks", "chance", "draw_waits", "looked_at", "next_five", "put", "shuffled_away"]
