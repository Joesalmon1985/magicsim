"""A win by what our creatures do as they enter: shared operations and the search over them.

The parts are known by their rules text, never by name:

* a *token maker* turns a creature card we discard into a token copy for a "may pay" cost (Hashaton);
* a *revealer* puts the creatures it finds in our library onto the battlefield, as many as we have opponents (Dack Fayden);
* an *emptier* exiles our library as it enters (Leveler); a *checker* wins when the library is small enough (Thassa's Oracle);
* *discard outlets* (a tap ability, a mana ability that discards the hand, a draw-then-discard spell), *reanimation* (any
  creature card in a graveyard, or the top one of ours), *burials* (a card from the library to the graveyard), tutors, and
  spells that exile our library (Demonic Consultation, Tainted Pact).

``solve(pos)`` answers "is there a win from here, and by which steps?". It works in two parts: ``_ways`` looks for the steps
that matter (zones, stack and timing; mana only as an upper bound), cheapest first; ``_fund`` then finds an order of real mana
moves (land, rocks, rituals, exact payments) that pays for them. Our own triggers and spells are on a stack that resolves from
the top, so a line may start from any point of itself: on another player's turn, with a trigger waiting, under a split second
spell (Lion's Eye Diamond is a mana ability).

Where the essential cards are is part of the position: the revealer finds only creatures still in the library, and no more than
we have opponents; when more creatures are there than it takes, the line is not claimed. ``chance`` counts cards drawn unseen on
the way (Careful Study may draw the piece the revealer needs); a line below ``LEAST`` is not played. A spell that exiles our library
until a named card comes is also a search for that card, and what lay above it is gone: ``named`` is the chance that this went well
(Demonic Consultation exiles six cards unseen first). Such a line is found whatever its odds; ``better_now`` says when it is played.

An opponent's answer is not foreseen: the coordinator and the interaction part weigh it when it comes.
"""

from __future__ import annotations

import heapq
import re
from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations, permutations
from math import comb
from types import SimpleNamespace
from typing import Any, Iterable

from . import modules as M
from . import resources as R
from . import win_search as W

LEAST = 0.85                    # a line that rests on unseen cards is played from this chance on
MAX_WAYS = 700                  # sets of steps looked at
MAX_WAYS_LIVE = 2400            # against opponents: a tutor, its copy and both cards they find (F-049) come after about 1100, in 0.04 s
MAX_FUND = 40                   # ways handed to the mana search
MAX_TRIES = 250                 # positions of one mana search
MAX_STEPS = 13


# ---- what a card is ------------------------------------------------------------------------------------------------

_NONE = SimpleNamespace(kind="", enters="", mana=0, shield="", aim="", flash=False, drop=0, regain="")
REGAIN = "return target creature card"
_CACHE: dict = {}
_COST = r"((?:\{[^}]+\})+)"


def role(card: dict | None) -> SimpleNamespace:
    """What the card does here. ``enters``: '', 'reveal', 'empty', 'check'. ``kind`` for the rest, with its numbers."""
    if not card:
        return _NONE
    key = (tuple(map(str, card.get("rules") or ())), tuple(card.get("types") or ()), card.get("mana_value"))      # all that is read below
    if key in _CACHE:
        return _CACHE[key]
    r = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(x)).replace("&bull", " ")).strip() for x in card.get("rules") or []]
    low = " ".join(r).lower()
    types = set(card.get("types") or [])
    o = SimpleNamespace(kind="", enters="", mana=0, cost="", life=0, types=(), draw=0, back=0, drop=0, gain="", colours="",
                        split="split second" in low, instant="Instant" in types, fast="Instant" in types or any(x.lower() == "flash" for x in r),
                        flash="cast spells this turn as though they had flash" in low, creature="Creature" in types, mv=None, text="", shared=False, dig=False, six=0, regain="",
                        saves="you can't lose the game this turn" in low)
    # a shield keeps opponents from answering; what one of them must be aimed at: a card in a graveyard, an ability on the stack
    o.aim = "grave" if "target card in a graveyard" in low else "ability" if "target activated or triggered ability" in low else ""
    o.shield = ("split" if o.split and (o.aim or "target" not in low) else
                "quiet" if "opponents can't cast spells this turn" in low and "target" not in low else
                "one" if "target player can't cast spells this turn" in low else "") if o.instant else ""         # one player's: hush_one.py
    life = re.search(r"you lose (\d+) life", low)
    o.life = int(life[1]) if life else 0
    spell = bool({"Instant", "Sorcery"} & types)
    m = re.search(r"whenever you discard a creature card, you may pay " + _COST + r"\. if you do, create a tapped token that's a copy", low)
    if m:
        o.kind, o.cost = "tokens", m[1].upper()
    elif o.creature:
        if re.search(r"when \{this\} enters, reveal cards from the top of your library until you reveal x creature cards, where x is the number of "
                     r"opponents[^.]*\. put those creature cards onto the battlefield", low):
            o.enters = "reveal"
        elif re.search(r"when \{this\} enters, exile all cards from your library", low):
            o.enters = "empty"
        elif re.search(r"when \{this\} enters, .*number of cards in your library, you win the game", low):
            o.enters = "check"
    elif re.search(r"discard your hand, sacrifice \{this\}: add three mana of any one color", low):
        o.kind = "diamond"
    elif not spell and (m := re.search(r"\{t\}, discard a card: ([^|]*?token)", low)):
        o.kind, o.text = "outlet", "discard a card"
        m = re.search(_COST + r", \{t\}, sacrifice \{this\}: " + REGAIN + " from your graveyard to your hand", low)
        o.regain = m[1].upper() if m else ""            # its other ability, once: a creature card of our graveyard comes back
    elif spell and "exile the top six cards of your library, then reveal cards from the top of your library until you reveal a card with the chosen name" in low:
        o.kind, o.six = "exiler", 6
    elif spell and "exile the top card of your library. you may put that card into your hand unless it has the same name" in low:
        o.kind, o.dig = "exiler", True      # each card is seen before we take it or go on
    elif spell and "put target creature card from a graveyard onto the battlefield under your control" in low:
        o.kind = "raise"
    elif spell and "return the top creature card of your graveyard to the battlefield" in low:
        o.kind = "raise_top"
    elif spell and re.search(r"search your library for a card, put that card into your graveyard", low):
        o.kind = "bury"
    elif spell and re.search(r"search your library for a card, put (?:that card|it) into your hand", low):
        o.kind = "tutor"
    elif spell and (m := re.search(r"search your library for an? ([a-z ]*?)card,.* put (?:that card|it) on top", low)):
        o.kind, o.types = "top", tuple(t.capitalize() for t in re.findall(r"artifact|enchantment|instant|sorcery|creature", m[1]))
    elif spell and "choose two target players. each of them searches their library for a card, then shuffles and puts that card on top" in low:
        o.kind, o.shared = "top", True
    elif not spell and (m := re.search(_COST + r", \{t\}, remove a wish counter from \{this\}: search your library for a card, put it into your hand", low)):
        o.kind, o.cost, o.text = "wish", m[1].upper(), "remove a wish counter"
    elif not spell and "land" not in {t.lower() for t in types} and re.search(r"-3: search your library for an artifact card with mana value 1 or less", low):
        o.kind, o.types, o.mv, o.text = "walker", ("Artifact",), 1, "search your library"
    elif spell and (m := re.search(r"^(?:add )((?:\{[wubrgc]\})+)\.", low)):
        o.kind, o.gain = "ritual", "".join(re.findall(r"\{(\w)\}", m[1])).upper()
        t = re.search(r"threshold[^a-z]*(?:mdash;?)?[^a-z]*add ((?:\{[wubrgc]\})+) instead", low)
        o.more = "".join(re.findall(r"\{(\w)\}", t[1])).upper() if t else ""
    elif spell and (m := re.search(r"^(?:you may cast spells this turn as though they had flash\. )?draw (a|two|three) cards?", low)) and "target" not in low:
        o.kind, o.draw = "draw", {"a": 1, "two": 2, "three": 3}[m[1]]
        o.drop = 2 if "then discard two cards" in low else 0
        o.back = 2 if "then put two cards from your hand on top of your library" in low else 0
        if not (o.drop or o.back or o.flash):
            o.kind = ""
    elif spell and "search your library for three cards and reveal them. target opponent chooses one. put that card into your hand and the rest into your graveyard" in low:
        o.kind = "pile"
    elif spell and "search target opponent's library for a card and exile it face down" in low and "you may look at and play that card" in low:
        o.kind = "grasp"
    elif spell and low.startswith("copy target instant or sorcery spell"):
        o.kind = "copy"
    if (m := re.search(r"transmute " + _COST, low)):
        o.kind, o.cost, o.mv, o.text = "transmute", m[1].upper(), int(card.get("mana_value") or 0), "transmute"
    if not types & {"Creature", "Land"} and not spell and any("{T}" in a.text and a.effect.lower().startswith("add ") for a in M.abilities(r)):
        o.mana = 1
    _CACHE[key] = o
    return o


