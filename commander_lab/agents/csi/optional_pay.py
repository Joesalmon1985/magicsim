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

import re
from collections import Counter
from itertools import combinations
from typing import Any

from ..generalist.core import choice_key
from . import sisay_dev as sd

VAULT_ASK = "pay {4} to untap mana vault"
CHECK_CAP = 4000          # covering sets examined at most; past it only the total is compared


def _sources(ctx: Any) -> tuple[list, list[list]]:
    """(pool units, one unit list per untapped usable source), as sisay_dev.units_now counts them."""
    pool_units, out, _names_ = _sources_named(ctx)
    return pool_units, out


def _sources_named(ctx: Any) -> tuple[list, list[list], list[str]]:
    """(pool units, one unit list per untapped usable source, their names): the shared source model (csi/resources.py,
    M1), Relic of Legends' legends included, Kinnan's one extra a tap."""
    from . import resources
    groups = resources.group_units(resources.read(ctx, relic=True, fetch=True))
    return resources.pool_units(resources.floating(ctx)), [u for _n, u in groups], [n for n, _u in groups]


def untapped_total(ctx: Any) -> int:
    """Mana our untapped sources and the floating pool make now (no card model needed)."""
    pool_units, srcs = _sources(ctx)
    return len(pool_units) + sum(len(s) for s in srcs)


def _pay_all(units: tuple, plays: list[tuple[str, list, int]]) -> str | None:
    """None when every play pays in turn from ``units``; else the first play that does not."""
    from .resources import pay_units
    left = tuple(units)
    for name, pips, generic in plays:
        nxt = pay_units(left, pips, generic)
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


def check(ctx: Any, n: int, refund: list | None = None, plays_all: list | None = None, soon: tuple = (), whole: bool = False) -> tuple[bool, str]:
    """(True, why) when paying {n} now, whichever sources the engine taps, leaves every planned play that fits now
    payable (``refund``: units the payment gives back); (False, why) naming the play it can cost. ``plays_all``: these
    instead of the planned plays; ``soon``: units still to come before they are paid (our land drop); ``whole``: a win or set-up
    under way, where a play that does not fit yet waits for mana that is still coming, and nothing is spare."""
    from . import held_mana
    pool_units, srcs, src_names = _sources_named(ctx)
    avail = len(pool_units) + sum(len(x) for x in srcs)
    bound = held_mana.bound(ctx)                    # floating mana that pays for some things only (Shang-Chi's) pays no {n}
    if avail - sum(bound.values()) < n:
        return False, f"{avail - sum(bound.values())} untapped or floating free for it, {n} asked"
    plays_all = _plays(ctx, avail) if plays_all is None else plays_all
    units = tuple(pool_units) + tuple(u for x in srcs for u in x) + tuple(soon)
    plays, left = [], units
    from .resources import pay_units
    for name, pips, generic in plays_all:           # the plays that fit now, packed in order
        nxt = pay_units(left, pips, generic)
        if nxt is not None:
            plays.append((name, pips, generic))
            left = nxt
        elif whole:
            return False, f"{name} is still to be paid, and what we have does not cover it"
    if not plays:
        return True, "nothing planned this turn"
    names = " and ".join(p[0] for p in plays)
    back = [*(refund or []), *soon]
    # the engine takes the floating mana, whole sources, or some of each (tax_ways.py): every way has to leave the plays payable
    checked = 0
    pays = list(pool_units)
    for c in bound.elements():
        pays.remove(frozenset(c))
    for part in _floats(pays, n):
        rest, after_pool = n - len(part), list(pool_units)
        for u in part:
            after_pool.remove(u)
        for size in range(min(len(srcs), rest) + 1):    # each source makes one or more: no more of them are needed
            for combo in combinations(range(len(srcs)), size):
                tot = sum(len(srcs[i]) for i in combo)
                if tot < rest or any(tot - len(srcs[i]) >= rest for i in combo):
                    continue                         # not enough, or not minimal: the engine stops tapping once paid
                checked += 1
                if checked > CHECK_CAP:
                    spare = avail - n + len(back) - sum(len(p[1]) + p[2] for p in plays)
                    return spare >= 0, f"too many tap choices to check; {spare} spare after {names}"
                # a source tapped for more than the payment leaves the excess floating (wasted at upkeep)
                remain = tuple(after_pool) + tuple(u for i, x in enumerate(srcs) if i not in combo for u in x)
                bad = _pay_all(remain + tuple(back), plays)
                if bad is not None:
                    tapped = ", ".join(src_names[i] for i in combo)
                    return False, f"paying {{{n}}} can {f'tap {tapped}' if tapped else 'take the floating mana'}, and then {bad} cannot be paid"
    return True, f"{names} still payable whichever sources pay {{{n}}}"


