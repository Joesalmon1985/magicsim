"""What is held back, and the one place where a payment is chosen (brief v9, part ``pay_request`` of configs/agents/parts.toml).

    holds(ctx, request) -> (Hold, ...)               what our mana, our permanents and our life are kept for, each with its holder and its reason
    pay(ctx, request, holds, given) -> Paid           the payment that leaves the most of it, and which holds it keeps and gives up

No strategy of its own: every hold comes from the function that has always known it (pact.hold, the interaction part's ``keeps``, payment.wanted,
payment.line_costs), and ``given`` is the payment the chooser of the play made. Before, eight stages each replaced the payment of the one before
without knowing what that one had kept (payment.repair); here their demands stand together:

* rank 0 loses the game: a debt (pact.py), our last life. A payment that takes it is no payment.
* rank 1 is our win: what a line still pays this turn, and the card a ritual is cast for.
* rank 2 stops a win: the answers the interaction part names, the best first.
* rank 3 is worth a card: the rest of the hand, in the order of payment.wanted.

``given`` stands unless another payment keeps more, in that order, and costs no more life, sacrifice or permanent that stays tapped. A line's own
payment is changed only for a hold of rank 2 and only where the line loses nothing; a win this turn is never touched. Among payments that keep the
same, nothing is sacrificed. A hold that could be paid before and cannot be after is named in ``given_up``; one that nothing could pay anyway in
``open``. (runs/review-v9/B-mana.md has the measurements behind this page.)

``can_pay`` is the one question "is this still payable", put to the exact payer (resources.py): ``mana_of`` gives our mana as it stands, and
``Mana.after`` the same mana with a cost already owed.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations
from typing import Any, Iterator

DEBT, LAST_LIFE, WIN, ANSWER, CARD = 0, 0, 1, 2, 3


@dataclass(frozen=True)
class Hold:
    who: str                    # "pact", "life", "win", "ritual", "interact", "hand", "board", "plan"
    why: str
    kind: str                   # "mana" | "source" (permanents) | "card" | "life"
    cost: str = ""              # mana
    cards: tuple = ()           # the card it is for, or the cards held
    sources: tuple = ()         # permanent ids: kind "source" those kept; mana: the one whose ability it pays
    amount: int = 0             # life
    rank: int = CARD
    worth: float = 0.0          # turns as the clock counts them, where the holder counts
    until: str = "turn"         # "pool" (while mana floats) | "turn" | "their_turn" (what floats now is gone) | "next_upkeep"

    def __str__(self) -> str:
        return f"{self.who}: {self.why}"[:90]


@dataclass(frozen=True)
class Request:
    card: str
    cost: str
    mode: str = "cast"          # cast | commander | kicked | flashback | escape | ability
    payer: str = ""             # the permanent whose ability it is
    text: str = ""              # that ability
    line: str = ""              # "" | "line": a plan of ours made this payment | "win": it is a win's own, nothing is held against it
    serves: tuple = ()          # (card, cost) of what only this ritual's mana casts
    undone: tuple = ()          # payments the engine has undone this turn
    tax: int = 0                # the part of ``cost`` that permanents in play add


@dataclass(frozen=True)
class Paid:
    plan: str | None
    kept: tuple = ()
    given_up: tuple = ()
    open: tuple = ()
    why: str = "as given"
    given: str | None = None

    def record(self) -> dict:
        """For the decision's own record: about 200 characters."""
        out: dict = {"why": self.why}
        if self.given != self.plan:
            out["given"] = self.given
        for k in ("kept", "given_up", "open"):
            if v := getattr(self, k):
                out[k] = [str(h) for h in v][:4]
        return out


# ---- what is held -------------------------------------------------------------------------------------------------------------------------------

def _gold(ctx: Any) -> bool:
    return bool(ctx.p("csi_goldfish", 0))


def answers(ctx: Any) -> list[tuple[str, float]]:
    """(answer in hand, turns it buys) whose mana the interaction part wants kept, the best first; none in a goldfish game."""
    who = getattr(ctx.memory.__dict__.get("csi_spec"), "interact", None)
    if who is None or _gold(ctx):
        return []
    worth = dict.fromkeys(who.keeps(ctx), 0.0)
    return [(n, getattr(ctx, "csi_held_worth", {}).get(n, w)) for n, w in worth.items()]


