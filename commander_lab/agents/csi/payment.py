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
from itertools import combinations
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


def _card(ctx: Any, name: str) -> dict:
    cat = getattr(ctx, "catalogue", None)
    return (cat.get(name) if cat is not None else None) or {}


def pays_for(line: str, rules: list[str], card: dict) -> bool:
    """Whether the mana of this ability may be spent on casting ``card``: its own words ("Spend this mana only to cast a creature
    spell of the chosen type ...") against the card's types. Words we cannot read pay nothing."""
    m = re.search(r"spend this mana only to (.*)", line.replace("\n", " "), re.I)
    if not m:
        return True
    kinds = {str(t).lower() for k in ("types", "subtypes", "supertypes") for t in card.get(k) or []}
    chosen = next((str(r).split(":", 1)[1].strip().lower() for r in rules if str(r).lower().startswith("chosen type:")), "")
    for what, typed in re.findall(r"\bcast (?:an? )?([a-z ]*?)spells?\b( of the chosen type)?", m[1], re.I):
        if typed and (not chosen or chosen not in kinds and not any("changeling" in str(r).lower() for r in card.get("rules") or [])):
            continue
        words = [w for w in what.lower().split() if w not in ("or", "and")]
        if any(w[3:] not in kinds if w.startswith("non") else w in kinds for w in words):
            return True
    return False


def legal_sources(ctx: Any, card: dict, sources: list | None = None) -> list:
    """Our sources as they pay for casting ``card``: restricted mana that may be spent on it is mana like any other, the rest is left
    out (resources.read has the colours each makes now: Mox Amber those of our legends)."""
    from dataclasses import replace
    from . import resources
    perms = {str(p.id): p for p in ctx.view.me.battlefield}
    out = []
    for s in sources if sources is not None else resources.read(ctx, hand=True):
        if s.spend and s.id in perms:
            p = perms[s.id]
            rules = [str(x) for x in list(p.rules or []) or list((p.card or {}).get("rules") or [])]
            lines = resources.mana_lines(rules)
            if s.index >= len(lines) or not pays_for(lines[s.index], rules, card):
                continue
            s = replace(s, spend="")
        out.append(s)
    return out


def loop_held(ctx: Any, pool: Any) -> Any:
    """The part of the pool that an engine's own plan keeps as mana for creatures' abilities (win_loops.Pool)."""
    from collections import Counter
    from . import win_loops
    where, items = getattr(getattr(ctx, "memory", None), "__dict__", {}).get("csi_pool_items") or (None, None)
    v = ctx.view
    return win_loops.track(items, pool).held if items is not None and where == (v.turn, v.step, v.me.name) else Counter()


def spell_pool(ctx: Any, card: dict | None = None) -> Any:
    """The floating mana that pays for a spell (``card``): all of it but what is known to be for something else (win_loops.Pool, held_mana.py)."""
    from . import held_mana, resources
    pool = resources.floating(ctx)
    return pool - (loop_held(ctx, pool) | held_mana.barred(ctx, card, spell=True))


def spell_sent(ctx: Any, action: dict[str, Any]) -> tuple[str, str] | None:
    """(name, mana cost) when ``action`` casts a card from hand or our commander, its tax counted."""
    from ..generalist.core import choice_key
    c = next((c for c in getattr(ctx, "choices", None) or [] if choice_key(c) == str(action.get("choice", ""))), None)
    if c is None:
        return None
    name = str(c.get("name") or "")
    if c.get("action") == "cast":
        return name, str(c.get("mana_cost") or "")
    if c.get("action") in ("activate", "commander") and any(str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or []):
        from .specialist import _commander_cost
        return name, _commander_cost(ctx, name)
    return None


BACK = re.compile(r"(flashback|escape)\b\W*?(?:&mdash;)?\W*?((?:\{[^{}]+\})+)", re.I)       # "Flashback {2}{R}", as the engine names the ability


FOR_LIFE = re.compile(r"\{([WUBRG])/P\}", re.I)


def asked_of_mana(ctx: Any, cost: str) -> str:
    """``cost`` as our mana is asked for it. The engine puts "Pay 2 life instead of {B}?" for each Phyrexian symbol before any source is tapped, so what
    those answers leave is a cost like any other: the {1} of Dismember took Starting Town, any colour, beside Boseiju, and Swan Song was not castable any
    more (F-074, the owner's game 142445, Sisay row 96). The answers are those of generalist._ask, card_use.pays_mana and intent._symbol; another
    answer than this one leaves a plan too short or too long, and the bridge pays or drops the rest."""
    if not FOR_LIFE.search(cost):
        return cost
    from . import card_use, resources
    from .win_search import read_hate
    mana, life = FOR_LIFE.sub(r"{\1}", cost), int(ctx.view.me.life or 0)
    if card_use.coloured(cost) and read_hate(ctx.view).free_off:
        return mana
    if life - 2 < ctx.p("life_payment_floor", 10) and (life <= 2 or resources.pay(mana, resources.read(ctx, hand=True), resources.floating(ctx)) is not None):
        return mana
    return FOR_LIFE.sub("", cost)


def request(ctx: Any, action: dict[str, Any]) -> Any:
    """What ``action`` asks our mana for (ledger.Request): a spell, our commander, a card from the graveyard, an ability; None where it asks for none."""
    from . import extra_cost, ledger, unpayable
    from ..generalist.core import choice_key
    mem = ctx.memory.__dict__
    chosen = str(action.get("choice", ""))
    plan = action.get("mana_plan")
    booked = ((mem.get("csi_payment") or (0, {}))[1] or {}).get(chosen)
    # only a win of this turn keeps the payment its search wrote, whatever else is held. The one a planner has noted for its next step (Tymna for
    # progress) is a payment like any other: what is to stay payable is read against it (F-152, tr-r23 ia-seen-10 s3 row 34)
    line = "win" if plan and plan == mem.get("csi_ordered_plan") or (booked or not ctx.p("csi_goldfish", 0)) and wins_now(ctx) else \
        "line" if plan or getattr(mem.get("csi_win"), "turn", None) == ctx.view.turn else ""
    act = activated(ctx, action)
    if act is not None:
        text = next(str(t) for t in act[0]["playable_abilities"])
        return ledger.Request(act[2].name, symbols(text), "ability", payer=str(act[2].id), text=text, line=line)
    c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
    sent = spell_sent(ctx, action)
    if sent is None or not sent[1]:
        back = [m for t in (c or {}).get("playable_abilities") or [] if (m := BACK.match(str(t).strip()))]
        if len(back) != 1 or not (more := parse_cost(back[0][2])).total or more.x:
            return None
        name = str(c.get("name") or "")
        tax = unpayable.tax(ctx, _card(ctx, name))
        return ledger.Request(name, back[0][2] + "{%d}" % tax * bool(tax), back[0][1].lower(), line=line)
    name, cost = sent
    undone = (mem.get("csi_rolled_back") or {}).get(name) or {}
    tries = tuple(b for t in undone["at"].values() for b in t) if undone.get("turn") == ctx.view.turn and "{X}" not in cost.upper() else ()
    kicker, cost = extra_cost.needed(ctx, name, cost), asked_of_mana(ctx, cost)
    tax = unpayable.tax(ctx, _card(ctx, name)) if parse_cost(cost).total and "{X}" not in cost.upper() else 0       # Damping Sphere's {1} (F-011, tr-r24 ia-seen-15 s3 row 268)
    return ledger.Request(name, cost + kicker + "{%d}" % tax * bool(tax), tax=tax, mode="kicked" if kicker else "cast" if c.get("action") == "cast" else "commander", line=line,
                          serves=() if line else ledger.serves(ctx, name), undone=tries)