def deck_can(cards: Iterable[str], cat: Any) -> bool:
    """The decklist holds a revealer or a token maker together with an emptier and a checker."""
    if cat is None:
        return False
    got = [role(cat.get(n)) for n in cards]
    have = {g.enters for g in got}
    return {"empty", "check"} <= have and ("reveal" in have or any(g.kind == "tokens" for g in got))


def can_be_forced(cat: Any, name: str) -> bool:
    return bool(role(cat.get(name)).enters)


# ---- the position --------------------------------------------------------------------------------------------------

_SPHERE = re.compile(r"if a land is tapped for two or more mana, it produces \{c\} instead", re.I)
_PER_SPELL = re.compile(r"each spell a player casts costs \{1\} more to cast for each other spell that player has cast this turn", re.I)
_DISCARD_OFF = re.compile(r"whenever you discard a card, exile that card from your graveyard", re.I)
_GRAVE_OFF = re.compile(r"(?:card|creature) would (?:be put into a[^.]*graveyard|die)[^.]*exile it instead", re.I)


class Table(W.Pos):
    """A position with what this search needs beside it: graveyard order, our stack, timing."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: tuple = ()              # ours, bottom first: ('token', card) ('reveal',) ('empty',) ('check',) ('spell', name, target)
        #                                     ('cast', creature) ('other', name): a creature spell; anything else of ours, or a passing trigger
        self.top_creature: str | None = None    # the top creature card of our graveyard, when known
        self.flash_now = False              # spells as though they had flash this turn
        self.theirs: frozenset = frozenset()    # creature cards in opponents' graveyards
        self.sphere = self.per_spell = self.no_graves = self.no_enter = self.no_discards = False
        self.known_top: tuple = ()          # cards we put on top of the library ourselves
        self.away: frozenset = frozenset()  # cards counted with the hand that we may play from exile: never discarded
        self.saga: tuple = ()               # artifacts of which one is put into play as our next turn begins
        self.ordered = True                 # the engine names triggers when it asks for their order
        self.naming = True                  # a spell that exiles our library may be a search as well

    def _read(self, skip: Any) -> list:
        got = super()._read(skip)
        if self.sphere:
            got = [replace(s, units=(R.COLOURLESS,), prompt=False) if s.land and len(s.units) > 1 else s for s in got]
        return got

    def copy(self) -> "Table":
        p = super().copy()
        p.__class__ = Table
        return p

    def key(self) -> tuple:
        return super().key() + (self.stack, self.casts_now, self.flash_now)


def from_pos(p: W.Pos) -> Table:
    t = Table.__new__(Table)
    Table.__init__(t)
    t.__dict__.update(p.__dict__)
    t.inf = False
    for owner, bf in [(True, p.bf)] + [(False, o.battlefield) for o in p.opps]:
        for q in bf:
            text = " ".join(str(r) for r in q.rules or (q.card or {}).get("rules") or [])
            t.sphere |= bool(_SPHERE.search(text))
            t.per_spell |= bool(_PER_SPELL.search(text))
            t.no_graves |= bool(_GRAVE_OFF.search(text)) and (owner or "you" not in text.lower() or "opponent" in text.lower())
            t.no_enter |= M.no_enter_triggers([text])
            t.no_discards |= owner and bool(_DISCARD_OFF.search(text))       # Necropotence: a token of the card still comes
    t._src = None
    return t


def alive(pos: W.Pos) -> int:
    return sum(1 for o in pos.opps if getattr(o, "alive", True))


# ---- the steps that matter -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class K:
    """The state of a line without its mana."""
    hand: tuple
    lib: frozenset
    left: int
    gy: tuple                       # creature cards of our graveyard that matter, the top one last
    top_known: bool
    bf: frozenset                   # our permanents with a part here, by name; 'x used' for a spent one
    stack: tuple
    life: int
    flash: bool = False
    known: tuple = ()               # known top cards of the library
    unseen: int = 0                 # cards that left the library unseen
    chance: float = 1.0
    named: float = 1.0              # the part of ``chance`` that a named card was not among the first six
    found: int = 0                  # searches made for a card (tutors, transmute, Wishclaw, Tezzeret)
    need: int = 0                   # mana the steps cost
    gain: int = 0                   # mana Lion's Eye Diamond gave
    odd: int = 0                    # times the library was given up with no win check on the stack yet
    steps: tuple = ()

    def sig(self) -> tuple:
        return (self.hand, self.lib, self.gy, self.bf, self.stack, self.flash, self.known, self.gain, self.unseen, self.left == 0, self.odd, self.found)


def _total(cost: str) -> int:
    return R.parse(cost).total


def _less(hand: tuple, *names: str) -> tuple:
    h = list(hand)
    for n in names:
        if n in h:
            h.remove(n)
    return tuple(h)


class Search:
    def __init__(self, pos: Table, tutors: int = 2) -> None:
        self.pos, self.tutors = pos, tutors
        self.n_opp = alive(pos)
        self.cat = pos.card
        self.bodies = {n for n in pos.lib if "Creature" in (pos.card(n).get("types") or [])}
        self.bound = self._bound()
        self.won: list = []

    def role(self, name: str) -> SimpleNamespace:
        return role(self.cat(name))

    # -- an upper bound of the mana we can make
    def _bound(self) -> int:
        pos, most = self.pos, {}
        for s in pos.sources():
            most[s.key] = max(most.get(s.key, 0), s.amount - s.cost.total)
        n = sum(most.values()) + sum(pos.pool.values())
        lands = [x for x in pos.hand if "Land" in (self.cat(x).get("types") or [])]
        if pos.land_drop and pos.main and lands:
            n += 2 if any("{C}{C}" in str(self.cat(x).get("rules")) for x in lands) else 1
        n += sum(1 for p in pos.bf if p.is_land and not p.tapped and R.FETCH_RE.search(" ".join(map(str, pos.rules(p))).lower()))
        for x in pos.hand:
            r, c = self.role(x), self.cat(x)
            if r.kind == "ritual":
                n += max(0, max(len(r.gain), len(getattr(r, "more", ""))) - int(c.get("mana_value") or 0))
            elif r.mana and r.kind != "diamond":
                makes = 3 if "{C}{C}{C}" in str(c.get("rules")) else 2 if "{C}{C}" in str(c.get("rules")) else 1
                n += max(0, makes - int(c.get("mana_value") or 0))
        return n + (1 if any(self.role(x).mana for x in pos.hand) and any("three or more artifacts" in str(p.rules) for p in pos.bf) else 0)

    # -- helpers
    def present(self, k: K, n: int = 1) -> float:
        """The chance that ``n`` named cards we take to be in the library are there, after ``unseen`` cards left it unseen."""
        size = k.left + k.unseen
        if not k.unseen or size <= 0:
            return 1.0
        return comb(size - n, k.unseen) / comb(size, k.unseen) if size - n >= k.unseen else 0.0

    def cost(self, name: str) -> str:
        return W.cost_of(self.pos, name)

    def may_cast(self, k: K, name: str, casts: int) -> bool:
        h, c = self.pos.hate, self.cat(name)
        nc = "Creature" not in (c.get("types") or [])
        if h.spells_left <= casts or (name in self.pos.command and h.hand_only):
            return False
        ncs = sum(1 for s in k.steps if s.kind == "cast" and "Creature" not in (self.cat(s.name).get("types") or []))
        if nc and (h.noncreature_left <= ncs or int(c.get("mana_value") or 0) > h.mv_cap):
            return False
        if h.free_off and not _total(self.cost(name)):
            return False
        return True

    def sorcery(self, k: K) -> bool:
        return self.pos.main and not k.stack

    def step(self, k: K, st: W.Step, cost: str = "", **ch: Any) -> K:
        st.cost = cost
        return replace(k, need=k.need + _total(cost), steps=k.steps + (st,), **ch)

    def enter(self, k: K, name: str) -> K | None:
        """The creature enters under our control: its trigger goes on the stack."""
        e = self.role(name).enters
        if self.pos.no_enter:
            return None
        return replace(k, stack=k.stack + ((e,),)) if e else k

    # -- moves
    def moves(self, k: K) -> list[K]:
        out: list[K] = []
        pos, hate = self.pos, self.pos.hate
        top = k.stack[-1] if k.stack else None
        # what is on top resolves
        if top is not None:
            out += self.resolve(k, top)
        sorc = self.sorcery(k)
        casts = sum(1 for s in k.steps if s.kind == "cast")
        checks = any(s[0] == "check" for s in k.stack)
        maker = next((n for n in k.bf if self.role(n).kind == "tokens"), "")
        mine = set(k.hand) | (set(pos.command) - {s.name for s in k.steps if s.kind == "cast"})
        for n in sorted(mine):
            r = self.role(n)
            if not (r.kind or r.enters) or r.kind == "ritual":
                continue
            when = sorc or ((r.fast or k.flash) if "Land" not in (self.cat(n).get("types") or []) else False)
            if r.kind == "transmute":
                if sorc and not hate.no_search:
                    for t in self.wanted(k):
                        if int(self.cat(t).get("mana_value") or 0) == r.mv and t != n:
                            out.append(self.step(k, W.Step("transmute", n, picks=(t,), text="transmute"), r.cost, hand=_less(k.hand, n) + (t,),
                                                 lib=k.lib - {t}, left=k.left - 1, known=(), chance=k.chance * self.present(k), found=k.found + 1))
                continue
            if not when or not self.may_cast(k, n, casts):
                continue
            hand, cost = _less(k.hand, n), self.cost(n)
            if r.kind in ("tokens", "outlet", "diamond", "wish", "walker"):
                if n in k.bf or (r.kind in ("outlet", "diamond", "wish", "walker") and hate.artifacts_off and r.kind != "walker"):
                    continue
                if k.stack and not k.flash:
                    continue
                out.append(self.step(k, W.Step("cast", n), cost, hand=hand, bf=k.bf | {n}))
            elif r.enters:
                q = self.step(k, W.Step("cast", n), cost, hand=hand)
                q = self.enter(q, n)
                if q is not None and not k.stack:
                    out.append(q)
            elif r.kind == "exiler":
                # over the checker's trigger, or before it with the checker still to come
                if k.left and not hate.unknown and (checks or not k.stack and any(self.role(x).enters == "check" for x in hand)):
                    out.append(self.step(k, W.Step("cast", n), cost, hand=hand, stack=k.stack + (("spell", n, ""),), odd=k.odd + (not checks)))
                # or for a card: nothing else of the library is left to count on, so what ends the game is at hand
                near = {self.role(x).enters for x in (*hand, *k.gy)} | {"empty" for x in hand if self.role(x).kind == "exiler"}
                for t in self.wanted(k) if pos.naming and k.left > r.six + 1 and not k.stack and not hate.unknown else ():
                    if t != n and t not in k.known and {"check", "empty"} <= near | {self.role(t).enters, "empty" if self.role(t).kind == "exiler" else ""}:
                        out.append(self.step(k, W.Step("cast", n, picks=(t,)), cost, hand=hand, stack=k.stack + (("spell", n, t),), found=k.found + 1))
            elif r.kind == "raise":
                if hate.cage:
                    continue
                for t in sorted(set(k.gy) | pos.theirs):
                    if self.role(t).enters and k.life > int(self.cat(t).get("mana_value") or 0):
                        out.append(self.step(k, W.Step("cast", n, picks=(t,)), cost, hand=hand, stack=k.stack + (("spell", n, t),)))
            elif r.kind == "raise_top":
                if not hate.cage and (k.gy or any(self.role(x).kind == "diamond" for x in k.bf)):
                    out.append(self.step(k, W.Step("cast", n), cost, hand=hand, stack=k.stack + (("spell", n, ""),)))
            elif r.kind == "bury":
                if not hate.no_search and not pos.no_graves:
                    for t in sorted(x for x in k.lib if self.role(x).enters):
                        out.append(self.step(k, W.Step("cast", n, picks=(t,)), cost, hand=hand, stack=k.stack + (("spell", n, t),)))
            elif r.kind in ("tutor", "top"):
                if hate.no_search or (k.stack and not checks) or k.life <= r.life + 1:
                    continue
                if r.kind == "top" and not any(self.role(x).kind == "draw" for x in hand):
                    continue
                for t in self.wanted(k):
                    if t != n and (not r.types or set(r.types) & set(self.cat(t).get("types") or [])):
                        out.append(self.step(k, W.Step("cast", n, picks=(t,)), cost, hand=hand, stack=k.stack + (("spell", n, t),), found=k.found + 1))
            elif r.kind == "copy":
                # over a search of ours: the copy finds the other piece
                if top is not None and top[0] == "spell" and self.role(top[1]).kind in ("tutor", "bury") and not hate.no_search:
                    for t in self.wanted(k):
                        if t != top[2] and (self.role(top[1]).kind == "tutor" or self.role(t).enters):
                            out.append(self.step(k, W.Step("cast", n, picks=(t,)), cost, hand=hand, stack=k.stack + (("spell", n, t),), found=k.found + 1))
            elif r.kind == "draw":
                if hate.no_draw or k.left <= r.draw or (k.stack and not r.flash):
                    continue
                if r.drop and not any(self.role(x).enters for x in hand + k.known[:2]):
                    continue
                if r.drop or k.known or r.flash and not k.flash and any(not self.role(x).fast for x in hand if self.role(x).kind or self.role(x).enters):
                    out.append(self.step(k, W.Step("cast", n), cost, hand=hand, stack=k.stack + (("spell", n, ""),)))
        for n in sorted(k.bf):
            r = self.role(n)
            if r.kind == "outlet" and not hate.artifacts_off:
                for c in sorted(set(k.hand) - pos.away):
                    if self.role(c).enters:
                        q = self.step(k, W.Step("activate", n, picks=(c,), text=r.text), "", hand=_less(k.hand, c), bf=k.bf - {n} | {n + " used"})
                        out.append(self.discarded(q, (c,), maker))
                if r.regain and not k.stack:
                    for t in sorted(x for x in set(k.gy) if self.role(x).enters):
                        out.append(self.step(k, W.Step("activate", n, picks=(t,), text=REGAIN), r.regain, bf=k.bf - {n}, stack=(("regain", n, t),)))
            elif r.kind == "diamond" and not hate.artifacts_off:
                got = tuple(sorted(c for c in k.hand if self.role(c).enters and c not in pos.away))
                if not got and not k.stack and k.need <= self.bound:
                    continue
                orders = [got] if len(got) < 2 or not maker else [got, got[::-1]]
                for o in orders:
                    q = self.step(k, W.Step("diamond", n), "", hand=tuple(c for c in k.hand if c in pos.away), bf=k.bf - {n}, gain=k.gain + 3)
                    out.append(self.discarded(q, o, maker))
            elif r.kind == "wish" and sorc and not hate.no_search and not hate.artifacts_off:
                for t in self.wanted(k):
                    out.append(self.step(k, W.Step("activate", n, picks=(t,), text=r.text), r.cost, hand=k.hand + (t,), lib=k.lib - {t}, left=k.left - 1,
                                         known=(), bf=k.bf - {n}, chance=k.chance * self.present(k), found=k.found + (self.role(t).kind != "tutor")))
            elif r.kind == "walker" and sorc and not hate.no_search:
                for t in self.wanted(k):
                    if "Artifact" in (self.cat(t).get("types") or []) and int(self.cat(t).get("mana_value") or 0) <= r.mv:
                        out.append(self.step(k, W.Step("activate", n, picks=(t,), text=r.text), "", hand=k.hand + (t,), lib=k.lib - {t}, left=k.left - 1,
                                             known=(), bf=k.bf - {n} | {n + " used"}, chance=k.chance * self.present(k), found=k.found + 1))
        return out

    def discarded(self, k: K, cards: tuple, maker: str) -> K:
        """Creature cards went from the hand to the graveyard: the token maker's triggers wait, one for each."""
        gy = k.gy if self.pos.no_graves or self.pos.no_discards else k.gy + cards
        return replace(k, gy=gy, top_known=k.top_known if not cards else len(cards) == 1,
                       stack=k.stack + (tuple(("token", c) for c in cards) if maker else ()))

    def wanted(self, k: K) -> list[str]:
        """Library cards a search may be made for: a part of a line that we do not hold yet. With a card in hand that copies a spell, a
        tutor is one too: it and its copy bring both halves (F-049, tr-r22 ia-fresh-12 row 77: Wishclaw Talisman for Demonic Tutor, Twincast
        over it, seven mana of eight; the Talisman was cast as development instead)."""
        if k.found >= self.tutors:
            return []
        have = {self.role(n).kind for n in k.hand} | {self.role(n).kind for n in k.bf}
        ent = {self.role(n).enters for n in k.hand}
        out = []
        for n in sorted(k.lib):
            r = self.role(n)
            if r.enters and r.enters not in ent or r.kind in ("outlet", "diamond", "exiler", "raise", "raise_top", "bury") and r.kind not in have \
                    or r.kind == "tutor" and "copy" in have and "tutor" not in have and not r.types and not self.pos.goldfish:
                out.append(n)
        return out

    def resolve(self, k: K, top: tuple) -> list[K]:
        rest = k.stack[:-1]
        k0 = replace(k, stack=rest)
        what = top[0]
        if what in ("cast", "other"):
            q = self.step(k0, W.Step("resolve", top[1], text=what))
            if self.role(top[1]).kind in ("tokens", "outlet", "diamond", "wish", "walker"):
                q = replace(q, bf=q.bf | {top[1]})
            q = self.enter(q, top[1]) if what == "cast" else q
            return [q] if q is not None else []
        if what == "token":
            maker = next((self.role(n) for n in list(k.bf) + [p.name for p in self.pos.bf] if self.role(n).kind == "tokens"), None)
            no = self.step(k0, W.Step("resolve", top[1], text="decline"))
            if maker is None:
                return [no]
            q = self.enter(self.step(k0, W.Step("resolve", top[1], text="token"), maker.cost), top[1])
            return [q, no] if q is not None else [no]
        st = W.Step("resolve", top[1] if len(top) > 1 else "", text=what)
        if what == "regain":
            return [self.step(k0, replace(st, picks=(top[2],)), hand=k.hand + (top[2],), gy=_less(k.gy, top[2]))] if top[2] in k.gy else []
        if what == "empty":
            return [self.step(k0, st, lib=frozenset(), left=0, known=())]
        if what == "check":
            if k.left == 0 or self.devotion(k) >= k.left:
                self.won.append(self.step(k0, st))
            return []
        if what == "reveal":
            if self.pos.hate.cage:
                return []
            found = sorted(n for n in k.lib if n in self.bodies)
            if len(found) > self.n_opp:
                return []                   # some would stay behind, and we do not choose which
            parts = [n for n in found if self.role(n).enters]
            if len(parts) > 1 and not self.pos.ordered:
                return []                   # the order of their triggers would be a guess
            q = self.step(k0, st, lib=k.lib - set(found), left=k.left - len(found), known=(), chance=k.chance * self.present(k, len(parts)))
            if self.pos.no_enter:
                return []
            # we order them: the check under the emptier, a revealer (none here) above both
            for e in ("check", "empty", "reveal"):
                q = replace(q, stack=q.stack + tuple((e,) for n in parts if self.role(n).enters == e))
            return [q]
        name, target = top[1], top[2]
        r = self.role(name)
        st = W.Step("resolve", name, picks=(target,) if target else (), text="spell")
        if r.kind == "copy":
            return [self.step(k0, st, stack=rest + (("spell", rest[-1][1], target),))] if rest and rest[-1][0] == "spell" else []
        if r.kind == "exiler":
            if target:
                if target not in k.lib or k.left <= r.six + 1:
                    return []
                good = 1 - r.six / (k.left + k.unseen)
                return [self.step(k0, st, hand=k.hand + (target,), lib=frozenset(), left=k.left - r.six - 1, known=(), named=k.named * good,
                                  chance=k.chance * self.present(k) * good)]
            return [self.step(k0, st, lib=frozenset(), left=0, known=())]
        if r.kind == "raise":
            q = self.step(k0, st, gy=_less(k.gy, target), life=k.life - int(self.cat(target).get("mana_value") or 0))
            q = self.enter(q, target)
            return [q] if q is not None else []
        if r.kind == "raise_top":
            if not k.gy or not k.top_known or not self.role(k.gy[-1]).enters:
                return []
            q = self.enter(self.step(k0, st, gy=k.gy[:-1]), k.gy[-1])
            return [q] if q is not None else []
        if r.kind == "bury":
            return [self.step(k0, st, gy=k.gy + (target,), top_known=True, lib=k.lib - {target}, left=k.left - 1, known=(), chance=k.chance * self.present(k))]
        if r.kind in ("tutor", "wish", "walker", "transmute"):
            if target not in k.lib:
                return []
            return [self.step(k0, st, hand=k.hand + (target,), lib=k.lib - {target}, left=k.left - 1, known=(), life=k.life - r.life,
                              chance=k.chance * self.present(k))]
        if r.kind == "top":
            return [self.step(k0, st, known=(target,), life=k.life - r.life, chance=k.chance * self.present(k))]
        if r.kind == "draw":
            got = k.known[:r.draw]
            q = self.step(k0, st, hand=k.hand + got, known=k.known[r.draw:], lib=k.lib - set(got), left=k.left - r.draw,
                          unseen=k.unseen + r.draw - len(got), flash=k.flash or r.flash)
            if r.drop:
                maker = next((n for n in k.bf if self.role(n).kind == "tokens"), "")
                mine = sorted(set(c for c in q.hand if self.role(c).enters and c not in self.pos.away))
                out = []
                for c in [(a,) for a in mine] + [(a, b) for a in mine for b in mine if a != b]:
                    d = replace(q, hand=_less(q.hand, *c), steps=q.steps[:-1] + (W.Step("resolve", name, picks=c, text="spell"),))
                    out.append(self.discarded(d, c, maker))
                return out
            return [q]
        return [self.step(k0, st)]

    def devotion(self, k: K) -> int:
        return sum(len(re.findall(r"\{[^}]*U[^}]*\}", str((p.card or {}).get("mana_cost") or ""))) for p in self.pos.bf if not p.is_land)

    # -- the search
    def start(self) -> K:
        pos = self.pos
        keep = {n for n in set(pos.hand) if self.role(n).kind or self.role(n).enters}
        bf = set()
        for p in pos.bf:
            r = role(p.card)
            if r.kind in ("tokens", "outlet", "diamond", "wish", "walker"):
                used = r.kind in ("outlet", "wish") and p.tapped or r.kind != "tokens" and pos.off(p) or r.kind == "walker" and p.has("used loyalty")
                bf.add(p.name + (" used" if used else ""))
        gy = [n for n in sorted(pos.gy) if "Creature" in (pos.card(n).get("types") or [])]
        known = len(gy) <= 1
        if pos.top_creature in gy:
            gy.remove(pos.top_creature)
            gy.append(pos.top_creature)
            known = True
        hidden = max(0, len(pos.lib) - pos.lib_size)
        return K(hand=tuple(sorted(n for n in pos.hand if n in keep)), lib=pos.lib, left=pos.lib_size, gy=tuple(gy), top_known=known, bf=frozenset(bf),
                 stack=pos.stack, life=pos.life, flash=pos.flash_now, known=pos.known_top, unseen=hidden)

    def possible(self) -> bool:
        """A cheap necessary condition: a checker and a way to empty the library are in reach."""
        pos = self.pos
        if pos.no_enter or pos.hate.unknown:
            return False
        near = set(pos.hand) | pos.lib | pos.gy | pos.theirs | {s[-1] for s in pos.stack if len(s) > 1}
        ent = {self.role(n).enters for n in near} | {s[0] for s in pos.stack}
        if "check" not in ent:
            return False
        hot = [n for n in set(pos.hand) | {p.name for p in pos.bf}
               if self.role(n).enters or self.role(n).kind in ("outlet", "diamond", "raise", "raise_top", "bury", "tutor", "wish", "draw", "top", "transmute",
                                                              "exiler", "walker", "copy", "pile")]
        return bool(hot or pos.stack)

    def ways(self, most: int = MAX_WAYS) -> Iterable[K]:
        """Complete lines, the cheapest first."""
        heap = [(0.0, 0, self.start())]
        seen: dict = {}
        n = i = 0
        while heap and n < most:
            _c, _i, k = heapq.heappop(heap)
            s = k.sig()
            if seen.get(s, 99) <= k.need:
                continue
            seen[s] = k.need
            n += 1
            if len(k.steps) >= MAX_STEPS:
                continue
            for q in self.moves(k):
                if q.need > self.bound + q.gain or q.chance < LEAST * q.named or q.life < 1:
                    continue
                i += 1
                heapq.heappush(heap, (q.need - q.gain * 0.5 + 0.4 * len(q.steps) + 4 * q.odd + 6 * (1 - q.chance), i, q))
            while self.won:
                yield self.won.pop(0)


