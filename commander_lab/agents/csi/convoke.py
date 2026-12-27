"""Convoke: creatures that help to cast a spell. Each one tapped pays {1} or one mana of its own colour, a summoning-sick one too.

Off until the bridge can do it (engine patch 0023): the seat asks once whether the bridge knows the entry "convoke:p7" (seat.py) and
tells the pilot. Until then ``on`` is false, nothing here gives a plan, and convoke is no way to pay.

After the first creature the engine takes no mana ability for the spell, so a plan names the floating mana and the taps first, then the
creatures with a colour ("convoke:p7:G"), then those that pay {1}. The fewest creatures are tapped, the least useful first. Kept back:
a creature whose mana can pay for the spell (that is its better use), the attackers of a lethal attack still to come, and blockers
without which the opponents' creatures would kill us. When the bridge cannot do what the plan says, it cancels the payment.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from itertools import combinations
from typing import Any, Callable

from . import resources
from .resources import COLOUR_WORDS, GENERIC, WUBRG, Cost

ENTRY = "convoke:"
KEY = "csi_convoke"
WORTH = 5.0        # staple searches for nothing it values less (CreatureCheat.cast)
TOKEN = re.compile(r"\b(?:creates?|put) [^.]*?\b(white|blue|black|red|green|colou?rless)((?: and (?:white|blue|black|red|green))?) ([A-Z][A-Za-z' ]*?) (?:artifact |enchantment )*creature tokens?")


def on(ctx: Any) -> bool:
    return bool(getattr(getattr(ctx, "memory", None), "__dict__", {}).get(KEY))


def has(card: dict | None) -> bool:
    return any(re.sub(r"<[^>]+>", "", str(r)).strip().lower().startswith("convoke") for r in (card or {}).get("rules") or [])


def named(plan: str | None) -> bool:
    return ENTRY in str(plan or "")


@lru_cache(maxsize=4)
def _token_colours(cards: Any) -> dict[str, frozenset]:
    """The colours of each kind of creature token by the words of the cards that make it; a kind made in several colours has none."""
    seen: dict[str, set] = {}
    for rules in cards.rules:
        for m in TOKEN.finditer(rules):
            words = [m[1], *m[2].split(" and ")]
            seen.setdefault(m[3], set()).add(frozenset(COLOUR_WORDS[w.strip()] for w in words if w.strip() in COLOUR_WORDS))
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


class _Texts:
    """A catalogue's rules texts, hashable by the catalogue itself."""
    def __init__(self, catalogue: Any):
        self.key = catalogue

    @property
    def rules(self):
        cards = getattr(self.key, "cards", None) or self.key
        for c in cards.values() if hasattr(cards, "values") else ():
            yield from (str(r) for r in (c or {}).get("rules") or [] if "token" in str(r))

    def __hash__(self):
        return id(self.key)

    def __eq__(self, other):
        return self.key is other.key


def colours(ctx: Any, p: Any) -> frozenset:
    """The colours of our creature; none when nothing says them, and then it pays only {1}."""
    from .cardfacts import INDICATOR
    card = (ctx.catalogue.get(p.name) if ctx.catalogue is not None else None) or p.card or {}
    if any(str(r).startswith("Devoid") for r in p.rules or card.get("rules") or []):
        return frozenset()
    if p.name in INDICATOR:
        return frozenset(INDICATOR[p.name])
    if card and not p.is_token:
        return frozenset(c for c in WUBRG if re.search(r"\{[^}]*" + c + r"[^}]*\}", str(card.get("mana_cost") or "")))
    kind = re.sub(r" Token$", "", p.name)
    return _token_colours(_Texts(ctx.catalogue)).get(kind, frozenset()) if ctx.catalogue is not None else frozenset()


def _worth(p: Any) -> tuple:
    own = any("{t}" in str(r).split(":", 1)[0].lower() for r in p.rules or [] if ":" in str(r))
    return (p.is_commander, own and not p.summoning_sick, not p.is_token, not p.summoning_sick, int(p.power or 0), int(p.toughness or 0), str(p.id))


def _danger(view: Any, tapped: set[str]) -> int:
    """The damage the opponents' creatures can do before we untap, those of ours in ``tapped`` not blocking."""
    from .combat import blockers_of, through
    from types import SimpleNamespace
    ours = blockers_of(SimpleNamespace(creatures=[p for p in view.me.battlefield if p.is_creature and str(p.id) not in tapped]))
    return sum(through([a for a in o.creatures if not a.has("defender")], ours) for o in view.opponents if getattr(o, "alive", True))