def holds(ctx: Any, request: Request | None = None) -> tuple[Hold, ...]:
    """The book for this decision; the card being paid for is no hold. Once a decision and request."""
    book = ctx.__dict__.setdefault("csi_holds", {}) if hasattr(ctx, "__dict__") else {}
    if request in book:
        return book[request]
    from . import attack_set, pace, pact, payment
    card, line = (request.card, request.line) if request else ("", "")
    out: list[Hold] = []
    if (debt := pact.hold(ctx)) is not None:
        out += [Hold("pact", "the debt that loses the game", "mana", cost=k, rank=DEBT, until="pool") for k in debt.keep]
        if debt.out:
            out.append(Hold("pact", "it pays the debt of our next upkeep", "source", sources=tuple(sorted(debt.out)), rank=DEBT, until="next_upkeep"))
    if line != "win" and (attack := attack_set.needed(ctx)):
        out.append(Hold("attack", "the attack that wins this turn", "source", sources=tuple(sorted(attack)), rank=WIN))
    if line != "win" and (once := pace.kept(ctx)):
        out.append(Hold("pace", "the win we hold", "source", sources=once, rank=WIN, until="next_upkeep"))
    if getattr(ctx.view.me, "life", None) is not None:
        out.append(Hold("life", "our last life", "life", amount=1, rank=LAST_LIFE))
    named = [(n, w) for n, w in answers(ctx) if n != card] if line != "win" else []
    out += [Hold("ritual", f"{n} needs this mana", "mana", cost=k, cards=(n,), rank=WIN, until="pool") for n, k in (request.serves if request else ())]
    served = {h.cards[0] for h in out if h.who == "ritual"}
    for n, w in named:
        k = payment.answer_cost(ctx, n)
        if n not in served and k and not payment.parse_cost(k).x and not payment.parse_cost(k).phyrexian:
            out.append(Hold("interact", n, "mana", cost=k, cards=(n,), rank=ANSWER, worth=w, until="their_turn"))
    if line == "line":
        for k in payment.line_costs(ctx) or ():
            out.append(Hold("win", f"a later step for {k}", "mana", cost=k, rank=WIN))
        for p in ctx.view.me.battlefield:
            for r in p.rules or []:
                k = payment.symbols(str(r)) if ":" in str(r) and not re.search(r":\s*add\b|discard this card", str(r), re.I) else ""
                if k and not payment.parse_cost(k).x and not payment.parse_cost(k).phyrexian and payment.parse_cost(k).total:
                    out.append(Hold("board", f"{p.name}'s {k}", "mana", cost=k, sources=(str(p.id),)))
    if line != "win":
        names = {n for n, _w in named} | served
        out += [Hold("hand", str(c.get("name")), "mana", cost=k, cards=(str(c.get("name")),)) for c, k in payment.wanted(ctx, card) if c.get("name") not in names]
    if kept := sorted(getattr(ctx, "csi_reserved", None) or ()):
        out.append(Hold("plan", "cards of the turn's plan", "card", cards=tuple(kept), rank=WIN))
    out.sort(key=lambda h: h.rank)                      # within a rank as its holder orders them
    book[request] = tuple(out)
    return book[request]


# ---- is it still payable ------------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Mana:
    """Our untapped sources, what floats, and costs already owed from them."""
    ctx: Any
    sources: tuple
    pool: tuple = ()
    owed: tuple = ()

    def after(self, cost: str, card: str = "") -> "Mana | None":
        """The same with ``cost`` owed too; None when it cannot be paid."""
        return replace(self, owed=(*self.owed, cost)) if can_pay(self, cost, card) else None

    def without_floating(self) -> "Mana":
        return replace(self, pool=())


def mana_of(ctx: Any) -> Mana:
    """What we can make now, the legends of Relic of Legends and a spirit guide in hand too."""
    from . import resources
    return Mana(ctx, tuple(resources.read(ctx, hand=True, relic=True)), tuple(sorted(resources.floating(ctx).items())))


EXACT = ("kinnan", "sisay", "rogthras")         # their sources are not in the card model, which was written for the other decks (B-mana.md, section 1)


def exact(player: Any) -> bool:
    """What this deck can still pay is asked of the exact payer."""
    from . import parts
    return parts.on("pay_request") and getattr(player, "deck", "") in EXACT


def beside(state: Mana, cost: str, card: str, other: str, name: str) -> bool:
    """A play for ``cost`` (the card ``card``, "" for an ability) leaves ``other`` payable for ``name``, with the mana the play brings itself."""
    from . import resources
    paid = state.after(cost, card) if resources.parse(cost).total else state
    if paid is None:
        return False
    return can_pay(paid, other, name) or any(can_pay(m, other, name) for m in brought(state, cost, card))


def brought(state: Mana, cost: str, card: str) -> Iterator[Mana]:
    """Our mana once the artifact ``card`` is paid for and makes its own, for each source that its payment may spare."""
    from . import payment, resources
    ctx, rows = state.ctx, state.sources
    brings = payment.its_own_mana(ctx, card) if card and ctx.catalogue is not None else []
    legal = payment.legal_sources(ctx, payment._card(ctx, card), [s for s in rows if s.name != card]) if brings else []
    for out in ("", *dict.fromkeys(s.key for s in legal)) if brings else ():
        p = resources.pay(cost, [s for s in legal if s.key != out], Counter(dict(state.pool)))
        if p is not None:
            yield replace(state, sources=(*(s for s in rows if s.key not in p.used), *brings), pool=())


