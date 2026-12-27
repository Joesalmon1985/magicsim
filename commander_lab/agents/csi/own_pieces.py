"""Which cards of ours are the pieces of a win that is near, and that they are not given up for something smaller.

The frozen layers keep a line's pieces from being pitched, imprinted or discarded by ``st.statuses``, the lines of data/cedh/lines.toml:
none for RogSi and Hashaton (tr-r17 ia-fresh-02 seat 1 row 170: Thassa's Oracle exiled for Force of Will, Tainted Pact and the
mana for both ready for the next turn). Filling that list would change tutoring and development too, so protection reads this module.
The lines are ``st.statuses``' where that is filled, else those of data/csi/six-lines.toml, which the threat clock reads as well.

``Reading.turns`` is how many turns of ours the nearest win takes with the cards we hold: every piece at hand or found by a tutor
we hold, paid with our sources untapped, one land drop a turn and the fast mana of the hand. A card is worth the turns
that win moves away without it, so a spare copy, a piece another line replaces and a piece of a win that is lost anyway are free
to go. Only what the seat sees is read, and only when a card of ours is asked for.
"""

from __future__ import annotations

import copy
import re
import tomllib
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any

from ..competitive.combo import hand_cost_prompt
from ..competitive.mana import ManaPlan, ManaSource, build_plan, can_pay_with_hand, hand_fast_mana_units, parse_cost, source_options
from ..competitive.plans import BLOCKED, BREACH, load_lines, tutor_can_find
from ..competitive.roles import role_of
from ..generalist.core import Recommendation, choice_key
from ..generalist.specialists import target_intent
from .cardfacts import is_blue
from .decks import new_deck_of

SIX = Path(__file__).resolve().parents[3] / "data/csi/six-lines.toml"
FAR = 99.0
NEAR = 4.0                   # a win further off than this is no reason to keep a card from its use now
LOSS = 1.0                   # turns the win must move away for the card to be kept
DROPS = 3                    # land drops looked ahead
SHORT = 2.0                  # turns for each mana still short then: about one card in two or three is a source
ESCAPE = 3                   # other graveyard cards an escape under Underworld Breach exiles
ENTERS = re.compile(r"^when(?:ever)? \{this\} enters", re.I)
COPIES = re.compile(r"^create a token that's a copy of target ((?:nonland )?\w+)(?: you control)?[.,]", re.I)
TO_EXILE = re.compile(r"whenever you discard a card, exile that card", re.I)      # Necropotence
STAYS_TAPPED = re.compile(r"doesn't untap during your untap step", re.I)
PITCH = re.compile(r"exile (a|two) blue cards? from your hand rather than pay", re.I)
SELECTED = re.compile(r"\(selected ([1-9]\d*) of ", re.I)
WHY = "a piece of our own win"


@dataclass(frozen=True)
class Line:
    id: str
    pieces: tuple[str, ...]
    free: frozenset[str] = frozenset()       # not cast (discarded)
    yard: frozenset[str] = frozenset()       # they have to lie in the graveyard
    outlets: tuple[str, ...] = ()            # one of these is needed as well
    mana: str = ""
    life: int = 0


@lru_cache(maxsize=None)
def _added(deck: str) -> tuple[Line, ...]:
    with SIX.open("rb") as h:
        data = tomllib.load(h)
    also = set((data["decks"].get(deck) or {}).get("also") or ())
    shared = {ln.id: Line(ln.id, tuple(ln.pieces), mana=ln.mana) for ln in load_lines() if ln.id in also}
    return (*shared.values(), *(Line(r["id"], tuple(r["pieces"]), frozenset(r.get("free", ())), frozenset(r.get("yard", ())),
                                     mana="{%d}" % r["mana"] if r.get("mana") else "", life=r.get("life", 0))
                                for r in data["lines"] if r["deck"] == deck and r["outcome"] == "win" and not r.get("hand")))


