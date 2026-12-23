"""Mana plans for an activated ability's cost: what the shared (frozen) planner gets wrong, repaired here.

The competitive planner (competitive/mana.py, frozen with BlueFarm-Reference-v1) treats every untapped permanent's
mana abilities as sources for any cost. Training round 7 (gf g01-77b9 Sisay2 rows 181, 225, 280; 1a75 row 99; ia 13f8
row 361) paid Sisay's {W}{U}{B}{R}{G} search with 'p61,p65,p10:0,p344,p62': p10 is Sisay herself, and
  * the bridge never taps the object it is paying for ('tap target ... not available, cancelling'), and
  * her '{T}: Add one mana of any color. Spend this mana only to cast a legendary spell' pays no ability anyway.
The payment was cancelled, no target prompt came, the bridge hid the ability for the turn, and the plan was sent
again on later turns. ``repair`` re-plans such a payment on a view where the paying permanent and spell-only mana
lines are no sources (the mana line keeps its position, so the ability indexes still match the engine's picker), or
returns None so that the bridge pays. Agatha's Soul Cauldron ('spend mana as though it were mana of any color to
activate abilities of creatures you control') turns the cost's coloured pips into generic ones."""

from __future__ import annotations

import re
from typing import Any

from ..competitive.combo import cost_of_text
from ..competitive.mana import parse_cost

CAULDRON = "Agatha's Soul Cauldron"


def _mana_lines(rules: list[str]) -> list[str]:
    """The lines competitive.mana._taps enumerates as a permanent's mana abilities (their order is the picker's)."""
    return [r for r in rules if ":" in r and "add" in r.split(":", 1)[1].lower()
            and "{t}" in r.split(":", 1)[0].lower()]


def name_filters(view: Any, plan: str | None) -> str | None:
    """``plan`` with each filter among a permanent's several mana abilities named by its index (Talon Gates of Madara:
    {T}: Add {C} comes before its {1}, {T} filter). mana.filter_mana_plan (frozen) names the permanent alone, so the
    bridge took the first ability and the colour was never made (null-casts.md G3)."""
    from ..competitive.mana import _FILTER_RE
    if not plan:
        return plan
    perms = {str(p.id): p for p in view.me.battlefield}
    out = []
    for e in str(plan).split(","):
        p = perms.get(e.strip())
        lines = _mana_lines([str(r) for r in list(p.rules) or list((p.card or {}).get("rules") or [])]) if p is not None else []
        i = next((i for i, r in enumerate(lines) if _FILTER_RE.match(r)), None)
        out.append(f"{e.strip()}:{i}" if i is not None and len(lines) > 1 else e.strip())
    return ",".join(out)


def in_order_of(plan: str | None, wanted: str | None) -> str | None:
    """``plan`` with its entries in the order of ``wanted``, or None when it is another payment. A payment is its sources, each with
    its ability, and its pool words by colour; the order they are written in is not part of it, but the colour answers held for
    ``wanted`` follow its order. An entry without an ability index stands for any of that permanent's abilities."""
    have = [e.strip() for e in str(plan or "").split(",") if e.strip()]
    want = [e.strip() for e in str(wanted or "").split(",") if e.strip()]
    if not want or len(have) != len(want):
        return None
    out: list[str] = []
    for w in want:
        e = w if w in have else next((h for h in have if h.partition(":")[0] == w.partition(":")[0]
                                      and not (":" in h and ":" in w)), None)
        if e is None:
            return None
        have.remove(e)
        out.append(e)
    return ",".join(out)


def same_payment(a: str | None, b: str | None) -> bool:
    """The same sources and pool colours, in whatever order; two empty plans are the same."""
    return not (a or b) or in_order_of(a, b) is not None


def _spell_only(line: str) -> bool:
    eff = line.split(":", 1)[1].lower()
    return "spend this mana only" in eff and "abilit" not in eff