def _by_life(cost: str, life: int) -> list[str]:
    """``cost``, and the same with one Phyrexian symbol more paid by two life each time, while we stay above zero."""
    out = [cost]
    while life > 2 and (less := re.sub(r"\{[WUBRG]/P\}", "", out[-1], count=1)) != out[-1]:
        life -= 2
        out.append(less)
    return out


def can_pay(state: Mana, cost: str, card: str = "") -> bool:
    """Whether ``state`` still pays ``cost`` beside what it owes. ``card``: the spell it is for, whose own mana source (a spirit guide in hand) pays
    nothing and which mana for some spells only may fit; '' for an ability."""
    from . import payment, resources
    ctx, life = state.ctx, int(getattr(state.ctx.view.me, "life", None) or 99)
    rows = [s for s in state.sources if not card or s.id in {str(p.id) for p in ctx.view.me.battlefield} or s.name != card]
    entry = payment._card(ctx, card) if card else {}
    legend = "Legendary" in (entry.get("supertypes") or [])
    rows = payment.legal_sources(ctx, entry, rows) if card else [s for s in rows if not s.spend]
    pool = Counter(dict(state.pool))
    for n, k in enumerate(_by_life(cost, life)):
        first, *rest = (*state.owed, k)
        if resources.pay(first, rows, pool, keep=rest, legendary=legend, life=life - 2 * n, floor=0) is not None:
            return True
    return False


# ---- the payment --------------------------------------------------------------------------------------------------------------------------------

