"""An exchange of text boxes ("you may exchange his text box and another creature's": Deadpool, Trading Card).

The pilot always kept its own text. The engine moves the printed abilities both ways for as long as the two creatures stay (names,
colours and power stay where they are), so the swap is worth what the other creature's text does for our next turns, and our own
upkeep loss goes with it. tr-r13 gf-fresh-01 row 48: an opponent's Kinnan stood there, and beside Cryptolith Rite each creature of
ours would have made one mana more. Of twelve such prompts in rounds 10 to 13 seven came while our win was going off (the
committed win answers those itself) and five on a set-up turn, an opponent's Kinnan beside us each time.

What a text is worth is read from its words, never from a name: mana added to our taps, times the permanents it doubles; a mana
ability of its own; haste for abilities; a draw for spare mana. A text that costs its controller something is not taken, a creature of
ours is not robbed, and a swap that only spares us our own loss is made when nothing speaks against it. Afterwards the engine
lists the new text on the permanent, and what reads rules lines (win_loops, win_chain, sisay_dev, resources) sees it there."""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

_ASK = re.compile(r"exchange .*text box", re.I)
_COSTS = re.compile(r"you lose|sacrifice (it|\{this\})\b|at the beginning of your upkeep|can't|doesn't untap|cumulative|echo|each opponent|to you\b", re.I)
_LOSS = re.compile(r"at the beginning of your upkeep, you lose \d+ life", re.I)
_MARKUP = re.compile(r"<[^>]+>")
MEM = "csi_textswap"


def lines(p: Any) -> list[str]:
    """The printed text: abilities other permanents grant do not move with it."""
    return [str(r) for r in (p.card or {}).get("rules") or p.rules or []]


def _makers(ctx: Context) -> int:
    """Our nonland permanents that tap for mana (the entering creature too, when our creatures are given a mana ability)."""
    from . import resources
    bf = ctx.view.me.battlefield
    n = len({s.id for p in bf if not p.is_land for s in resources.perm_sources(ctx, p, check_tap=False) if not s.sac})
    return n + any(re.search(r'creatures you control have "\{t\}: add', str(r), re.I) for p in bf for r in p.rules or [])


def worth(ctx: Context, p: Any) -> tuple[float, str]:
    """(what the text of ``p`` is worth on our creature, why)."""
    from . import modules as M
    from . import resources
    text = [r for r in lines(p) if not re.match(r"\s*(<[^>]+>)?\s*(partner|commander|whenever you cast this)", r, re.I)]
    if any(_COSTS.search(r) for r in text):
        return -1.0, "its text costs its controller"
    out, why = 0.0, []
    if M.tap_bonus(text):
        n = _makers(ctx)
        if n:
            out, why = out + 3.0 * n, why + [f"one mana more from each of our {n} nonland source(s)"]
    made = [ln for ln in resources.mana_lines(text) if "{t}" in ln.split(":", 1)[0].lower() and "sacrifice" not in ln.lower() and '"' not in ln]
    if made:
        out, why = out + 2.0, why + ["it taps for mana"]
    if M.ability_haste(text) and not any(M.ability_haste(q.rules or []) for q in ctx.view.me.battlefield):
        out, why = out + 3.0, why + ["our creatures' abilities have haste"]
    if M.draw_outlet(text):
        out, why = out + 1.5, why + ["it draws for spare mana"]
    return out, ", ".join(why)


def best(ctx: Context) -> tuple[Any, float, str] | None:
    """The opposing creature whose text we want most, or None when we keep ours."""
    own = next((c for it in reversed(ctx.view.stack or []) if (c := (ctx.catalogue.get(str(it.get("name"))) if ctx.catalogue is not None else None))
                and any(_ASK.search(str(r)) for r in c.get("rules") or [])), None)
    spared = 1.0 if own and any(_LOSS.search(str(r)) for r in own.get("rules") or []) else 0.0
    got = []
    for o in ctx.view.opponents:
        for p in o.battlefield:
            if p.is_creature and o.alive:
                v, why = worth(ctx, p)
                if v >= 0 and v + spared > 0:
                    got.append((v + spared, str(p.id), p, why))
    if not got:
        return None
    v, _i, p, why = max(got, key=lambda t: (t[0], t[1]))
    return p, v, "; ".join(x for x in (why, "our upkeep loss goes to its controller" if spared else "") if x)


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    if not ctx.p("csi_text_swap", 1):
        return []
    mem = ctx.memory.__dict__
    if ctx.kind == "ask" and _ASK.search(str(ctx.req.message or "")):
        got = best(ctx)
        mem.pop(MEM, None)
        if got is None:
            return [spec.rec({"choice": "no"}, 1000.0, "text box: no creature's text is worth ours", csi_level=2)]
        p, _v, why = got
        mem[MEM] = (ctx.view.turn, str(p.id))
        return [spec.rec({"choice": "yes"}, 1000.0, f"text box: {p.name}'s for ours: {why}", csi_level=2)]
    if ctx.kind == "target" and mem.get(MEM) and mem[MEM][0] == ctx.view.turn:
        want = mem.pop(MEM)[1]
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"text box: {c.get('name')}'s, as planned", csi_level=2)
                for c in ctx.choices if choice_key(c) == want]
    return []


__all__ = ["evaluate", "best", "worth"]


def as_read(view: Any, catalogue: Any) -> Any:
    """Our permanents under the names of the cards whose text they have now. After Deadpool, Trading Card took Kinnan's text box, "Kinnan,
    Bonder Prodigy" makes no mana and loses us 3 life: every plan knows a card by its name, so the view gives it Deadpool's
    (tr-r20 ia-seen-02 Kinnan rows 173 to 189: Mana Vault and Basalt Monolith were played for an engine that was not there)."""
    def plain(rules: Any) -> frozenset[str]:
        """Without markup: the catalogue writes an ability word in italics, the board does not, and the Unbeatable Squirrel Girl beside Enduring Vitality was
        read as a Squirrel token, so that two searches went for her (F-075, tr-r24 ia-fresh-02 s0 rows 570, 590)."""
        return frozenset(_MARKUP.sub("", str(r)) for r in rules or ())

    def text(n: str) -> frozenset[str]:
        return plain(((catalogue.get(n) if catalogue is not None else None) or {}).get("rules"))
    for p in view.me.battlefield:
        now, printed = plain(p.rules), text(p.name)
        if not now or not printed or printed & now:
            continue
        name = next((q.name for o in (view.me, *view.opponents) for q in o.battlefield if q is not p and (t := text(q.name)) and t <= now), None)
        if name is not None:
            p.body = p.name                 # name, colours and power stay where they are: Mox Amber's colours are read from this one
            p.name, p.card = name, catalogue.get(name)
    return view
