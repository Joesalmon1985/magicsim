"""A dual land's colour inside a payment: the colour that leaves the rest of the cost payable (all decks).

The shared payer (competitive/combo.py PaymentSpecialist, frozen with BlueFarm-Reference-v1) answers "Choose which
mana to produce from X" with the needed colour our other untapped sources make least. It reads Chrome Mox ("{T}: Add
one mana of any of the exiled card's colors.") as making nothing, so with two colours equally "scarce" it picks by
set order. Human benchmark 2 game 3, the all-AI baseline (g01-1932 Sisay rows 33-35): Eladamri's Call {G}{W} with
Savannah and a Chrome Mox imprinting Colossal Skyturtle (G/U): Savannah made G, the Mox could not make W, the cast
was rolled back, and the tutor was not cast until turn 5.

Here, only when the shared payer's colour would leave the remaining coloured pips unpayable (a matching of the pips
to the pool and our other untapped sources, Chrome Mox by its imprinted card's colours), the colour that keeps them
payable is answered instead, and the payment memory is told which colour was paid.
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key


def imprinted_colours(ctx: Context, rules: list[str] | None) -> set[str]:
    """Chrome Mox's colours: those of the card the engine shows as '[Imprinted card - X]' (resources.imprint_colours)."""
    from types import SimpleNamespace
    from . import resources
    if not rules or not any("exiled card's colo" in str(r) for r in rules):
        return set()
    return set(resources.imprint_colours(ctx, SimpleNamespace(rules=list(rules), card=None)))


def source_colours(ctx: Context, perm: Any) -> set[str]:
    """The colours ``perm``'s mana abilities make (the shared source model, imprint and all)."""
    from . import resources
    from ..competitive.combo import colours_produced
    rules = list(perm.rules or [])
    made = {c for s in resources.perm_sources(ctx, perm, check_tap=False) for u in s.units for c in u if c in "WUBRG"}
    return made or (set(colours_produced(ctx, perm.name, rules or None)) | imprinted_colours(ctx, rules))


def _paying_legendary(ctx: Context) -> bool:
    """The spell being paid for (our newest stack object) is legendary: legendary-only mana may pay it."""
    me = getattr(ctx.view.me, "name", None)
    for o in reversed(list(getattr(ctx.view, "stack", None) or [])):
        if isinstance(o, dict) and (o.get("controller") or o.get("owner")) == me:
            e = (ctx.catalogue.get(str(o.get("name") or "")) if ctx.catalogue else None) or {}
            return "Legendary" in (e.get("supertypes") or [])
    return False


def rest_payable(ctx: Context, need: list[str], col: str, exclude: str) -> bool:
    """Whether the coloured pips left after this source pays ``col`` stay payable from floating mana and our other
    untapped sources, the source being tapped (``exclude``, by name, once) left out. Pips: 'G' or 'RG'. Paid by the
    shared payer (csi/resources.py, M1): Chrome Mox by its imprint, Gaea's Cradle's mana per creature, filters with
    their own cost, legendary-only mana only for a legendary spell, Relic of Legends' untapped legends."""
    from . import resources
    rest = list(need)
    pip = next((x for x in rest if x == col), None) or next((x for x in rest if col in x), None)
    if pip is None:
        return False
    rest.remove(pip)
    if not rest:
        return True
    srcs = resources.read(ctx, relic=True)
    gone = next((s.key for s in srcs if exclude and s.name == exclude), None)
    srcs = [s for s in srcs if s.key != gone]
    cost = resources.Cost(tuple(frozenset(x) for x in rest), 0)
    return resources.pay(cost, srcs, resources.floating(ctx), legendary=_paying_legendary(ctx)) is not None


