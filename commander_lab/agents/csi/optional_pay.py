"""Optional payments come only from the surplus after our planned plays (tr-r08 fix brief, mana area).

An optional cost the engine asks about in our upkeep ("Pay {4} to untap Mana Vault?") is paid by the engine's own
automatic payment: it taps whole sources of its choosing, and their mana empties before the main phase. The old
answers counted only the total (cedh_ask: 'untap Mana Vault: 9 mana'); the coloured sources a planned play needs could
be the ones tapped:

* tr-r08 ia d618 Sisay rows 177-179 and 220: Sisay's {W}{U}{B}{R}{G} search was offered in the upkeep; the {4}
  tapped Chrome Mox, Ignoble Hierarch, Tropical Island and Tundra, and in the main phase the search was gone, two
  turns running;
* tr-r08 gf ecdf Sisay row 153: the same with Derevi's {G}{W}{U} and the search planned for the turn.

The rule (every deck): the planned plays are cushion.planned_plays (a tapped monolith's untap, Kinnan's dig, Sisay's
search, the largest spell in hand, a Thrasios draw) and, for Sisay, the development plan's steps for this turn
(sisay_dev). The plays that fit the untapped sources now, paid in colour one after another, must still fit after the
payment whichever sources the engine taps for it (every minimal set of whole sources that covers it), with what the
payment gives back (an untapped Mana Vault's {C}{C}{C}). If some choice of taps leaves a planned play unpayable the
payment is declined, with the play named. Otherwise this module says nothing and the existing answers decide.
"""

from __future__ import annotations

from itertools import combinations
from typing import Any

from . import sisay_dev as sd

VAULT_ASK = "pay {4} to untap mana vault"
CHECK_CAP = 4000          # covering sets examined at most; past it only the total is compared


def _sources(ctx: Any) -> tuple[list, list[list]]:
    """(pool units, one unit list per untapped usable source), as sisay_dev.units_now counts them."""
    pool_units, out, _names_ = _sources_named(ctx)
    return pool_units, out


def _sources_named(ctx: Any) -> tuple[list, list[list], list[str]]:
    from ..competitive.combo import pool
    ouphe = sd.ouphe_out(ctx)
    haste = sd._haste(ctx)
    kinnan = sd._kinnan(ctx)
    pool_units: list = []
    for c, n in pool(ctx).items():
        pool_units += [sd.COLOURLESS if c == "C" else sd.Unit(c)] * int(n)
    out: list[list] = []
    names: list[str] = []
    for p in ctx.view.me.battlefield:
        if p.tapped or sd._restricted(p):
            continue
        if p.is_creature and p.summoning_sick and not (haste or p.has("haste")):
            continue
        u, _ = sd.perm_units(ctx, p, ouphe=ouphe)
        if u:
            out.append(list(u) + (([sd.GENERIC] * len(u)) if kinnan and not p.is_land else []))
            names.append(p.name)
    relic = sd.relic_units(ctx, ouphe, now=True)
    out += [[u] for u in relic]
    names += ["Relic of Legends"] * len(relic)
    return pool_units, out, names


def untapped_total(ctx: Any) -> int:
    """Mana our untapped sources and the floating pool make now (no card model needed)."""
    pool_units, srcs = _sources(ctx)
    return len(pool_units) + sum(len(s) for s in srcs)


def _pay_all(units: tuple, plays: list[tuple[str, list, int]]) -> str | None:
    """None when every play pays in turn from ``units``; else the first play that does not."""
    left = tuple(units)
    for name, pips, generic in plays:
        nxt = sd.pay(left, pips, generic)
        if nxt is None:
            return name
        left = nxt
    return None


def _plays(ctx: Any, avail: int) -> list[tuple[str, list, int]]:
    from . import cushion
    s = getattr(getattr(ctx, "csi", None), "state", None)
    out: list[tuple[str, list, int]] = []
    seen: set[str] = set()
    out += _sisay_steps(ctx, seen)
    for _mv, name, text in cushion.planned_plays(ctx, s, avail):
        if name in seen:
            continue
        seen.add(name)
        pips, generic = sd.parse_cost(text)
        out.append((name, pips, generic))
    return out


