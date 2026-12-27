"""Cards of the opponents that a spell of ours lets us cast this turn ("Exile all opponents' graveyards. You may cast spells from among those cards
this turn, and you may spend mana as though it were mana of any type"): what the card model knows of them.

(F-047, tr-r22 ia-fresh-16 s0 row 227: Demonic Consultation and Lotus Petal lay in the opponents' graveyards, Thassa's Oracle was in our hand with
the mana for all of it, and the model saw no win.)

Three fields of the model's state: ``graves``, what the spell would lend us, read only while we hold it or it is on the stack; ``lent``, what we may cast
from exile this turn; ``theirs``, what we have cast of it. A lent card is cast like one in hand, for mana of any type, and is not in our hand: Lion's Eye
Diamond discards none of it. What we have cast never comes to our graveyard, so nothing brings it back; a permanent stays ours. The rest goes back at the
end step: a later turn knows none of it. All of it is public.

Cards of our own that a spell of ours exiles from the top of our library to be played this turn (Jeska's Will) are read the same way: they are in ``lent``,
and in ``ours`` as well, since they cost their own colours, come to our graveyard, and a land among them is this turn's drop. (tr-r23 gf-seen-19 s1 rows 94
to 105: Infernal Plunge lay there with Rograkh in play, and Gamble took the last red mana for a card that nothing could pay.)

Not modelled: the opponents' graveyards of our next turn, a tutor for the spell itself, a loop through Underworld Breach with a card of theirs."""
from __future__ import annotations

import re
from typing import Any

from .knowledge import knowledge

TEXT = re.compile(r"exile all opponents' graveyards\. you may cast spells from among those cards this turn", re.I)
FROM_HAND_ONLY = re.compile(r"can't cast spells from anywhere other than", re.I)
MEM = "csi_borrow"                       # (turn, what their graveyards held while we had the spell)
TURNS_UP = re.compile(r"exile the top \w+ cards? of your library\. you may (?:play|cast) (?:them|that card|those cards) this turn", re.I)
UP = "csi_turned_up"                     # (turn, our exile and hand while we had such a spell)
KEPT = "csi_borrowed"                    # what we have cast of it in this game
# with Underworld Breach these make a loop out of our graveyard, and theirs do not come to it
LOOPS = ("led", "petal", "brain_freeze", "station", "rock", "mox_opal", "mox_chrome")
# what a win of this turn is made of; the rest of their cards would only widen the search
USED = (*LOOPS, "oracle", "oracle_partner", "ritual", "ritual_cabal", "ritual_culling", "tutor", "ad_nauseam", "borne")

_TEXTS: dict[tuple[int, str], bool] = {}


def lends(name: str, catalogue: Any) -> bool:
    """Whether this spell lets us cast from the opponents' graveyards."""
    key = (id(catalogue), name)
    hit = _TEXTS.get(key)
    if hit is None:
        rules = ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or []
        hit = _TEXTS[key] = any(TEXT.search(str(r)) for r in rules)
    return hit


def turns_up(name: str, catalogue: Any) -> bool:
    """Whether this spell exiles cards from the top of our library for us to play this turn."""
    return any(TURNS_UP.search(re.sub(r"<[^>]+>", "", str(r))) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ()
               if "exile the top" in str(r).lower())


def _turned(ctx: Any, hand: Any, on_stack: Any, mem: dict) -> frozenset[str]:
    """The cards of ours that such a spell has exiled this turn and that lie there still. Noted while we hold the spell: what was in our hand then went
    to exile for something else (a pitched card, Simian Spirit Guide)."""
    view = ctx.view
    now = frozenset(str(c.get("name")) for c in getattr(view, "my_exile", None) or () if isinstance(c, dict))
    if not view.my_turn:
        return frozenset()
    if any(turns_up(n, ctx.catalogue) for n in (*hand, *on_stack)):
        mem[UP] = (view.turn, now | set(hand))
        return frozenset()
    turn, before = mem.get(UP) or (None, frozenset())
    return now - before if turn == view.turn else frozenset()


def useful(names: Any, catalogue: Any) -> frozenset[str]:
    """The spells among `names` that a win may use, and of their tutors the cheapest one that finds any card."""
    from . import turbo
    from .model import card_cost, card_types
    out, tutors = set(), []
    for n in set(names):
        k = turbo.CARDS.get(n) or knowledge(n)
        if k is None or not card_types(n, catalogue) or "Land" in card_types(n, catalogue):
            continue
        fx = turbo.LIKE.get(k.fx, k.fx)
        if fx == "tutor":
            if k.params.get("kind") == "direct" and not turbo.asks_types(n, catalogue):
                tutors.append((card_cost(n, catalogue).total, n))
        elif fx in USED:
            out.add(n)
    return frozenset(out | {n for _c, n in sorted(tutors)[:1]})