# ---- the mana ------------------------------------------------------------------------------------------------------

def _hand_imprint(pos: Table, keep: set) -> str:
    """What Chrome Mox may exile: a coloured card with no part in the line, blue or black first."""
    c = []
    for n in sorted(set(pos.hand) - keep):
        card = pos.card(n)
        cols = M.card_colours(card)
        if {"Artifact", "Land"} & set(card.get("types") or []) or not cols:
            continue
        r = role(card)
        c.append((bool(r.enters), bool(r.kind), not cols & {"U", "B"}, "U" not in cols, n))
    return min(c)[-1] if c and not min(c)[0] else ""


def _mana_moves(pos: Table, keep: set, sorc: bool, colours: set) -> list[tuple[W.Step, Table]]:
    """What makes mana and is no part of the line itself: the land drop, a fetch, rocks and rituals from hand."""
    out: list = []
    for p in pos.bf:
        m = R.FETCH_RE.search(" ".join(str(r) for r in pos.rules(p)).lower()) if p.is_land and not p.tapped else None
        if not m or pos.hate.no_search or pos.life < 3:
            continue
        kinds, seen = {m.group(1).capitalize(), m.group(2).capitalize()}, set()
        lands = [n for n in sorted(pos.lib) if "Land" in (pos.card(n).get("types") or []) and kinds & set(pos.card(n).get("subtypes") or [])]
        for n in lands:
            c = frozenset(R._produced(pos.card(n).get("rules") or []) & colours)
            if not c or c in seen:
                continue
            seen.add(c)
            q = pos.copy()
            q.leave(str(p.id))
            q.life -= 1
            q.lib, q.lib_size = q.lib - {n}, q.lib_size - 1
            W._enter_land(q, n)
            out.append((W.Step("crack", p.name, pid=str(p.id), picks=(n,), text="Search your library"), q))
    if sorc and pos.land_drop:
        for n in sorted(set(pos.hand)):
            if "Land" in (pos.card(n).get("types") or []):
                q = pos.copy()
                q.drop(n)
                q.land_drop = False
                W._enter_land(q, n)
                out.append((W.Step("land", n), q))
    for n in sorted(set(pos.hand) - keep):
        r, c = role(pos.card(n)), pos.card(n)
        if r.kind == "ritual":
            if not W.castable_now(pos, n):
                continue
            for st, q in _cast(pos, n)[:2]:
                gain = getattr(r, "more", "") if getattr(r, "more", "") and len(pos.gy) + len(pos.stack) >= 7 else r.gain
                q.pool = q.pool + Counter(gain)
                q.gy = q.gy | {n}
                out.append((st, q))
        elif r.mana and r.kind != "diamond" and (sorc or pos.flash_now) and int(c.get("mana_value") or 0) <= 2 and W.castable_now(pos, n):
            text = " ".join(str(x) for x in c.get("rules") or []).lower()
            picks: tuple = ()
            if "you may exile a nonartifact, nonland card from your hand" in text:
                im = _hand_imprint(pos, keep | {n})
                if not im:
                    continue
                picks = (im,)
            elif "you may discard a land card instead" in text:
                land = [x for x in sorted(set(pos.hand)) if "Land" in (pos.card(x).get("types") or [])]
                land.sort(key=lambda x: (x in keep, bool(R._produced(pos.card(x).get("rules") or [])), x))
                if not land:
                    continue
                picks = (land[0],)
            for st, q in _cast(pos, n)[:2]:
                rules = list(c.get("rules") or [])
                if picks:
                    q.drop(picks[0])
                    if "imprint" in text:
                        rules.append(f"[Imprinted card - {picks[0]}]")
                    else:
                        q.gy = q.gy | {picks[0]}
                q.add(n, rules=rules, tapped=pos.hate.enter_tapped)
                st.picks = picks
                out.append((st, q))
    return out