def _sisay_steps(ctx: Any, seen: set[str]) -> list[tuple[str, list, int]]:
    """The Sisay development plan's steps for this turn (Sisay decks only)."""
    _cards, commanders = getattr(ctx, "csi_deck", None) or ([], [])
    if sd.SISAY not in (commanders or []):
        return []
    try:
        b = sd.read_board(ctx)
        plan = sd.search(b)
    except Exception:  # noqa: BLE001 - no plan: the shared plays still count
        return []
    out = []
    for step in plan.steps:
        if step[0] != 0:
            break
        pips, generic, _anyc = sd.step_cost(b, step)
        name = "Sisay's search" if step[1] == "fetch" else step[2]
        if name in seen:
            continue
        seen.add(name)
        out.append((name, pips, generic))
    return out


def check(ctx: Any, n: int, refund: list | None = None) -> tuple[bool, str]:
    """(True, why) when paying {n} now, whichever sources the engine taps, leaves every planned play that fits now
    payable (``refund``: units the payment gives back); (False, why) naming the play it can cost."""
    pool_units, srcs, src_names = _sources_named(ctx)
    avail = len(pool_units) + sum(len(x) for x in srcs)
    if avail < n:
        return False, f"{avail} untapped, {n} asked"
    plays_all = _plays(ctx, avail)
    units = tuple(pool_units) + tuple(u for x in srcs for u in x)
    plays, left = [], units
    for name, pips, generic in plays_all:           # the plays that fit now, packed in order
        nxt = sd.pay(left, pips, generic)
        if nxt is not None:
            plays.append((name, pips, generic))
            left = nxt
    if not plays:
        return True, "nothing planned this turn"
    names = " and ".join(p[0] for p in plays)
    back = list(refund or [])
    # the pool pays first (the engine spends floating mana before tapping), then whole sources
    k = min(n, len(pool_units))
    rest = n - k
    after_pool = list(pool_units[k:])
    if rest == 0:
        bad = _pay_all(tuple(after_pool) + tuple(u for x in srcs for u in x) + tuple(back), plays)
        return (bad is None, f"paid from the pool; {names} still payable" if bad is None
                else f"paying {{{n}}} costs {bad}")
    checked = 0
    for size in range(1, len(srcs) + 1):
        any_cover = False
        for combo in combinations(range(len(srcs)), size):
            tot = sum(len(srcs[i]) for i in combo)
            if tot < rest:
                continue
            any_cover = True
            if any(tot - len(srcs[i]) >= rest for i in combo):
                continue                             # not minimal: the engine stops tapping once paid
            checked += 1
            if checked > CHECK_CAP:
                spare = avail - n + len(back) - sum(len(p[1]) + p[2] for p in plays)
                return spare >= 0, f"too many tap choices to check; {spare} spare after {names}"
            # a source tapped for more than the payment leaves the excess floating (wasted at upkeep)
            remain = tuple(after_pool) + tuple(u for i, x in enumerate(srcs) if i not in combo for u in x)
            bad = _pay_all(remain + tuple(back), plays)
            if bad is not None:
                tapped = ", ".join(src_names[i] for i in combo)
                return False, f"paying {{{n}}} can tap {tapped}, and then {bad} cannot be paid"
        if not any_cover and size > n:
            break
    return True, f"{names} still payable whichever sources pay {{{n}}}"


