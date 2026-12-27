"""The seven cards kept at our cleanup, chosen together (Blue Farm in a goldfish race).

One card at a time, the planner rates nearly every card of a twenty-card hand alike (any one of them can go), and the order of
the ties decided: Mana Vault, Chrome Mox and Fellwar Stone were discarded and three mana short decided the next turn (tr-r11e
fresh-01). Here the whole hand is asked first: when it wins next turn, on the mana we will really have, the cards of that win are
kept. Without one the cards go one by one, each time the one whose loss costs the least of what the seven do next turn: the mana
they make, the pieces they hold, and what Necropotence's next cards would win from there.

Only cards we hold are used; no draw is known. The work is counted in nodes."""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from . import parts
from .bf_model import actions, apply
from .knowledge import knowledge
from .model import BREACH, HAND_GUIDES, NECRO, AState, card_types, land_source, next_turn, src_colours
from .planner import colour_fit, search_win

AGAIN = frozenset({BREACH, "Flashback", "Will of the Jeskai"})      # they cast what lies in our graveyard
SEARCH = 10000                  # nodes for the win of the whole hand
SHORT = 4000                    # nodes to prove it again with a card less
LONG = 0.5                      # a win that fails more often is no reason to keep its cards
PERMANENT = frozenset({"rock", "mox_opal", "mox_chrome", "mox_diamond"})
RITUALS = frozenset({"ritual", "ritual_cabal", "ritual_culling"})
# what a card still in hand is worth to a later turn, in the units of one permanent mana being 3
HELD = {"oracle": 6.0, "oracle_partner": 6.0, "breach": 6.0, "tutor": 6.0, "led": 5.0, "brain_freeze": 2.5, "station": 3.0,
        "ad_nauseam": 6.0, "wheel": 4.0, "necro": 5.0, "borne": 3.0, "flash_creature": 3.0, "reclamation": 2.0, "photo": 2.0,
        "petal": 4.0, "ritual": 3.0, "guide": 2.0, "land": 2.0, "fetch": 2.0, "mox_chrome": 1.0, "mox_diamond": 1.0}


def _fx(name: str) -> str:
    k = knowledge(name)
    return k.fx if k is not None else ""


def _turn(s: AState, hand: tuple[str, ...]) -> AState:
    """Our next turn with these cards; what we draw is unknown (under Necropotence nothing). For the turbo deck the cards that
    go lie in the graveyard then, for Underworld Breach and Flashback (Necropotence exiles them), in a race as well (F-105, tr-r23 gf-fresh-22
    rows 52 to 74: 23 cards discarded beside Breach, and next turn was read with three to escape by)."""
    if s.kit and NECRO not in s.battlefield and AGAIN & (s.battlefield | set(hand)):
        s = replace(s, graveyard=s.graveyard | (set(s.hand) - set(hand)))
    # a Guide makes mana from the hand only: discarded, it paid for a win none of the seven had (tr-r19 ia-seen-08 rows 123-130: Underground
    # Sea, the fourth land for Thassa's Oracle and Tainted Pact, was discarded)
    held = tuple(x for x in s.sources if x.name not in HAND_GUIDES or x.name in hand)
    return next_turn(replace(s, hand=hand, top=(), sources=held), None)


def _less(hand: tuple[str, ...], c: str) -> tuple[str, ...]:
    i = hand.index(c)
    return hand[:i] + hand[i + 1:]


def _search(V: Any, s: AState, hand: tuple[str, ...], budget: int):
    r = search_win(_turn(s, hand), V.catalogue, V.p, budget)
    V.nodes += r.nodes
    return r


def winning(V: Any, s: AState, hand: tuple[str, ...], budget: int = SEARCH) -> float:
    """The chance of the best win next turn with these cards."""
    r = _search(V, s, hand, budget)
    return 1.0 - r.risk if r.won and r.risk <= LONG else 0.0