class _Till:
    """One request at the till: what may pay it, what it costs, and what a payment of it leaves."""

    def __init__(self, ctx: Any, request: Request, book: tuple, given: str | None) -> None:
        from . import payment, resources
        self.ctx, self.request, self.book = ctx, request, book
        self.me = ctx.view.me
        self.ability = request.mode == "ability"
        self.cost = payment.parse_cost(request.cost)
        self.price = resources.parse(request.cost)
        self.debts = [h.cost for h in book if h.rank == DEBT and h.kind == "mana"]
        self.banned = {i for h in book if h.kind == "source" for i in h.sources}
        self.owed = {i for h in book if h.kind == "source" and h.rank == DEBT for i in h.sources}
        self.payer = next((p for p in self.me.battlefield if request.payer and str(p.id) == request.payer), None)
        self.creature = bool(getattr(self.payer, "is_creature", False))
        self.any_colour = self.creature and any(p.name == payment.CAULDRON for p in self.me.battlefield)
        self.have = resources.read(ctx, exclude=[] if self.ability else [request.card], hand=True)
        if self.ability:
            self.legal = [s for s in self.have if s.id != request.payer and (not s.spend or s.spend == "creature_ability" and self.creature)]
            self.pool = resources.floating(ctx)
        else:
            self.legal = payment.legal_sources(ctx, payment._card(ctx, request.card), self.have)
            self.pool = payment.spell_pool(ctx)
        self.once = {str(p.id) for p in self.me.battlefield if any("doesn't untap during your untap step" in str(r).lower() for r in p.rules or [])}
        self.makes = [] if self.ability or request.line else payment.its_own_mana(ctx, request.card) if ctx.catalogue is not None else []
        self.ritual = bool(request.serves)
        # Angel's Grace against the damage that kills us: the life a source costs now is lost anyway, and at the 1 life that is left it pays for nothing more
        self.spent = not ctx.view.my_turn and int(self.me.life or 0) > 1 and any(
            "reduces it to 1 instead" in str(r) for r in payment._card(ctx, request.card).get("rules") or [])
        if self.ritual:
            self.makes = [*self.makes, *made(ctx, request.card)]
        self.gone = {request.payer} if self.ability and re.search(r"\{T\}", request.text.split(":", 1)[0]) else set()
        self.entries = [e for e in (given or "").split(",") if e]
        self.taps = [s for s in self.have if s.entry in self.entries or s.index == 0 and s.id in self.entries]
        self.given_units = resources.plan_units(given, self.legal) if given else None
        if self.cost.x:                                 # the plan's own X stands
            n = len(self.given_units or ())
            self.price = next((k for x in range(n + 1) for k in (resources.parse(request.cost, x),) if k.total == n), None)

    # what a payment leaves -----------------------------------------------------------------------------
    def fits(self, spare: Any) -> list[tuple]:
        """(hold, the sources that may pay it, its cost, the mana that may float to it) of the mana holds beyond the debt, payable as things stand."""
        from . import payment, resources
        rows = []
        for h in self.book:
            if h.kind != "mana" or h.rank == DEBT:
                continue
            have = self.have + ([] if self.ritual and h.until == "their_turn" else self.makes)
            if h.who == "board":
                body = next((p for p in self.me.battlefield if str(p.id) == h.sources[0]), None)
                srcs = [s for s in have if not s.spend or s.spend == "creature_ability" and getattr(body, "is_creature", False)]
            else:
                srcs = payment.legal_sources(self.ctx, payment._card(self.ctx, h.cards[0]), have) if h.cards else have
            rows.append((h, [s for s in srcs if s.id not in self.gone], resources.parse(h.cost), Counter() if h.until == "their_turn" else self.pool))
        payable = [r for r in rows if resources.pay(r[2], r[1], r[3]) is not None]
        spare.extend(r[0] for r in rows if r not in payable)
        return payable

    def one(self, row: tuple, ids: set, words: Counter, keep: list) -> bool:
        from . import resources
        _h, srcs, k, floats = row
        return resources.pay(k, [s for s in srcs if s.id not in ids], (floats - words) if floats else None, keep=keep, **({"life": 1, "floor": 0} if self.spent else {})) is not None

    def kept(self, rows: list, ids: set, words: Counter) -> list[int]:
        """Which of these holds what is left still pays, one beside another in their order."""
        got: list[int] = []
        for i, row in enumerate(rows):
            if self.one(row, ids, words, [rows[j][2] for j in got]):
                got.append(i)
        return got

    # payments ------------------------------------------------------------------------------------------
    def go(self, sources: list, keep: list, prefer: Any = ()) -> Any:
        """The exact payment that leaves the debts, our last life and ``keep``; from what untaps next turn where that is enough."""
        from . import resources
        rows = [s for s in sources if s.id not in self.banned]
        how: dict = dict(keep=[*self.debts, *keep], ability=self.ability, creature_ability=self.creature, any_colour=self.any_colour, prefer=prefer)
        if self.me.life is not None:
            how.update(life=int(self.me.life), floor=0)
        if self.debts:                                  # the engine pays the debt itself, and feeds no filter
            rows = [s for s in rows if not s.cost.total]
        plain = [s for s in rows if s.id not in self.once]
        return (resources.pay(self.price, plain, self.pool, **how) if len(plain) < len(rows) else None) or resources.pay(self.price, rows, self.pool, **how)

    def written(self, p: Any) -> str | None:
        from . import payment
        return payment._written(self.ctx, p, self.price) if p is not None and p.explicit else None

    def refused(self, plan: str | None) -> bool:
        from . import payment
        return any(payment.same_payment(plan, b) for b in self.request.undone)

    def used(self, p: Any) -> tuple[set, Counter]:
        from . import resources
        return {s.id for s, _c in p.taps}, Counter(resources.WORD_COLOUR[w] for w in p.words)

    def dear(self, taps: list) -> tuple:
        return sum(bool(s.life) for s in taps), sum(bool(s.sac) for s in taps), sum(s.id in self.once for s in taps)

    # why the payment we were given is none --------------------------------------------------------------
    def broken(self, given: str | None) -> str:
        """Why ``given`` cannot stand, whatever else it keeps: '' when it can."""
        from . import resources
        if self.request.undone and self.refused(given):
            return "the engine has undone that payment"
        if self.request.tax and given and self.given_units is not None and not any(s.cost.total or s.crew is not None for s in self.taps) and \
                len(self.given_units) + (0 if any(e.isupper() for e in self.entries) else sum(self.pool.values())) < self.price.total:
            return "it leaves out what the table adds to the cost"
        if self.request.mode == "kicked" and (self.given_units is None or resources.pay_units(self.given_units, self.price.pips, self.price.generic) is None):
            return "the kicker its reason needs is paid too"
        ids = {e.partition(":")[0] for e in self.entries}
        if any(str(p.id) in ids and "Artifact" in resources._types(self.ctx, p) for p in self.me.battlefield) and resources.ouphe_out(self.ctx.view) or \
                any(str(p.id) in ids and resources.restricted(p) for p in self.me.battlefield):
            return "it names a permanent whose abilities cannot be activated"
        if self.owed & ids:
            return "it takes what the debt needs"
        if self.banned & ids or given is None and self.banned & {s.id for s in self.legal}:
            return "it could tap an attacker of the attack that wins"
        if self.debts:
            words = Counter(resources.WORD_COLOUR[e] for e in self.entries if e in resources.WORD_COLOUR)
            left = [s for s in self.have if s.id not in ids and not s.cost.total]
            if given is None or resources.pay(self.debts[0], left, self.pool - words, keep=self.debts[1:], ability=True) is None:
                return "it takes what the debt needs"
        life = self.me.life
        if life is not None:
            pain: dict[str, int] = {}
            for s in self.have:
                pain[s.id] = max(pain.get(s.id, 0), s.life)
            if sum(pain.values()) >= life:
                lost = sum(max((s.life for s in self.have if s.entry == e or s.id == e), default=0) for e in self.entries)
                whole = self.given_units is not None and (self.cost.x or len(self.given_units) >= self.price.total)
                if not (whole and lost < life):
                    return "it could cost our last life"
        return ""


def made(ctx: Any, name: str) -> list:
    """The mana a ritual adds, as a source that pays only once it is cast."""
    from . import pact, payment, resources
    card = payment._card(ctx, name)
    units = pact._made({**card, "types": ["Instant"]}) if {"Instant", "Sorcery"} & set(card.get("types") or ()) else ()
    return [resources.Source(id="~cast", name=name, entry="~cast", units=units, group="~cast")] if units else []