def creatures(ctx: Any, card: dict, cost: Cost) -> list[tuple[Any, frozenset]]:
    """Our creatures that may be tapped for ``card`` and their colours, the least useful first; no more than ``cost`` can use."""
    from . import attack_set, payment
    from .combat import our_lethal_attack, table_lethal
    v, spared = ctx.view, attack_set.needed(ctx)
    makes = {s.id for s in payment.legal_sources(ctx, card, resources.read(ctx, relic=True))}
    ours = sorted((p for p in v.me.battlefield if p.is_creature and not p.tapped and str(p.id) not in makes | spared), key=_worth)
    need = Counter(c for pip in cost.pips for c in pip & frozenset(WUBRG))
    lethal, life = our_lethal_attack(v) is not None, int(v.me.life or 0)
    dead = _danger(v, set()) >= life
    ready = {str(p.id) for p in ours} | {str(p.id) for p in v.me.battlefield if p.is_creature and not p.tapped}
    out: list = []
    taken: set[str] = set()
    for p in ours:
        col = colours(ctx, p)
        if len(out) >= cost.total and not any(need[c] > sum(c in k for _q, k in out) for c in col):
            continue
        now = taken | {str(p.id)}
        if lethal and table_lethal(v, ready - now) is None or not dead and _danger(v, now) >= life:
            continue
        out.append((p, col))
        taken = now
    return out


def sources(ctx: Any, card: dict, cost: str | Cost, x: int = 0) -> list:
    """The same creatures as the payer's sources, for asking whether anything can pay; [] when the bridge cannot tap them."""
    if not on(ctx) or not has(card):
        return []
    return [resources.Source(id=str(p.id), name=p.name, entry=f"{ENTRY}{p.id}", units=(k or GENERIC,), group=str(p.id), creature=True, rank=(9,))
            for p, k in creatures(ctx, card, resources.parse(cost, x))]


def _match(pips: tuple, crew: list) -> list[tuple[Any, str]] | None:
    """A creature for each coloured pip, the least useful that has the colour."""
    if not pips:
        return []
    for i, (p, k) in enumerate(crew):
        if fit := sorted(k & pips[0]):
            rest = _match(pips[1:], crew[:i] + crew[i + 1:])
            if rest is not None:
                return [(p, fit[0]), *rest]
    return None


def split(ctx: Any, card: dict, cost: str | Cost, x: int, payer: Callable[[Cost], Any]) -> tuple[Any, list[str], set[str]] | None:
    """(``payer``'s payment of what is left, the convoke entries, the creatures' ids) with the fewest creatures; None when even all
    of them do not help. ``payer`` pays a Cost from mana alone and gives None when it cannot."""
    if not on(ctx) or not has(card):
        return None
    c = resources.parse(cost, x)
    crew = creatures(ctx, card, c)

    def attempt(n: int) -> tuple | None:
        # as few creatures as can be for coloured pips: the engine spends coloured mana on those first
        for m in range(max(0, n - c.generic), min(n, len(c.pips)) + 1):
            for some in dict.fromkeys(tuple(sorted(s, key=sorted)) for s in combinations(c.pips, m)):
                pairs = _match(some, crew)
                if pairs is None:
                    continue
                left = list(c.pips)
                for pip in some:
                    left.remove(pip)
                got = payer(Cost(tuple(left), c.generic - (n - m)))
                if got is None:
                    continue
                used = {str(p.id) for p, _c in pairs}
                plain = [p for p, _k in crew if str(p.id) not in used][:n - m]
                return got, [f"{ENTRY}{p.id}:{k}" for p, k in pairs] + [f"{ENTRY}{p.id}" for p in plain], used | {str(p.id) for p in plain}
        return None
    lo, hi = 1, min(len(crew), c.total)
    best = attempt(hi) if hi else None
    if best is None:
        return None
    while lo < hi:                                  # one more creature never makes a payment harder
        mid = (lo + hi) // 2
        got = attempt(mid)
        if got is None:
            lo = mid + 1
        else:
            best, hi = got, mid
    return best


def _tax(ctx: Any, card: dict, counted: bool) -> int:
    """What the permanents in play add to the spell now; a cast the engine undid was none, nor is this one (``counted`` among them already)."""
    from . import spelltax
    v, mem = ctx.view, ctx.memory.__dict__
    turn, casts = mem.get("csi_casts") or (None, 0)
    casts = casts - sum(f["n"] for f in (mem.get("csi_rolled_back") or {}).values() if f["turn"] == v.turn) if turn == v.turn else 0
    tax = spelltax.read((p.rules, pl is v.me) for pl in [v.me, *(o for o in v.opponents if getattr(o, "alive", True))] for p in pl.battlefield)
    return tax.on(max(0, casts - counted), "Creature" in (card.get("types") or []), bool(v.my_turn))