def vault_answer(spec: Any, ctx: Any) -> list:
    """'Pay {4} to untap Mana Vault?' in our upkeep: declined when the {4} can cost a planned play this turn (the
    untapped Vault's {C}{C}{C} counted back); otherwise no answer (the existing rules decide)."""
    if getattr(ctx, "kind", "") != "ask" or not (ctx.req.message or "").lower().startswith(VAULT_ASK):
        return []
    if "icon_good" in (ctx.req.message or "").lower():
        return []                                   # already untapped: the existing answer declines
    if not getattr(ctx.view, "my_turn", False):
        return []
    if getattr(ctx, "csi_model_enabled", True) and getattr(ctx, "csi", None) is not None:
        # a deck with the card model (Blue Farm, Kinnan): its valuation of the untapped Vault decides
        # (specialist._vault_untap, bench b1 adn-l1); this rule replaces the reference's '9 mana or more' for the
        # decks without it. On the tr-r08 records it would also have declined three Blue Farm untaps the valuation
        # took (0ba7 row 158, bbf3 row 240, d618 row 121); not shown to be mistakes, so not changed
        return []
    back = [sd.COLOURLESS] * 3 + ([sd.GENERIC] if sd._kinnan(ctx) else [])
    try:
        ok, why = check(ctx, 4, back)
    except Exception as e:  # noqa: BLE001 - the existing answers still decide
        ctx.memory.unsupported[f"optional_pay_error:{type(e).__name__}"] += 1
        return []
    if ok:
        return []
    return [spec.rec({"choice": "no"}, 300.0, f"optional payment: leave Mana Vault tapped: {why} (optional costs "
                     f"come only from the surplus after the planned plays)", csi_level=3)]


# ---- Transmute Artifact's {X} ---------------------------------------------------------------------------------------
TRANSMUTE = "Transmute Artifact"
TRANSMUTE_ASK = "do you want to pay {x} to put it onto the battlefield"
PICK_MEM = "csi_transmute_pick"


def _transmute_on_stack(ctx: Any) -> bool:
    me = getattr(ctx.view.me, "name", None)
    return any(isinstance(o, dict) and o.get("name") == TRANSMUTE and (o.get("controller") or o.get("owner")) == me
               for o in getattr(ctx.view, "stack", None) or [])


def note_pick(ctx: Any, action: dict) -> None:
    """Remember the artifact card picked while our Transmute Artifact resolves (its {X} is the mana value difference)."""
    if not _transmute_on_stack(ctx):
        return
    ch = next((c for c in ctx.choices if str(c.get("id", c.get("index"))) == str(action.get("choice"))), None)
    if ch is not None and ch.get("name"):
        ctx.memory.__dict__[PICK_MEM] = {"turn": ctx.view.turn, "name": str(ch.get("name"))}


def _mv(ctx: Any, name: str) -> int | None:
    e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    return int(e["mana_value"]) if "mana_value" in e else None


def transmute_answer(spec: Any, ctx: Any) -> list:
    """Transmute Artifact: "Sacrifice an artifact. If you do, search your library for an artifact card. If that
    card's mana value is less than or equal to the sacrificed artifact's mana value, put it onto the battlefield. If
    it's greater, you may pay {X}, where X is the difference. If you do, put it onto the battlefield." Declined, the
    card goes to the graveyard. The old answer asked for 3 mana in all, whatever X (tr-r08 ia c227 Kinnan rows 99-103:
    Mana Vault sacrificed for Basalt Monolith, X = 2 with Boseiju and Command Tower untapped, 'too little mana', and
    the verified own-turn-4 win was lost with Basalt). X is the picked card's mana value minus the sacrificed one's
    (the newest artifact in our graveyard); it is paid when our untapped sources and pool cover it."""
    if getattr(ctx, "kind", "") != "ask" or not (ctx.req.message or "").lower().startswith(TRANSMUTE_ASK):
        return []
    pick = ctx.memory.__dict__.get(PICK_MEM) or {}
    if pick.get("turn") != ctx.view.turn:
        return []
    got = _mv(ctx, pick.get("name", ""))
    gy = [g for g in getattr(ctx.view.me, "graveyard", []) or []]
    sac = None
    for g in reversed(gy):
        name = getattr(g, "name", None) or (g.get("name") if isinstance(g, dict) else str(g))
        e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
        if "Artifact" in (e.get("types") or []) and name != TRANSMUTE:
            sac = _mv(ctx, name)
            break
    if got is None:
        return []
    x = max(0, got - (sac or 0))
    avail = untapped_total(ctx)
    if avail >= x:
        return [spec.rec({"choice": "yes"}, 300.0, f"Transmute Artifact: pay X={x} for {pick['name']} ({avail} "
                         f"untapped or floating)", csi_level=3)]
    return [spec.rec({"choice": "no"}, 300.0, f"Transmute Artifact: X={x} for {pick['name']} but only {avail} "
                     f"untapped or floating", csi_level=3)]