def askers(ctx: Any, plan: str | None) -> list[str]:
    """The permanents of ``plan`` that may ask for a colour, in its order."""
    from . import resources
    have = {s.entry: s for s in resources.read(ctx, hand=True)}
    return [have[e].id for e in (plan or "").split(",") if e in have and have[e].prompt]


def next_colour(ctx: Any, mem: dict[str, Any]) -> str:
    """The planned colour of the source that asks now, taken off ``mem["colours"]``. The engine asks nothing of a source only one of
    whose colours is still owed: Chrome Mox (blue or white) paid {U} unasked, Starting Town was given the Mox's blue, no black was
    left for {W}{U}{B}{R}{G} and Sisay's search was undone (tr-r15 ia-fresh-02 rows 80 and 84). ``mem["askers"]``: whose colours they
    are; one whose follower is tapped too, or gone, has been paid with."""
    colours, who = mem["colours"], mem.get("askers") or []
    if len(who) == len(colours):
        up = {str(p.id) for p in ctx.view.me.battlefield if not p.tapped}
        while len(who) > 1 and who[1] not in up:
            del who[0], colours[0]
        del who[0]
    return colours.pop(0)


def _written(ctx: Any, p: Any, cost: Any = None) -> str | None:
    """The payment as a plan. The engine puts a source's mana wherever something is still owed, and takes a painless {C} ability of
    the same source while generic is: pool words, then what makes one colour, then what asks for one, such a source last."""
    from . import resources
    plan = resources.plan_of(p)
    if not plan or getattr(p, "order", None):
        return filters_last(ctx, plan, cost)
    lands: dict[str, list] = {}
    for s in resources.read(ctx, hand=True):
        lands.setdefault(s.id, []).append(s)
    taps = {s.entry: s for s, _c in p.taps}

    def rank(e: str) -> tuple:
        s = taps.get(e)
        if s is None:
            return (0,)
        twin = s.life and any(o is not s and not o.life and o.colours <= {"C"} for o in lands.get(s.id, []))
        return (4 if twin else 3 if s.sac else 2 if s.prompt else 1,)
    return ",".join(sorted(plan.split(","), key=rank))


def filters_last(ctx: Any, plan: str | None, cost: Any = None) -> str | None:
    """``plan`` with a land's ability that costs mana, and what feeds it, after everything else where the land has a plain ability too: while
    generic mana is owed the engine takes the plain one, whatever the plan names (Talon Gates of Madara for the {U} of {1}{U} or {6}{U}{U}:
    F-177 and F-011, tr-r21 ia-seen-01 s0 row 124, ia-fresh-04 s2 row 149). A cost without generic mana (``cost``) leaves the plan as it is. What
    makes more than the filter asks pays the generic mana first, where a single mana feeds the filter as well (Sol Ring under Kinnan)."""
    from . import resources
    k = resources.parse(cost) if isinstance(cost, str) else cost
    if k is not None and not k.generic:
        return plan
    entries = [e for e in (plan or "").split(",") if e]
    have = resources.read(ctx, hand=True, relic=True)
    by = {s.entry: s for s in have}
    plain = {s.id for s in have if not s.cost.total}
    first, last, i = [], [], 0
    while i < len(entries):
        s = by.get(entries[i])
        if s is None or not s.cost.total or s.id not in plain:
            first.append(entries[i])
            i += 1
            continue
        chain, owed, i = [entries[i]], s.cost.total, i + 1
        while owed > 0 and i < len(entries):
            f = by.get(entries[i])
            owed += (f.cost.total - f.amount) if f is not None else -1
            chain.append(entries[i])
            i += 1
        last += chain
    if k is not None and len(last) == 2 and last[0] in by and last[1] in by:
        gate, feed = by[last[0]], by[last[1]]
        if feed.amount + feed.extra > gate.cost.total:
            for e in first:
                f = by.get(e)
                rest = [x if x != e else last[1] for x in first]
                if f is None or f.cost.total or f.amount != gate.cost.total or f.extra or f.life:
                    continue
                units = resources.plan_units(",".join(rest), have)
                units = units and units + [frozenset().union(*s.units) for x in rest if (s := by.get(x)) is not None and s.extra and s.units] + list(gate.units)
                if units and resources.pay_units(units, k.pips, k.generic) is not None:
                    return ",".join(rest + [last[0], e])
    return ",".join(first + last) if last else plan


def _pay(ctx: Any, cost: Any, sources: list, pool: Any) -> Any:
    """The exact payment, from what untaps next turn when that is enough (Mana Vault is not tapped for one mana)."""
    from . import resources
    once = {str(p.id) for p in ctx.view.me.battlefield if any("doesn't untap during your untap step" in str(r).lower() for r in p.rules or [])}
    rest = [s for s in sources if s.id not in once]
    return (resources.pay(cost, rest, pool) if len(rest) < len(sources) else None) or resources.pay(cost, sources, pool)


def _plainly(sources: list, pool: Any) -> int:
    """The mana the sources make that ask for none themselves, and the pool's."""
    most: dict[str, int] = {}
    for s in sources:
        if not s.cost.total and s.crew is None:
            most[s.id] = max(most.get(s.id, 0), s.amount)
    return sum(most.values()) + sum(pool.values())