def _tax(pos: Table) -> str:
    return "{%d}" % pos.casts_now if pos.per_spell and pos.casts_now else ""


def _cast(pos: Table, name: str, keeps: tuple = ("",)) -> list[tuple[W.Step, Table]]:
    cost = _tax(pos) + W.cost_of(pos, name)
    out = []
    for p in W.pays(pos, cost, keeps=keeps, legendary="Legendary" in (pos.card(name).get("supertypes") or [])):
        q = pos.copy()
        q.paid(p)
        q.drop(name)
        q.spent(name)
        out.append((W.Step("cast", name, cost=cost, pay=p), q))
    return out


def _later(steps: tuple) -> tuple[str, ...]:
    """The costs still to come that the present sources must pay: all up to the Diamond's three mana, then with it in mind."""
    before, after, seen = "", "", False
    for s in steps:
        seen = seen or s.kind == "diamond"
        if seen:
            after += s.cost
        else:
            before += s.cost
    spare = R.parse(after)
    if seen and spare.total > 3:
        left = spare.total - 3
        before2 = before + "{%d}" % left
        return tuple(dict.fromkeys((before2, before, "")))
    nxt = next((s.cost for s in steps if s.cost), "")
    return tuple(dict.fromkeys((before, nxt, "")))


def _fund(pos: Table, steps: tuple, banned: set) -> list[W.Step] | None:
    """The line's steps with the mana moves between them, every payment exact; None when they cannot all be paid."""
    tries = [0]
    dead: set = set()
    colours = {c for s in steps for p in R.parse(s.cost).pips for c in p} or {"U"}
    if any(s.kind == "diamond" for s in steps):
        colours |= {"U"}

    def go(q: Table, i: int, last: str) -> list | None:
        if i == len(steps):
            return []
        key = (i, q.key())
        if key in dead or tries[0] >= MAX_TRIES:
            return None
        tries[0] += 1
        s, rest = steps[i], steps[i + 1:]
        sorc = q.main and not q.stack
        for st, n in apply(q, s, rest):
            got = go(n, i + 1, st.name)
            if got is not None:
                return [st] + got
        if any(x.cost for x in steps[i:]):
            keep = {x.name for x in steps[i:]} | {c for x in steps[i:] for c in x.picks if x.kind != "crack"}
            for st, n in _mana_moves(q, keep, sorc, colours):
                if st.key in banned:
                    continue
                got = go(n, i, st.name)
                if got is not None:
                    return [st] + got
        dead.add(key)
        return None

    def apply(q: Table, s: W.Step, rest: tuple) -> list:
        """The step as it changes the board and pays; the zones follow the line's own account."""
        r = role(q.card(s.name))
        if s.kind == "cast":
            out = []
            for st, n in _cast(q, s.name, _later(rest)):
                st.picks = s.picks
                types = set(q.card(s.name).get("types") or [])
                if types & {"Instant", "Sorcery"}:
                    n.stack = n.stack + (("spell", s.name, s.picks[0] if s.picks else ""),)
                elif r.enters:
                    n.add(s.name)
                    n.stack = n.stack + ((r.enters,),)
                else:
                    n.add(s.name)
                out.append((st, n))
            return out
        if s.kind == "transmute":
            out = []
            for p in W.pays(q, s.cost, ability=True, keeps=_later(rest)):
                n = q.copy()
                n.paid(p)
                n.drop(s.name)
                n.gy = n.gy | {s.name}
                n.hand += s.picks
                out.append((replace(s, pay=p), n))
            return out
        if s.kind == "activate":
            p = next((p for p in q.bf if p.name == s.name and not (p.tapped and r.kind != "walker")), None)
            if p is None:
                return []
            out = []
            for pay in (W.pays(q, s.cost, ability=True, exclude=[str(p.id)], keeps=_later(rest)) if s.cost else [None]):
                n = q.copy()
                if pay is not None:
                    n.paid(pay)
                if s.text == REGAIN:
                    n.leave(str(p.id))
                    n.stack = n.stack + (("regain", s.name, s.picks[0]),)
                elif r.kind == "outlet":
                    n.tap(str(p.id))
                    n.drop(s.picks[0])
                    n.gy = n.gy | {s.picks[0]}
                    n.stack = n.stack + (("token", s.picks[0]),) * any(role(b.card).kind == "tokens" for b in n.bf)
                else:
                    if r.kind == "wish":
                        n.leave(str(p.id))
                    n.hand += s.picks
                out.append((replace(s, pid=str(p.id), pay=pay), n))
            return out
        if s.kind == "diamond":
            p = next((p for p in q.bf if p.name == s.name), None)
            if p is None:
                return []
            after = [c for x in rest for pip in R.parse(x.cost).pips for c in sorted(pip)]
            out = []
            for c in dict.fromkeys([c for c in after if c in "UBW"] or ["U"]):
                n = q.copy()
                n.leave(str(p.id))
                gone = [x for x in n.hand if role(q.card(x)).enters and x not in q.away]
                n.gy = n.gy | (set(n.hand) - q.away) | {p.name}
                n.hand = tuple(x for x in n.hand if x in q.away)
                n.pool = n.pool + Counter({c: 3})
                if any(role(b.card).kind == "tokens" for b in n.bf):
                    n.stack = n.stack + tuple(("token", x) for x in gone)
                out.append((replace(s, pid=str(p.id), give=c), n))
            return out
        # resolve
        out = []
        for pay in (W.pays(q, s.cost, ability=True, keeps=_later(rest)) if s.cost else [None]):
            n = q.copy()
            if pay is not None:
                n.paid(pay)
            n.stack = n.stack[:-1]
            if s.text == "token":
                e = role(q.card(s.name)).enters
                n.stack = n.stack + (((e,),) if e else ())
            elif s.text in ("cast", "other"):
                e = r.enters if s.text == "cast" else ""
                n.stack = n.stack + (((e,),) if e else ())
                if r.kind == "ritual":
                    n.pool = n.pool + Counter(getattr(r, "more", "") if getattr(r, "more", "") and len(n.gy) >= 7 else r.gain)
                elif s.name and not {"Instant", "Sorcery"} & set(q.card(s.name).get("types") or ["Instant"]):
                    n.add(s.name)
            elif s.text == "empty":
                n.lib, n.lib_size = frozenset(), 0
            elif s.text == "regain":
                n.hand += s.picks
                n.gy = n.gy - set(s.picks)
            elif s.text == "reveal":
                parts = [x for x in n.lib if role(q.card(x)).enters]
                n.lib = frozenset(x for x in n.lib if "Creature" not in (q.card(x).get("types") or []))
                n.stack = n.stack + tuple((e,) for e in ("check", "empty") for x in parts if role(q.card(x)).enters == e)
            elif s.text == "spell":
                k = r.kind
                if k in ("raise", "raise_top"):
                    n.stack = n.stack + (("raised",),)
                    if k == "raise" and s.picks:
                        n.life -= int(q.card(s.picks[0]).get("mana_value") or 0)
                elif k in ("tutor", "wish", "walker", "transmute"):
                    n.hand += s.picks
                    n.life -= r.life
                elif k == "top":
                    n.life -= r.life
                elif k == "copy":
                    n.stack = n.stack + (("spell", n.stack[-1][1] if n.stack else "", s.picks[0]),)
                elif k == "exiler":
                    n.hand += s.picks
                    n.lib, n.lib_size = frozenset(), max(1, n.lib_size - r.six - 1) if s.picks else 0
                elif k == "draw":
                    n.flash_now = n.flash_now or r.flash
                    for x in s.picks:
                        n.drop(x)
                        n.gy = n.gy | {x}
                        if any(role(b.card).kind == "tokens" for b in n.bf):
                            n.stack = n.stack + (("token", x),)
                if {"Instant", "Sorcery"} & set(q.card(s.name).get("types") or []):
                    n.gy = n.gy | {s.name}
            out.append((replace(s, pay=pay), n))
        return out

    return go(pos, 0, "")