def serves(ctx: Any, name: str) -> tuple:
    """((card, cost), ...) of what the mana of the ritual ``name`` casts and our own does not: what the ritual is cast for. A card with a price in cards
    counts where that price cannot be paid (Force of Will without another blue card)."""
    from . import payment, resources, unpayable
    extra = made(ctx, name)
    if not extra:
        return ()
    cost = str(payment._card(ctx, name).get("mana_cost") or "")
    have, pool, out = resources.read(ctx, exclude=[name], hand=True), payment.spell_pool(ctx), []
    bare = {h.name for h in ctx.view.hand if h.name != name and unpayable.lacks_pitch(ctx, h.name, name)}
    for card, k in payment.wanted(ctx, name, by_mana=bare):
        mine = payment.legal_sources(ctx, card, have)
        if not payment.parse_cost(k).x and resources.pay(k, mine, pool) is None and resources.pay(k + cost, mine + extra, pool) is not None:
            out.append((str(card.get("name")), k))
    return tuple(out)


def _search(t: _Till, given: str | None, must: bool) -> tuple[Any, list, list, set]:
    """(another payment or None, the holds as rows, those kept by it, the ids and words it uses). ``must``: the given one cannot stand."""
    from . import payment, resources
    from .goldfish import interaction_cards
    r, soft, spare, answer = t.request, True, [], interaction_cards()
    act = t.ability
    if r.line == "win" or t.cost.phyrexian or t.any_colour or act and (
            any("less to activate" in x and "this ability costs" not in x for p in t.me.battlefield for x in (str(y).lower() for y in p.rules or []))
            or "costs {" in r.text.lower()):
        soft = False
    tight = bool(r.line) or act or bool(t.cost.x)       # changed only for an answer or what a ritual is for
    rows = t.fits(spare) if soft else []
    commander = [bool(t.makes) and not t.ritual and h.who == "hand" and h.cards[0] in (t.me.commanders or []) for h, *_x in rows]
    lead = [h.who in ("interact", "ritual") or c for (h, *_x), c in zip(rows, commander)]
    rows = [x for x, a in zip(rows, lead) if a] + [x for x, a in zip(rows, lead) if not a]
    first = sum(lead)
    named = {i for i, x in enumerate(rows) if x[0].who == "interact"}
    entries, taps, colour = t.entries, t.taps, resources.WORD_COLOUR
    legal = [s for s in t.legal if s.crew is None]
    if given and not must:
        # what the engine takes besides is not known: a short plan, a filter it may not feed
        if len({s.id for s in taps}) != sum(e not in colour for e in entries) or \
                resources.plan_pays(given, legal, t.price) is not True and (tight or not any(e in colour for e in entries)) or \
                any(s.cost.total for s in taps) and tight:
            return None, rows, [], spare
    if not must and tight and not first:
        return None, rows, (t.kept(rows, {s.id for s in taps}, Counter(colour[e] for e in entries if e in colour)) if given else []), spare
    asks = [s.entry for s in taps if s.prompt]
    whole = legal
    if r.line:
        legal = [s for s in legal if not s.prompt or s.entry in asks] if given else legal
    # what nothing held first may spend (Shang-Chi's mana) pays first
    useless = [s.key for s in legal if first and (t.spent and s.life or not any(s.id == q.id for _h, srcs, _k, _f in rows[:first] for q in srcs))]

    def pay(keep: list[int]) -> Any:
        if not t.makes or not keep:
            p = t.go(legal, [rows[j][2] for j in keep], useless)
            if p is None and keep and len(legal) < len(whole):
                # what a line's payment may not tap, for it would ask for a colour nobody planned, still pays what is kept (F-132, tr-r23 ia-seen-09
                # s3 row 91: Tyvar took Bayou and Savannah beside Tundra, and the Treasure alone was left for Abrupt Decay)
                ids = list(dict.fromkeys(s.id for s in legal))
                for out in (*((i,) for i in ids), *combinations(ids, 2)):
                    q = t.go([s for s in legal if s.id not in out], [], useless)
                    if q is not None and set(keep) <= set(t.kept(rows, *t.used(q))):
                        return q
            return p
        for out in ((), *dict.fromkeys(s.id for s in legal)):       # what is kept may need mana that this payment brings: one source is spared at a time
            p = t.go([s for s in legal if s.id != out], [], useless)
            if p is not None and set(keep) <= set(t.kept(rows, *t.used(p))):
                return p
        return None

    base = None
    if given and not must:
        old = {s.id for s in taps}, Counter(colour[e] for e in entries if e in colour)
        before = t.kept(rows, *old)
    else:
        base = t.go(legal, [], useless) or t.go(t.legal, [])
        if base is None or not base.explicit:
            return None, rows, [], spare
        taps, before, old = [s for s, _c in base.taps], [], t.used(base)
        if must:
            before = t.kept(rows, *old)
    alone = {i for i, x in enumerate(rows) if t.one(x, *old, [])} if r.line and given else set()
    guard = set(t.kept(rows[first:], *old)) if r.line and given else set()
    held: list[int] = []
    best, order = None, [*range(first), *([] if r.line else [*before, *range(first, len(rows))])]
    if given and set(range(first)) <= set(before):      # what comes first is safe: nothing is given up for another card
        held, order = list(before), list(range(len(rows)))
        if not must and tight:
            return None, rows, before, spare
    for i in dict.fromkeys(order):
        if i in held:
            continue
        p = pay([*held, i])
        if p is None or not p.explicit or t.refused(t.written(p)):
            continue
        life, gone, stays = (a > b for a, b in zip(t.dear([s for s, _c in p.taps]), t.dear(taps)))
        held_answer = i in named or bool(rows[i][0].cards) and rows[i][0].cards[0] in answer
        if gone or stays and not (held_answer and sum(p.left.values()) <= sum((t.pool - t.used(p)[1]).values())):
            continue                                    # a Mana Vault, wholly spent, for an answer that stays open: its burst is what it is for (F-362)
        if life and not t.spent and not (i < first and i not in named) and not (
                i in named and int(t.me.life or 0) - sum(s.life for s, _c in p.taps) + sum(s.life for s in taps) >= payment.HEALTHY):
            continue                                    # a life for our commander a turn sooner, for what the ritual casts, or for the answer to a win
        now = t.used(p)
        got = t.kept(rows, *now)
        if not set(got) >= {*held, i}:
            continue
        if r.line and given and (not guard <= set(t.kept(rows[first:], *now)) or not alone <= {j for j, x in enumerate(rows) if t.one(x, *now, [])}
                                 or sorted(s.entry for s, _c in p.taps if s.prompt) != sorted(asks)):
            continue
        best, held = p, got
    if best is None or given and not must and tuple(i in held for i in range(first)) <= tuple(i in before for i in range(first)) and not set(held) > set(before):
        return (base if must else None), rows, before, spare
    if not given and not must:
        # the engine takes any source it can: only where one more of ours tapped would cost a card
        mine, words = t.used(best)
        others = {s.id for s in legal} - mine
        if not mine or all(set(t.kept(rows, mine | {o}, words)) >= set(held) for o in others):
            return None, rows, before, spare
    return best, rows, held, spare