def _floats(pool: list, n: int) -> list[tuple]:
    """Every different part of the floating mana that a payment of {n} may take."""
    kinds = [(u, min(n, k)) for u, k in Counter(pool).items()]
    out = [()]
    for u, k in kinds:
        out = [part + (u,) * i for part in out for i in range(k + 1) if len(part) + i <= n]
    return out


LIFE_FLOOR = 10            # a source that costs life pays no tax below this


def _spell_brings(ctx: Any) -> tuple:
    """The mana an artifact of ours on the stack makes as soon as it lies there, each unit counted as any colour (tr-r18 ia-fresh-03 row 88:
    Relic of Legends under the tax, and with it Mount Doom paid for Sisay in the same turn)."""
    from . import payment
    from .specialist import _ours_item
    n = 0
    for it in ctx.view.stack or []:
        if not _ours_item(ctx, it) or it.get("ability_text"):
            continue
        name = str(it.get("name") or "")
        n += max((s.amount for s in payment.its_own_mana(ctx, name)), default=0)
        if any(re.search(r"tap an untapped legendary creature you control: add", str(r), re.I) for r in payment._card(ctx, name).get("rules") or []):
            n += sum(p.is_creature and not p.tapped and "Legendary" in ((p.card or {}).get("supertypes") or []) for p in ctx.view.me.battlefield)
    return (frozenset("WUBRG"),) * n


def _card_comes(ctx: Any) -> str:
    """Our spell or ability on the stack that puts a card into our hand: what it will cost is not known yet (tr-r19 ia-fresh-07 row 137:
    a tax under our own Demonic Tutor)."""
    from . import payment
    from .specialist import _ours_item
    for it in ctx.view.stack or []:
        name = str(it.get("name") or "")
        card = payment._card(ctx, name)
        # a permanent brings what it does as it enters: Tymna's cards and Kraum's come later, or not (tr-r22 ia-seen-07 s0 row 122)
        spell = {"Instant", "Sorcery"} & set(card.get("types") or [])
        text = str(it.get("ability_text") or "") or " ".join(str(r) for r in card.get("rules") or [] if spell or re.search(r"\bwhen\b[^.,]*\benters\b", str(r), re.I))
        if _ours_item(ctx, it) and re.search(r"into your hand|\bdraws? (a|two|three|four|five|six|seven|x|that many|cards)\b", text, re.I):
            return name
    return ""


def stays_tapped(ctx: Any) -> str:
    """The untapped source of ours that does not untap in our untap step, and that the engine may tap for a tax: its mana is gone for the next turn
    as well (tr-r22 ia-seen-08 s1 row 46: Grim Monolith for Rhystic Study's {1}, and the turn after it paid for Imposter Mech)."""
    from . import resources
    from .kinnan_dev import stays
    kept = {str(p.id): p.name for p in ctx.view.me.battlefield if stays(p.rules or ())}
    return next((kept[s.key] for s in resources.read(ctx) if s.key in kept), "") if kept else ""