# ---- the answer ----------------------------------------------------------------------------------------------------

KEEPS = ("", "{2}{U}", "{U}{U}", "{U}", "{B}")          # what the payment of an answer tries to leave: the token's cost, Thassa's Oracle's


def solve(pos: Table, banned: Iterable[tuple] = (), note: dict | None = None) -> W.Route | None:
    """``_lines``; where there is none, an answer in hand may take away what forbids the win, and the line is paid from what is left (unlock.py)."""
    got = _lines(pos, banned, note)
    if got is not None or pos.stack:
        return got
    from . import unlock

    def after(q: Table) -> W.Route | None:
        q.sphere = q.per_spell = q.no_graves = q.no_enter = q.no_discards = False
        return _lines(from_pos(q), banned)
    way = unlock.first(pos, after, lambda q, n: _cast(q, n, KEEPS), banned,
                       lambda q: [m for m in _mana_moves(q, set(), pos.main, set("WUBRG")) if m[0].kind in ("land", "crack")])
    if way is None:
        return None
    steps, got = way
    got.steps = [*steps, *([W.Step("resolve", steps[-1].name, text="other")] if steps[-1].kind == "cast" else []), *got.steps]
    return got


def _lines(pos: Table, banned: Iterable[tuple] = (), note: dict | None = None) -> W.Route | None:
    """The cheapest line that wins from here, paid to the last mana, or None."""
    if not Search(pos).possible():
        return None
    banned, best = set(banned), None
    for tutors in (0, 1, 2):                # a line with fewer searches first: many tutors in hand multiply the ways
        got = _solve(Search(pos, tutors), pos, banned, note)
        if got is not None and got[0] >= 1:
            return got[1]
        best = max(best, got, key=lambda g: g[0] if g else 0.0)
    if best is None and not pos.stack:
        return piled(pos, banned)
    return best[1] if best else None


