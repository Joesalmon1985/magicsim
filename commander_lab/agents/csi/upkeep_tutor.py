"""An instant that searches for a card and puts it on top of our library is cast before we draw.

In our main phase the card it finds comes a round later; in our upkeep, with everything untapped, it is drawn this turn. Of 39 such casts
after our first turn (tr-r16 to tr-r18, 72 games) 15 had the card in hand and its mana in play before the turn began. XMage asks nobody in
an upkeep with an empty stack; ``skips`` asks for ours while we hold one of these cards.

The question there: is the best card it finds, drawn now, worth more this turn than the mana it takes from the main phase? ``advise`` puts
both main phases to the card model, each with its best first play: this hand with all its mana, and the hand with the found card and what is
left. A win this turn that needs the mana goes first. The card model is Blue Farm's and RogSi's; Sisay's plans weigh it themselves
(sisay_dev._upkeep_veto), and Hashaton's say what the search is for (hashaton_dev), without weighing the mana.

In our main phase it waits as well, for the end of the turn before ours, unless something of ours takes the top card this turn (``now``,
asked by validate.before_our_turn).

``waits`` holds for every deck: being asked in our upkeep is no reason to cast the rest there. A search to the hand finds the same card in the
main phase, after the draw and the land (v8-live, up-sisay: Eladamri's Call in the upkeep took the mana the Bloom Tender just found
could have been cast with), and a second search to the top would be shuffled away by the first.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from ..generalist.core import Recommendation, choice_key
from . import turn_order
from .model import (AState, actions, apply, card_cost, card_types, never_drawn, pay, relevant_cards, replace, shuffled,
                    tutor_can_find)

TAGS = re.compile(r"<[^>]+>")
TO_TOP = re.compile(r"search your library for [^.]*?\bcard\b[^.]*? then shuffle and put that card on top", re.I)
LEAVES_TOP = re.compile(r"look at the top [^.]*? cards? of your library\.(?=.*\bshuffle and put [^.]*? on top\b)", re.I | re.S)
TO_HAND = re.compile(r"search your library for [^.]*?\bcard\b[^.]*? into your hand", re.I)
TAKES = re.compile(r"\bdraws? (?:a|two|three|four|five|six|seven|that many|x|cards)\b|(?:exile|reveal|look at) the top\b|top \w+ cards? of your library", re.I)
MANA = re.compile(r"\{(?!T\}|Q\})[^}]+\}", re.I)
THEIRS = re.compile(r"^whenever (?:an opponent|a player|another player)\b[^.]*?,(?: you may)? draws? (?:a|two|that many) cards?\b", re.I)
LOSS = re.compile(r"you lose (\d+) life", re.I)
MARGIN = 1.0                    # smaller differences are the card model's noise (csi_progress_margin)
NAMES, FULL, PLAYS = 24, 3, 4   # cards looked at for this turn alone; of those, in full; first plays tried in each main phase
SURE = 0.5                      # a win that fails more often than not is a hope, and holds nothing back
MODELLED = ("bluefarm", "rogsi")


def to_top(rules: Iterable[Any]) -> bool:
    return any(TO_TOP.search(TAGS.sub("", str(r))) for r in rules or [])


def sets_top(rules: Iterable[Any]) -> bool:
    """It puts cards of our choice on top of the library: a search for one, or five looked at and left there (Lim-Dul's Vault, tr-v9 ia-fresh-06
    s0 row 72, ia-fresh-09 s1 row 92 and ia-seen-13 s1 row 235: "card advantage" in our main phase, our combat and Blue Farm's turn)."""
    return any(TO_TOP.search(t := TAGS.sub("", str(r))) or LEAVES_TOP.search(t) for r in rules or [])


def held(cards: Iterable[Any]) -> list[str]:
    """The cards of a hand, as the bridge shows them, that search for a card and put it on top (their text does not say whether they
    are instants: with a sorcery the question is asked for nothing)."""
    return [str(c.get("name")) for c in cards or [] if isinstance(c, dict) and to_top(c.get("rules"))]


def _rules(ctx: Any, name: str) -> list[str]:
    return [TAGS.sub("", str(r)).strip() for r in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or []]


def now(ctx: Any, c: dict[str, Any]) -> str:
    """Why a search for the top of the library is cast in our own main phase and not at the end of the turn before our next one, or '': it wins
    this turn, its mana floats, that turn is closed to our spells, or something of ours draws the card today: an attack, a draw in hand or an
    ability in play that our mana pays for besides."""
    from . import payment, resources
    view, name, pool = ctx.view, str(c.get("name")), payment.spell_pool(ctx)
    if str(choice_key(c)) in (ctx.__dict__.get("csi_found") or {}):
        return "it wins this turn"
    if why := closed(ctx):
        return why
    if who := turn_order.combat_draws(ctx):
        return f"{who} draws after combat"
    if who := next((p.name for p in view.me.battlefield if any(THEIRS.search(r) for r in _rules(ctx, p.name))), ""):
        return f"{who} draws it in their turns"
    price = turn_order._price(ctx, name)
    if resources.pay(price, [], pool) is not None:
        return "its mana floats"
    drops = [] if view.land_drops_used else sorted({h.name for h in view.hand if h.is_land and not turn_order.enters_tapped(ctx, h.name)})
    ways = [resources.read(ctx, hand=True, relic=True)] + [turn_order.with_land(ctx, n) for n in drops]

    def paid(cost: str, card: str = "") -> bool:
        return any(resources.pay(price + cost, payment.legal_sources(ctx, ctx.catalogue.get(card) or {}, w) if card else w, pool, ability=not card) is not None for w in ways)
    for h in view.hand:
        spell = {"Instant", "Sorcery"} & set(card_types(h.name, ctx.catalogue))
        if h.name != name and any(TAKES.search(r) and (spell and "{t}" not in r.lower() or re.match(r"when \{this\} enters", r, re.I)) for r in _rules(ctx, h.name)) \
                and paid(turn_order._price(ctx, h.name), h.name):
            return f"{h.name} draws it"
    for p in view.me.battlefield:
        for r in _rules(ctx, p.name):
            cost, _, does = r.partition(":")
            if not does or not TAKES.search(does) or re.search(r"\bsacrifice\b|\bdiscard\b", cost, re.I) or \
                    "{t}" in cost.lower() and (p.tapped or p.is_creature and p.summoning_sick and not p.has("haste")):
                continue
            if paid("".join(m[0] for m in MANA.finditer(cost))):
                return f"{p.name} draws it"
    return ""


def closed(ctx: Any) -> str:
    """Why the turn before ours is no time for a spell of ours, or ''."""
    from types import SimpleNamespace

    from . import silenced, spelltax
    view = ctx.view
    others = [o for o in view.opponents if getattr(o, "alive", True)]
    before = (ctx.memory.__dict__.get("csi_skip_order") or {}).get("before_us")
    for o in [o for o in others if o.name == before] or others:
        if silenced.board(SimpleNamespace(active_player=o.name, me=view.me, opponents=view.opponents)).what:
            return f"no spell of ours in the turn of {o.name}"
    if spelltax.read((p.rules or (p.card or {}).get("rules"), pl is view.me) for pl in [view.me, *view.opponents] for p in pl.battlefield).theirs:
        return "it costs more in their turns"
    return ""


def for_later(ctx: Any, c: dict[str, Any], found: str) -> str:
    """The answer in our hand that keeps its mana when this instant, which puts ``found`` into our hand, waits for the end of the turn before ours; '' where it is
    cast now: ``found`` can be played this turn or is not known, both are payable, the mana floats, or that turn is closed to it. The card is there for our
    next turn all the same, and the mana comes back (F-074, the owner's game 142445, Sisay row 116: Eladamri's Call for a Selvala that nothing could
    cast that turn, with the last blue source, and Swan Song could not be cast at Demonic Consultation)."""
    from . import ledger, payment, resources
    from .goldfish import interaction_cards
    view, name, cat = ctx.view, str(c.get("name")), ctx.catalogue
    if cat is None or view.my_turn and (not found or cat.get(found) is None or len(view.hand) > 7) or resources.floating(ctx) or closed(ctx) \
            or "Instant" not in ((cat.get(name) or {}).get("types") or ()) or not any(TO_HAND.search(r) for r in _rules(ctx, name)):
        return ""
    state, price = ledger.mana_of(ctx), turn_order._price(ctx, name)
    left = state.after(price, name) if "{X}" not in price.upper() else None
    if left is None:
        return ""
    if not view.my_turn:
        pass                                        # nothing is cast from the hand here but an answer, and that is asked over their spell
    elif "Land" in card_types(found, cat):
        if not view.land_drops_used:
            return ""
    else:
        drops = [] if view.land_drops_used else sorted({h.name for h in view.hand if h.is_land and not turn_order.enters_tapped(ctx, h.name)})
        lands = [left, *(replace_sources(left, turn_order.with_land(ctx, n)) for n in drops)]
        if any(ledger.can_pay(m, turn_order._price(ctx, found), found) for m in lands):
            return ""
    for n in sorted({h.name for h in view.hand} & interaction_cards()):
        cost = payment.answer_cost(ctx, n)
        if n != name and "Instant" in card_types(n, cat) and resources.parse(cost).total and "{X}" not in cost.upper() and not _free(ctx, n) \
                and ledger.can_pay(state, cost, n) and not ledger.can_pay(left, cost, n):
            return n
    return ""


def replace_sources(state: Any, sources: list) -> Any:
    from dataclasses import replace as with_
    return with_(state, sources=tuple(sources))


def _free(ctx: Any, name: str) -> bool:
    """It is cast on their turn without its mana (a commander of ours is there, a blue card for it)."""
    from types import SimpleNamespace

    from .interact.answers import free_now
    v = ctx.view
    return bool(free_now(SimpleNamespace(view=SimpleNamespace(hand=v.hand, me=v.me, my_turn=False), catalogue=ctx.catalogue), name))


def promise(ctx: Any, name: str, level: int) -> None:
    """Refused before its time: it is cast when the time comes, whichever part of the pilot asked for it."""
    if ctx.view.my_turn:
        ctx.memory.__dict__["csi_top_later"] = (ctx.view.turn, name, level)


def owed(ctx: Any) -> tuple[str, int]:
    """(the search that waits since our last turn began, the level it was asked for at), or ('', 0): its mana is not for a lesser play until then,
    whether or not the search is named again in the decision at hand."""
    view, mem = ctx.view, ctx.memory.__dict__
    kept = mem.get("csi_top_later")
    if kept is None:
        return "", 0
    if view.my_turn and view.turn != kept[0] or view.turn - kept[0] > 1 or kept[1] not in {h.name for h in view.hand}:
        mem.pop("csi_top_later")                    # our next turn has come, or it is cast
        return "", 0
    return kept[1], kept[2]


def promised(player: Any, ctx: Any) -> list[Recommendation]:
    """The end of the turn before ours: the search that waited for it since our last turn."""
    from .skips import END_STEPS, _last_turn_before_ours
    view, (name, level) = ctx.view, owed(ctx)
    if not name or view.my_turn or view.stack or str(view.step or "").upper() not in END_STEPS or not _last_turn_before_ours(ctx.memory, ctx.req):
        return []
    return [player.csi.rec({"choice": choice_key(c)}, 45.0, f"{name} at the end of the turn before ours: its card is {'our next draw' if sets_top(_rules(ctx, name)) else 'there for our turn'}", csi_level=level)
            for c in ctx.choices if c.get("action") == "cast" and c.get("name") == name][:1]


def _best(V: Any, s: AState, cat: Any, rel: set[str]) -> Any:
    """The state's worth in our main phase, or after the one first play that raises it most; no further plays once the nodes of one
    decision are spent."""
    best, stop = V.value(s), V.nodes + V.p.decision_nodes // 4
    if best.win_now.won:
        return best
    quick = []
    for a in actions(s, cat, rel):
        n = apply(s, a, cat)
        if n is not None:
            quick.append((V.value(n, horizon=False).value, len(quick), n))
    for _v, _i, n in sorted(quick, key=lambda t: (-t[0], t[1]))[:PLAYS]:
        if V.nodes > stop:
            break
        v = V.value(n)
        if v.win_now.won or v.value > best.value:
            best = v
    return best


def _sure(v: Any) -> bool:
    return bool(v.win_now.won) and v.win_now.risk <= SURE


def compare(V: Any, s: AState, name: str, cat: Any) -> tuple[Any, Any, str] | None:
    """(this turn without the search, with it, the card it finds): None when it cannot be paid or finds nothing."""
    now = replace(s, main=True, sorcery=True)
    hand = list(now.hand)
    if name not in hand:
        return None
    hand.remove(name)
    rules = " ".join(TAGS.sub("", str(r)) for r in ((cat.get(name) or {}).get("rules") or []))
    loss = sum(int(x) for x in LOSS.findall(rules))
    left = pay(replace(shuffled(now), hand=tuple(hand)), card_cost(name, cat))
    if left is None or left.life <= loss:
        return None
    left = replace(left, life=left.life - loss, graveyard=left.graveyard | {name}, storm=0)
    rel = relevant_cards(left, cat)

    def with_card(n: str) -> AState:
        return replace(left, hand=left.hand + (n,), library=left.library - {n}, library_size=max(0, left.library_size - 1))
    finds = sorted(n for n in rel if tutor_can_find(name, n, cat))
    quick = sorted(((-V.value(with_card(n), horizon=False).value, n) for n in finds))[:NAMES]
    if not quick:
        return None
    full = sorted(((V.value(with_card(n)), n) for _v, n in quick), key=lambda t: (not _sure(t[0]), -t[0].value, t[1]))[:FULL]
    got = [(_best(V, with_card(n), cat, rel), n) for _v, n in full]
    best, found = min(got, key=lambda t: (not _sure(t[0]), -t[0].value, t[1]))
    return _best(V, now, cat, rel), best, found


def waits(player: Any, ctx: Any) -> list[Recommendation]:
    """In our upkeep: a search to the hand, and a search to the top over one of ours on the stack, wait. Not while an opponent's object is there."""
    view = ctx.view
    if ctx.kind != "priority" or not view.my_turn or str(view.step or "") != "UPKEEP" or getattr(player, "csi", None) is None:
        return []
    stack, me, out = list(getattr(view, "stack", None) or []), getattr(view.me, "name", None), []
    if any((it.get("controller") or it.get("owner")) not in (None, me) for it in stack):
        return []
    under = next((str(it.get("name")) for it in stack if to_top((ctx.catalogue.get(str(it.get("name"))) or {}).get("rules"))), None)
    for c in ctx.choices:
        name = str(c.get("name") or "")
        rules = (ctx.catalogue.get(name) or {}).get("rules")
        if c.get("action") != "cast":
            continue
        if to_top(rules):
            if under:
                out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {under} would shuffle away what {name} finds", csi_level=4))
            elif getattr(player, "deck", None) not in MODELLED and (kept := turn_order.engine_kept(ctx, name)):
                # tr-r20 gf-fresh-01 s2 row 47: Vampiric Tutor took Watery Grave's {B}, and Black Market Connections stayed in hand
                out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {name} takes the mana of {kept}, which draws from this turn on", csi_level=4))
        elif any(TO_HAND.search(TAGS.sub("", str(x))) for x in rules or []):
            out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {name} waits for the main phase, after the draw and the land", csi_level=4))
    return out


def advise(player: Any, ctx: Any) -> list[Recommendation]:
    view, csi = ctx.view, getattr(ctx, "csi", None)
    if ctx.kind != "priority" or not view.my_turn or str(view.step or "") != "UPKEEP" or csi is None or getattr(player, "deck", None) not in MODELLED:
        return []
    cat, out = ctx.catalogue, []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        if c.get("action") != "cast" or not to_top((cat.get(name) or {}).get("rules")) or "Instant" not in card_types(name, cat):
            continue
        if csi.state.top or never_drawn(csi.state):
            continue                                                        # the card model has its own word on both
        got = compare(ctx.csi_valuer, csi.state, name, cat)
        if got is None:
            continue
        without, found, card = got
        key = {"choice": choice_key(c)}
        if _sure(without) and not (_sure(found) and found.win_now.risk <= without.win_now.risk):
            out.append(player.csi.rec(key, -150.0, f"protects the plan: {name} would take mana from this turn's win ({without.win_now.won})", csi_level=3))
        elif _sure(found) and not _sure(without):
            out.append(player.csi.rec(key, 250.0, f"{name} in our upkeep: {card} is drawn this turn and wins ({found.win_now.won})", csi_level=3))
            _mean(ctx, name, card)
        elif found.value >= without.value + MARGIN:
            out.append(player.csi.rec(key, min(90.0, 45.0 + 4.0 * (found.value - without.value)), f"{name} in our upkeep: {card} is drawn this "
                                      f"turn (worth {found.value:.1f} with the mana that is left, {without.value:.1f} without it)", csi_level=5))
            _mean(ctx, name, card)
        elif found.value < without.value - MARGIN:
            out.append(player.csi.rec(key, -150.0, f"protects the plan: {name} waits, this turn's main phase needs its mana more "
                                      f"({without.value:.1f} against {found.value:.1f} with {card})", csi_level=4))
    return out


def _mean(ctx: Any, name: str, card: str) -> None:
    """The search that follows takes the card this was cast for (specialist._library_pick)."""
    from .specialist import _pick_position
    ctx.memory.__dict__.setdefault("csi_tutor_for", {})[name] = (_pick_position(ctx, name), card)


__all__ = ["advise", "compare", "held", "now", "owed", "promise", "promised", "to_top", "waits"]