def _finishes(V: Any, s: AState, hand: tuple[str, ...], n: int) -> tuple[str, ...]:
    """A win next turn that a hand of twenty or thirty cards hides from its own search: each finish we hold by itself, with one land, the
    cheapest mana beside it, and Underworld Breach to cast again what goes."""
    from .model import CONSULT, ORACLE, PACT, card_cost
    from .turbo import entry
    cat = V.catalogue
    mana = [h for h in dict.fromkeys(hand) if (k := entry(h)) is not None and (k.fx in RITUALS - {"ritual_culling"} or k.fx in ("petal", "led", "t_treasure"))]
    mana.sort(key=lambda h: (card_cost(h, cat).total, h))
    lands = [h for h in dict.fromkeys(hand) if (x := land_source(h)) is not None and x.colours]
    lands.sort(key=lambda h: (-len(land_source(h).colours), -land_source(h).amount, h))
    for partner in (CONSULT, PACT):
        for again in ((BREACH,), ()):
            base = (ORACLE, partner, *again)
            if not set(base) <= set(hand):
                continue
            for land in (*lands[:2], None):
                got = (*base, *((land,) if land else ()), *mana)[:n]
                if winning(V, s, got, SHORT) >= 1.0 - LONG:
                    return got
    return ()


def _core(V: Any, s: AState, hand: tuple[str, ...], n: int, idle: frozenset[str]) -> tuple[str, ...]:
    """At most `n` cards that win next turn; empty when there are none. As surely as the whole hand when that can be: Gamble's
    discard falls on the line more often from seven cards than from twenty, and the line is still the best we have."""
    r = _search(V, s, hand, SEARCH)
    if not r.won or r.risk > LONG:
        return _finishes(V, s, hand, n) if s.kit else ()
    named = {x for a in r.acts for x in (a.card, a.target, *a.extra)}
    used = tuple(h for h in hand if h in named)
    for p in dict.fromkeys((1.0 - r.risk - 0.02, 1.0 - LONG)):
        # the cards the line names, when they win alone (what a pile needs after its split is not named)
        rest = used if len(used) < len(hand) and winning(V, s, used, SHORT) >= p else hand
        for c in sorted(rest, key=lambda h: (h not in idle, _fx(h) not in ("", "none"), h)):
            if len(rest) <= n and p < 1.0 - r.risk - 0.02:
                break                               # the other cards share the random discard: no fewer than needed
            less = _less(rest, c)
            if winning(V, s, less, SHORT) >= p:
                rest = less
        if len(rest) <= n:
            return rest
    return ()


def _built(V: Any, s: AState) -> AState:
    """The land and the permanent mana of `s` in play. With the part ``sources``, of lands that add alike the one that
    makes more colours itself (Command Tower before a fetched Watery Grave)."""
    ours = parts.on("sources")
    for _ in range(6):
        best = None
        for a in actions(s, V.catalogue, set()):
            if a.kind not in ("land", "fetch") and not (a.kind == "cast" and _fx(a.card) in PERMANENT):
                continue
            nxt = apply(s, a, V.catalogue)
            if nxt is None:
                continue
            made = nxt.sources + nxt.tapped
            t = (sum(x.amount for x in made), len({c for x in made for c in x.colours}), len(nxt.hand),
                 *((sum(len(src_colours(x, nxt.opp_colours)) for x in made),) if ours else ()), a.label())
            if best is None or t > best[0]:
                best = (t, nxt)
        if best is None:
            return s
        s = best[1]
    return s


def _use(name: str, cat: Any) -> str:
    """What a card in hand is for. The model's registry has no entry for some searches: Wishclaw Talisman, and Lim-Dul's Vault, a pile on top of the library
    (tr-r24 ia-fresh-01 s0 rows 143 to 150: both discarded as worth nothing)."""
    from . import vault
    from .turbo import entry
    fx = _fx(name)
    if fx in ("", "none"):
        text = re.sub(r"<[^>]+>", "", " ".join(map(str, (cat.get(name) or {}).get("rules") or [])))
        fx = "tutor" if getattr(entry(name), "fx", "") == "t_wish" or vault.ON_TOP.search(text) and "Creature" not in card_types(name, cat) else fx
    return fx