# ---- the discard to hand size -------------------------------------------------------------------------------------------

def to_hand_size(pos: Table, missed: Any, over: int | None = None) -> tuple[W.Route, tuple] | None:
    """Our cleanup as an outlet: the ``over`` cards to discard (what is above seven when not given) with which the token maker's
    triggers win, and the line. The triggers give every player priority in that step (rule 514.3a), so untapped lands pay for them;
    the pool is empty and nothing at sorcery speed is left. The cards beside the pieces are the ones ``missed`` least."""
    held = [n for n in pos.hand if n not in pos.away]
    over = len(held) - 7 if over is None else over
    if over < 1 or not any(role(p.card).kind == "tokens" for p in pos.bf):
        return None
    pieces = sorted({n for n in held if role(pos.card(n)).enters})
    best = None
    for r in range(1, min(over, 2, len(pieces)) + 1):
        for combo in permutations(pieces, r):
            spare = sorted((n for n in held if n not in combo), key=missed)[:over - r]
            t = pos.copy()
            for n in (*combo, *spare):
                t.drop(n)
            bodies = [n for n in (*combo, *spare) if "Creature" in (pos.card(n).get("types") or [])]
            if not (pos.no_graves or pos.no_discards):
                t.gy = t.gy | set(combo) | set(spare)
                t.top_creature = bodies[0] if len(bodies) == 1 else None
            t.pool, t.main, t.stack, t._src = type(pos.pool)(), False, tuple(("token", n) for n in combo), None
            route = solve(t)
            if route is not None and (best is None or len(route.steps) < len(best[0].steps)):
                best = (route, (*combo, *spare))
        if best is not None:
            return best
    return None