COUNTS = re.compile(r"\badd\b[^.]*\bfor each creature you control", re.I)


def _way(s: Any) -> str:
    """One ability of one source: Phyrexian Tower for {C} stays, and only its other ability gives a creature up."""
    return s.entry or s.key


def _dearer(t: _Till) -> set[str]:
    """The sources (by ``_way``) that another one spares: what is gone when it pays (Lotus Petal, a spirit guide in the hand), what stays tapped (Grim Monolith),
    and, for a creature, the land that makes a mana more once it is there (Gaea's Cradle)."""
    from . import payment, resources
    # a line counts what is left for the looks after this spell: which rock it takes is its own (F-016)
    out = {_way(s) for s in t.legal if s.sac or s.id in t.once and t.request.line != "line" or s.id not in {str(p.id) for p in t.me.battlefield}}
    if "Creature" in (payment._card(t.ctx, t.request.card).get("types") or []) and not t.ability and t.ctx.view.my_turn:
        counts = {str(p.id) for p in t.me.battlefield if any(COUNTS.search(re.sub(r"<[^>]+>", "", str(r))) for r in resources._rules(p))}
        out |= {_way(s) for s in t.legal if s.id in counts}
    return out


def _whole(t: _Till, taps: list, keep: list, rows: list, given: str | None) -> Any:
    """The payment with a lasting source (a rock, or a land for one life at most) in place of each dearer one, where it keeps the same; None where there is
    none. For a spell and an ability, in goldfish too (F-225: Lotus Petal for Kinnan's look beside Treasure Vault, tr-r24 ia-seen-01 s2 row 63; for Esper
    Sentinel beside City of Brass, gf-fresh-18 s1 row 6; Grim Monolith for Sol Ring beside three lands and a Drum, ia-seen-02 s3 row 63). Not in a win."""
    from . import payment, resources
    if payment._promised(t.ctx) or t.cost.phyrexian or t.request.line == "win" or t.any_colour or t.price is None:
        return None
    dearer = _dearer(t)
    if not dearer or taps and not any(_way(s) in dearer for s in taps) or not taps and given:
        return None
    if not taps and any(_other_price(t.ctx, t.request.card)):
        return None                                     # which price is paid is asked first
    pain = 1 if int(t.me.life or 0) >= payment.HEALTHY else 0
    fair = [s for s in t.legal if _way(s) not in dearer and s.life <= pain and not s.cost.total]
    alone = [s for s in fair if s.crew is None]         # Springleaf Drum taps a creature besides: only where nothing else will do

    def ok(q: Any, held: list) -> bool:
        """Named in full, not undone before, and as many are kept, those before the others that come first."""
        if q is None or not q.explicit or t.refused(t.written(q)):
            return False
        got = t.kept(rows, *t.used(q))
        return len(got) >= len(held) and [i in got for i in range(len(rows))] >= [i in held for i in range(len(rows))]
    held, best = list(keep), None
    if not held and taps:
        held = t.kept(rows, {s.id for s in taps}, Counter(resources.WORD_COLOUR[e] for e in t.entries if e in resources.WORD_COLOUR))
    for fair in (alone, fair) if len(alone) < len(fair) else (alone,):
        paid = t.go(fair, [rows[i][2] for i in held]) or t.go(fair, [])
        if ok(paid, held):
            best = paid
            break
    else:                                               # not without all of them: without one, the others as they are
        mine = [s for s in t.legal if _way(s) in {_way(u) for u in taps} and _way(s) in dearer]
        for out in dict.fromkeys(_way(s) for s in mine) if len({_way(s) for s in mine}) > 1 else ():
            q = t.go([*alone, *(s for s in mine if _way(s) != out)], [rows[i][2] for i in held])
            if ok(q, held):
                best = q
                break
    lost = {_way(s) for s in t.legal if s.sac or s.id not in {str(p.id) for p in t.me.battlefield}}
    if best is None and t.request.line != "line" and any(_way(s) in lost for s in taps):
        # a rock that stays tapped, wholly spent, before what is gone for good (F-362: Lotus Petal and every coloured land for Kraum beside Mana Vault)
        q = t.go([s for s in t.legal if _way(s) not in lost and s.life <= pain and not s.cost.total and s.crew is None], [rows[i][2] for i in held])
        if ok(q, held) and sum(q.left.values()) <= sum((t.pool - t.used(q)[1]).values()):
            best = q
    if best is None:
        return None
    for i in range(len(rows)):                          # what else the hand needs is kept as far as it goes
        if i not in held and best is paid and ok(q := t.go(fair, [rows[j][2] for j in [*held, i]]), [*held, i]):
            best = paid = q
            held.append(i)
    return best