def lines(ctx: Any) -> tuple[Line, ...]:
    st = getattr(ctx, "cedh", None)
    known = list(getattr(st, "statuses", None) or ())
    if known:
        return tuple(Line(s.line.id, tuple(s.line.pieces), outlets=tuple(s.line.outlets), mana=s.line.mana) for s in known
                     if s.line.outcome in ("win", "engine") and s.stage != BLOCKED)
    deck = new_deck_of((getattr(ctx, "csi_deck", None) or ((), ()))[1])
    return _added(deck) if deck else ()


def fuel(ctx: Any, name: str) -> tuple[int, list[str]]:
    """How many blue cards the spell exiles instead of its mana, and those of our hand (0 for a spell without that cost)."""
    cat = ctx.catalogue
    text = " ".join(str(r) for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or ())
    m = PITCH.search(text)
    if not m:
        return 0, []
    blue, itself = [], False
    for h in ctx.view.hand:
        if h.name == name and not itself:
            itself = True
        elif not h.is_land and is_blue(h.card):
            blue.append(h.name)
    return (2 if m[1].lower() == "two" else 1), blue


class Reading:
    """Our own win as it stands, with and without a card."""

    def __init__(self, ctx: Any, gone: tuple[str, ...] = ()):
        self.ctx, self.cat, self.lines = ctx, ctx.catalogue, lines(ctx)
        me = ctx.view.me
        self.hand = [h.name for h in ctx.view.hand]
        for n in gone:
            if n in self.hand:
                self.hand.remove(n)
        self.field = [p.name for p in me.battlefield]
        self.yard = {str(g.get("name")) for g in me.graveyard or () if isinstance(g, dict)} | set(gone)
        commanders = (getattr(ctx, "csi_deck", None) or ((), ()))[1] or ()
        self.command = {c for c in commanders if c not in self.field and c not in self.yard and c not in self.hand}
        self.commanders = set(commanders)
        self.life = int(me.life or 0)
        self._plans: dict[tuple, ManaPlan] = {}
        self._now: float | None = None

    def _card(self, name: str) -> dict:
        return (self.cat.get(name) if self.cat is not None else None) or {}

    def _cost(self, name: str) -> str:
        return str(self._card(name).get("mana_cost") or "")

    # -- mana --------------------------------------------------------------------------------------------------------
    def _untapped(self, field: tuple[str, ...]) -> ManaPlan:
        """Our permanents as our next turn finds them."""
        if field not in self._plans:
            view, left, perms = copy.copy(self.ctx.view), list(field), []
            for p in self.ctx.view.me.battlefield:
                if p.name not in left:
                    continue
                left.remove(p.name)
                stays = p.tapped and any(STAYS_TAPPED.search(str(r)) for r in p.rules or (p.card or {}).get("rules") or ())
                perms.append(replace(p, tapped=stays, summoning_sick=False))
            view.me = copy.copy(view.me)
            view.me.battlefield = perms
            self._plans[field] = build_plan(view, self.cat, getattr(self.ctx.profile, "colors", "") or "")
        return self._plans[field]

    def _pay_turn(self, cost: str, hand: list[str], used: set[str], field: tuple[str, ...]) -> float:
        """The first of our coming turns that pays ``cost``: 1 for the next one (or this)."""
        need = parse_cost(cost)
        if not need.total:
            return 1.0
        base = self._untapped(field)
        view = copy.copy(self.ctx.view)
        spare = [n for n in hand if n not in used]
        view.hand = [h for h in self.ctx.view.hand if h.name in spare]
        fast = hand_fast_mana_units(view, base, used)[1]
        opts = {n: o for n in sorted(set(spare)) if "Land" in (self._card(n).get("types") or ())
                and (o := source_options(n, list(self._card(n).get("rules") or ()), identity=frozenset(getattr(self.ctx.profile, "colors", "") or "WUBRG")))}
        best = 0
        for k in range(1, DROPS + 1):
            for some in combinations(opts, min(k, len(opts))):
                plan = ManaPlan(sources=[*base.sources, *(ManaSource(id=f"hand:{n}", name=n, options=opts[n]) for n in some)], life=base.life, kinnan=base.kinnan)
                if can_pay_with_hand(plan, need, fast):
                    return float(k)
                best = max(best, plan.total)
            if k >= len(opts):
                break
        return DROPS + SHORT * max(1, need.total - best - len(fast))

    # -- lines -------------------------------------------------------------------------------------------------------
    def _line(self, ln: Line, hand: list[str], field: tuple[str, ...], yard: set[str], command: set[str], copies: bool = True) -> float:
        if self.life < ln.life:
            return FAR
        cost, used, missing, escapes = ln.mana, set(), [], 0
        wants = list(ln.pieces)
        if ln.outlets and not any(o in hand or o in field or o in command for o in ln.outlets):
            wants.append(ln.outlets[0])
        for n in wants:
            enters = any(ENTERS.match(str(r)) for r in self._card(n).get("rules") or ())
            if n in ln.yard:
                if n not in yard:
                    return FAR
            elif n in field and not enters:
                continue
            elif copies and n in field and (twin := self._copier(n, hand, used)):
                used.add(twin)                  # a copy of it enters as well
                cost += self._cost(twin)
            elif n in command:
                cost += self._cost(n)
            elif n in hand:
                used.add(n)
                cost += "" if n in ln.free else self._cost(n)
            elif n in yard and (BREACH in hand or BREACH in field) and len(yard) >= (ESCAPE + 1) * (escapes + 1):
                escapes += 1
                cost += self._cost(n)
                if BREACH in hand and BREACH not in used and BREACH not in ln.pieces:
                    used.add(BREACH)
                    cost += self._cost(BREACH)
            elif n in yard or n in self._exile():
                return FAR
            else:
                missing.append(n)
        if not missing:
            return self._pay_turn(cost, hand, used, field)
        if len(missing) > 1:
            return FAR
        finds = [t for t in hand if t not in used and tutor_can_find(t, missing[0], self.cat)]
        if not finds:
            return FAR
        t = min(finds, key=lambda t: (parse_cost(self._cost(t)).total, t))
        return 1.0 + self._pay_turn(cost + self._cost(missing[0]), hand, used | {t}, field)

    def _copier(self, name: str, hand: list[str], used: set[str]) -> str | None:
        """A card of the hand that makes one more of this permanent of ours, whose entering is what wins: Flash Photography beside Thassa's Oracle in play, with
        Demonic Consultation in hand, is the second win (F-352, tr-r24 ia-seen-03 s2 row 320: discarded as least useful)."""
        kinds = {"permanent", "nonland permanent", *(str(x).lower() for x in self._card(name).get("types") or ())}
        for n in hand:
            m = next((m for r in self._card(n).get("rules") or () if (m := COPIES.search(str(r)))), None)
            if n != name and n not in used and m and m[1].lower() in kinds:
                return n
        return None

    def _exile(self) -> set[str]:
        return {str(c.get("name")) for c in getattr(self.ctx.view, "my_exile", None) or () if isinstance(c, dict)}

    def _turns(self, hand: list[str], field: tuple[str, ...], yard: set[str], command: set[str]) -> float:
        # a card that copies the piece is one way among others: the search that finds what is missing may be there first (tr-r22 ia-seen-16 BlueFarm row 259)
        return min((self._line(ln, hand, field, yard, command, copies) for ln in self.lines for copies in (True, False)), default=FAR)

    @property
    def turns(self) -> float:
        if self._now is None:
            self._now = self._turns(self.hand, tuple(self.field), self.yard, self.command)
        return self._now

    def without(self, *names: str, to: str = "exile") -> float:
        """The same once these cards have left our hand (or the battlefield) for the graveyard or exile."""
        hand, field, yard, command = list(self.hand), list(self.field), set(self.yard), set(self.command)
        for n in names:
            (hand if n in hand else field).remove(n)
            if n in self.commanders:
                command.add(n)
            elif to == "graveyard":
                yard.add(n)
        return self._turns(hand, tuple(field), yard, command)

    def loss(self, *names: str, to: str = "exile") -> float:
        """The turns our win moves away without them; 0 while no win is near."""
        if self.turns > NEAR or not all(n in self.hand or n in self.field for n in names):
            return 0.0
        return max(0.0, self.without(*names, to=to) - self.turns)

    def keeps(self, *names: str, to: str = "exile") -> bool:
        return self.loss(*names, to=to) >= LOSS


