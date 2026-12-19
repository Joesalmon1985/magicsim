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
    """Chrome Mox's colours: those of the card the engine shows as '[Imprinted card - X]'."""
    if not rules or not any("exiled card's colo" in str(r) for r in rules):
        return set()
    out: set[str] = set()
    for r in rules:
        r = str(r)
        if r.startswith("[Imprinted card") and "-" in r:
            card = r.split("-", 1)[1].strip(" ]")
            out |= set(re.findall(r"[WUBRG]", str(((ctx.catalogue.get(card) if ctx.catalogue else None) or {})
                                                   .get("mana_cost") or "")))
    return out


def source_colours(ctx: Context, perm: Any) -> set[str]:
    from ..competitive.combo import colours_produced
    rules = list(perm.rules or [])
    return set(colours_produced(ctx, perm.name, rules or None)) | imprinted_colours(ctx, rules)


def rest_payable(ctx: Context, need: list[str], col: str, exclude: str) -> bool:
    """Whether the coloured pips left after this source pays ``col`` can each be paid by a different untapped source
    of ours or floating mana, the source being tapped (``exclude``, by name, once) left out. Pips: 'G' or 'RG'."""
    from ..competitive.combo import pool
    from ..competitive.mana import is_filter_source
    rest = list(need)
    pip = next((x for x in rest if x == col), None) or next((x for x in rest if col in x), None)
    if pip is None:
        return False
    rest.remove(pip)
    if not rest:
        return True
    sets: list[set[str]] = []
    for k, n in pool(ctx).items():
        sets += [{k}] * int(n)
    skipped = False
    for perm in ctx.view.me.battlefield:
        if perm.tapped:
            continue
        if exclude and perm.name == exclude and not skipped:
            skipped = True
            continue
        rules = list(perm.rules or [])
        if rules and is_filter_source(rules):
            continue
        if perm.is_creature and perm.summoning_sick and not perm.has("haste"):
            continue
        made = source_colours(ctx, perm)
        if made:
            sets.append(made)

    def match(i: int, used: frozenset[int]) -> bool:
        if i == len(rest):
            return True
        return any(j not in used and set(rest[i]) & sets[j] and match(i + 1, used | {j}) for j in range(len(sets)))
    return match(0, frozenset())


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    from ..competitive.combo import PaymentSpecialist, paid, paying
    p = paying(ctx)
    msg = ctx.req.message or ""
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