def cast_plan(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` for a spell, replaced when it cannot pay it: it taps mana that is not for this spell (Shang-Chi's, tr-r11 fresh-12;
    Cavern of Souls' for a sorcery, tr-r13 gf-fresh-04), or as many units as the cost has and not its colours (Mox Amber read as
    any colour, Starting Town's {C} ability for {U}: tr-r13 ia-fresh-05, one spell undone eight times). Without a plan, one is made while a
    source stands untapped whose mana is not for this spell, or the cost names a colour and more: the engine's own payment takes the sources as
    they come (Starting Town for the {2} of {2}{W} beside Mana Vault; Chrome Mox, blue, and Tundra before Fellwar Stone for the {B} of
    Vampiric Tutor: tr-r15b ia-fresh-04). None when nothing pays it exactly."""
    from . import resources
    sent = spell_sent(ctx, action)
    if sent is None or not sent[1]:
        return plan
    name, cost = sent
    c = parse_cost(cost)
    if c.x and copies_by_mana(ctx, name):
        got = clone_payment(ctx, name, cost)
        if got is not None:
            ctx.memory.__dict__["csi_clone_x"] = (ctx.view.turn, name, got[0], got[2])
            return got[1]
        return plan
    if c.x and not ctx.view.my_turn and not c.phyrexian:
        # a spell with X at instant speed: on our own turn the decks' planners choose its X, and here a plan for X = 0 went out with whatever
        # X the mana seemed to allow (tr-r21 ia-fresh-04 s2 rows 149-158: Wan Shi Tong with Talon Gates named alone, undone twice)
        most = most_x(ctx, name, cost)
        if most is not None:
            ctx.memory.__dict__["csi_clone_x"] = (ctx.view.turn, name, most[0], "no more")
            return most[1]
    if c.x or c.phyrexian or not c.total:
        return plan
    have = resources.read(ctx, exclude=[name], hand=True)
    legal = legal_sources(ctx, _card(ctx, name), have)
    barred = {s.entry for s in have} - {s.entry for s in legal}
    pool = spell_pool(ctx)
    wrong = False
    if plan:
        entries = [e for e in plan.split(",") if e]
        named = [s for s in have if s.entry in entries or s.id in entries]
        wrong = any(e in barred or all(s.entry in barred for s in have if s.id == e) and any(s.id == e for s in have) for e in entries)
        if not wrong:
            units = resources.plan_units(plan, legal)
            if any(s.cost.total for s in named) and not any(s.crew is not None for s in named):
                # the bridge pays what a plan leaves, but it feeds no filter: Talon Gates of Madara named alone for {1}{R} (F-177:
                # tr-r20 ia-fresh-04 s3 row 111)
                feeds, fed = {s.id: s.cost.total for s in named if s.cost.total}, sum(e.isupper() for e in entries)
                fed += sum({s.id: s.amount for s in named if s.id not in feeds}.values())
                if (fed < sum(feeds.values()) or filters_last(ctx, plan, cost) != plan or fed + sum(s.amount - s.cost.total for s in named if s.cost.total) < c.total) and \
                        (p := _pay(ctx, cost, legal, pool)) is not None:
                    return _written(ctx, p, cost) or plan
                return plan
            if units is None or any(s.cost.total or s.crew is not None for s in named):
                return plan
            # what Kinnan adds to a tap is of a colour the tap made
            units = units + [frozenset().union(*s.units) for s in {s.id: s for s in named if s.extra and s.units}.values()]
            if not any(e.isupper() for e in entries):
                units = units + resources.pool_units(pool)
            k = resources.parse(cost)
            if len(units) < k.total and _plainly(legal, pool) >= k.total or resources.pay_units(units, k.pips, k.generic) is not None:
                return plan                             # the bridge pays what a short plan leaves, but it feeds no filter: Simic Signet
                #                                         was needed for Kinnan's {6}{G}{U}, four casts undone (tr-r16 ia-seen-05 row 319)
    elif not barred and (not c.pips or c.total < 2 and all(any(u & q for u in s.units) for s in legal for q in resources.parse(cost).pips)):
        return None                                     # one mana, and whatever the engine takes pays it
    p = _pay(ctx, cost, legal, pool)
    new = _written(ctx, p, cost) if p is not None else None
    return new or (None if wrong else plan)


def barred_mana(ctx: Any, c: dict[str, Any]) -> bool:
    """The cast the engine offers is paid only with mana that is not for it, so its payment would be undone."""
    from dataclasses import replace
    from . import resources
    from ..generalist.core import choice_key
    sent = spell_sent(ctx, {"choice": choice_key(c)})           # a commander, or a card we may play from elsewhere, is offered as an ability
    if sent is None:
        return False
    name, cost = sent
    k = parse_cost(cost)
    card = _card(ctx, name)
    text = " ".join(str(r) for r in card.get("rules") or []).lower()
    if not k.total or k.x or k.phyrexian or not card or \
            re.search(r"rather than pay|convoke|delve|improvise|affinity|without paying|costs? \{?\w+\}? less", text):
        return False
    have = resources.read(ctx, exclude=[name], hand=True, relic=True)
    legal = legal_sources(ctx, card, have)
    pool, mine = resources.floating(ctx), spell_pool(ctx, card)
    if len(legal) == len(have) and pool == mine or resources.pay(cost, legal, mine) is not None:
        return False
    return resources.pay(cost, [replace(s, spend="") for s in have], pool) is not None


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


GIVES_UP = re.compile(r"\bsacrifice an? (?:other |untapped )?creature\b", re.I)


def own_mana_first(ctx: Any, plan: str) -> str:
    """``plan`` with the ability that gives up a creature behind the creatures that pay themselves: what is given up has made its mana by then (tr-r24
    ia-fresh-19 s3 row 113: Phyrexian Tower took Rograkh, whose Paradise Mantle was the fifth mana of Ad Nauseam). A filter keeps its place."""
    perms = {str(p.id): p for p in ctx.view.me.battlefield}
    entries = plan.split(",")

    def gives_up(e: str) -> bool:
        sid, _, idx = e.partition(":")
        lines = _mana_lines(list(perms[sid].rules or [])) if sid in perms else []
        i = int(idx) if idx.isdigit() else 0
        return i < len(lines) and GIVES_UP.search(lines[i].split(":", 1)[0]) is not None
    last = [e for e in entries if gives_up(e)]
    if not last or not any((p := perms.get(e.partition(":")[0])) is not None and p.is_creature for e in entries):
        return plan
    return ",".join([*(e for e in entries if e not in last), *last])


def copies_by_mana(ctx: Any, name: str) -> bool:
    """Sisay's clone that copies what the mana spent on it reaches: its X, its payment and its copy are one choice. (RogThras's
    pilot makes that choice itself: rogthras.guard_x_spell.)"""
    from . import win_loops
    return getattr(getattr(ctx, "cedh", None), "deck", None) == "sisay" and win_loops.by_spent(_card(ctx, name))


COPY_WORTH = 5.0        # staple's Mockingbird is held below this


def clone_payment(ctx: Any, name: str, cost: str) -> tuple[int, str, str] | None:
    """(X, payment, what it copies): the creature worth most (as staple ranks them) that an exact payment reaches. The mana spent
    counts, the coloured part too: {X}{U} reaches a mana value of X + 1."""
    from . import resources
    from ..staple.categories.combo import CopyEffect
    from ..staple.state import StapleState
    s = StapleState(ctx=ctx, registry=None, book=None)
    legal, pool = legal_sources(ctx, _card(ctx, name), resources.read(ctx, exclude=[name], hand=True)), spell_pool(ctx, _card(ctx, name))
    base, met = resources.parse(cost).total, {}
    for t, worth in CopyEffect.candidates(None, s):
        if worth < COPY_WORTH:
            return None
        x = max(0, int(t.mana_value or s.mv_of(t.name)) - base)
        if x not in met:
            p = _pay(ctx, resources.parse(cost, x), legal, pool)
            met[x] = _written(ctx, p) if p is not None else None
        if met[x]:
            return x, met[x], t.name
    return None


def most_x(ctx: Any, name: str, cost: str) -> tuple[int, str] | None:
    """(the largest X an exact payment reaches, that payment)."""
    from . import resources
    legal, pool = legal_sources(ctx, _card(ctx, name), resources.read(ctx, exclude=[name], hand=True)), spell_pool(ctx, _card(ctx, name))
    for x in range(max(0, _plainly(legal, pool) + sum(s.amount for s in legal if s.cost.total) - resources.parse(cost).total), -1, -1):
        p = _pay(ctx, resources.parse(cost, x), legal, pool)
        if p is not None and (new := _written(ctx, p, resources.parse(cost, x))):
            return x, new
    return None


def clone_answer(spec: Any, ctx: Any) -> list:
    """The X its payment was made for."""
    turn, name, x, what = ctx.memory.__dict__.get("csi_clone_x") or (None, "", 0, "")
    msg = ctx.req.message or ""
    if ctx.kind != "amount" or turn != ctx.view.turn or "{X}" not in msg or f"source: {name}" not in msg:
        return []
    return [spec.rec({"amount": x}, 450.0, f"{name}: X={x}, the mana spent reaches {what}", csi_level=3)]


def ability_payment(ctx: Any, cost: str, payer: Any) -> str | None:
    """A plan for a coloured cost no plan was made for, the floating mana counted: the engine's own payment asks each source for
    whatever is owed first (tr-r13b ia-seen-04: Tundra tapped for {W} with 77 white floating, and the {R} was not there)."""
    from . import resources
    c = parse_cost(cost)
    if c.x or c.phyrexian or not c.pips or c.total < 2 or any(p.name == CAULDRON for p in ctx.view.me.battlefield):
        return None
    return resources.explicit_plan(ctx, cost, exclude=[str(payer.id)], ability=True, creature_ability=bool(getattr(payer, "is_creature", False)),
                                   with_pool=True)


HAND_WANTS = 6          # cards asked for, the first of ``wanted``


def wanted(ctx: Any, name: str, by_mana: Any = ()) -> list[tuple[dict, str]]:
    """(card, mana cost) of the spells our mana may still be needed for, ``name`` being cast now: the instants held first, the
    answers before the others, then in our main phase what else could be cast, the cheapest first. A goldfish game casts no
    answers. A spell with a free way to be cast needs nothing, but for those of ``by_mana``: their other price cannot be paid. A commander that is there
    for its colours alone is never cast, and nothing is kept for it."""
    from .decks import COLOURS_ALONE
    from .goldfish import forbidden_choice, interaction_cards
    from .specialist import _commander_cost
    v = ctx.view
    gold, main = bool(ctx.p("csi_goldfish", 0)), v.my_turn and v.is_main_phase
    out, once = [], [name]
    for n, zone in [(h.name, "") for h in v.hand] + [(n, "command") for n in v.me.commanders or [] if n not in COLOURS_ALONE]:
        if n in once and (zone or n in once[1:]):
            continue
        if n == name and not zone:
            once.append(n)                      # the copy being cast
            if sum(h.name == n for h in v.hand) < 2:
                continue
        once.append(n)
        card = _card(ctx, n)
        text = " ".join(str(r) for r in card.get("rules") or []).lower()
        cost = _commander_cost(ctx, n) if zone else str(card.get("mana_cost") or "")
        k = parse_cost(cost)
        if not k.total or k.phyrexian or "rather than pay this spell's mana cost" in text and n not in by_mana or \
                "without paying its mana cost" in text and "if you control a commander" in text and any(p.is_commander for p in v.me.battlefield):
            continue
        instant = "Instant" in (card.get("types") or []) or re.search(r"(^|[ ,])flash\b(?! ?back)", text[:40]) is not None
        if gold and (not main or forbidden_choice({"action": "cast", "name": n})) or not (instant or main):
            continue
        out.append((0 if gold else 0 if instant and n in interaction_cards() else 1 if instant else 2, k.total, n, card, cost))
    return [(card, cost) for *_o, card, cost in sorted(out, key=lambda t: t[:3])][:HAND_WANTS]


def symbols(text: str) -> str:
    """The mana symbols of an ability's cost, {X} and hybrid ones too (cost_of_text leaves those out)."""
    return "".join(x for x in re.findall(r"\{[^{}]+\}", text.split(":", 1)[0]) if x.upper() not in ("{T}", "{Q}", "{E}", "{THIS}"))


def answer_cost(ctx: Any, name: str) -> str:
    """The mana an answer in hand needs: its mana cost, or a land's channel, less {1} for each legend it counts."""
    card = _card(ctx, name)
    if card.get("mana_cost"):
        return str(card["mana_cost"])
    for r in card.get("rules") or []:
        m = re.search(r"channel\W.*?((?:\{[^{}]+\})+), discard this card", str(r).replace("&mdash;", "-"), re.I)
        if m:
            k = parse_cost(m[1])
            less = sum("Legendary" in ((p.card or {}).get("supertypes") or _card(ctx, p.name).get("supertypes") or []) for p in ctx.view.me.creatures) \
                if "less to activate for each legendary creature you control" in str(r) else 0
            pips = re.sub(r"\{\d+\}", "", m[1])
            return "{%d}" % max(0, k.generic - less) + pips
    return ""


def line_costs(ctx: Any) -> list[str] | None:
    """What the committed set-up still pays for this turn after the step it takes now, or None where that is not a row of plain casts
    and abilities (an engine's own mana, a land still to come)."""
    from .coordinator import win_plan
    plan = win_plan(ctx.memory)
    if plan is None or plan.turn != ctx.view.turn:
        return []
    steps = plan.route.steps[1:]
    if any(s.act is not None or s.kind not in ("cast", "activate", "transmute", "draw") or not s.cost for s in [plan.route.steps[0], *steps]):
        return None
    return [re.sub(r"\{X\}", "{%d}" % s.x, s.cost) for s in steps]


def wins_now(ctx: Any) -> bool:
    """A win of ours is under way or proved for this turn: its mana is its own."""
    from .coordinator import win_plan
    plan = win_plan(ctx.memory)
    base = getattr(getattr(ctx, "csi", None), "base", None)
    return plan is not None and plan.turn == ctx.view.turn and plan.word == "committed win" or \
        bool(getattr(getattr(base, "win_now", None), "won", None))


def its_own_mana(ctx: Any, name: str) -> list:
    """What the artifact being cast makes as soon as it lies there: Mana Vault's {C}{C}{C} for the {1} it costs."""
    from . import resources
    from ..generalist.view import build_perm
    card = _card(ctx, name)
    rules = [str(r) for r in card.get("rules") or []]
    if "Artifact" not in (card.get("types") or []) or "Creature" in (card.get("types") or []) or not resources.mana_lines(rules) or \
            any(re.search(r"\{this\} enters tapped", r, re.I) for r in rules):
        return []
    p = build_perm({"id": "~cast", "name": name, "tapped": False, "types": card["types"], "rules": rules}, ctx.view.me.name, ctx.catalogue, [])
    return [s for s in resources.perm_sources(ctx, p) if s.crew is None]


def keep_hand(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` for a spell or an ability, replaced when it taps what a card we hold needs and another exact payment does not.

    The answers the interaction part names (port.keeps: an opponent is near a win; none in a goldfish game) come first: a payment
    that keeps them is taken even where it strands other cards. Then, for a spell no line of ours pays for, one that keeps every card
    the old one kept and one more (tr-r14 ia-fresh-06: Voice of Victory took both red sources, and Redirect Lightning stayed in
    hand). Without a plan, one is made where the engine could tap such a source (ia-seen-06: {U} was paid with Scrubland and Volcanic
    Island, and Silence was stranded). The new payment costs no life, sacrifice or permanent that stays tapped that the old one
    did not. A line's own payment (its plan, or a committed set-up's step) changes only for a named answer, and only when the
    line loses nothing: its later steps, our other cards and the abilities in play stay as payable as they were, and the same sources
    ask for a colour. A win this turn is never touched. With {X} the plan's own X stands.

    An artifact that makes mana is counted with what it makes, and then our commander comes before the other cards: Mana Vault paid by
    Taiga and not by the one white source casts Sisay in the same turn (tr-r16 gf-fresh-05 row 10, gf-seen-02 row 14)."""
    from collections import Counter

    from . import resources
    if getattr(ctx, "memory", None) is None or ctx.kind != "priority":
        return plan
    sent, act = spell_sent(ctx, action), activated(ctx, action)
    if act is not None:
        payer = act[2]
        text = next(str(t) for t in act[0]["playable_abilities"])
        name, cost, creature = "", symbols(text), bool(getattr(payer, "is_creature", False))
    elif sent is not None and sent[1]:
        (name, cost), payer, creature = sent, None, False
    else:
        return plan
    mem, me, gold = ctx.memory.__dict__, ctx.view.me, bool(ctx.p("csi_goldfish", 0))
    if ((mem.get("csi_payment") or (0, {}))[1] or {}).get(str(action.get("choice", ""))) or not gold and wins_now(ctx):
        return plan
    if plan and plan == mem.get("csi_ordered_plan"):
        return plan
    own = bool(action.get("mana_plan")) or getattr(mem.get("csi_win"), "turn", None) == ctx.view.turn
    c = parse_cost(cost)
    if c.phyrexian or not (c.total or c.x):
        return plan
    who = getattr(mem.get("csi_spec"), "interact", None)
    named = [n for n in who.keeps(ctx) if n != name] if who is not None and not gold else []
    if not named and (own or act is not None or c.x):
        return plan
    have = [s for s in resources.read(ctx, exclude=[name] if name else (), hand=True) if s.crew is None]
    pool = spell_pool(ctx, _card(ctx, name)) if act is None else resources.floating(ctx)
    if act is None:
        legal = legal_sources(ctx, _card(ctx, name), have)
    else:
        if any("less to activate" in r and "this ability costs" not in r for p in me.battlefield for r in (str(x).lower() for x in p.rules or [])) or \
                "costs {" in text.lower() or creature and any(p.name == CAULDRON for p in me.battlefield):
            return plan
        legal = [s for s in have if s.id != str(payer.id) and (not s.spend or s.spend == "creature_ability" and creature)]
    colour = resources.WORD_COLOUR
    entries = [e for e in (plan or "").split(",") if e]
    taps = [s for s in have if s.entry in entries or s.index == 0 and s.id in entries]
    price_of = resources.parse(cost)
    if c.x:
        units = resources.plan_units(plan, legal) if plan else None
        price_of = next((k for x in range(len(units or ()) + 1) for k in (resources.parse(cost, x),) if k.total == len(units or ())), None)
        if units is None or price_of is None:
            return plan
    if plan and (len({s.id for s in taps}) != sum(e not in colour for e in entries) or
                 resources.plan_pays(plan, legal, price_of) is not True and (own or act is not None or not any(e in colour for e in entries))):
        return plan                                     # what the engine takes besides is not known
    if any(s.cost.total for s in taps) and (own or act is not None or c.x):
        return plan
    makes = its_own_mana(ctx, name) if act is None and not own and ctx.catalogue is not None else []
    have = have + makes

    # what must stay payable: (key, sources that may pay it, cost, whether the mana may float now)
    fits = []
    for n in named:
        k = answer_cost(ctx, n)
        if k and not parse_cost(k).x and not parse_cost(k).phyrexian:
            fits.append((legal_sources(ctx, _card(ctx, n), have), resources.parse(k), Counter()))
    first = answers = len(fits)
    if not (own or act is not None or c.x) or first:
        others = [(card, k) for card, k in wanted(ctx, name) if card.get("name") not in named]
        if makes:
            others.sort(key=lambda t: t[0].get("name") not in (me.commanders or []))
            first += sum(card.get("name") in (me.commanders or []) for card, _k in others)      # no other card is worth as much
        fits += [(legal_sources(ctx, card, have), resources.parse(k), pool) for card, k in others]
    if own:
        later = line_costs(ctx)
        if later is None:
            return plan
        fits += [(have, resources.parse(k), pool) for k in later]
        for p in me.battlefield:
            for r in p.rules or []:
                k = symbols(str(r)) if ":" in str(r) and not re.search(r":\s*add\b|discard this card", str(r), re.I) else ""
                if k and not parse_cost(k).x and not parse_cost(k).phyrexian and parse_cost(k).total:
                    fits.append(([s for s in have if not s.spend or s.spend == "creature_ability" and p.is_creature], resources.parse(k), pool))
    spent = {str(payer.id)} if act is not None and re.search(r"\{T\}", text.split(":", 1)[0]) else set()
    ways = [i for i, (srcs, k, float_) in enumerate(fits) if resources.pay(k, [s for s in srcs if s.id not in spent], float_) is not None]
    first, answers = sum(i < first for i in ways), sum(i < answers for i in ways)
    fits = [fits[i] for i in ways]
    if not fits or (own or act is not None or c.x) and not first:
        return plan
    once = {str(p.id) for p in me.battlefield if any("doesn't untap during your untap step" in str(r).lower() for r in p.rules or [])}

    def kept(gone: set, words: Any, since: int = 0) -> list[int]:
        """Which of these (from the one numbered ``since``) what is left still pays, one after another."""
        got: list[int] = []
        for i, (srcs, k, float_) in enumerate(fits[since:], since):
            if resources.pay(k, [s for s in srcs if s.id not in gone and s.id not in spent], (float_ - words) if float_ else None,
                             keep=[fits[j][1] for j in got]) is not None:
                got.append(i)
        return got

    def each(gone: set, words: Any) -> set[int]:
        """Which of these what is left still pays, each by itself."""
        return {i for i, (srcs, k, float_) in enumerate(fits)
                if resources.pay(k, [s for s in srcs if s.id not in gone and s.id not in spent], (float_ - words) if float_ else None) is not None}

    def price(taps: list) -> tuple:
        return sum(bool(s.life) for s in taps), sum(bool(s.sac) for s in taps), sum(s.id in once for s in taps)

    # what no named answer may spend (Shang-Chi's mana) pays first
    useless = [s.key for s in legal if first and not any(s.id == t.id for srcs, _k, _f in fits[:first] for t in srcs)]

    def pay(keep: list[int]) -> Any:
        """A payment that leaves these payable."""
        def go(srcs: list, costs: list) -> Any:
            return resources.pay(price_of, srcs, pool, keep=costs, ability=act is not None, creature_ability=creature, prefer=useless)
        if not makes or not keep:
            p = go(legal, [fits[j][1] for j in keep])
            # the payer lets the mana of this spell alone stand in for what is kept (F-074, tr-r23 ia-fresh-12 s0 row 72: Tropical Island went for Thrasios, and
            # Delighted Halfling's blue, for legendary spells, was to pay for Swan Song): then one source is spared at a time
            if p is None or not keep or act is not None or set(keep) <= set(kept({s.id for s, _c in p.taps}, Counter(colour[w] for w in p.words))):
                return p
        for out in ((), *dict.fromkeys(s.id for s in legal)):       # what is kept may need mana that this payment brings: one source is spared at a time
            p = go([s for s in legal if s.id != out], [])
            if p is not None and set(keep) <= set(kept({s.id for s, _c in p.taps}, Counter(colour[w] for w in p.words))):
                return p
        return None

    asks = [s.entry for s in taps if s.prompt]
    if own:
        legal = [s for s in legal if not s.prompt or s.entry in asks]
    if plan:
        old = {s.id for s in taps}, Counter(colour[e] for e in entries if e in colour)
        before, alone, rest = kept(*old), each(*old) if own else set(), set(kept(*old, first)) if own else set()
    else:
        p = _pay(ctx, cost, legal, pool) if act is None else pay([])
        if p is None or not p.explicit:
            return plan
        taps, before, alone, rest = [s for s, _c in p.taps], [], set(), set()
    best, held, order = None, [], [*range(first), *([] if own else [*before, *range(first, len(fits))])]
    if set(range(first)) <= set(before):                # the answers are safe: nothing is given up for another card
        held, order = list(before), list(range(len(fits)))
        if plan and (own or act is not None or c.x):
            return plan
    for i in dict.fromkeys(order):
        if i in held:
            continue
        p = pay([*held, i])
        if p is None or not p.explicit:
            continue
        dear = [a > b for a, b in zip(price([s for s, _c in p.taps]), price(taps))]
        if any(dear[1:]) or dear[0] and not answers <= i < first:       # a life for our commander a turn sooner
            continue
        now = {s.id for s, _c in p.taps}, Counter(colour[w] for w in p.words)
        got = kept(*now)
        if set(got) >= {*held, i}:
            if own and (not rest <= set(kept(*now, first)) or not alone <= each(*now) or sorted(s.entry for s, _c in p.taps if s.prompt) != sorted(asks)):
                continue
            best, held = p, got
    if best is None or plan and tuple(i in held for i in range(first)) <= tuple(i in before for i in range(first)) and not set(held) > set(before):
        return plan
    if not plan:
        # the engine takes any source it can: only where one more of ours tapped would cost a card
        mine, words = {s.id for s, _c in best.taps}, Counter(colour[w] for w in best.words)
        others = {s.id for s in legal} - mine
        if not mine or all(set(kept(mine | {o}, words)) >= set(held) for o in others):
            return plan
    return _written(ctx, best) or plan


def spare_life(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` replaced by a payment that leaves us a life, when it (or, without a plan, whatever the engine takes) could cost our
    last one: tr-r13b ia-seen-04, Blue Farm paid for Kraum with Mana Confluence at 1 life and was dead. The plan stays where no such
    payment exists: whether to cast at all is the specialist's question."""
    from . import resources
    life = getattr(ctx.view.me, "life", None) if getattr(ctx, "view", None) is not None else None
    if life is None or getattr(ctx, "memory", None) is None:
        return plan
    have = resources.read(ctx, hand=True)
    pain: dict[str, int] = {}
    for s in have:
        pain[s.id] = max(pain.get(s.id, 0), s.life)
    if sum(pain.values()) < life:
        return plan
    sent, act = spell_sent(ctx, action), activated(ctx, action)
    if act is not None:
        payer, creature = act[2], bool(getattr(act[2], "is_creature", False))
        cost = symbols(str(act[0]["playable_abilities"][0]))
        legal = [s for s in have if s.id != str(payer.id) and (not s.spend or s.spend == "creature_ability" and creature)]
        pool, any_colour = resources.floating(ctx), creature and any(p.name == CAULDRON for p in ctx.view.me.battlefield)
    elif sent is not None and sent[1]:
        (name, cost), creature, any_colour = sent, False, False
        have = [s for s in have if s.name != name]
        legal, pool = legal_sources(ctx, _card(ctx, name), have), spell_pool(ctx, _card(ctx, name))
    else:
        return plan
    k = parse_cost(cost)
    price = resources.parse(cost)
    entries = [e for e in (plan or "").split(",") if e]
    taps = [e for e in entries if e not in resources.WORD_COLOUR]
    units = resources.plan_units(plan, legal) if plan else None
    whole = units is not None and (k.x or len(units) >= price.total)
    # by the ability named; by the dearest one where the engine picks it
    lost = sum(max((s.life for s in have if s.entry == e or s.id == e), default=0) for e in taps)
    if whole and lost < life or k.phyrexian or not plan and (k.x or not price.total):
        return plan
    if k.x:
        price = next((c for x in range(len(units or ()) + 1) for c in (resources.parse(cost, x),) if c.total == len(units or ())), None)
        if price is None:
            return plan
    p = resources.pay(price, legal, pool, life=life, floor=0, ability=act is not None, creature_ability=creature, any_colour=any_colour)
    return (_written(ctx, p) if p is not None and p.explicit else None) or plan