OTHER_TAP = re.compile(r"\{T\}[^:]*:(?!\s*add\b)", re.I)


def _narrow(t: _Till, new: Any, keep: list, rows: list, given: str | None) -> Any:
    """The same payment with a land or a rock for one that makes all its colours and more, where an answer we hold has no source of its colour to spare
    besides creatures, which die (F-074, the owner's game 142445, Sisay row 96: Starting Town's {C} for a generic mana beside Boseiju; then Birds of
    Paradise died, and Eladamri's Call took the last blue source from Swan Song). Only what makes one mana, costs nothing besides and has no other use
    for its tap; not in a goldfish game or a payment of a line."""
    from . import payment, resources
    if _gold(t.ctx) or t.request.line or t.cost.x or t.cost.phyrexian or t.ritual or t.makes or t.any_colour:
        return None
    if new is None and (not given or len(t.taps) != len(t.entries) or resources.plan_pays(given, t.legal, t.price) is not True):
        return None                                     # what the engine takes is not known, or mana floats
    taps = [s for s, _c in new.taps] if new is not None else t.taps
    if not taps or new is not None and (new.words or not new.explicit):
        return None
    colours: dict[str, set] = {}
    for s in t.have:
        colours.setdefault(s.id, set()).update(c for u in s.units for c in u if c != "C")
    plain = {str(p.id) for p in t.me.battlefield if not p.is_creature and not any(OTHER_TAP.search(re.sub(r"<[^>]+>", "", str(r))) for r in resources._rules(p))}
    pain = 1 if int(t.me.life or 0) >= payment.HEALTHY else 0          # a colour that costs a life is one to keep while we have life enough
    rest = {i for i in plain - t.banned - t.gone if (own := [s for s in t.legal if s.id == i])
            and all(s.amount == 1 and s.life <= pain and not s.sac and not s.cost.total and s.crew is None and not s.spend for s in own)}
    from .goldfish import interaction_cards
    ids, best, answer = [s.id for s in taps], None, interaction_cards()

    def scarce(i: str) -> set[str]:
        """The colours of ``i`` that an answer of ours needs and this payment leaves on no more lasting sources than it needs."""
        up = [colours[x] for x in plain & set(colours) if x not in ids]
        need = [Counter(next(iter(c)) for c in k.pips if len(c) == 1) for h, _s, k, _f in rows if h.who == "interact" or h.cards and h.cards[0] in answer]
        return {c for n in need for c in n if c in colours[i] and sum(c in u for u in up) <= n[c]}
    for i in list(ids):
        if i not in rest or not (short := scarce(i)):
            continue
        for q in sorted(rest - set(ids), key=lambda q: (len(colours[q]), q)):
            if not colours[q] < colours[i] or short <= colours[q]:
                continue
            some = [*(x for x in ids if x != i), q]
            p = t.go([s for s in t.legal if s.id in some], [])
            if p is None or not p.explicit or {s.id for s, _c in p.taps} != set(some) or t.refused(t.written(p)) or any(p.left.values()) \
                    or any(a > b for a, b in zip(t.dear([s for s, _c in p.taps]), t.dear(taps))) or not set(keep) <= set(t.kept(rows, *t.used(p))):
                continue
            ids, best = some, p
            break
    return best