def cast_plan(ctx: Any, action: dict[str, Any], counted: bool = False) -> tuple[str, str] | None:
    """(mana plan, what it is for) of a convoke spell this action casts. With {X}, X is the mana value of the creature the search
    values most among those a payment reaches; the X prompt answers it (``announced``)."""
    from . import payment
    if not on(ctx):
        return None
    sent = payment.spell_sent(ctx, action)
    card = payment._card(ctx, sent[0]) if sent is not None else None
    if not has(card):
        return None
    name = sent[0]
    cost = str((card or {}).get("mana_cost") or sent[1]) + "{%d}" % _tax(ctx, card, counted)
    legal, pool = payment.legal_sources(ctx, card, resources.read(ctx, exclude=[name], hand=True)), payment.spell_pool(ctx)

    def mana(c: Cost, tap: bool = True) -> Any:
        """Only from mana the bridge can be told to tap in this order: no filter's order, no tap that wants a creature besides."""
        if not c.total:
            return resources.Payment([], [], [], set(), Counter(pool))
        p = resources.pay(c, [s for s in legal if s.crew is None], pool)
        return p if p is not None and p.explicit and not p.order else None

    def plan(x: int) -> str | None:
        p = resources.pay(resources.parse(cost, x), legal, pool)
        if p is not None and (written := payment._written(ctx, p)):
            return written
        got = split(ctx, card, cost, x, mana)
        return ",".join(filter(None, [payment._written(ctx, got[0]), *got[1]])) if got else None
    if "{X}" not in cost.upper():
        got = plan(0)
        return (got, name) if got else None
    from ..staple.categories.cards import creature_value
    from ..staple.state import StapleState
    s = StapleState(ctx=ctx, registry=None, book=None)
    tried: dict[int, str | None] = {}
    lib = [n for n in s.library_assumed if "Creature" in ((ctx.catalogue.get(n) or {}).get("types") or [])]
    for v, n in sorted(((-creature_value(s, n)[0], n) for n in lib)):
        if -v < WORTH:
            break
        x = s.mv_of(n)
        if x not in tried:
            tried[x] = plan(x) if not any(y < x and tried[y] is None for y in tried) else None
        if tried[x]:
            ctx.memory.__dict__["csi_convoke_x"] = (ctx.view.turn, name, x, n)
            return tried[x], f"{name} X={x} for {n}"
    return None


def fed(ctx: Any, plan: str) -> str:
    """``plan`` with the floating mana that a filter in it takes named behind the filter: with a creature as the next entry the bridge meets the filter's own cost
    with "tap a creature", which pays nothing there, and takes the whole cast back (tr-r24 ia-seen-22 s3 rows 63 and 73: Simic Signet's {1} for Chord of
    Calling, five colourless floating). Without that mana the plan stays as it is."""
    entries = [e for e in plan.split(",") if e]
    if not named(plan):
        return plan
    pool = resources.floating(ctx)
    for e in entries:
        if e in resources.WORD_COLOUR:
            pool[resources.WORD_COLOUR[e]] -= 1
    word = {c: w for w, c in resources.WORD_COLOUR.items()}
    by = {s.entry: s for s in resources.read(ctx)}
    out: list[str] = []
    for i, e in enumerate(entries):
        out.append(e)
        s = by.get(e)
        if s is None or not s.cost.total or i + 1 >= len(entries) or not entries[i + 1].startswith(ENTRY):
            continue
        paid = resources.pay(s.cost, [], +pool)
        if paid is None:
            return plan
        used = +pool - paid.left
        out += [word[c] for c in used.elements()]
        pool -= used
    return ",".join(out)


def announced(ctx: Any, card: str) -> tuple[int, str] | None:
    """(X, for what) of the payment ``cast_plan`` made for this spell this turn."""
    turn, name, x, what = getattr(ctx.memory, "__dict__", {}).get("csi_convoke_x") or (None, "", 0, "")
    return (x, what) if on(ctx) and turn == ctx.view.turn and name == card else None


def misread(ctx: Any, recs: list) -> list:
    """The recommendations that count our mana alone and call the X of a convoke spell too small, where creatures pay the rest."""
    if ctx.kind != "priority" or not on(ctx):
        return []
    from ..generalist.core import choice_key
    out = []
    for c in ctx.choices:
        if c.get("action") != "cast" or not has(ctx.catalogue.get(str(c.get("name"))) if ctx.catalogue is not None else None):
            continue
        act = {"choice": choice_key(c)}
        short = [r for r in recs if r.score < 0 and "X would be" in r.reason and str(r.action.get("choice")) == str(act["choice"])]
        if short and cast_plan(ctx, act):
            out += short
    return out


def answer(ctx: Any) -> list:
    """The X the payment was made for, at its prompt."""
    from ..generalist.core import Recommendation
    m = re.search(r"announce the value for \{x\} \(source: ([^)]+)\)", ctx.req.message or "", re.I)
    got = announced(ctx, m[1]) if ctx.kind == "amount" and m else None
    lo, hi = ctx.req.legal.min or 0, ctx.req.legal.max
    if got is None or got[0] < lo or hi is not None and got[0] > hi:
        return []
    return [Recommendation(action={"amount": got[0]}, score=450.0, reason=f"{m[1]}: X={got[0]} for {got[1]}, as its payment was made",
                           specialist="csi", features={"csi_level": 3})]


__all__ = ["misread", "answer", "on", "has", "named", "colours", "creatures", "sources", "split", "cast_plan", "announced", "ENTRY", "KEY"]