def idle(ctx: Any, n: int) -> tuple[bool, str]:
    """(True, why) when {n} can be paid and nothing of ours has another use for that mana before our next turn: every planned play, and each
    held card, commander and ability of ours that is payable now, stays payable whichever sources the engine taps (tr-r18
    ia-fresh-03: Rhystic Study's {1} was declined with {G} floating that could cast nothing, and the opponent drew)."""
    from . import held_mana, payment, resources
    v = ctx.view
    short = n - len(resources.pool_units(held_mana.free(ctx)))
    have = [s for s in resources.read(ctx) if not s.cost.total and s.spend not in ("other", "creature_ability") and s.crew is None]
    if sum(len(u) for _n, u in resources.group_units(have)) < short:
        return False, "our untapped sources do not cover it"
    tokens = {str(p.id) for p in v.me.battlefield if p.is_token}
    if any(s.sac and (n > 1 or s.key not in tokens) for s in have):     # a Treasure for their one card is an even trade; it goes with enough
        # floating too (tr-r22 ia-fresh-18 rows 468 to 781: fourteen Treasures)
        return False, "the engine could sacrifice a source for it"
    if name := stays_tapped(ctx):
        return False, f"the engine could tap {name}, which does not untap"
    if v.me.life - sum(s.life for s in have) < LIFE_FLOOR and any(s.life for s in have):
        return False, f"it could cost life at {v.me.life}"
    soon = ()
    if v.my_turn and not v.land_drops_used and any("Land" in (payment._card(ctx, h.name).get("types") or []) for h in v.hand):
        soon = (frozenset("WUBRG"),)
    if found := _card_comes(ctx):       # on their turn too: our search for an answer needs what pays for it (F-022, tr-r24 ia-seen-05 s1 row 107)
        return False, f"the card {found} brings may need it"
    if v.my_turn:
        soon += _spell_brings(ctx)
    ok, why = check(ctx, n, soon=soon)
    if not ok:
        return ok, why
    needs = [(str(card.get("name")), cost) for card, cost in payment.wanted(ctx, "")]
    for p in v.me.battlefield:
        for r in p.rules or []:
            price = str(r).split(":", 1)[0] if ":" in str(r) and "add {" not in str(r).lower() else ""
            # a use from the hand or the graveyard (Otawara's channel) is not this permanent's, nor one that taps it again
            k = "" if re.search(r"discard this card|exile this card", price, re.I) or p.tapped and "{T}" in price else payment.symbols(str(r)) if price else ""
            if k:
                needs.append((f"{p.name}'s ability", k))
    for name, cost in needs:
        pips, generic = sd.parse_cost(cost)
        ok, why = check(ctx, n, plays_all=[(name, pips, generic)], soon=soon)
        if not ok:
            return ok, why
    return True, "nothing of ours can use that mana"


def vault_answer(spec: Any, ctx: Any) -> list:
    """'Pay {4} to untap Mana Vault?' in our upkeep: declined when the {4} can cost a planned play this turn (the
    untapped Vault's {C}{C}{C} counted back); otherwise no answer (the existing rules decide)."""
    if getattr(ctx, "kind", "") != "ask" or not (ctx.req.message or "").lower().startswith(VAULT_ASK):
        return []
    if "icon_good" in (ctx.req.message or "").lower():
        return []                                   # already untapped: the existing answer declines
    if not getattr(ctx.view, "my_turn", False):
        return []
    from .resources import restricted
    vaults = [p for p in ctx.view.me.battlefield if p.name == "Mana Vault"]
    if vaults and all(restricted(p) for p in vaults):       # F-242, tr-r22 ia-fresh-02 row 277: every land tapped for a Vault that Collector Ouphe silences
        return [spec.rec({"choice": "no"}, 1000.0, "optional payment: leave Mana Vault tapped: its ability cannot be activated", csi_level=1)]
    if getattr(ctx, "csi_model_enabled", True) and getattr(ctx, "csi", None) is not None:
        # a deck with the card model (Blue Farm, Kinnan): its valuation of the untapped Vault decides
        # (specialist._vault_untap, bench b1 adn-l1); this rule replaces the reference's '9 mana or more' for the
        # decks without it. On the tr-r08 records it would also have declined three Blue Farm untaps the valuation
        # took (0ba7 row 158, bbf3 row 240, d618 row 121); not shown to be mistakes, so not changed
        return []
    back = [sd.COLOURLESS] * (4 if sd._kinnan(ctx) else 3)     # Kinnan: one more {C} for the tap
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
GIVEN_MEM = "csi_transmute_given"