def pitch_takes_a_piece(ctx: Any, name: str) -> bool:
    """The blue cards the spell exiles instead of its mana could only be pieces of a win of ours that is near."""
    need, blue = fuel(ctx, name)
    if not need or len(blue) < need:
        return False
    now = Reading(ctx, (name,))            # the spell itself is spent either way
    return now.turns <= NEAR and all(now.keeps(*some) for some in combinations(sorted(set(blue)) if len(set(blue)) >= need else blue, need))


def _already(ctx: Any) -> tuple[str, ...]:
    """The cards this prompt has taken so far: the observation still shows them in our hand."""
    msg = str(ctx.req.message or "")
    if not SELECTED.search(msg):
        return ()
    offered, out = [str(c.get("name")) for c in ctx.choices], []
    for h in ctx.view.hand:
        if h.name in offered:
            offered.remove(h.name)
        elif "blue" not in msg.lower() or is_blue(h.card):
            out.append(h.name)
    return tuple(out[:int(SELECTED.search(msg)[1])])


def waits(ctx: Any, c: dict) -> str | None:
    """Why this cast waits: its mana is not there, and only a piece of a win of ours that is near could be exiled for it instead."""
    name = str(c.get("name") or "")
    if c.get("action") != "cast" or name not in {h.name for h in ctx.view.hand} or not fuel(ctx, name)[0]:
        return None
    st, cost = getattr(ctx, "cedh", None), str(role_of(name, ctx.catalogue).get("cost") or c.get("mana_cost") or "")
    if st is not None and cost and st.mana.can_pay(parse_cost(cost)):
        return None
    return f"{name} waits: only {WHY} could be exiled for it" if pitch_takes_a_piece(ctx, name) else None