def activated(ctx: Any, action: dict[str, Any]) -> tuple[dict[str, Any], str, Any] | None:
    """(choice, ability cost text, the permanent) when ``action`` activates an ability of a permanent we control."""
    from ..generalist.core import choice_key
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice", ""))), None)
    if c is None or c.get("action") != "activate":
        return None
    texts = [str(t) for t in (c.get("playable_abilities") or [])]
    if len(texts) != 1 or ":" not in texts[0] or texts[0].lower().startswith("cast "):
        return None
    if texts[0].split(":", 1)[1].strip().lower().startswith("add"):
        return None
    perm = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
    if perm is None:
        return None
    return c, cost_of_text(texts[0]), perm


def bad_entries(ctx: Any, payer: Any, plan: str) -> list[str]:
    """The plan's entries the bridge or the engine cannot honour for an ability's cost."""
    perms = {str(p.id): p for p in ctx.view.me.battlefield}
    bad = []
    for e in plan.split(","):
        sid, _, idx = e.partition(":")
        if sid not in perms:
            continue                                    # a pool word
        if sid == str(payer.id):
            bad.append(e)
            continue
        lines = _mana_lines(list(perms[sid].rules or []))
        i = int(idx) if idx.isdigit() else 0
        if lines and i < len(lines) and _spell_only(lines[i]):
            bad.append(e)
    return bad


def ability_plan(ctx: Any, st: Any, cost: str, payer: Any) -> str | None:
    """An explicit plan for ``cost`` that spares the payer and spell-only mana; None when none pays it. Paid by the
    shared payer (csi/resources.py, M1): the payer excluded, spell-only and legendary-only mana never paying an
    ability, Chrome Mox by its imprint, Agatha's Soul Cauldron's any-colour payment for a creature's ability."""
    from . import resources
    c = parse_cost(cost)
    if c.x or c.phyrexian or not c.total:
        return None
    cauldron = getattr(payer, "is_creature", False) and any(p.name == CAULDRON for p in ctx.view.me.battlefield)
    return resources.explicit_plan(ctx, cost, exclude=[str(payer.id)], ability=True,
                                   creature_ability=bool(getattr(payer, "is_creature", False)), any_colour=cauldron)


def cast_plan(ctx: Any, action: dict[str, Any], plan: str) -> str | None:
    """``plan`` for a spell, replaced when it taps mana that only activates abilities (Shang-Chi's: the cast was undone,
    tr-r11 fresh-12); None when nothing else pays the spell."""
    from ..generalist.core import choice_key
    from . import resources
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice", ""))), None)
    if c is None or c.get("action") != "cast":
        return plan
    perms = {str(p.id): p for p in ctx.view.me.battlefield}

    def ability_only(entry: str) -> bool:
        sid, _, idx = entry.partition(":")
        lines = _mana_lines(list(perms[sid].rules or [])) if sid in perms else []
        i = int(idx) if idx.isdigit() else 0
        return i < len(lines) and bool(re.search(r"spend this mana only to activate", lines[i], re.I))
    if not any(ability_only(e) for e in plan.split(",")):
        return plan
    cost = str(c.get("mana_cost") or "")
    p = parse_cost(cost) if cost else None
    if p is None or p.x or p.phyrexian or not p.total:
        return plan
    cat = getattr(ctx, "catalogue", None)
    card = (cat.get(str(c.get("name") or "")) if cat else None) or {}
    return resources.explicit_plan(ctx, cost, legendary="Legendary" in (card.get("supertypes") or []))


def filter_plan(ctx: Any, action: dict[str, Any]) -> str | None:
    """A payment for a spell the planner names none for, while a permanent whose mana costs mana stands untapped: the engine's
    own payment feeds it and runs out (tr-r11 fresh-04: Ancient Tomb's mana went into Stonework Packbeast's {2} and the cast was
    undone, twice). None when no exact payment exists."""
    from ..generalist.core import choice_key
    from . import resources
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice", ""))), None)
    if c is None or c.get("action") != "cast" or not c.get("mana_cost"):
        return None
    cost = str(c["mana_cost"])
    p = parse_cost(cost)
    if p.x or p.phyrexian or not p.total or not any(
            re.match(r"(\{\w\})*\{[0-9WUBRG]\}[^:]*: add ", str(r), re.I) and not (q.tapped and "{t}" in str(r).lower())
            for q in ctx.view.me.battlefield for r in q.rules or []):
        return None
    cat = getattr(ctx, "catalogue", None)
    card = (cat.get(str(c.get("name") or "")) if cat else None) or {}
    return resources.explicit_plan(ctx, cost, legendary="Legendary" in (card.get("supertypes") or []), with_pool=True)