def another_way(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan``, or another exact payment when the engine undid this spell with that one this turn (specialist.rolled_back_vetoes keeps
    the tries): one of the sources it named did not pay, so each is left out in turn. A commander too: it is offered as an ability, and the
    general retry looks at spells alone."""
    from . import resources
    undone = getattr(getattr(ctx, "memory", None), "__dict__", {}).get("csi_rolled_back")
    sent = spell_sent(ctx, action) if undone else None
    f = undone.get(sent[0]) if sent is not None and sent[1] else None
    if not f or f["turn"] != ctx.view.turn or "{X}" in sent[1].upper():
        return plan
    bad = [b for tries in f["at"].values() for b in tries]
    if not any(same_payment(plan, b) for b in bad):
        return plan
    legal, pool = legal_sources(ctx, _card(ctx, sent[0]), resources.read(ctx, exclude=[sent[0]], hand=True)), spell_pool(ctx, _card(ctx, sent[0]))
    named = [e.partition(":")[0] for b in bad for e in b.split(",") if e]
    for out in ("", *dict.fromkeys(named)):
        p = _pay(ctx, sent[1], [s for s in legal if s.id != out], pool)
        new = _written(ctx, p) if p is not None else None
        if new and not any(same_payment(new, b) for b in bad if b):
            return new
    return plan


UNTAPS = re.compile(r"^untap all (nonland permanents|artifacts|creatures|artifacts and creatures) you control", re.I)


def untapped_after(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """A spell that untaps our rocks is paid with them, and the lands it leaves tapped are kept for what follows (tr-r21 ia-seen-09 s3 row
    70: Dramatic Reversal paid with both lands beside Mox Opal; Consecrated Sphinx, the six mana's use, was not offered after it)."""
    from . import resources
    sent = spell_sent(ctx, action)
    if sent is None or not sent[1] or "{X}" in sent[1].upper() or any(e in resources.WORD_COLOUR for e in (plan or "").split(",")):
        return plan                                  # (mana that floats already is spent first)
    what = next((m[1].lower() for r in _card(ctx, sent[0]).get("rules") or [] if (m := UNTAPS.match(re.sub(r"<[^>]+>", "", str(r)).strip()))), None)
    if what is None or +resources.floating(ctx):
        return plan
    back = {str(p.id) for p in ctx.view.me.battlefield if what.startswith("nonland") and not p.is_land or "creatures" in what and p.is_creature
            or "artifacts" in what and "Artifact" in ((p.card or {}).get("types") or [])}
    legal = legal_sources(ctx, _card(ctx, sent[0]), resources.read(ctx, exclude=[sent[0]]))
    rest = sorted({s.id for s in legal if s.id not in back and not s.sac})
    for n in range(min(len(rest), 2) + 1):
        for some in combinations(rest, n):
            p = _pay(ctx, sent[1], [s for s in legal if not s.sac and (s.id in back or s.id in some)], resources.floating(ctx))
            new = _written(ctx, p) if p is not None else None
            if new:
                return new
    return plan


HEALTHY = 15                    # life at which a pain land's damage is cheaper than a Lotus Petal


def spare_once(ctx: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` without the source it sacrifices, where one that untaps next turn pays as exactly and at most a life more, against opponents who
    play and outside a committed line (F-225, tr-r21 ia-seen-12 s1 row 15: Lotus Petal paid for Mystical Tutor beside City of Brass)."""
    from . import resources
    sent = spell_sent(ctx, action)
    if not plan or sent is None or not sent[1] or ctx.p("csi_goldfish", 0) or int(ctx.view.me.life or 0) < HEALTHY or _promised(ctx):
        return plan
    c, entries = parse_cost(sent[1]), plan.split(",")
    have = resources.read(ctx, exclude=[sent[0]], hand=True)
    once = {s.entry for s in have if s.sac} & set(entries)
    if not once or c.x or c.phyrexian:
        return plan
    legal = [s for s in legal_sources(ctx, _card(ctx, sent[0]), have) if not s.sac and s.life <= 1 and s.amount == 1 and not s.cost.total and s.crew is None]
    p = _pay(ctx, sent[1], legal, spell_pool(ctx))
    return p is not None and _written(ctx, p, sent[1]) or plan


def repair(ctx: Any, st: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``_repair``, what the hand still needs left untapped and our last life unspent, with the colour-asking sources last. A debt that
    loses the game (pact.py) comes before what the hand needs."""
    from . import extra_cost, pact, parts
    if parts.on("pay_request"):
        try:
            return _asked(ctx, st, action, plan)
        except Exception as e:  # noqa: BLE001 - the older stages still pay if the request breaks
            ctx.memory.unsupported[f"pay_request_error:{type(e).__name__}:{str(e)[:80]}"] += 1
    plan = pact.spare(ctx, action, another_way(ctx, action, spare_life(ctx, action, untapped_after(ctx, action, keep_hand(
        ctx, action, spare_once(ctx, action, _repair(ctx, st, action, plan)))))))
    plan = extra_cost.plan(ctx, action, plan)
    return own_index(ctx, action, own_mana_first(ctx, asks_last(ctx, plan))) if plan else plan


def _asked(ctx: Any, st: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """The same as one request (ledger.pay): a legal payment first, then what it may not take, then how it is written for the bridge."""
    from . import ledger
    plan = _repair(ctx, st, action, plan)
    ask = request(ctx, action) if getattr(ctx, "memory", None) is not None and ctx.kind == "priority" else None
    if ask is not None:
        ctx.csi_paid = paid = ledger.pay(ctx, ask, given=plan)
        plan = paid.plan
    return own_index(ctx, action, own_mana_first(ctx, asks_last(ctx, plan))) if plan else plan


CAST_CHOICE = re.compile(r"\bwhenever you cast\b.*\bchoose\b", re.I | re.S)


def own_index(ctx: Any, action: dict[str, Any], plan: str) -> str:
    """``plan`` for a spell without the ability index of its last tap, when the engine will not ask that source which ability it is
    and a "whenever you cast ... choose" trigger of ours asks next. The bridge holds the index until a question comes and would answer
    the trigger's mode with it: Hullbreaker Horror's "Done", and nothing comes back. The engine (ManaUtil.tryToAutoPay) asks nothing when the
    permanent has one mana ability, or plain ones of which exactly one makes a colour still owed, or none does and generic is
    owed. Where it does ask, or we cannot tell, the index stays: it answers its own question."""
    from . import resources
    head, _, last = plan.rpartition(",")
    sid, _, idx = last.partition(":")
    if not idx.isdigit() or idx == "0" or not any(CAST_CHOICE.search(str(r)) for p in ctx.view.me.battlefield for r in p.rules or []):
        return plan
    sent = spell_sent(ctx, action)
    if sent is None:
        return plan
    have = resources.read(ctx, hand=True, relic=True)
    ways = [s for s in have if s.id == sid]
    perm = next((p for p in ctx.view.me.battlefield if str(p.id) == sid), None)
    lines = resources.mana_lines(perm.rules or []) if perm is not None else []
    if sum('"' not in x.split(":", 1)[0] for x in lines) != 1:             # quoted: granted to others, not its own (Enduring Vitality)
        mine = next((s for s in ways if s.entry == last), None)
        if mine is None or len(ways) != len(lines) or any(s.cost.total or s.sac or s.spend or s.prompt or s.crew is not None or len(s.colours) != 1 for s in ways):
            return plan
        c = parse_cost(sent[1])
        if c.x or c.phyrexian or not c.total:
            return plan
        k = resources.parse(sent[1])
        by = {s.entry: s for s in have}
        by.update({s.id: s for s in have if s.index == 0 and s.id not in by})
        owed, generic = list(k.pips), k.generic
        for e in head.split(",") if head else []:
            units = [frozenset(e)] if e in resources.POOL_WORDS else list(by[e].units) if e in by and not by[e].cost.total else None
            if units is None or any(len(u) != 1 for u in units) or e in by and by[e].extra:
                return plan
            for u in units:
                pip = next((p for p in owed if u & p), None)
                if pip is not None:
                    owed.remove(pip)
                else:
                    generic -= 1
        if len({s.colours for s in ways if any(s.colours & p for p in owed)}) > 1 or not owed and generic <= 0 or \
                owed and generic <= 0 and not any(mine.colours & p for p in owed):
            return plan
    return ",".join(x for x in (head, sid) if x)


def _repair(ctx: Any, st: Any, action: dict[str, Any], plan: str | None) -> str | None:
    """``plan`` for the chosen action, replaced when it taps the permanent being activated or spell-only mana for an
    ability (None when the ability cannot then be paid by a plan: the bridge's own payment goes ahead)."""
    if not plan:
        act = activated(ctx, action)
        return filter_plan(ctx, action) or (cast_plan(ctx, action, None) if act is None else ability_payment(ctx, act[1], act[2]))
    if not re.search(r"\d", plan):
        return plan
    act = activated(ctx, action)
    if act is None:
        return cast_plan(ctx, action, plan)
    _c, cost, payer = act
    if not bad_entries(ctx, payer, plan):
        return plan
    return ability_plan(ctx, st, cost, payer)


def _promised(ctx: Context) -> str | None:
    """The spell a committed win is casting now."""
    from .coordinator import WIN
    plan = ctx.memory.__dict__.get(WIN)
    step = getattr(getattr(plan, "act", None), "step", None) if plan is not None and plan.turn == ctx.view.turn else None
    return step.name if step is not None else None


def alternative_cost(spec: Any, ctx: Context) -> list[Recommendation]:
    """'You may choose an alternative cost': the frozen reference rule (competitive cedh_ask) takes any alternative
    whose text names no card cost as 'free', so Ragavan's Dash ({1}{R}) was chosen over its {R} with one red source
    and a Deathrite Shaman that had no land to exile, and the cast was rolled back (tr-m1-s5 g02-9672 Sisay rows
    32-33). An alternative that costs more mana than the normal cost and cannot be paid is declined while the normal
    cost can (csi/resources.py, spirit guides in hand included); a payable Dash is for spend.dearer_way, then the reference's call.

    A step of a committed win is cast for the cost the plan counted, its normal one: tr-r13 ia-seen-05 row 110, Ragavan's {R} floated
    for it, Dash was taken, and the green it spent was the one Sisay's next activation needed."""
    from ..generalist.core import choice_key
    from . import resources
    if not (ctx.req.message or "").lower().startswith("you may choose an alternative cost"):
        return []
    normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
    if normal is None:
        return []

    source = next((m[1] for c in ctx.choices if (m := re.search(r"\(source: (.+)\)\s*$", str(c.get("description", ""))))), None)
    if source and source == _promised(ctx):
        return [spec.rec({"choice": choice_key(normal)}, 1000.0, f"committed win: {source} for the cost the plan counted", csi_level=2)]

    free = next((c for c in ctx.choices if str(c.get("description", "")).lower().startswith("cast without paying its mana cost")), None)
    if free is not None and "{X}" not in str(normal.get("description", "")):
        # it asks for nothing else, a commander in play is enough (Deflecting Swat, Fierce Guardianship): tr-r15b ia-fresh-02 row 423 paid
        # {2}{R} with the untapped Gaea's Cradle of its own loop. Lavinia's counter is for a spell no mana was spent on
        traps = any("no mana was spent to cast it, counter that spell" in str(r).lower() for o in ctx.view.opponents for p in o.battlefield for r in p.rules or [])
        if not traps:
            return [spec.rec({"choice": choice_key(free)}, 460.0, f"alternative cost: {source} is free", csi_level=3)]

    def mana(c: dict) -> resources.Cost | None:
        text = str(c.get("description", "")).split(":", 1)[-1]
        sym = re.findall(r"\{[^}]+\}", text.split("(")[0])
        return resources.parse("".join(sym)) if sym else None
    base = mana(normal)
    if base is None:
        return []
    # the way that asks for no mana, where our mana does not cover the normal cost and the cast has its target and its price (Snapback under
    # Collector Ouphe, undone because Chrome Mox was counted for its {1}{U}: tr-r22 ia-fresh-02 row 133). One made by habit is undone
    from . import unpayable
    turn, card, _at = ctx.memory.__dict__.get("csi_moment") or (None, "", "")
    other = None if turn != ctx.view.turn or card != source else next((c for c in ctx.choices if c is not normal and mana(c) is None), None)
    if other is not None and source and (why := unpayable._no_mana(ctx, source, "".join(re.findall(r"\{[^}]+\}", str(normal.get("description")))), _card(ctx, source))):
        return [spec.rec({"choice": choice_key(other)}, 460.0, f"alternative cost: {why}", csi_level=3)]
    srcs, pool = resources.read(ctx, hand=True), resources.floating(ctx)
    dearer = [c for c in ctx.choices if c is not normal and mana(c) is not None and mana(c).total > base.total
              and not resources.payable(mana(c), srcs, pool)]
    if not resources.payable(base, srcs, pool):
        return []
    from . import spend
    for c in ctx.choices:
        if c is not normal and mana(c) is not None and mana(c).total > base.total and c not in dearer and source and \
                (why := spend.dearer_way(ctx, source, str(c.get("description")), base, mana(c), srcs, pool)):
            return [spec.rec({"choice": choice_key(normal)}, 460.0, f"alternative cost: {why}", csi_level=3)]
    if not dearer:
        return []
    names = ", ".join(str(c.get("description", "")).split(":", 1)[0] for c in dearer)
    return [spec.rec({"choice": choice_key(normal)}, 30.0, f"alternative cost: {names} cannot be paid; the normal cost "
                     f"({base.total} mana) can", csi_level=3)]