def _other_price(ctx: Any, name: str) -> list[str]:
    from . import payment, unpayable
    rules = [unpayable.TAGS.sub("", str(r)).strip() for r in payment._card(ctx, name).get("rules") or []]
    return [r for r in rules if unpayable.OTHERWISE.search(r) or unpayable.KEYWORD.match(r)]


def _back(t: _Till, keep: list, rows: list) -> Any:
    """A spell that untaps our rocks is paid with them, and the fewest others (F-177's neighbour, payment.UNTAPS), or None."""
    from . import payment
    if t.ability or t.cost.x or any(e.isupper() for e in t.entries) or +t.pool:
        return None
    what = next((m[1].lower() for x in payment._card(t.ctx, t.request.card).get("rules") or [] if (m := payment.UNTAPS.match(re.sub(r"<[^>]+>", "", str(x)).strip()))), None)
    if what is None:
        return None
    back = {str(p.id) for p in t.me.battlefield if what.startswith("nonland") and not p.is_land or "creatures" in what and p.is_creature
            or "artifacts" in what and "Artifact" in ((p.card or {}).get("types") or [])}
    legal = [s for s in t.legal if not s.sac and s.entry and s.id in {str(p.id) for p in t.me.battlefield}]
    rest = sorted({s.id for s in legal if s.id not in back})
    for n in range(min(len(rest), 2) + 1):
        for some in combinations(rest, n):
            p = t.go([s for s in legal if s.id in back or s.id in some], [])
            if p is not None and t.written(p) and set(keep) <= set(t.kept(rows, t.used(p)[0] - back, t.used(p)[1])):
                return p
    return None


def pay(ctx: Any, request: Request, book: tuple | None = None, given: str | None = None) -> Paid:
    """See the module's words."""
    from . import payment, resources
    book = holds(ctx, request) if book is None else book
    if not (payment.parse_cost(request.cost).total or payment.parse_cost(request.cost).x):
        return Paid(given, given=given, why="it costs no mana")
    t = _Till(ctx, request, book, given)
    if t.price is None:
        return Paid(given, given=given, why="its X is not ours to say")
    why = t.broken(given)
    new, rows, held, spare = _search(t, given, bool(why)) if not (t.cost.x and not given) else (None, [], [], [])
    if why and new is not None and t.refused(t.written(new)):
        # one of the sources that payment named did not pay: each is left out in turn
        ids = dict.fromkeys(e.partition(":")[0] for b in request.undone for e in b.split(",") if e)
        new = next((p for i in ids if (p := t.go([s for s in t.legal if s.id != i], [])) is not None and t.written(p) and not t.refused(t.written(p))), None)
        held = t.kept(rows, *t.used(new)) if new is not None else []
    if why and new is None:
        return Paid(None if "cannot be activated" in why else given, given_up=tuple(h for h in book if h.rank == DEBT and h.kind != "life") if "debt" in why else (), given=given,
                    open=tuple(spare), why=f"{why}, and nothing else pays it")
    if new is not None and not why:
        why = "it keeps more"
    if new is None and not given and request.mode in ("flashback", "escape"):
        p = t.go(t.legal, [])                           # the engine takes the sources as they come
        new, why = (p, "named, for the engine takes what comes first") if p is not None and t.written(p) else (None, why)
        held = t.kept(rows, *t.used(new)) if new is not None else held
    taps = [s for s, _c in new.taps] if new is not None else t.taps if given else []
    if (p := _back(t, held, rows)) is not None:
        new, why = p, "what it untaps pays for it"
    elif (p := _whole(t, taps, held, rows, given)) is not None:
        new, why = p, "what lasts pays for it"
    if why != "what it untaps pays for it" and (p := _narrow(t, new, held, rows, given)) is not None:
        new, why = p, "what makes more colours stays untapped"
    plan = t.written(new) if new is not None else given
    if new is not None and plan is None:
        new, plan, why = None, given, "as given"
    used = t.used(new) if new is not None else ({s.id for s in t.taps}, Counter(resources.WORD_COLOUR[e] for e in t.entries if e in resources.WORD_COLOUR)) if given else None
    left = set(t.kept(rows, *used)) if used is not None else set(range(len(rows)))
    hard = tuple(h for h in book if h.rank == DEBT and h.kind != "life")
    return Paid(plan, hard + tuple(x[0] for i, x in enumerate(rows) if i in left), tuple(x[0] for i, x in enumerate(rows) if i not in left), tuple(spare),
                why if new is not None else "as given" if given else "the engine pays", given)


__all__ = ["Hold", "Mana", "Paid", "Request", "beside", "brought", "can_pay", "exact", "holds", "mana_of", "pay", "serves"]