# ---- three cards, of which an opponent gives us one (Intuition) ------------------------------------------------------

def given(q: Table, spell: str, card: str, rest: Iterable[str]) -> Table:
    """The position once an opponent chose ``card``: it is in hand, the others are in our graveyard."""
    t, rest = q.copy(), tuple(rest)
    t.lib, t.lib_size = q.lib - {card} - set(rest), q.lib_size - 1 - len(rest)
    t.hand, t.gy, t.known_top, t._src = tuple(q.hand) + (card,), q.gy | set(rest) | {spell}, (), None
    bodies = [n for n in rest if "Creature" in (q.card(n).get("types") or [])]
    if bodies:
        t.top_creature = bodies[0] if len(bodies) == 1 else None
    return t


def piles(q: Table, spell: str, worth: Any, good: float) -> tuple[float, tuple] | None:
    """The three cards whose worst gift is best, by ``worth`` (less is better); the first pile at ``good`` or better is taken."""
    cards = [n for n in sorted(q.lib) if (r := role(q.card(n))).enters in ("reveal", "check")
             or r.kind in ("outlet", "diamond", "raise", "raise_top", "exiler", "tutor") or r.kind == "draw" and r.drop]
    if len(cards) < 3 or q.lib_size < 3:
        return None
    known: dict = {}

    def value(card: str, rest: tuple) -> float:
        # what else lies in the graveyard counts by its creatures alone; the pile that is taken is asked again as it is
        bodies = tuple(n for n in rest if role(q.card(n)).enters)
        if (card, bodies) not in known:
            known[card, bodies] = worth(given(q, spell, card, bodies))
        return known[card, bodies]

    best: tuple | None = None
    for trio in combinations(cards, 3):
        worst = 0.0
        for c in trio:
            worst = max(worst, value(c, tuple(n for n in trio if n != c)))
            if best is not None and worst >= best[0]:
                break
        else:
            worst = max(worth(given(q, spell, c, [n for n in trio if n != c])) for c in trio)
            if best is None or worst < best[0]:
                best = (worst, trio)
                if worst <= good:
                    break
    return best