def guard(player: Any, ctx: Any, kind: str) -> list[Recommendation]:
    """Vetoes on giving up a piece: the answer that would exile one is not cast unless it stops a win now (level 2), and of the cards
    asked for any other goes first. The seven kept at cleanup were chosen together and stand (specialist._keep_seven). When only pieces are offered all of them are vetoed alike, and the one we lose least by goes."""
    if player.goldfish or getattr(ctx, "csi_seven", False) or not ctx.choices or int(ctx.view.turn or 0) < 1:
        return []
    rec = player.csi.rec
    if kind == "priority":
        return [rec({"choice": choice_key(c)}, -150.0, why, csi_level=3, any_payment=True) for c in ctx.choices if (why := waits(ctx, c))]
    if kind != "target" or len(ctx.choices) < 2:
        return []
    hand, field = {str(h.id): h.name for h in ctx.view.hand}, {str(p.id): p.name for p in ctx.view.me.battlefield}
    keys, what = [str(choice_key(c)) for c in ctx.choices], target_intent(ctx)[0]
    if all(k in hand for k in keys) and (what == "discard" or hand_cost_prompt(ctx, set(hand))):
        where, to = hand, "graveyard" if what == "discard" else "exile"
    elif what == "sacrifice" and all(k in field for k in keys):
        where, to = field, "graveyard"
    else:
        return []
    if to == "graveyard" and where is hand and any(TO_EXILE.search(str(r)) for p in ctx.view.me.battlefield for r in p.rules or (p.card or {}).get("rules") or ()):
        to = "exile"
    now = Reading(ctx, _already(ctx))
    if now.turns > NEAR:
        return []
    out = []
    for c, k in zip(ctx.choices, keys):
        lost = now.loss(where[k], to=to)
        if lost >= LOSS:
            out.append(rec({"choice": choice_key(c)}, -150.0 - min(lost, 50.0), f"keep {where[k]}: {WHY}, {now.turns:.0f} turns away with it", csi_level=4))
    return out


__all__ = ["NEAR", "Reading", "fuel", "guard", "lines", "pitch_takes_a_piece", "waits"]