def split_answer(spec: Any, ctx: Context) -> list[Recommendation]:
    """'Distribute mana among colors' (Selvala) inside a payment: first the colours the cost still lacks, the rest as the
    general adviser has it. tr-r09si1 fresh-03 (Sisay row 148): four green for Mystic Remora's {U}, and the cast failed."""
    from ..competitive.combo import paying, pool as floating
    from ..generalist.specialists import ManaSpecialist
    p = paying(ctx)
    if p is None or ctx.kind != "multi_amount" or "distribute mana" not in (ctx.req.message or "").lower() or not p["pips"]:
        return []
    items = [str(i.get("description") or "").strip().upper() for i in ctx.req.legal.items or []]
    total = int(ctx.req.legal.total_min or 0)
    base = ManaSpecialist().evaluate(ctx)
    pool = floating(ctx)
    lack = []
    for pip in sorted(p["pips"], key=len):
        c = next((c for c in pip if pool.get(c, 0) > 0), None)
        if c is not None:
            pool[c] -= 1
            continue
        c = next((c for c in pip if c in items), None)
        if c is not None:
            lack.append(c)
    if not base or not lack or total < 1:
        return []
    amounts = [0] * len(items)
    for c in lack[:total]:
        amounts[items.index(c)] += 1
    rest = max(range(len(items)), key=lambda i: base[0].action["amounts"][i])
    amounts[rest] += total - sum(amounts)
    return [spec.rec({"amounts": amounts}, 60.0, f"colour pay: {''.join(lack[:total])} for the cost", csi_level=3)]


DEBT = re.compile(r"\bpay ((?:\{[^{}]+\})+)\. if you don't, you lose the game", re.I)
PLAIN = re.compile(r"^\{t\}: add (?:((?:\{[wubrgc]\})+)|one mana of any color)\.?$", re.I)


def debt_answer(spec: Any, ctx: Context) -> list[Recommendation]:
    """A source tapped for a debt at our upkeep (Pact of Negation's {3}{U}{U}) makes a colour that the debt asks for, where it can: its first listed
    ability makes one that is good for the generic part alone, and one source more is tapped (F-339, tr-r23 ia-fresh-10 RogThras row 145: Dryad Arbor
    beside Enduring Vitality made {G}). In interactive games."""
    top = next(iter(reversed(list(ctx.view.stack or []))), None)
    m = DEBT.search(str((top or {}).get("ability_text") or ""))
    me = ctx.view.me.name
    if spec.p("csi_goldfish", 0) or m is None or (top.get("controller") or top.get("owner")) != me:
        return []
    asked = set(re.findall(r"[WUBRG]", m[1].upper()))
    made = [(c, PLAIN.match(str(c.get("description") or "").strip())) for c in ctx.choices]
    if not asked or not made or not all(x for _, x in made):
        return []
    fits = [c for c, x in made if x[1] is None or asked & set(re.findall(r"[WUBRG]", x[1].upper()))]
    if not fits or len(fits) == len(made):
        return []
    return [spec.rec({"choice": choice_key(fits[0])}, 60.0, f"the debt of {m[1]} asks for {''.join(sorted(asked))}", csi_level=3)]


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    from ..competitive.combo import PaymentSpecialist, paid, paying
    p = paying(ctx)
    msg = ctx.req.message or ""
    if ctx.kind == "choose_ability" and (debt := debt_answer(spec, ctx)):
        return debt
    if p is None or ctx.kind != "choose_ability" or "which mana" not in msg.lower():
        return []
    need = list(p["pips"])
    if len(need) < 2:
        return []
    m = re.search(r"produce from (.+?) \(", msg)
    src = m.group(1).strip() if m else ""
    base = PaymentSpecialist().evaluate(ctx)
    base_col = next((r.features.get("colour") for r in base if r.features.get("colour")), "") if base else ""
    if not base_col or rest_payable(ctx, need, base_col, src):
        return []
    for c in ctx.choices:
        d = str(c.get("description") or "")
        if "add" not in d.lower() or "spend this mana only" in d.lower():
            continue
        cols = set(re.findall(r"\{([WUBRG])\}", d.split(":", 1)[-1]))
        if len(cols) != 1:
            continue
        col = next(iter(cols))
        if any(col in pip for pip in need) and rest_payable(ctx, need, col, src):
            paid(ctx, col)
            return [spec.rec({"choice": choice_key(c)}, 60.0, f"colour pay: {src} makes {col}: {base_col} would leave "
                             f"the rest of the cost ({''.join(need)}) unpayable", csi_level=3, colour=col)]
    return []
