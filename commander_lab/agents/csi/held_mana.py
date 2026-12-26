"""The floating mana that not everything may be paid with: Shang-Chi's two for abilities of creatures, a Cavern's for one creature type, a Halfling's for
legendary spells. The engine shows one pool and never says which part of it is bound, so it is remembered here from the source that made it, at every
prompt, whoever tapped that source: our own plan, or the engine for a cost it could not pay with it.

tr-v9 ia-fresh-13 s1 rows 249 to 263: {G}{G} of Shang-Chi's floated, Rhystic Study's {1} was "paid from mana nothing of ours can use", and the engine,
which may not take that mana for a tax, tapped Shang-Chi and Selvala, the next steps of a win that was under way.

``note``    at every prompt: what a bound source made since the last one, and what was spent
``barred``  the part of the pool that does not pay for a card, or (none named) for a cost that is no spell of ours and no creature's ability: a tax
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

MEM = "csi_held_mana"
COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
FED = re.compile(r"\{(?!T\}|Q\})[^{}]+\}[^:]*:\s*add\b", re.I)            # a mana ability that costs mana (Selvala)


def _makes(line: str) -> tuple[str, int]:
    """(the colours, the amount) of one mana ability."""
    eff = re.split(r"spend this mana", line.split(":", 1)[1], flags=re.I)[0]
    if m := re.search(r"\badd (\w+) mana\b", eff, re.I):
        return "WUBRG", COUNT.get(m[1].lower(), 1)
    named = re.findall(r"\{([WUBRGC])\}", eff)
    return "".join(sorted(set(named))), 1 if re.search(r"\bor\b", eff) else len(named)


def _bound(entry: dict) -> tuple[str, str, int] | None:
    """(the bound ability, the colours only it makes, its amount) of a permanent; None when it has none."""
    from . import resources
    lines = resources.mana_lines([str(r) for r in entry.get("rules") or []])
    mine = next((x for x in lines if resources._spend(x.split(":", 1)[1])), None)
    if mine is None:
        return None
    colours, n = _makes(mine)
    plain = "".join(_makes(x)[0] for x in lines if x is not mine)
    return mine, "".join(c for c in colours if c not in plain), n


def note(memory: Any, req: Any, catalogue: Any = None) -> None:
    obs = req.observation or {}
    me = next((p for p in obs.get("board") or [] if isinstance(p, dict) and p.get("is_you")), None)
    if me is None:
        return
    mem = memory.__dict__
    was = mem.get(MEM) or {}
    here = [x for x in me.get("battlefield") or [] if isinstance(x, dict)]
    tapped = {str(x.get("id")): bool(x.get("tapped")) for x in here}
    fresh = {i for i, t in tapped.items() if t and was.get("tapped", {}).get(i) is False}
    sources = [x for x in here if str(x.get("id")) in fresh | was.get("waiting", set())] if fresh or was.get("waiting") else []
    pool = Counter({k: int(v) for k, v in (me.get("mana_pool") or {}).items() if isinstance(v, (int, float)) and v})
    where = (req.turn, req.step)
    same = was.get("where") == where
    before = was["pool"] if same else Counter()
    held: Counter = Counter(was["held"]) if same else Counter()         # (colour, ability, its permanent's rules) -> how many
    if held and before - pool:
        _spent(held, before, pool, obs.get("stack") or [], me, [x for x in here if str(x.get("id")) in fresh], catalogue)
    rise, waiting = pool - before, set()
    for x in sources:
        got = _bound(x)
        if got is None:
            continue
        line, colours, n = got
        c = max(colours, key=lambda c: rise[c], default="")
        if c and rise[c]:
            held[(c, line, tuple(str(r) for r in x.get("rules") or []))] += min(n, rise[c])
            rise[c] -= min(n, rise[c])
        elif req.action_type != "GAME_SELECT":
            waiting.add(str(x.get("id")))                               # tapped, and its colour is still asked
    for c in "WUBRGC":
        _take(held, [k for k in held if k[0] == c], sum(n for k, n in held.items() if k[0] == c) - pool[c])
    mem[MEM] = {"where": where, "pool": pool, "tapped": tapped, "held": +held, "waiting": waiting}


def _take(held: Counter, keys: list, n: int) -> int:
    for k in keys:
        if n <= 0:
            break
        used = min(n, held[k])
        held[k] -= used
        n -= used
    return n


def _spent(held: Counter, before: Counter, pool: Counter, stack: list, me: dict, fresh: list, catalogue: Any) -> None:
    """What left the pool: the engine takes bound mana first wherever it may be spent, and nowhere else."""
    from . import payment, resources
    top = stack[0] if stack and isinstance(stack[0], dict) else {}
    ours = (top.get("controller") or top.get("owner")) == me.get("name")
    bodies = {str(x.get("name")) for x in me.get("battlefield") or [] if isinstance(x, dict) and x.get("power") is not None}
    ability = bool(top.get("ability_text"))
    creature = ours and ability and str(top.get("source_card") or top.get("name")) in bodies or \
        any(x.get("power") is not None and any(FED.search(str(r)) for r in x.get("rules") or []) for x in fresh)
    card = (catalogue.get(str(top.get("name"))) if catalogue is not None and ours and not ability else None) or {}
    for c, d in (before - pool).items():
        fits = [k for k in held if k[0] == c and (creature if resources._spend(k[1].split(":", 1)[1]) == "creature_ability" else
                                                  bool(card) and payment.pays_for(k[1], list(k[2]), card))]
        left = _take(held, fits, d)
        free = before[c] - sum(n for k, n in held.items() if k[0] == c) - (d - left)
        _take(held, [k for k in held if k[0] == c], left - max(0, free))


def barred(ctx: Any, card: dict | None = None, spell: bool = False) -> Counter:
    """The floating mana, by colour, that ``card`` cannot be paid with; for a ``spell`` not named, what pays for none; else what a tax cannot be
    paid with: all that is bound."""
    from . import payment, resources
    got = getattr(getattr(ctx, "memory", None), "__dict__", {}).get(MEM) or {}
    out: Counter = Counter()
    pool = resources.floating(ctx)
    if not got.get("held") or got["where"][0] != ctx.view.turn or +got["pool"] != +pool:
        return out
    for (c, line, rules), n in got["held"].items():
        if not (payment.pays_for(line, list(rules), card) if card else spell and re.search(r"\bcast\b", line, re.I)):
            out[c] += n
    return out


def bound(ctx: Any) -> Counter:
    """The floating mana that pays no tax: what this module remembers, and what an engine's own plan keeps (win_loops.Pool)."""
    from . import payment, resources
    return barred(ctx) | payment.loop_held(ctx, resources.floating(ctx)) if hasattr(ctx, "req") else Counter()


def free(ctx: Any) -> Counter:
    """The floating mana that pays anything: an opponent's tax too."""
    from . import resources
    return resources.floating(ctx) - bound(ctx)