def _later(V: Any, s: AState, hand: tuple[str, ...]) -> float:
    """What a hand that does not win next turn is worth to the turn after it: the mana it builds, what Necropotence's next cards
    would win from there, and the pieces, tutors and one-shot mana still held."""
    end = _built(V, _turn(s, hand))
    seen: dict[str, int] = {}
    held = 0.0
    creature = bool(end.creatures) or any("Creature" in card_types(h, V.catalogue) for h in end.hand)
    for h in end.hand:
        fx = _use(h, V.catalogue)
        if fx == "ritual_culling" and not creature:
            continue
        w = HELD.get("ritual" if fx in RITUALS else fx, 0.0)
        kind = "ritual" if fx in RITUALS else fx
        held += w / (1 + seen.get(kind, 0))             # a second card of the same use adds less
        seen[kind] = seen.get(kind, 0) + 1
    made = end.sources + end.tapped
    mana = sum(min(x.amount, 2) if x.one_shot else x.amount for x in made)
    return V.p.win_next * (V._dig(end) or 0.0) + held + 3.0 * min(mana, 8) + 3.0 * colour_fit(end)


def keep(V: Any, s: AState, hand: tuple[str, ...], n: int = 7, idle: frozenset[str] = frozenset()) -> tuple[str, ...]:
    """The `n` cards of `hand` to keep (``_kept``). Where the others lie in the graveyard next turn (``_turn``), that is one more way to
    choose: a ritual that Underworld Breach casts again need not be held. The better of the two next turn stands, the plain one in a tie."""
    plain = _kept(V, replace(s, hand=()), hand, n, idle)
    if len(hand) <= n or _turn(s, hand[:1] + tuple(AGAIN & set(hand))).graveyard == s.graveyard:
        return plain
    sure = winning(V, s, plain)
    if sure >= 0.98:
        return plain
    other = _kept(V, s, hand, n, idle)
    return other if set(other) != set(plain) and winning(V, s, other) > sure + 0.02 else plain


def _kept(V: Any, s: AState, hand: tuple[str, ...], n: int, idle: frozenset[str]) -> tuple[str, ...]:
    """`idle`: cards that do nothing in this race (counters, shields); they go first, but one
    may pay for Chrome Mox."""
    if len(hand) <= n:
        return hand
    core = _core(V, s, hand, n, idle)
    left = hand
    for c in sorted(set(hand), key=lambda h: (_fx(h) not in ("", "none"), h)):
        while len(left) > n and c in idle and left.count(c) > core.count(c):
            left = _less(left, c)
    while len(left) > n:
        free = [c for c in sorted(set(left)) if left.count(c) > core.count(c)]
        spare_lands = [c for c in free if "Land" in card_types(c, V.catalogue)]
        if len(spare_lands) > 3:
            # one land a turn: beyond three the choice is only which colours stay
            free = spare_lands
        left = _less(left, max(free, key=lambda c: (_later(V, s, _less(left, c)), c)))
    return left


def dead_first(plan: Any, hand: list[str], cat: Any) -> str | None:
    """The London mulligan's bottom card in a race: a counter or a shield no line uses, before the plan's estimate is asked.
    Its samples could not tell Enlightened Tutor from Flusterstorm (tr-r11e fresh-09: 8.40 against 9.25 turns from twenty deals),
    and one of the two does nothing. One is kept as Chrome Mox's only fuel; a creature that costs up to three is a body."""
    from .goldfish import interaction_cards, shield_cards
    from .model import card_cost
    if plan.deck != "bluefarm":
        return None
    dead = [h for h in hand if h in interaction_cards() | shield_cards() and h not in plan.pieces and h not in plan.tutors
            and h not in plan.mana and not plan.is_land(h)
            and not ("Creature" in card_types(h, cat) and card_cost(h, cat) is not None and card_cost(h, cat).total <= 3)]
    if not dead or "Chrome Mox" in hand and len(dead) == 1:
        return None
    return max(dead, key=lambda h: (card_cost(h, cat).total if card_cost(h, cat) is not None else 9, h))


__all__ = ["keep", "winning", "dead_first"]
