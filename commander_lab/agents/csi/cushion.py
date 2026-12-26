"""The mana cushion and Finale of Devastation at large X (Joe's rule, 19 Dec 2026).

Joe: "once infinite mana can be produced at least 50 of each colour is created. That way there is a cushion in case
mistakes are made. Also the Finale of devastation kill should be easy, it can be cast with an x value of say 500".

Shared by the three loop executors (Kinnan: specialist._kinnan_step; RogThras: rogthras.next_step; Sisay:
sisay_convert.simulate):

* once an executor has a verified net-positive loop (unbounded for the turn), it keeps looping before it spends on
  the outlet until the floating pool holds ``PER_COLOUR`` of each colour the loop makes (``COLOURLESS`` for a
  colourless-only loop such as Kinnan + Basalt Monolith); colours the loop cannot make are not required;
* the cushion is bounded by the turn's interaction budget (the bridge's per-turn cap, config.py
  ``bridge_max_interactions_per_turn``): the kill's own decisions, with a margin, are always kept, so the cushion
  never makes the cap cut the turn off. It stops early when the next iteration would eat into that reserve, and says
  why;
* XMage empties the mana pool between steps, so the cushion is built in the main phase where it is spent;
* Finale of Devastation with unbounded mana: X = min(``X_CAP``, what the pool pays after {G}{G} and any reserve),
  never below 10 (Finale: "If X is 10 or more, creatures you control get +X/+X and gain haste until end of turn",
  data/catalogue/lab-decks-v1.json) nor below the highest opposing life.

Every decision the cushion shapes records its target, the amounts reached and the reason it stopped
(``note``: the decision record's plan JSON, key ``cushion``; player.py).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

from . import parts

PER_COLOUR = 50
COLOURLESS = 250
X_CAP = 500
X_FLOOR = 10
MARGIN = 40                  # decisions kept beyond the kill's own estimate
COLOURS = "WUBRG"
MEM = "csi_cushion"


def target(colours: Iterable[str], per_colour: int = PER_COLOUR, colourless: int = COLOURLESS) -> dict[str, int]:
    """The cushion for a loop that makes ``colours`` ("C" for colourless): ``per_colour`` of each colour it makes,
    or ``colourless`` when it makes no colour at all."""
    cols = [c for c in COLOURS if c in set(colours)]
    if cols:
        return {c: per_colour for c in cols}
    return {"C": colourless}


def short(pool: dict[str, int], want: dict[str, int]) -> dict[str, int]:
    """What the pool still lacks of the cushion, per colour. A colourless target counts every mana in the pool (any
    mana pays generic costs)."""
    out = {}
    for c, n in want.items():
        have = sum(int(v) for v in pool.values()) if c == "C" else int(pool.get(c, 0))
        if have < n:
            out[c] = n - have
    return out


def reached(pool: dict[str, int], want: dict[str, int]) -> dict[str, int]:
    return {c: (sum(int(v) for v in pool.values()) if c == "C" else int(pool.get(c, 0))) for c in want}


def keep_building(pool: dict[str, int], want: dict[str, int], budget: int, per_iteration: int, kill: int,
                  margin: int = MARGIN) -> tuple[bool, str]:
    """(True, '') while another loop iteration fits before the kill; else (False, why the cushion stops):
    'reached' or the interaction budget (the kill's decisions and ``margin`` are always kept)."""
    if not short(pool, want):
        return False, "cushion reached"
    if budget - per_iteration < kill + margin:
        return False, (f"interaction budget: {budget} left, the kill needs about {kill} (+{margin} margin), an "
                       f"iteration {per_iteration}: cushion stopped short")
    return True, ""


def finale_x(available: int, lives: Iterable[int], cap: int = X_CAP) -> int:
    """Finale's X from ``available`` mana (the pool after {G}{G} and any reserve): as large as it pays, up to
    ``cap``; 0 when it cannot reach 10 and the highest opposing life."""
    need = max([X_FLOOR] + [int(x) for x in lives])
    x = min(int(cap), int(available))
    return x if x >= need else 0


def note(ctx: Any, deck: str, want: dict[str, int], pool: dict[str, int], why: str, **extra: Any) -> dict[str, Any]:
    """Record the cushion for the decision record (player.py puts it in the plan JSON as ``cushion``) and remember
    the turn's last state."""
    rec = {"deck": deck, "target": dict(want), "reached": reached(pool, want), "stop": why}
    rec.update(extra)
    ctx.memory.__dict__["cushion_record"] = rec
    ctx.memory.__dict__[MEM] = dict(rec, turn=getattr(ctx.view, "turn", None))
    return rec


def pool_total(pool: dict[str, int] | Counter) -> int:
    return sum(int(v) for v in pool.values())


def budget_left(ctx: Any) -> int:
    """Interactions left this turn under the bridge's cap, counted by the stack coordinator's one counter
    (``coordinator.interactions_used``). The cap is the loop executors' shared parameter (``sisay_convert_budget``: 2990
    in the training configs, just under bridge_max_interactions_per_turn = 3000; 496 when unset, the old cap of 500)."""
    from . import coordinator
    return coordinator.budget_left(ctx)


__all__ = ["PER_COLOUR", "COLOURLESS", "X_CAP", "X_FLOOR", "MARGIN", "target", "short", "reached", "keep_building",
           "finale_x", "note", "pool_total"]


# ---- 'pay or they profit' taxes while our loop runs (Joe, 19 Dec 2026, c145) ---------------------------------------
# c145 (play-20261219-141219, Kinnan seat, turn 4 rows 97-432): every Thrasios draw triggered two opposing Smothering
# Tithes ("Whenever an opponent draws a card, that player may pay {2}. If the player doesn't, you create a Treasure
# token."); the pilot answered all 30 'Pay {2} to prevent this effect?' prompts 'no' and the opponents made about 30
# Treasures, enough for the human Sisay to win on their own turn after Kinnan failed to finish. With unbounded mana the
# tax is free: it is paid from the floating pool, never from the kill's reserve.
TAX = re.compile(r"\bpay \{(\d+)\}", re.I)
TAX_TEXT = re.compile(r"\bmay pay\b|\bunless\b[^.]*\bpays?\b", re.I)
OWN_QUESTION = re.compile(r"\bimprint\b|\bwould enter\b[^.]*\byou may discard\b", re.I)      # a card of ours asked for as it enters
LOOP_MEM = "csi_loop_running"


def loop_running(ctx: Any, deck: str, reserve: dict[str, int] | None = None) -> None:
    """An executor's verified unbounded loop is running this turn; ``reserve``: pool mana the kill still needs
    (Finale's {G}{G} from the pool, Mount Doom's {B}{R}+1)."""
    ctx.memory.__dict__[LOOP_MEM] = {"turn": getattr(ctx.view, "turn", None), "deck": deck,
                                     "reserve": dict(reserve or {})}


def tax_amount(ctx: Any) -> int | None:
    """The opposing 'unless you pay' tax this prompt asks about ({N}), or None: a yes/no prompt 'Pay {N} ...' while the
    top stack item is an opponent's ability whose text lets us pay (Smothering Tithe, Rhystic Study, Mystic Remora,
    Esper Sentinel and the like)."""
    if getattr(ctx, "kind", "") != "ask":
        return None
    m = TAX.search(getattr(ctx.req, "message", "") or "")
    if not m:
        return None
    stack = list(getattr(ctx.view, "stack", None) or [])
    me = getattr(getattr(ctx.view, "me", None), "name", None)
    top = stack[-1] if stack else None      # the pilot's view: top LAST (player.decide reverses the observation)
    if not isinstance(top, dict):
        return None
    owner = top.get("controller") or top.get("owner")
    if owner in (None, me) or not TAX_TEXT.search(_stack_text(ctx, top)):
        return None
    return int(m.group(1))


def _stack_text(ctx: Any, top: dict) -> str:
    """A stack object's rules text: its own (abilities carry ``ability_text``), else the catalogue's text for the
    card of that name (a spell on the stack carries only its name: tr-r08 ia 6068 row 123, Flusterstorm)."""
    own = top.get("ability_text") or top.get("rules")
    if own:
        return str(own)
    cat = getattr(ctx, "catalogue", None)
    e = (cat.get(str(top.get("name") or "")) if cat is not None else None) or {}
    return " ".join(str(r) for r in e.get("rules") or [])


def tax_answer(spec: Any, ctx: Any) -> list:
    """Pay the opposing tax from the floating pool while our loop runs this turn and the pool covers it beyond the
    kill's reserve; otherwise no answer here (the general advisers decline, as before)."""
    n = tax_amount(ctx)
    if n is None:
        return []
    run = ctx.memory.__dict__.get(LOOP_MEM) or {}
    kin = ctx.memory.__dict__.get("csi_kinnan") or {}
    if kin.get("finale_cast") and kin.get("turn") == getattr(ctx.view, "turn", None):
        # the loop is over and the attack is next: the engine may pay the tax by tapping an attacker (tr-r07acc
        # replay gf-seen-single g01 row 989: Rhystic Study's {1} 'from the pool' tapped Prophet of Distortion)
        return [spec.rec({"choice": "no"}, 1000.0, "tax: not paid after Finale of Devastation: the attack is next and "
                         "paying could tap an attacker", csi_level=3)]
    if run.get("turn") != getattr(ctx.view, "turn", None):
        return untapped_tax_answer(spec, ctx, n)
    from ..competitive.combo import pool
    from .modules import restart_need
    fl = pool(ctx)
    reserve = sum(int(v) for v in (run.get("reserve") or {}).values())
    # M2: the loop's own requirement is kept too (round 9 fresh-09 row 206, fresh-11 rows 492-551: Smothering Tithe's
    # and Esper Sentinel's taxes took the pool with Basalt Monolith tapped, 'reserve 0', and the untap was never paid)
    keep, keep_why = restart_need(ctx, str(run.get("deck") or ""))
    reserve += keep
    spare = pool_total(fl) - reserve
    top = (getattr(ctx.view, "stack", None) or [{}])[-1]
    who = top.get("source_card") or top.get("name") or "the trigger"
    log = ctx.memory.__dict__.setdefault("csi_tax_log", {"turn": None, "paid": 0, "declined": 0})
    if log.get("turn") != run.get("turn"):
        log.update(turn=run.get("turn"), paid=0, declined=0)
    if spare < n:
        log["declined"] += 1
        return [spec.rec({"choice": "no"}, 1000.0, f"tax: {who} {{{n}}} not paid: the pool ({pool_total(fl)}) holds "
                         f"no {n} beyond the kill's reserve ({reserve}{', with ' + keep_why if keep else ''})",
                         csi_level=3)]
    log["paid"] += 1
    return [spec.rec({"choice": "yes"}, 1000.0, f"tax: pay {who}'s {{{n}}} from the floating pool ({pool_total(fl)}, "
                     f"reserve {reserve}{', with ' + keep_why if keep else ''}): our {run.get('deck')} loop runs, so "
                     f"the opponent gets nothing", csi_level=3)]


# spells the tax reserve does not count: castable without mana (pitch, Pact, free on the opponent's turn)
FREE_SPELLS = frozenset({"Force of Will", "Force of Negation", "Pact of Negation", "Fierce Guardianship",
                         "Mental Misstep", "Mindbreak Trap", "Deflecting Swat", "Deadly Rollick", "Flawless Maneuver",
                         "Commandeer", "Misdirection", "Endurance", "Subtlety", "Solitude", "Snapback",
                         "Gitaxian Probe", "Gut Shot", "Elvish Spirit Guide", "Simian Spirit Guide", "Lotus Petal",
                         "Mox Diamond", "Chrome Mox", "Mox Opal", "Mox Amber", "Lion's Eye Diamond"})
KINNAN_DIG = 7          # Kinnan, Bonder Prodigy's {5}{G}{U}


THRASIOS_DRAW = 4       # Thrasios, Triton Hero's {4}
SISAY_SEARCH = 5        # Sisay, Weatherlight Captain's {W}{U}{B}{R}{G}
MONOLITH_UNTAP = {"Basalt Monolith": 3, "Grim Monolith": 4}


def tax_need(ctx: Any, s: Any, avail: int) -> tuple[int, str]:
    """The mana our planned plays still need this turn cycle, for the tax rule: the plays that fit in ``avail``,
    packed in order: a tapped monolith's untap, Kinnan's dig ({5}{G}{U}) while his engine is not assembled, Sisay's
    search, the largest spell in hand we could otherwise cast (on an opponent's turn, the largest instant-speed one),
    then a Thrasios draw. Engine activations count on our turn only. Free spells and lands do not count. A tax is
    paid only from what is left after these (tr-r07acc gf-fresh-single g01 Kinnan turn 4, rows 106-110: Smothering
    Tithe's {2} and Mystic Remora's {4} took 6 of 7 mana, '0 kept for nothing planned', and Kinnan's dig, which the
    old count skipped with Thrasios on the battlefield, never happened)."""
    need, names = 0, []
    for cost, name, _text in planned_plays(ctx, s, avail):
        if need + cost <= avail:
            need += cost
            names.append(name)
    return need, (" and ".join(names) if names else "nothing planned")


def planned_plays(ctx: Any, s: Any, avail: int) -> list[tuple[int, str, str]]:
    """The plays tax_need counts, in its order, as (mana value, name, mana cost): a tapped monolith's untap, Kinnan's
    dig while his engine is not assembled, Sisay's search, the largest spell in hand of mana value <= ``avail`` (on
    an opponent's turn the largest instant-speed one), a Thrasios draw. ``s`` (the card model's state) may be None
    (RogThras and Sisay play without it): then Kinnan's dig is not counted. Shared with optional_pay.py, which pays
    the same plays in colour."""
    from .model import card_cost, card_types, parse
    cat = getattr(ctx, "catalogue", None)
    mine = bool(getattr(ctx.view, "my_turn", False))
    perms = list(getattr(ctx.view.me, "battlefield", []) or [])
    bf = {getattr(p, "name", "") for p in perms}
    plays: list[tuple[int, str, str]] = []
    if mine:
        for p in perms:
            n = getattr(p, "name", "")
            if n in MONOLITH_UNTAP and getattr(p, "tapped", False) and (
                    "Kinnan, Bonder Prodigy" in bf or "Nyxbloom Ancient" in bf):
                plays.append((MONOLITH_UNTAP[n], f"{n}'s untap", "{%d}" % MONOLITH_UNTAP[n]))
        if s is not None and "Kinnan, Bonder Prodigy" in bf and getattr(s, "deck", "") == "kinnan":
            from . import kinnan as kn
            if not kn.engine(s):
                plays.append((KINNAN_DIG, "Kinnan's dig", "{5}{G}{U}"))
        if "Sisay, Weatherlight Captain" in bf:
            plays.append((SISAY_SEARCH, "Sisay's search", "{W}{U}{B}{R}{G}"))
    if mine and not (hasattr(ctx, "p") and ctx.p("csi_goldfish", 0)):
        # a commander waiting in the command zone is a play of this turn as much as a card in hand (tr-r22 ia-seen-18 row 163: Smothering Tithe's
        # {2} was paid out of four mana in the draw step, with Kinnan still to be cast, and his dig came to nothing)
        from .specialist import _commander_cost
        waiting = [(cost.generic + len(cost.pips), n, text) for n in getattr(ctx.view.me, "commanders", None) or [] if n not in bf
                   for text in [_commander_cost(ctx, n)] for cost in [parse(text)]]
        if fits := [w for w in waiting if 0 < w[0] <= avail]:
            plays.append(max(fits))
    best, best_name = 0, ""
    for h in getattr(ctx.view, "hand", []) or []:
        name = getattr(h, "name", "") or ""
        if not name or name in FREE_SPELLS:
            continue
        types = card_types(name, cat)
        if "Land" in types:
            continue
        if not mine and not ("Instant" in types or "flash" in " ".join(getattr(h, "rules", []) or []).lower()):
            continue
        c = card_cost(name, cat)
        mv = c.generic + len(c.pips)
        if 0 < mv <= avail and mv > best:
            best, best_name = mv, name
    if best:
        e = (cat.get(best_name) if cat is not None else None) or {}
        plays.append((best, best_name, str(e.get("mana_cost") or "{%d}" % best)))
    if mine and "Thrasios, Triton Hero" in bf:
        plays.append((THRASIOS_DRAW, "a Thrasios draw", "{4}"))
    return plays


COUNTER_TAX = re.compile(r"\bcounter target\b[^.]*\bunless\b", re.I)


def untapped_tax_answer(spec: Any, ctx: Any, n: int) -> list:
    """The coordinator's rule (game 5, 19 Dec 2026: three Kinnan Tithe taxes declined by the generic 'decline costs
    that hurt us', a Treasure paid for the human Sisay's win search): an opposing draw tax is paid from untapped
    sources when what is left still covers the mana our planned plays need this turn cycle (tax_need), on any turn and
    for every deck. Otherwise declined, with the reason. Without the card model it is paid with mana that nothing of ours can use
    (optional_pay.idle), and otherwise the advisers decide."""
    s = getattr(getattr(ctx, "csi", None), "state", None)
    top = (getattr(ctx.view, "stack", None) or [{}])[-1]
    who = top.get("source_card") or top.get("name") or "the trigger"
    if COUNTER_TAX.search(_stack_text(ctx, top)):
        # 'counter target spell unless its controller pays {N}' aimed at our spell (tr-r08 ia 6068 RogThras1 rows
        # 118-124: Flusterstorm's {1} on our Green Sun's Zenith declined by the generic 'decline costs that hurt us'
        # with Chrome Mox and Mox Amber untapped): the spell is already paid for, so the tax is paid whenever our
        # untapped sources cover it. Counted from the untapped sources, not the floating pool.
        from . import optional_pay
        firm = ctx.memory.__dict__.get("csi_uncounterable") or (None, "")
        if firm[0] == ctx.view.turn and {str(t.get("name") if isinstance(t, dict) else t) for t in top.get("targets") or []} == {firm[1]}:
            # Cavern of Souls paid for it: the mana is for the rest of the win (tr-r21 ia-fresh-04 s3, replayed from row 70: Daze's {1} was Tainted Pact's)
            return [spec.rec({"choice": "no"}, 1000.0, f"tax: {who}'s {{{n}}} is not paid: {firm[1]} cannot be countered", csi_level=1)]
        avail = int(s.mana_total) if s is not None else optional_pay.untapped_total(ctx)
        if avail >= n:
            return [spec.rec({"choice": "yes"}, 1000.0, f"tax: pay {who}'s {{{n}}} (counter unless paid) from "
                             f"untapped sources ({avail}): our spell resolves", csi_level=3)]
        return [spec.rec({"choice": "no"}, 1000.0, f"tax: {who}'s {{{n}}} (counter unless paid) cannot be paid: "
                         f"{avail} untapped", csi_level=3)]
    if s is None:
        # the advisers take the question for one of the spell under the tax: Chrome Mox's "yes" to its imprint and Mox Diamond's to its
        # discard paid Mystic Remora's {4} with the only land (20 of 1424 recorded taxes); as for any other spell, it is declined
        ours = next((it for it in reversed(ctx.view.stack[:-1]) if isinstance(it, dict) and (it.get("controller") or it.get("owner")) == ctx.view.me.name), {})
        if OWN_QUESTION.search(_stack_text(ctx, {"name": ours.get("name")})):
            return [spec.rec({"choice": "no"}, 1000.0, f"tax: {who}'s {{{n}}} is not {ours.get('name')}'s own question", csi_level=3)]
        if ctx.p("csi_goldfish", 0):
            return []
        from . import optional_pay
        try:
            ok, why = optional_pay.idle(ctx, n)
        except Exception as e:  # noqa: BLE001 - the advisers decline, as before
            ctx.memory.unsupported[f"optional_pay_error:{type(e).__name__}"] += 1
            return []
        return [spec.rec({"choice": "yes" if ok else "no"}, 1000.0, f"tax: {'pay' if ok else 'not paid:'} {who}'s {{{n}}}: {why}", csi_level=3)]
    from .model import HAND_GUIDES, card_types
    avail = int(s.mana_total)
    if parts.on("sources"):                          # a card of our hand that is one mana (a spirit guide) is worth more than their Treasure
        avail -= sum(x.amount for x in s.sources if x.name in HAND_GUIDES and x.name in s.hand)
    cat = getattr(ctx, "catalogue", None)
    drop = bool(getattr(ctx.view, "my_turn", False)) and s.land_drop and any(
        "Land" in card_types(h, cat) and not ((cat.get(h) if cat is not None else None) or {}).get("enters_tapped")
        for h in s.hand)
    avail_turn = avail + (1 if drop else 0)          # our land drop this turn adds to what the plays can use
    need, why = tax_need(ctx, s, avail_turn)
    log = ctx.memory.__dict__.setdefault("csi_tax_log", {"turn": None, "paid": 0, "declined": 0})
    if log.get("turn") != getattr(ctx.view, "turn", None):
        log.update(turn=getattr(ctx.view, "turn", None), paid=0, declined=0)
    if avail >= n and avail_turn - n >= need:
        log["paid"] += 1
        return [spec.rec({"choice": "yes"}, 1000.0, f"tax: pay {who}'s {{{n}}} from untapped sources ({avail} now, "
                         f"{avail_turn} this turn; {need} kept for {why}): the opponent gets no Treasure or card",
                         csi_level=3)]
    log["declined"] += 1
    return [spec.rec({"choice": "no"}, 1000.0, f"tax: {who} {{{n}}} not paid: {avail} untapped ({avail_turn} with "
                     f"the land drop) and {need} needed for {why}", csi_level=3)]


def tax_per_draw(ctx: Any) -> int:
    """Mana a draw of ours costs in opposing draw taxes we pay: {2} per opposing Smothering Tithe."""
    return sum(2 for o in getattr(ctx.view, "opponents", []) or [] if getattr(o, "alive", True)
               for p in getattr(o, "battlefield", []) or [] if getattr(p, "name", "") == "Smothering Tithe")