def read(ctx: Any, hand: Any, on_stack: Any, battlefield: Any) -> dict[str, frozenset]:
    """The three fields as the table shows them; {} in nearly every state."""
    view, cat = ctx.view, ctx.catalogue
    mem = getattr(getattr(ctx, "memory", None), "__dict__", {})
    kept = mem.get(KEPT) or set()
    held = [n for n in (*hand, *on_stack) if lends(n, cat)]
    noted = mem.get(MEM) or (None, ())
    up = _turned(ctx, hand, on_stack, mem)
    if not held and noted[0] != view.turn and not kept and not up:
        return {}
    out: dict[str, frozenset] = {}
    alive = [o for o in view.opponents if getattr(o, "alive", True)]
    barred = not view.my_turn or any(FROM_HAND_ONLY.search(str(r)) for o in alive for p in o.battlefield for r in p.rules or ())
    there = frozenset(str(c.get("name")) for o in alive for c in o.graveyard or () if isinstance(c, dict))
    if held:
        if view.my_turn:
            mem[MEM] = (view.turn, there)
        if not barred and (got := useful(there, cat)):
            out["graves"] = got
    elif noted[0] == view.turn and any(lends(str(c.get("name")), cat) for c in getattr(view, "my_exile", None) or () if isinstance(c, dict)):
        # it has resolved: it exiles itself, and what it lends lies in the opponents' exile until it is cast
        seen = getattr(getattr(ctx, "req", None), "observation", None) or {}
        now = {str(c.get("name")) for b in seen.get("board") or () if isinstance(b, dict) and not b.get("is_you") and b.get("name") != view.me.name
               for c in b.get("exile") or () if isinstance(c, dict)} - there           # (a card still in a graveyard was not taken)
        cast = {n for n in set(noted[1]) - now if n in battlefield}
        if cast:
            kept = mem[KEPT] = kept | cast
        if not barred and (got := useful(noted[1] & now, cat)):
            out["lent"] = got
    if mine := frozenset(kept & set(battlefield)):
        out["theirs"] = mine
    if up and not any(FROM_HAND_ONLY.search(str(r)) for o in alive for p in o.battlefield for r in p.rules or ()):
        out["ours"], out["lent"] = up, out.get("lent", frozenset()) | up
    return out


def as_held(s: Any, graves: bool = False) -> Any:
    """`s` with the lent cards in hand, and with ``graves`` those the spell in hand would lend: for a question about what is in reach."""
    from .model import replace
    more = s.lent | (s.graves if graves else frozenset())
    return replace(s, hand=s.hand + tuple(sorted(more - set(s.hand))), lent=frozenset(), ours=frozenset(), graves=frozenset())


def offers(s: Any, acts: Any) -> list:
    """The actions of `s`, ``acts`` its own function: a lent card is one more to cast. It is not in our hand, so nothing else is done with it."""
    from .model import replace
    more = s.lent - set(s.hand)
    shut = {n for n in more - s.ours if s.breach and _loops(n)}
    out = []
    for a in acts(as_held(s)):
        if a.card in more and (a.kind != "cast" and not (a.kind == "land" and a.card in s.ours) or a.card in shut):
            continue
        if a.target in more and (k := knowledge(a.card)) is not None and k.fx == "mox_chrome":
            a = replace(a, target="")              # it is not there to be exiled
        out.append(a)
    return list(dict.fromkeys(out))


def _loops(name: str) -> bool:
    k = knowledge(name)
    return k is not None and k.fx in LOOPS


def opens_loop(s: Any, a: Any) -> bool:
    """Underworld Breach beside a card of theirs that its loop would count as ours."""
    from .model import BREACH
    return BREACH in (a.card, a.target) and (a.card == BREACH or a.kind != "cast" or "free" in a.extra) and any(_loops(n) for n in s.theirs)


def cast(s: Any, a: Any, step: Any) -> Any | None:
    """The state after the lent card is cast; ``step`` applies an action to a state."""
    from .model import replace
    if a.card in s.ours:
        return step(replace(s, hand=s.hand + (a.card,), lent=s.lent - {a.card}, ours=s.ours - {a.card}), a)
    out = step(replace(s, hand=s.hand + (a.card,), lent=s.lent - {a.card}, theirs=s.theirs | {a.card}, any_mana=True), a)
    return None if out is None else replace(out, any_mana=False)


def back(s: Any, nxt: Any) -> Any:
    """`nxt`, which came from `s`: what is theirs goes to their graveyards, never to ours."""
    from .model import replace
    gone = nxt.graveyard & (nxt.theirs - s.graveyard)
    return replace(nxt, graveyard=nxt.graveyard - gone) if gone else nxt


__all__ = ["as_held", "back", "cast", "lends", "offers", "opens_loop", "read", "turns_up", "useful"]