def _transmute_on_stack(ctx: Any) -> bool:
    me = getattr(ctx.view.me, "name", None)
    return any(isinstance(o, dict) and o.get("name") == TRANSMUTE and (o.get("controller") or o.get("owner")) == me
               for o in getattr(ctx.view, "stack", None) or [])


def note_pick(ctx: Any, action: dict) -> None:
    """Remember the artifacts picked while our Transmute Artifact resolves: the one given up, and the card found (its {X} is the mana value difference)."""
    if not _transmute_on_stack(ctx):
        return
    where = GIVEN_MEM if "to sacrifice" in (ctx.req.message or "").lower() else PICK_MEM
    ch = next((c for c in ctx.choices if str(c.get("id", c.get("index"))) == str(action.get("choice"))), None)
    if ch is not None and ch.get("name"):
        ctx.memory.__dict__[where] = {"turn": ctx.view.turn, "name": str(ch.get("name"))}


def _mv(ctx: Any, name: str) -> int | None:
    e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    return int(e["mana_value"]) if "mana_value" in e else None


def _given(ctx: Any) -> int:
    """The mana value of what our search gave up: as noted at its prompt, else the last artifact listed in our graveyard (the engine lists it by name, not by age)."""
    was = ctx.memory.__dict__.get(GIVEN_MEM) or {}
    if was.get("turn") == ctx.view.turn:
        return _mv(ctx, was["name"]) or 0
    for g in reversed([g for g in getattr(ctx.view.me, "graveyard", []) or []]):
        name = getattr(g, "name", None) or (g.get("name") if isinstance(g, dict) else str(g))
        e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
        if "Artifact" in (e.get("types") or []) and name != TRANSMUTE:
            return _mv(ctx, name) or 0
    return 0


def unpaid_finds(spec: Any, ctx: Any) -> list:
    """A card whose difference we cannot pay goes to the graveyard as it is found, so the search does not take it, whoever names it: the nearest
    missing piece, a plan of an earlier decision, a general adviser (tr-r24 ia-fresh-03 s1 row 102: Basalt Monolith with every source tapped)."""
    if ctx.kind != "target" or not ctx.choices or not _transmute_on_stack(ctx) or not (ctx.req.message or "").lower().startswith("select an artifact card"):
        return []
    most = _given(ctx) + untapped_total(ctx)
    short = [c for c in ctx.choices if (_mv(ctx, str(c.get("name"))) or 0) > most]
    if len(short) == len(ctx.choices):
        return []                               # nothing can stay: which one goes to the graveyard is another question
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} would go to the graveyard: its difference is more than the "
                     f"{most} we can pay for", csi_level=2) for c in short]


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
    if got is None:
        return []
    x = max(0, got - _given(ctx))
    avail = untapped_total(ctx)
    if avail >= x:
        return [spec.rec({"choice": "yes"}, 300.0, f"Transmute Artifact: pay X={x} for {pick['name']} ({avail} "
                         f"untapped or floating)", csi_level=3)]
    return [spec.rec({"choice": "no"}, 300.0, f"Transmute Artifact: X={x} for {pick['name']} but only {avail} "
                     f"untapped or floating", csi_level=3)]