def asks_last(ctx: Any, plan: str) -> str:
    """``plan`` with the sources that ask for a colour moved behind the others. The bridge pays in the plan's order and the
    colour asked for is one still owed, so a source of one fixed colour must have paid the generic part by then (tr-r11b
    fresh-01: Starting Town, then Otawara, for {1}{R}: the Town paid the {1}, Otawara's {U} could not pay the {R}, the cast
    was undone). A plan with pool words or a filter keeps its order: a filter is fed by the entry after it."""
    perms = {str(p.id): p for p in ctx.view.me.battlefield}
    asks = []
    entries = plan.split(",")
    for e in entries:
        sid, _, idx = e.partition(":")
        if sid not in perms:
            return plan
        lines = _mana_lines(list(perms[sid].rules or []))
        i = int(idx) if idx.isdigit() else 0
        line = lines[i] if i < len(lines) else ""
        if re.search(r"\{[0-9WUBRGX]\}", line.split(":", 1)[0]):
            return plan
        asks.append(bool(re.search(r"\bany (one )?colou?r\b|\bone of (its|those|their) colou?rs\b", line, re.I)))
    return ",".join([e for e, a in zip(entries, asks) if not a] + [e for e, a in zip(entries, asks) if a])


def repair(ctx: Any, st: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``_repair`` with the colour-asking sources last."""
    plan = _repair(ctx, st, action, plan)
    return asks_last(ctx, plan) if plan else plan


def _repair(ctx: Any, st: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` for the chosen action, replaced when it taps the permanent being activated or spell-only mana for an
    ability (None when the ability cannot then be paid by a plan: the bridge's own payment goes ahead)."""
    if not plan:
        return filter_plan(ctx, action)
    if not re.search(r"\d", plan):
        return plan
    act = activated(ctx, action)
    if act is None:
        return cast_plan(ctx, action, plan)
    _c, cost, payer = act
    if not bad_entries(ctx, payer, plan):
        return plan
    return ability_plan(ctx, st, cost, payer)


def alternative_cost(spec: Any, ctx: Context) -> list[Recommendation]:
    """'You may choose an alternative cost': the frozen reference rule (competitive cedh_ask) takes any alternative
    whose text names no card cost as 'free', so Ragavan's Dash ({1}{R}) was chosen over its {R} with one red source
    and a Deathrite Shaman that had no land to exile, and the cast was rolled back (tr-m1-s5 g02-9672 Sisay rows
    32-33). An alternative that costs more mana than the normal cost and cannot be paid is declined while the normal
    cost can (csi/resources.py, spirit guides in hand included); a payable Dash (haste) stays the reference's call."""
    from ..generalist.core import choice_key
    from . import resources
    if not (ctx.req.message or "").lower().startswith("you may choose an alternative cost"):
        return []
    normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
    if normal is None:
        return []

    def mana(c: dict) -> resources.Cost | None:
        text = str(c.get("description", "")).split(":", 1)[-1]
        sym = re.findall(r"\{[^}]+\}", text.split("(")[0])
        return resources.parse("".join(sym)) if sym else None
    base = mana(normal)
    if base is None:
        return []
    srcs, pool = resources.read(ctx, hand=True), resources.floating(ctx)
    dearer = [c for c in ctx.choices if c is not normal and mana(c) is not None and mana(c).total > base.total
              and not resources.payable(mana(c), srcs, pool)]
    if not dearer or not resources.payable(base, srcs, pool):
        return []
    names = ", ".join(str(c.get("description", "")).split(":", 1)[0] for c in dearer)
    return [spec.rec({"choice": choice_key(normal)}, 30.0, f"alternative cost: {names} cannot be paid; the normal cost "
                     f"({base.total} mana) can", csi_level=3)]