def piled(pos: Table, banned: Iterable[tuple] = ()) -> W.Route | None:
    """Three cards that win this turn whichever of them the opponent gives us."""
    n = next((x for x in sorted(set(pos.hand)) if role(pos.card(x)).kind == "pile"), None)
    if n is None or pos.hate.no_search or not W.castable_now(pos, n):
        return None

    def worth(t: Table) -> float:
        got = _solve(Search(t, 1), t, set(banned), None) if Search(t).possible() else None
        return 1.0 - got[0] if got is not None else 1.0

    for st, q in _cast(pos, n)[:2]:
        got = piles(q, n, worth, 0.0)
        if got is not None and got[0] <= 1 - LEAST and (st.kind, st.name, got[1][:1]) not in set(banned):
            st.picks = got[1]
            return W.Route([st, W.Step("resolve", n, picks=got[1], text="pile")], why="whichever card they give")
    return None


def _solve(s: Search, pos: Table, banned: set, note: dict | None) -> tuple[float, W.Route] | None:
    tried, best = 0, None
    for k in s.ways(MAX_WAYS if pos.goldfish else MAX_WAYS_LIVE):
        if any(x.key in banned for x in k.steps):
            continue
        if best is not None and k.chance <= best[0]:
            continue
        tried += 1
        if tried > MAX_FUND:
            break
        got = _fund(pos, k.steps, banned)
        if note is not None:
            note["tried"] = tried
        if got is None:
            continue
        route = W.Route(got, why="" if k.chance >= 1 else f"{k.chance:.0%}: unseen cards leave the library on the way", nodes=tried)
        route.chance, route.named, route.line = k.chance, k.named, k.steps
        best = (k.chance, route)
        if k.chance >= 1:
            break
    return best


def better_now(chance: float, later: float, end: float = 0.0, answers: float = 1.0) -> bool:
    """Whether a line that ends us when it fails is played now at ``chance``, against waiting for the next turn, when we would win with
    ``later`` and an opponent wins before it with ``end``. ``answers``: how much likelier than now a spell of ours resolves then, by the
    mana the opponents have open now and will have (below 1 while they are tapped out). The same worth of a later win as RogSi's
    decision (turbo.Table.waits); a failed line is worth nothing here, for our library is gone with it."""
    from . import turbo as T
    return chance >= T.ROUND * (1.0 - end) * answers * (later + (1.0 - later) * T.SHARE) + T.SURER


def shielded(pos: Table, route: W.Route, banned: Iterable[tuple] = (), one: bool = False) -> W.Route | None:
    """The same win behind a spell of ours that keeps opponents from answering it, when the mana reaches for both: a split second
    spell held on the stack while a mana ability is the outlet (nothing but mana abilities can be played above it), or one that
    stops their spells, resolved first (every opponent's before one player's), above an ability that waits on the stack too: the win of an
    upkeep over Mana Vault's own trigger met answers with Silence in hand (F-264, tr-r23 ia-fresh-07 Hashaton rows 258 to 265). ``one``: such a spell has been
    cast this turn already, or an ability made for a split second spell waits; no second one."""
    waits = bool(pos.stack) and all(s == ("other", "") for s in pos.stack)          # an ability on its way: something to aim at
    if pos.stack and not waits:
        return None
    first = role(pos.card(route.steps[0].name)).kind if route.steps else ""
    aims = {role(pos.card(n)).aim for n in pos.hand}
    if "ability" in aims and not waits and first == "diamond":
        # Trickbind counters an ability: a fetch land the line does not need gives one
        for p in pos.bf:
            if p.is_land and not p.tapped and R.FETCH_RE.search(" ".join(map(str, pos.rules(p))).lower()) and not pos.hate.no_search and pos.life > 2:
                q = pos.copy()
                q.leave(str(p.id))
                q.life -= 1
                q.stack = (("other", ""),)
                got = shielded(q, route, banned, one=True)
                land = next((n for n in sorted(pos.lib) if "Land" in (pos.card(n).get("types") or [])
                             and any(k in " ".join(map(str, pos.rules(p))) for k in pos.card(n).get("subtypes") or [])), "")
                if got is not None and land:
                    return W.Route([W.Step("crack", p.name, pid=str(p.id), picks=(land,), text="Search your library")] + got.steps, why=got.why)
    for n in sorted(set(pos.hand), key=lambda n: (("split", "quiet", "one", "").index(role(pos.card(n)).shield), n)):
        kind, aim = role(pos.card(n)).shield, role(pos.card(n)).aim
        grave = sorted((c for c in pos.graves if "Basic" not in (pos.card(c).get("supertypes") or [])), key=lambda c: (c in pos.gy, bool(role(pos.card(c)).enters), c))
        if aim == "grave" and not grave or aim == "ability" and not waits or kind in ("quiet", "one") and one:
            continue
        if not kind or not W.castable_now(pos, n) or kind == "split" and route.steps[0].kind != "diamond":
            continue
        for st, q in _cast(pos, n, _later(tuple(route.steps)))[:3]:
            if st.key in banned:
                continue
            q.stack = pos.stack + (("other", n),) if kind == "split" else pos.stack
            st.picks = (grave[0],) if aim == "grave" else ()
            got = solve(q, banned)
            if got is not None and (kind != "split" or got.steps[0].kind == "diamond"):
                rest = got.steps if kind == "split" else [W.Step("resolve", n, text="other")] + got.steps
                return W.Route([st] + rest, why=got.why, nodes=route.nodes + got.nodes)
    return None


__all__ = ["K", "Search", "Table", "alive", "deck_can", "from_pos", "given", "piled", "piles", "role", "shielded", "solve"]
