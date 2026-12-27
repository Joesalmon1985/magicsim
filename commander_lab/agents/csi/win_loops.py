"""The committed win executor's blink engines (docs/briefs/combo-execution-v1.md sections 3-8, docs/cedh/combos/sisay.md): a
loop that nets mana by returning or untapping a permanent that makes several, and the outlet that turns the mana into the win.

``solve(pos)`` answers one question for the shared search (``win_search.prove``): from exactly this board and pool, does an
engine in play make the whole amount the kill costs, and which single actions do it? It plays the turn out on paper, one mana at a
time, with the policy *grow, then kill*:

* grow: turn the best engine over until an exact play-through of the kill succeeds from the pool (never a fixed amount): the
  highest life total among the opponents, the outlet's cost and its untap each time, and the pieces still to be found or cast;
* kill: find what is missing (Sisay's own search, or a cast from hand), then the outlet once per point of the highest life total
  (Mount Doom), or until every opponent has drawn from an empty library (Gleaming Splendor).

Everything is known by role, from rules text (``modules``): a blinker (Emiel), a creature that untaps a permanent as it enters
(Derevi), permanents that tap for several mana (Selvala, Bloom Tender, Gaea's Cradle), haste for abilities, two creatures that
untap each other and a third (Ioreth and Marvin), a crewed mana rock (Relic of Legends), a search that puts legends into play.

Mana is floated before it is spent: each source is tapped at priority ("mana:pN", bridge patch 0017) and costs are paid from
the pool by name, so what the pool holds after each action is exact. Under Agatha's Soul Cauldron a creature's ability takes the
first colour (B, U, G, R, W, C) of the oldest mana whatever colour is named; the pool is therefore kept in the order it was made.

Nothing assumed: hidden cards are the decklist's own less the zones we see, and an opponent that may pay a tax pays it.
"""

from __future__ import annotations

import heapq
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import SimpleNamespace
from typing import Any, Iterable

from . import modules as M
from . import resources as R
from . import work

ORDER = "BUGRWC"                # the engine's order of colours within one mana when any may be spent (Cauldron)
_cost = lru_cache(maxsize=4096)(R.parse)
LIFE_FLOOR = 3                  # our life stays above this through painful taps
MAX_STEPS = 2500
MANA_TAP = "mana:"              # the bridge's name for floating a permanent's mana at priority


# ---- roles ----------------------------------------------------------------------------------------------------------

_ROLES: dict = {}               # and, under ("chain", seat), the untap chain a seat is playing (win_chain.find): emptied with it for each game


def roles(card: dict | None) -> frozenset:
    """What a card is to a blink engine."""
    if not card:
        return frozenset()
    key = card.get("name")
    if key in _ROLES:
        return _ROLES[key]
    r = [str(x) for x in card.get("rules") or []]
    out = set()
    for role, test in (("blinker", M.blinker), ("untapper", M.enter_untapper), ("outlet", M.outlet), ("search", M.legend_search),
                       ("twiddler", M.legend_twiddler), ("haste", M.ability_haste), ("crew", M.legend_crew),
                       ("borrower", M.borrows_abilities), ("wild", M.creature_ability_wild), ("tribute", M.draw_tribute),
                       ("bonus", M.tap_bonus), ("turner", _turner)):
        if test(r):
            out.add(role)
    if _several(r):
        out.add("several")
    if key:
        _ROLES[key] = frozenset(out)
    return frozenset(out)


def _turner(rules: Iterable[Any]) -> bool:
    """'{T}: Untap another target permanent' (Ioreth): blinked with haste, it untaps an outlet that taps as an enter trigger would."""
    return any(a.tap and not a.mana and not a.sac and a.effect.lower().startswith("untap another target permanent") for a in M.abilities(rules))


def _several(rules: list[str]) -> bool:
    """It may tap for three mana or more, again and again."""
    for a in M.abilities(rules):
        low = a.effect.lower()
        if a.tap and not a.sac and not a.extra and low.startswith("add ") and re.search(
                r"for each (creature you control|color among permanents)|add x mana in any combination|"
                r"three mana of any one color|add \{\w\}\{\w\}\{\w\}", low):
            return True
        if a.tap and not a.sac and low.startswith("for each color among permanents you control, add"):
            return True
    return False


_DECKS: dict = {}


def deck_can(cards: Iterable[str], cat: Any) -> bool:
    """The decklist holds a blink engine and its outlet."""
    key = frozenset(cards)
    if key not in _DECKS:
        got: set = set()
        for n in key:
            got |= roles(cat.get(n)) if cat is not None else set()
        _DECKS[key] = {"blinker", "outlet"} <= got and bool({"untapper", "haste"} & got)
    return _DECKS[key]


# ---- the board ------------------------------------------------------------------------------------------------------

@dataclass
class Tapper:
    """A permanent that taps for several mana."""
    id: str
    name: str
    src: R.Source
    free: bool                      # the split among colours is ours (Selvala)
    creature: bool
    legend: bool
    line: str
    ways: tuple = ()                # (colour, ability) where it makes as much of one colour or another: Noble Hierarch beside Kinnan

    @property
    def net(self) -> int:
        return self.src.amount - self.src.cost.total


@dataclass
class Piece:
    """A card the kill still has to put into play, and how."""
    role: str
    how: str                        # 'search', 'cast' or 'land'
    name: str
    cost: R.Cost
    creature: bool = False          # paid for a creature's ability (the search)


@dataclass
class LoopAct:
    kind: str                       # tap crew food grave blink outlet search twiddle loyalty cast land crack
    pid: str
    name: str = ""
    words: list = field(default_factory=list)   # the pool's mana that pays it, by name
    text: str = ""                  # the ability meant
    target: str = ""                # the creature blinked, the legend that crews
    untap: str = ""                 # what an entering untapper untaps
    untap_name: str = ""
    targets: tuple = ()             # what a twiddler untaps; the players that draw
    colour: str = ""
    split: dict = field(default_factory=dict)
    picks: tuple = ()
    x: int = 0
    done: list = field(default_factory=list)    # the targets its prompts were answered with

    @property
    def key(self) -> tuple:
        return ("loop", self.kind, self.name, self.target if self.kind == "crew" else "", self.picks[:1])

    def label(self) -> str:
        if self.kind in ("tap", "crew", "food", "grave"):
            made = "".join(c * n for c, n in self.split.items()) or self.colour
            return f"{'float' if self.kind == 'tap' else self.kind} {self.name} for {made}"
        more = f" -> {self.picks[0]}" if self.picks else ""
        more += f" untapping {self.untap_name}" if self.untap_name else ""
        return f"{self.kind} {self.name}{more}"


def _legend(card: dict | None) -> bool:
    return "Legendary" in ((card or {}).get("supertypes") or [])


def _damage(card: dict) -> bool:
    o = M.outlet(card.get("rules"))
    return o is not None and o.damage > 0


@lru_cache(maxsize=8192)
def _does(rules: tuple) -> SimpleNamespace:
    """What a permanent's rules make it, asked once for each text."""
    return SimpleNamespace(haste=M.ability_haste(rules), wild=M.creature_ability_wild(rules), bonus=M.tap_bonus(rules), tribute=M.draw_tribute(rules),
                           orb=M.no_enter_triggers(rules), untapper=M.enter_untapper(rules), blinker=M.blinker(rules), outlet=M.outlet(rules),
                           search=M.legend_search(rules), twiddler=M.legend_twiddler(rules), crew=M.legend_crew(rules), grave=M.grave_mana(rules),
                           turner=_turner(rules), lines=R.mana_lines(rules))


@lru_cache(maxsize=4096)
def _parse(cost: str) -> R.Cost:
    return _cost(cost)


def face(pos: Any, p: Any) -> SimpleNamespace:
    """What a permanent is by itself, read once in a search however many boards it is on (``pos._seen`` is shared by them all)."""
    seen, k = pos._seen, ("face", id(p))
    got = seen.get(k)
    if got is None:
        rules = [str(x) for x in pos.rules(p)]
        does = _does(tuple(rules))
        got = seen[k] = SimpleNamespace(p=p, id=str(p.id), rules=rules, does=does, borrows=M.borrows_abilities(rules), legend=_legend(p.card) and p.is_creature,
                                        cub=R.CUB_RE.search(" ".join(rules).lower()) is not None, alone=R._alone(p.name, tuple(R._rules(p))))     # ``p`` held: its id is its own
    return got


class Board:
    """What stays the same while the engine turns: who does what."""

    def __init__(self, pos: Any) -> None:
        self.pos = pos
        bf = pos.bf
        self.memo: dict = {}
        faces = [face(pos, p) for p in bf]
        self.names = {f.id: f.p.name for f in faces}
        self.creatures = {f.id for f in faces if f.p.is_creature}
        self.rules = {f.id: self._rules(pos, f.p) if f.borrows else f.rules for f in faces}
        does = {f.id: _does(tuple(self.rules[f.id])) if f.borrows else f.does for f in faces}
        self.haste = any(d.haste for d in does.values())
        self.wild = any(d.wild for d in does.values())
        self.bonus = any(d.bonus for d in does.values())
        self.tribute = next((d.tribute for d in does.values() if d.tribute), 0)
        self.blinkers: list = []
        self.untappers: list = []
        self.tappers: list[Tapper] = []
        self.ones: list[R.Source] = []
        self.limited: list[Tapper] = []     # mana for abilities of creatures alone (Shang-Chi): win_chain's plans use it
        self.lines: dict = {}               # (permanent, index) -> its mana ability's text
        self.outlets: list = []
        self.search: tuple | None = None    # (id, cost, power)
        self.crew = ""
        self.twiddlers: list = []
        self.turners: list = []
        self.grave: list = []
        self.yard = sum(1 for n in pos.graves if "Land" in (pos.card(n).get("types") or []))      # land cards in all graveyards: each pays once
        self.legends: list = []             # legendary creatures (they crew, and are untapped by a twiddler)
        view = SimpleNamespace(me=SimpleNamespace(battlefield=bf, name=pos.name), opponents=pos.opps)
        ctx = SimpleNamespace(view=view, catalogue=pos.cat, cedh=None)
        theirs = ("opps", id(pos.opps))
        if theirs not in pos._seen:
            pos._seen[theirs] = (any(_does(tuple(str(x) for x in p.rules or (p.card or {}).get("rules") or ())).orb for o in pos.opps for p in o.battlefield),
                                 any(p.name == R.OUPHE for o in pos.opps for p in o.battlefield), pos.opps)
        orb, ouphe = pos._seen[theirs][:2]
        orb = orb or any(d.orb for d in does.values())
        ouphe = ouphe or R.OUPHE in self.names.values()
        like = (self.bonus, ouphe, sum(f.cub for f in faces), pos.hate.artifacts_off, pos.hate.creatures_off, R.lands_colourless(view))      # what others change about a permanent's mana
        for f in faces:
            p, i, d = f.p, f.id, does[f.id]
            if f.legend:
                self.legends.append(i)
            if p.is_creature and d.untapper and not orb and not p.is_token:
                self.untappers.append(i)
            k = ("mana", id(p), like)
            got = pos._seen.get(k)
            if got is not None:
                work.spend(work.READ)           # a decision's count does not depend on what is remembered
            elif pos.off(p):
                continue
            c = d.blinker
            if c and not pos.hate.cage:
                self.blinkers.append((i, _parse(c)))
            o = d.outlet
            if o is not None and (o.damage or not pos.hate.no_draw):
                self.outlets.append((i, o))
            c = d.search
            if c and not pos.hate.no_search and (self.search is None or int(p.power or 0) > self.search[2]):
                self.search = (i, _parse(c), int(p.power or 0))
            if d.twiddler:
                self.twiddlers.append(i)
            if d.turner and p.is_creature and not p.is_token:
                self.turners.append(i)
            if d.crew:
                self.crew = i
            if d.grave and self.yard > len(self.grave):
                self.grave.append(i)
            if got is None:
                got = self._mana(p if not f.borrows else replace(p, rules=self.rules[i]), f.legend, d, R.perm_sources(
                    ctx, p if not f.borrows else replace(p, rules=self.rules[i]), creatures=len(self.creatures), check_tap=False, kinnan=self.bonus, ouphe=ouphe, cubs=like[2]))
                if f.alone and not f.borrows:
                    pos._seen[k] = got
            limited, lines, big, ones = got
            self.limited += limited
            self.lines.update(lines)
            self.tappers += big
            self.ones += ones
        for i in self.grave:
            self.ones.append(R.Source(id=i, name=self.names[i], entry="grave", units=(R.ANY,), group=i, prompt=True, creature=True))
        if self.crew:
            busy = {t.id for t in self.tappers} | set(self.twiddlers) | {s.group for s in self.ones}
            self.ones += [self.crewed(i) for i in self.legends if i not in busy]
        self.engines = self._engines()

    @staticmethod
    def _mana(p: Any, legend: bool, d: Any, every: list) -> tuple:
        """(what pays for creatures' abilities alone, the texts of its mana abilities, what taps for several, its other taps)."""
        i, lines = str(p.id), d.lines
        got = [s for s in every if not s.spend and s.rank != (1,)]
        only = next((s for s in every if s.spend == "creature_ability" and s.prompt and not s.cost.total and not s.sac), None)
        limited = [Tapper(i, p.name, only, False, p.is_creature, legend, lines[only.index])] if only is not None and not got else []
        big = max((s for s in got if not s.sac), key=lambda s: s.amount - s.cost.total, default=None)
        several = []
        if big is not None and big.amount - big.cost.total >= 2:
            free = len(big.units) > 1 and all(u == R.ANY for u in big.units) and not big.prompt
            other = [s for s in got if s.amount == big.amount and not s.sac and not s.cost.total] if big.extra and len(big.units) == 1 and not big.cost.total else []
            several.append(Tapper(i, p.name, big, free, p.is_creature, legend, lines[big.index],
                                  tuple((c, lines[s.index]) for s in other for c in sorted(s.units[0])) if len({s.units for s in other}) > 1 else ()))
        else:
            big = None
        late = (5,) if d.outlet is not None and d.outlet.tap else (3,) if big is not None else ()
        return limited, {(i, s.index): lines[s.index] for s in got}, several, [replace(s, rank=late) for s in got if s is not big and not s.cost.total]

    def crewed(self, i: str) -> R.Source:
        """The legend is tapped as a cost, no permanent is tapped for mana: Kinnan adds nothing."""
        return R.Source(id=self.crew, name=self.names[i], entry="crew", units=(R.ANY,), group=i, prompt=True, rank=(2,))

    @staticmethod
    def _rules(pos: Any, p: Any) -> list[str]:
        r = [str(x) for x in pos.rules(p)]
        if M.borrows_abilities(r):
            # the engine lists what it borrows; one an earlier step puts into play, and what enters later, is added here
            more = [str(x) for q in pos.bf if q.is_creature and q.name != p.name for x in pos.rules(q) if M.abilities([x])]
            r = r + [x for x in dict.fromkeys(more) if x not in r]
        return r

    def power(self) -> int:
        return self.search[2] if self.search else 0

    def _engines(self) -> list[tuple]:
        """(net mana a turn, kind, what makes the mana, who does the work, who is blinked), best first."""
        out = []
        for b, cost in self.blinkers:
            for t in self.tappers:
                n = t.net - cost.total
                if n <= 0:
                    continue
                u = next((u for u in self.untappers if u != b), None)
                if u is not None:
                    out.append((n, "blink", t, (b, cost), u))
                if t.creature and t.id != b and self.haste and not self.pos.hate.enter_tapped:
                    out.append((n, "self", t, (b, cost), t.id))
        if len(self.twiddlers) >= 2:
            pair = tuple(self.twiddlers[:2])
            for t in self.tappers:
                if t.legend and t.id not in pair and t.net > 0:
                    out.append((t.net, "twiddle", t, pair, t.id))
            if self.crew:
                c = next((i for i in self.legends if i not in pair and not any(t.id == i for t in self.tappers)), None)
                if c is not None:
                    out.append((1, "twiddle", None, pair, c))      # the crew ability has no {T}: one mana, Kinnan or not
        return sorted(out, key=lambda e: (-e[0], e[1], e[2].name if e[2] else "", str(e[4])))

    def pair(self) -> tuple | None:
        """(the blinker, the untapper it blinks)."""
        return next(((b, u) for b in self.blinkers for u in self.untappers if u != b[0]), None)

    def way(self) -> tuple | None:
        """(the blinker, whom it blinks, whether that one's own ability does the untapping) for an outlet that taps: its enter trigger,
        else a creature with haste for its abilities that untaps a permanent (tr-r16 ia-seen-03 row 1066: Derevi was exiled, Selvala and
        Emiel made mana without end, and Mount Doom was thought to tap once with Ioreth in play)."""
        got = self.pair()
        if got is not None:
            return (*got, False)
        if not self.haste or self.pos.hate.enter_tapped:
            return None
        return next(((b, u, True) for b in self.blinkers for u in self.turners if u != b[0]), None)

    def boost(self, lib: Iterable[str]) -> tuple[int, str]:
        """(mana a turn gained, the legend) of the search that makes the engine's turns worth more: new colours for the
        creature whose power is the X, or for Bloom Tender; one more body for Gaea's Cradle."""
        if "boost" not in self.memo:
            best = (0, "")
            if self.search and self.engines:
                have = other_colours(self.pos, self.search[0])
                cands = [(-len(M.card_colours(c) - have), int(c.get("mana_value") or 0), n) for n in lib
                         for c in (self.pos.card(n),) if _legend(c) and (M.card_colours(c) - have or "Creature" in (c.get("types") or []))
                         and int(c.get("mana_value") or 0) < self.power()
                         and not (self.pos.hate.cage and "Creature" in (c.get("types") or []))]
                bodies = [(m, n) for _k, m, n in cands if "Creature" in (self.pos.card(n).get("types") or [])]
                for n in dict.fromkeys(([min(cands)[2]] if cands else []) + ([min(bodies)[1]] if bodies else [])):
                    q = enter(self.pos, n)
                    e = Board(q).engines if q is not None else []
                    gain = e[0][0] - self.engines[0][0] if e else 0
                    best = (gain, n) if gain > best[0] else best
            self.memo["boost"] = best
        return self.memo["boost"]


MAY_FAIL = ("cast", "search", "transmute", "crack")


SPENT = re.compile(r"as a copy of [^.]*mana value less than or equal to the amount of mana spent to cast", re.I)


def by_spent(card: dict | None) -> bool:
    """A clone that copies only what the mana spent on it reaches (Mockingbird): its X is chosen for its copy."""
    return any(SPENT.search(str(r)) for r in (card or {}).get("rules") or [])


def value_of(pos: Any, p: Any) -> int:
    return int((getattr(p, "card", None) or {}).get("mana_value") or pos.card(p.name).get("mana_value") or 0)


def enter(pos: Any, name: str, copy: str = "") -> Any:
    """``pos`` with a card of ours put onto the battlefield, powers and counts that follow from it brought up to date.
    ``copy``: what a clone whose reach is the mana spent on it copies; without it, it stays itself."""
    from . import win_search as W
    q = pos.copy()
    was = {str(p.id): len(other_colours(q, str(p.id))) for p in q.bf if _by_colours(p)}
    if "Land" in (q.card(name).get("types") or []):
        W._enter_land(q, name)
    elif by_spent(q.card(name)):
        rules = q.card(name).get("rules")
        t = next((t for t in W.copy_targets(q, M.clone(rules)) if t.name == copy), None) if copy else None
        if copy and t is None:
            return None
        if t is not None:
            W.add_copy(q, rules, t, tapped=q.hate.enter_tapped)
        else:
            q.add(name, tapped=q.hate.enter_tapped)
    elif W._entered(q, name) is None:
        return None
    refresh(q, was)
    return q


def other_colours(pos: Any, but: str) -> set:
    """The colours among our legendary permanents other than ``but``."""
    return {c for p in pos.bf if str(p.id) != but and _legendary(p) for c in M.card_colours(p.card)}


def _legendary(p: Any) -> bool:
    return "Legendary" in ((p.card or {}).get("supertypes") or [])


@lru_cache(maxsize=8192)
def _counts(rules: tuple) -> tuple:
    """(its power counts colours, it shows a count of the engine's, it gives our creatures a mana ability)."""
    return (any("gets +1/+1 for each color among other legendary permanents you control" in x.lower() for x in rules), any(HINT.search(x) for x in rules),
            any(f'creatures you control have "{GRANT.lower()}' in x.lower() for x in rules))


def _by_colours(p: Any) -> bool:
    return _counts(tuple(str(x) for x in p.rules or []))[0]


HINT = re.compile(r"greatest power among creatures you control:|colors among permanents you control:", re.I)
GRANT = "{T}: Add one mana of any color."


def refresh(q: Any, was: dict) -> None:
    """The engine's counts on our cards are of the board before: powers that count colours grow (``was``: how many each
    counted), the hints are dropped, and creatures have the mana ability a permanent of ours gives them (Cryptolith Rite)."""
    texts = [tuple(str(x) for x in p.rules or []) for p in q.bf]
    grant = any(_counts(r)[2] for r in texts)
    bf = []
    for p, r in zip(q.bf, texts):
        by, hint, _g = _counts(r)
        r = list(r)
        if by:
            new = len(other_colours(q, str(p.id))) - was.get(str(p.id), 0)
            if new:
                p = replace(p, power=int(p.power or 0) + new, toughness=int(p.toughness or 0) + new)
        if hint:
            r = [x for x in r if not HINT.search(x)]
            p = replace(p, rules=r)
        if grant and p.is_creature and GRANT not in r:
            p = replace(p, rules=r + [GRANT])
        bf.append(p)
    q.bf, q._src = bf, None


# ---- the play-through -----------------------------------------------------------------------------------------------

class Sim:
    """The turn played out on paper. Every method that acts changes the state and records the action."""

    def __init__(self, pos: Any, damage: bool = True) -> None:
        self.b = Board(pos)
        self.damage = damage                # the kind of outlet the kill uses
        items = [Counter({c: n for c, n in it.items() if n > 0}) for it in (pos.items or [pos.pool])]
        self.held = Counter(getattr(pos.items, "held", None) or {})     # of the pool, what pays for creatures' abilities alone
        for c, n in self.held.items():
            for it in items:
                k = min(n, it[c])
                it[c] -= k
                n -= k
        items = [+it for it in items]
        if not self.b.wild:
            items = [sum(items, Counter())]
        self.items = [it for it in items if it] or [Counter()]
        self.tapped = {str(p.id) for p in pos.bf if p.tapped}
        self.sick = {str(p.id) for p in pos.bf if p.is_creature and p.summoning_sick and not p.has("haste")} \
            if not self.b.haste else set()
        self.life = pos.life
        self.yard = self.b.yard             # an untap brings the creature back, not the card its mana ability exiled
        # an opponent with protection from everything is not reached by damage and cannot be a target: its kill waits
        opps = [o for o in pos.opps if getattr(o, "alive", True) and o.life > 0 and o.name not in pos.shield]
        self.lives = max((int(o.life) for o in opps), default=0)
        self.libs = {o.name: int(o.library_size) + 1 for o in opps}
        self.order = () if damage else tuple(n for n in pos.nearest if n in self.libs)     # whom two draws at a time finish first, the most dangerous first
        self.course = EVENLY                # and how strictly that order is kept (``drawn_out``)
        self.lib_size = pos.lib_size
        self.lib = frozenset(pos.lib)
        self.hand = tuple(pos.hand)
        self.command = dict(pos.command)
        self.land_drop = bool(pos.land_drop and pos.main)
        self.open = [_mana_of(o) for o in opps]                 # what they can still pay with: a tax that enters later is paid too
        self.taxes = self.taxed()
        self.extra: list = []               # Treasures to come
        self.made = 0
        self.plain = False                  # no more searches that only speed the engine up
        self.saving = False                 # colours for such a search are being put together
        self.asked = False                  # a colour for ``enrich`` itself is being looked for
        self.want: Counter = Counter()      # colours to be made beside those of the kill (``stock``: the next search)
        self.busy: frozenset = frozenset()  # permanents the engine needs untapped: no mana from them
        self.acts: list = []
        self.sigs: list = []

    def taxed(self) -> int:
        return sum(n // self.b.tribute for n in self.open) if self.b.tribute else 0

    def copy(self) -> "Sim":
        s = Sim.__new__(Sim)
        s.__dict__.update(self.__dict__)
        s.items, s.held = [Counter(i) for i in self.items], Counter(self.held)
        s.tapped, s.sick, s.libs = set(self.tapped), set(self.sick), dict(self.libs)
        s.extra, s.acts, s.sigs = list(self.extra), list(self.acts), list(self.sigs)
        return s

    # -- the pool
    @property
    def tot(self) -> Counter:
        return self.items[0] if len(self.items) == 1 else sum(self.items, Counter())

    @property
    def mana(self) -> int:
        return sum(sum(i.values()) for i in self.items)

    def sig(self, paid: Iterable[str] = ()) -> tuple:
        """The pool (with what has just been paid) and the tapped permanents: what the seat sees when it acts."""
        t = self.tot + self.held
        t.update(paid)
        return tuple(sorted((c, n) for c, n in t.items() if n > 0)), frozenset(i for i in self.tapped if i[0] != "~")

    def record(self, act: LoopAct, sig: tuple) -> None:
        """``sig``: what the seat should see when it takes ``act``. The pool and the taps do not show whether a spell or a search
        before it did anything: with opponents about it may have been countered (tr-r14 ia-fresh-05: Green Sun's Zenith was, and
        the mana for what Selvala was to pay went on), so after one the seat sees nothing it was promised and looks again."""
        if self.acts and self.acts[-1].kind in MAY_FAIL and not getattr(self.b.pos, "goldfish", False):
            sig = (*sig, "after " + self.acts[-1].name)
        self.acts.append(act)
        self.sigs.append(sig)

    def add(self, mana: Counter) -> None:
        if not +mana:
            return
        if self.b.wild and self.items[0]:
            self.items.append(+mana)
        else:
            self.items[0].update(+mana)

    def _drop(self, colour: str, creature: bool = False) -> None:
        """``creature``: for a creature's ability, which the engine pays with the mana held for those first."""
        if creature and self.held[colour] > 0:
            self.held[colour] -= 1
            return
        for i, it in enumerate(self.items):
            if it.get(colour, 0) > 0:
                it[colour] -= 1
                if not it[colour]:
                    del it[colour]
                if not it and len(self.items) > 1:
                    del self.items[i]
                return

    def reserve(self, o: M.Outlet | None) -> Counter:
        """Coloured mana the rest of the kill needs by name."""
        out: Counter = Counter(self.want)
        if o is not None:
            n = self.uses(o)
            for p in _cost(o.cost).pips:
                out[min(p)] += n
        for m in self.missing():
            if not (self.b.wild and m.creature):
                for p in m.cost.pips:
                    out[min(p)] += 1
        if not self.b.wild:
            if not self.plain and self.b.boost(self.lib)[1]:
                for p in self.b.search[1].pips:
                    out[min(p)] += 1
            if any(t.src.cost.pips for t in self.b.tappers):
                out["G"] += 1
        return out

    def pay(self, cost: R.Cost, creature: bool, res: Counter | None = None) -> list | None:
        """``cost`` from the pool: the colours spent, or None (nothing changed)."""
        held = +self.held if creature else Counter()
        if self.mana + sum(held.values()) < cost.total:
            return None
        out = []
        if self.b.wild and creature:
            for _ in range(cost.total):
                c = next(c for c in ORDER if (+self.held or self.items[0]).get(c, 0) > 0)
                self._drop(c, True)
                out.append(c)
            return out
        tot = self.tot + held
        for p in sorted(cost.pips, key=len):
            c = max((c for c in sorted(p) if tot[c] > 0), key=lambda c: tot[c], default=None)
            if c is None:
                return None
            tot[c] -= 1
            out.append(c)
        res = res if res is not None else Counter()
        next_tap = "G" if any(p == frozenset("G") for t in self.b.tappers for p in t.src.cost.pips) else ""
        for _ in range(cost.generic):
            c = max((c for c in tot if tot[c] > 0), key=lambda c: (held[c] > out.count(c), c != next_tap or tot[c] > 1, tot[c] - res[c] > 0, c == "C",
                                                                   tot[c] - res[c], c))
            tot[c] -= 1
            out.append(c)
        for c in out:
            self._drop(c, creature)
        return out

    # -- one-shot mana
    def ones(self) -> list:
        out = [s for s in self.b.ones if s.group not in self.tapped and s.group not in self.busy and not (s.creature and s.group in self.sick)]
        if self.b.grave:
            spare = [s for s in out if s.entry == "grave"][max(0, self.yard):]
            out = [s for s in out if s not in spare]
        return out + self.extra

    def cover(self, cost: R.Cost, creature: bool, res: Counter, keep: R.Cost | None = None, avoid: str = "") -> list | None:
        """``cost`` from the pool, tapping one-shot sources (each its own action) for what the pool lacks."""
        got = self.pay(cost, creature, res)
        if got is not None:
            return got
        c = R.Cost((), cost.total) if self.b.wild and creature else cost
        srcs = [s for s in self.ones() if s.group != avoid]
        pool = self.tot + self.held if creature else self.tot
        if not srcs or sum(s.amount for s in srcs) + sum(pool.values()) < c.total:
            return None
        k = [R.Cost((), keep.total) if self.b.wild else keep] if keep is not None and keep.total else []
        p = None
        for kk in ([k, []] if k else [[]]):
            p = R.pay(c, srcs, pool, keep=kk, ability=True, creature_ability=creature, life=self.life, floor=LIFE_FLOOR)
            if p is not None:
                break
        if p is None:
            return None
        for s, col in p.taps:
            self.one(s, col or self.colour_for(s, res))
        return self.pay(cost, creature, res)

    def colour_for(self, s: R.Source, res: Counter) -> str:
        cols = s.colours - {"C"} or s.colours
        if not s.prompt:
            return min(cols)
        tot = self.tot
        return max(sorted(cols), key=lambda c: res[c] - tot[c])

    def one(self, s: R.Source, colour: str) -> None:
        sig = self.sig()
        if s in self.extra:
            self.extra.remove(s)
        self.tapped.add(s.group)
        self.life -= s.life
        self.add(Counter({colour: s.amount}) if len(s.units) == 1 else Counter(min(u) for u in s.units))
        if s.entry == "grave":
            self.yard -= 1
            act = LoopAct("grave", s.id, s.name, text="exile target land card from a graveyard", colour=colour)
        elif s.entry == "crew":
            act = LoopAct("crew", s.id, self.b.names[s.id], text="tap an untapped legendary creature", target=s.group, colour=colour)
        else:
            act = LoopAct("tap", s.id, s.name, text=_wanted(self.b.lines.get((s.id, s.index), "")), colour=colour)
        self.record(act, sig)

    # -- the engine's actions
    def ready(self, t: Tapper) -> bool:
        return t.id not in self.tapped and t.id not in self.sick

    def tap(self, t: Tapper, res: Counter, more: int) -> bool:
        """``more``: how much mana the kill still wants after this pool."""
        words = self.cover(t.src.cost, t.creature, res, avoid=t.id) if t.src.cost.total else []
        if words is None:
            return False
        sig = self.sig(words)
        made = self.split(t, res, more)
        self.tapped.add(t.id)
        self.life -= t.src.life
        self.add(made)
        self.record(LoopAct("tap", t.id, t.name, words=words, text=_wanted(t.line), split=dict(made),
                            colour=max(sorted(made), key=lambda c: made[c]) if made else ""), sig)
        return True

    def split(self, t: Tapper, res: Counter, more: int) -> Counter:
        n, tot = t.src.amount, self.tot
        made: Counter = Counter()
        if not t.free and not (t.src.prompt and t.src.colours >= R.ANY):
            made.update(min(u) for u in t.src.units)
            if t.src.extra and made:
                made[max(sorted(made), key=lambda c: res[c] - tot[c])] += 1
            return made
        for _ in range(n):
            if self.b.wild:
                # creature abilities eat the oldest mana, black first: black while the pool grows, what the outlet needs by
                # name in the last turns, so it lies at the back
                c = next((c for c in "RWUGB" if tot[c] + made[c] < res[c]), "B") if more <= n else "B"
            elif tot["G"] + made["G"] < min(res["G"], 1):
                c = "G"
            else:
                lack = {c: res[c] - tot[c] - made[c] for c in "WUBRG"}
                low = [c for c in "WUBRG" if lack[c] > 0 and tot[c] + made[c] < 1]
                c = max(low or "WUBRG", key=lambda c: lack[c])
                c = c if lack[c] > 0 else "G"
            if t.src.prompt:
                return Counter({c: n})                      # one colour for all of it: the one wanted first
            made[c] += 1
        if t.src.extra and n > 1 and len(made) == n:            # Kinnan's mana is of a type the tap made: one colour twice
            least = min(sorted(made), key=lambda c: (res[c] - tot[c] > 0, res[c] - tot[c]))
            del made[least]
            made[max(sorted(made), key=lambda c: res[c] - tot[c] - made[c])] += 1
        return made

    def blink(self, who: tuple, target: str, untap: str, res: Counter, keep: R.Cost | None = None) -> bool:
        b, cost = who
        got = self.cover(cost, True, res, keep, avoid=untap)
        if got is None:
            return False
        sig = self.sig(got)
        self.tapped.discard(target)
        if self.b.pos.hate.enter_tapped:
            self.tapped.add(target)
        if not self.b.haste:
            self.sick.add(target)
        self.tapped.discard(untap)
        self.record(LoopAct("blink", b, self.b.names[b], words=got, text="exile another target creature", target=target,
                            untap=untap, untap_name=self.b.names.get(untap or target, "")), sig)
        return True

    def fresh(self, i: str, res: Counter, keep: R.Cost | None = None) -> bool:
        """One step that untaps ``i``, or one towards it."""
        who, u, own = self.b.way()
        if not own:
            return self.blink(who, u, i, res, keep)
        if u == i:
            return False
        if u in self.tapped or u in self.sick:
            return self.blink(who, u, "", res, keep) and self._turn(u, i)
        return self._turn(u, i)

    def _turn(self, u: str, i: str) -> bool:
        sig = self.sig()
        self.tapped.add(u)
        self.tapped.discard(i)
        self.record(LoopAct("twiddle", u, self.b.names[u], text="untap another target permanent", targets=(i,), untap_name=self.b.names.get(i, "")), sig)
        return True

    def use(self, i: str, o: M.Outlet, res: Counter) -> bool:
        who: list = []
        if not o.damage:
            who = _drawing(self.libs, self.order, self.course)
            if len(who) == 1:
                if self.lib_size < 1:
                    return False
                self.life -= self.b.pos.hate.draw_pain
                if self.life <= LIFE_FLOOR:
                    return False
                who.append(self.b.pos.name)
        got = self.cover(_cost(o.cost), i in self.b.creatures, res, avoid=i)
        if got is None:
            return False
        sig = self.sig(got)
        if o.tap:
            self.tapped.add(i)
        self.lives -= o.damage
        for n in who:
            if n not in self.libs:
                self.lib_size -= 1
                continue
            self.libs[n] -= 1
            if self.b.tribute and self.taxes > 0:
                self.taxes -= 1
            elif self.b.tribute:
                self.made += 1
                self.extra.append(R.Source(id=f"~t{self.made}", name="Treasure Token", entry="", units=(R.ANY,), sac=True,
                                           group=f"~t{self.made}", prompt=True, extra=self.b.bonus))
        self.record(LoopAct("outlet", i, self.b.names[i], words=got, text=o.text, targets=tuple(who)), sig)
        return True

    def get(self, m: Piece, res: Counter) -> bool:
        """A piece enters: the board is another one from here."""
        got = self.cover(m.cost, m.creature, res)
        if got is None:
            return False
        sig = self.sig(got)
        base = self.b.pos.copy()
        hand = list(self.hand)
        if m.how != "search" and m.name in hand:
            hand.remove(m.name)
        base.hand = tuple(hand)
        if m.how == "cast":
            base.spent(m.name)
        q = enter(base, m.name)
        if q is None:
            return False
        self.hand = q.hand
        if m.how == "search":
            act = LoopAct("search", self.b.search[0], self.b.names[self.b.search[0]], words=got,
                          text="search your library for a legendary", picks=(m.name,))
            self.lib = self.lib - {m.name}
            self.lib_size -= 1
        else:
            act = LoopAct(m.how, "", m.name, words=got)
            self.command = {n: c for n, c in self.command.items() if n != m.name}
            self.land_drop = self.land_drop and m.how != "land"
        self.entered(q, act, sig)
        return True

    def entered(self, q: Any, act: LoopAct, sig: tuple) -> None:
        """The board with one more permanent of ours (the last of ``q.bf``)."""
        self.b, was = Board(q), self.b
        if self.b.tribute and not was.tribute:
            self.taxes = self.taxed()
        p = q.bf[-1]
        new = str(p.id)
        if p.tapped:
            self.tapped.add(new)
        if self.b.haste:
            self.sick = set()
        elif p.is_creature:
            self.sick.add(new)
        if new in self.b.untappers:
            act.untap = self.wants_untap()
            act.untap_name = self.b.names.get(act.untap, "")
            self.tapped.discard(act.untap)
        if was.wild and not self.b.wild:
            self.items = [self.tot]
        self.record(act, sig)

    def tutor(self, name: str, t: Any, target: str, res: Counter) -> bool:
        """A search from hand whose card is ours to use this turn."""
        from . import win_search as W
        pos = self.b.pos
        card = pos.card(name)
        x = int(pos.card(target).get("mana_value") or 0) if t.mv == "X" else 0
        if t.mode not in ("spell", "transmute") or t.give or t.difference or target not in self.lib:
            return False
        if t.mode == "spell" and not (W.castable_now(pos, name, x) and (pos.main or "Instant" in (card.get("types") or []))):
            return False
        if t.mode == "transmute" and not pos.main:
            return False
        cost = _cost(t.cost if t.mode == "transmute" else W.cost_of(pos, name), x)
        got = self.cover(cost, False, res)
        if got is None:
            return False
        sig = self.sig(got)
        q = pos.copy()
        hand = list(self.hand)
        hand.remove(name)
        q.hand = self.hand = tuple(hand)
        if t.mode == "spell":
            q.spent(name)
        self.lib = self.lib - {target}
        self.lib_size -= 1
        act = LoopAct("transmute" if t.mode == "transmute" else "cast", "", name, words=got, picks=(target,), x=x,
                      text="transmute" if t.mode == "transmute" else "")
        if t.dest == "battlefield":
            q = enter(q, target)
            if q is None or (q.hate.cage and "Creature" in (q.card(target).get("types") or [])):
                return False
            self.hand = q.hand
            self.entered(q, act, sig)
            return True
        self.hand = self.hand + (target,)
        self.b = Board(q)
        self.record(act, sig)
        return True

    def wants_untap(self) -> str:
        best = [t for t in self.b.tappers if t.id in self.tapped and t.id not in self.sick]
        if best:
            return max(best, key=lambda t: (t.net, t.name)).id
        o = next((i for i, o in self.b.outlets if o.tap and i in self.tapped), "")
        return o or next((s.group for s in self.b.ones if s.group in self.tapped and s.entry != "crew" and not s.sac), "")

    def twiddle(self, who: str, targets: tuple) -> None:
        sig = self.sig()
        self.tapped.add(who)
        self.tapped -= set(targets)
        self.record(LoopAct("twiddle", who, self.b.names[who], text="untap two other target legendary", targets=targets,
                            untap_name=" and ".join(self.b.names[i] for i in targets)), sig)

    # -- what the kill needs
    def find(self, role: str) -> Piece | None:
        """How a card of this role gets into play: from hand when we may cast it now, else by the search."""
        key = (role, self.damage, len(self.lib), self.hand, len(self.command), self.land_drop)
        if key not in self.b.memo:
            self.b.memo[key] = self._find(role)
        return self.b.memo[key]

    def _find(self, role: str) -> Piece | None:
        from . import win_search as W
        pos, out = self.b.pos, []

        def ok(c: dict) -> bool:
            return role in roles(c) and (role != "outlet" or _damage(c) == self.damage) and \
                not (pos.hate.cage and "Creature" in (c.get("types") or []))
        for n in sorted(set(self.hand) | set(self.command)):
            c = pos.card(n)
            if role not in roles(c) or not pos.main or (role == "outlet" and _damage(c) != self.damage):
                continue
            if "Land" in (c.get("types") or []):
                if self.land_drop:
                    out.append((0, n, Piece(role, "land", n, R.Cost())))
            elif W.castable_now(pos, n):
                cost = _cost(W.cost_of(pos, n))
                out.append((cost.total, n, Piece(role, "cast", n, cost)))
        if self.b.search is not None:
            for n in sorted(self.lib):
                c = pos.card(n)
                if _legend(c) and ok(c):
                    far = int(c.get("mana_value") or 0) >= self.b.power()       # her power must grow first
                    out.append((50 if far else 5, n, Piece(role, "later" if far else "search", n, self.b.search[1], True)))
        return min(out, key=lambda t: t[:2])[2] if out else None

    def grower(self) -> Piece | None:
        """The legend within reach whose colours make the searcher's power grow most."""
        have, best = other_colours(self.b.pos, self.b.search[0]) if self.b.search else set(), None
        for n in sorted(self.lib) if self.b.search else ():
            c = self.b.pos.card(n)
            new = len(M.card_colours(c) - have)
            if _legend(c) and new and int(c.get("mana_value") or 0) < self.b.power() and \
                    not (self.b.pos.hate.cage and "Creature" in (c.get("types") or [])):
                best = min(best or (0, 0, ""), (-new, int(c.get("mana_value") or 0), n))
        return Piece("power", "search", best[2], self.b.search[1], True) if best else None

    def outlet(self) -> tuple:
        """(permanent id or '', the outlet) the kill uses: the one in play, or the one we can put there."""
        key = ("outlet", self.damage)               # asked at every step of the engine
        if key not in self.b.memo:
            self.b.memo[key] = min((x for x in self.b.outlets if bool(x[1].damage) == self.damage), key=lambda x: _cost(x[1].cost).total, default=None)
        if self.b.memo[key] is not None:
            return self.b.memo[key]
        p = self.find("outlet")
        if p is None or (not self.damage and self.b.pos.hate.no_draw):
            return "", None
        return "", M.outlet(self.b.pos.card(p.name).get("rules"))

    def missing(self) -> list:
        """The pieces the kill still has to put into play; a None among them cannot be had."""
        i, o = self.outlet()
        out = [] if i else [self.find("outlet")]
        if o is not None and o.tap and self.b.pair() is None:
            if not self.b.blinkers:
                out.append(self.find("blinker"))
            if not any(u != b[0] for u in self.b.untappers for b in self.b.blinkers or [("", None)]):
                m = self.find("untapper")
                if m is not None:
                    out.append(m)
                else:                               # none to be had: a creature that untaps by its own ability, and haste for it
                    out += ([] if self.b.turners else [self.find("turner")]) + ([] if self.b.haste else [self.find("haste")])
        if any(m is not None and m.how == "later" for m in out):
            out = [m for m in out if m is None or m.how != "later"] + [self.grower()] + [m for m in out if m and m.how == "later"]
        return [m for m in out if m is not None] if None not in out else [Piece("none", "none", "", R.Cost((), 10 ** 6))]

    def uses(self, o: M.Outlet) -> int:
        if o.damage:
            return max(0, -(-self.lives // o.damage))
        if self.course != EVENLY:
            return drawn_out(tuple(self.libs.items()), self.order, self.course)[0]
        left = [n for n in self.libs.values() if n > 0]
        return max(max(left), -(-sum(left) // 2)) if left else 0

    def won(self) -> bool:
        return self.lives <= 0 or all(n <= 0 for n in self.libs.values())

    def price(self) -> int:
        """The least mana the rest of the kill can cost (the Treasures it makes on the way pay for a taxed draw outlet)."""
        i, o = self.outlet()
        if o is None:
            return 10 ** 6
        n, each = self.uses(o), _cost(o.cost).total
        if not o.tap and self.b.tribute:
            return each + sum(m.cost.total for m in self.missing())
        got = n * each + sum(m.cost.total for m in self.missing())
        if o.tap:
            back = self.b.blinkers[0][1].total if self.b.blinkers else 3
            got += back * (n - (0 if i and i in self.tapped else 1))
        return got

    # -- putting an engine together
    def key(self) -> tuple:
        return (tuple(sorted(self.b.names.values())), frozenset(self.b.names[i] for i in self.tapped if i in self.b.names),
                tuple(sorted((self.tot + self.held).items())), self.hand, self.land_drop, frozenset(self.sick))

    def possible(self) -> bool:
        """A cheap necessary condition: an outlet, and every part of some engine, in play or in a zone we can reach."""
        if self.outlet()[1] is None:
            return False
        if self.b.engines or not self.outlet()[1].tap:
            return True
        cards = [p.card for p in self.b.pos.bf] + [self.b.pos.card(n) for n in set(self.hand) | set(self.command)]
        have: set = set()
        for c in cards:
            have |= roles(c)
        find = "search" in have or any(M.tutors(c) for c in cards)
        blink = ("blinker" in have or find) and ("untapper" in have or "haste" in have or find) and ("several" in have or find)
        twiddle = "twiddler" in have and ("borrower" in have or find)
        return blink or twiddle

    def distance(self) -> float:
        """How far this is from an engine: the parts it lacks."""
        b = self.b
        if b.engines:
            return 0.0
        blink = (not b.blinkers) + (not (b.untappers or b.haste)) + (not any(t.net > 3 for t in b.tappers))
        twiddle = max(0, 2 - len(b.twiddlers)) + (not (b.crew or b.tappers))
        return 2.0 * min([blink, twiddle] + ([len(self.taxing())] if not self.damage else []))

    def taxing(self) -> list:
        """What the draw outlet that pays for itself lacks: the outlet, the tax on their draws, the mana doubler."""
        b = self.b
        return [r for r, have in (("outlet", any(not o.damage for _i, o in b.outlets)), ("tribute", b.tribute), ("bonus", b.bonus)) if not have]

    def lacks(self) -> list:
        """The roles worth putting into play or finding."""
        b, out = self.b, []
        if not self.damage and self.distance() == 2.0 * len(self.taxing()) > 0:
            return self.taxing()
        if b.search is None:
            out.append("search")
        if not b.blinkers:
            out.append("blinker")
        if not b.untappers:
            out.append("untapper")
        if not b.haste and any(t.creature for t in b.tappers):
            out.append("haste")
        if not any(t.net > 3 for t in b.tappers):
            out.append("several")
        if len(b.twiddlers) == 1:
            out += ["borrower"]
        elif len(b.twiddlers) == 2 and not b.engines:
            out.append("crew")
        if self.outlet()[1] is None or not self.b.outlets:
            out.append("outlet")
        return out

    def openings(self) -> list:
        """The states one move away that may bring an engine nearer."""
        out: list = []
        o = self.outlet()[1]
        res = self.reserve(o)

        def try_(f: Any) -> None:
            q = self.copy()
            if f(q) and len(q.acts) > len(self.acts) and q.life > 0:
                out.append(q)
        for t in self.b.tappers:
            if self.ready(t):
                try_(lambda q, t=t: q.tap(t, res, 0))
                if t.free and not self.b.engines and not self.b.wild:
                    # her colours for what is cast next, not for the whole rest of the kill (tr-r10 fresh-07: Selvala's
                    # seven gave one white of Emiel's two)
                    for want in self.next_costs():
                        try_(lambda q, t=t, want=want: q.tap(t, want, 0))
        if len(self.b.twiddlers) >= 2 and (self.b.tappers or self.b.crew):
            # one of the two gives a mana before the other untaps it
            for s in self.b.ones:
                if s.group in self.b.twiddlers and s in self.ones():
                    for c in sorted(s.colours & (frozenset("G") | frozenset(c for c in res if res[c])) or s.colours)[:2]:
                        try_(lambda q, s=s, c=c: (q.one(s, c), True)[1])
            for a in self.b.twiddlers:
                if a in self.tapped or a in self.sick:
                    continue
                for c in [t.id for t in self.b.tappers if t.legend and t.id not in (a,)] + self.b.legends[:4]:
                    for d in self.b.twiddlers:
                        if d != a and c not in (a, d) and (c in self.tapped or d in self.tapped):
                            try_(lambda q, a=a, c=c, d=d: (q.twiddle(a, (d, c)), True)[1])
        # mana that costs less than it makes, and the land for the turn
        if self.b.pos.main:
            for n in sorted(set(self.hand)):
                c = self.b.pos.card(n)
                types = c.get("types") or []
                from . import win_search as W
                if "Land" in types:
                    if self.land_drop:
                        try_(lambda q, n=n: q.get(Piece("mana", "land", n, R.Cost()), res))
                elif int(c.get("mana_value") or 0) <= 1 and "Artifact" in types and W.castable_now(self.b.pos, n) and \
                        any(a.tap and a.effect.lower().startswith("add ") for a in M.abilities(c.get("rules"))):
                    try_(lambda q, n=n: q.get(Piece("mana", "cast", n, _cost(W.cost_of(self.b.pos, n))), res))
        lacks = self.lacks()
        done: set = set()
        if self.b.search is not None and not self.b.engines and self.b.tappers:
            # one more permanent that taps for several, untapped as it comes: more than its search costs
            m = self.find("several")
            if m is not None and m.how == "search":
                done.add(m.name)
                try_(lambda q, m=m: q.get(m, res))
        for role in lacks:
            m = self.find(role)
            if m is not None and m.how == "later":
                m = self.grower()
            if m is not None and m.name not in done:
                done.add(m.name)
                try_(lambda q, m=m: q.get(m, res))
        if not self.b.pos.hate.no_search:
            for n in sorted(set(self.hand)):
                for t in M.tutors(self.b.pos.card(n)):
                    own = int(self.b.pos.card(n).get("mana_value") or 0)
                    for target in sorted(x for x in self.lib if roles(self.b.pos.card(x)) & set(lacks)
                                         and t.finds(self.b.pos.card(x), own_mv=own))[:8]:
                        try_(lambda q, n=n, t=t, target=target: q.tutor(n, t, target, res))
        return out

    def next_costs(self) -> list:
        """The coloured pips of the pieces an engine still lacks, cheapest first: each alone, and with a search."""
        search = Counter(min(p) for p in self.b.search[1].pips) if self.b.search is not None else Counter()
        out: list = []
        for role in self.lacks():
            m = self.find(role)
            if m is not None and m.how == "cast" and m.cost.pips:
                pips = Counter(min(p) for p in m.cost.pips)
                out += [w for w in (pips, pips + search) if w not in out]
        return out[:4]

    # -- the kill
    def kill(self) -> "Sim | None":
        """The whole rest of the kill from this pool, or None when it does not close."""
        s = self.copy()
        s.plain, s.busy = True, frozenset()
        for _ in range(60):
            m = s.missing()
            if not m:
                break
            res = s.reserve(s.outlet()[1])
            if any(s.tap(t, res, 0) for t in s.b.tappers if s.ready(t)):
                continue
            if m[0].how in ("none", "later") or not (s.get(m[0], res) or s.colour(m[0].cost, res)):
                return None
        i, o = s.outlet()
        if not i or o is None:
            return None
        way = s.b.way()
        for _ in range(MAX_STEPS):
            if s.won():
                return s
            res = s.reserve(o)
            if any(s.tap(t, res, 0) for t in s.b.tappers if s.ready(t)):
                continue
            if s.painful(i, o) and s.enrich(res):
                continue
            if not o.tap or i not in s.tapped:
                if not s.use(i, o, res) and not s.colour(_cost(o.cost), res, i):
                    return None
            elif way is None or not s.fresh(i, res):
                return None
        return None

    def colour(self, cost: R.Cost, res: Counter, avoid: str = "") -> bool:
        """``cost`` lacks a colour: a tapped source of that colour is untapped by the blinked untapper and tapped again."""
        way = self.b.way()
        if way is None or self.mana < way[0][1].total + cost.total - 1:
            return False
        units = [frozenset(c) for c, n in self.tot.items() for _ in range(min(n, 5))]
        by: dict = {}
        for s in (s for s in self.ones() if s.group != avoid):
            by[s.group] = by.get(s.group, frozenset()) | s.colours
        units += by.values()
        paid: list = []
        for p in cost.pips:
            if R.pay_units(units, paid + [p], 0) is not None:
                paid.append(p)
                continue
            srcs = [s for s in self.b.ones if s.group in self.tapped and s.colours & p and not s.sac and s.entry not in ("crew", "grave")
                    and s.group not in self.sick and s.rank != (5,) and self.life - s.life > LIFE_FLOOR]
            # the engine makes one colour (Gaea's Cradle): what else taps for several mana gives the rest
            more = max((t for t in self.b.tappers if t.id in self.tapped and t.id not in self.sick and t.net > 0
                        and any(p & u for u in t.src.units) and self.life - t.src.life > LIFE_FLOOR
                        and all(any(self.tot[c] for c in q) or self.b.wild and t.creature for q in t.src.cost.pips)),
                       key=lambda t: (t.net, t.name), default=None)
            if more is not None:
                return self.fresh(more.id, res, more.src.cost)
            if not srcs:
                return self.enrich(res)
            s = min(srcs, key=lambda s: (s.life, len(s.colours), s.name))
            if not self.fresh(s.group, res):
                return False
            self.one(s, min(s.colours & p))
            return True
        return False

    def painful(self, i: str, o: M.Outlet) -> bool:
        """The colours of the uses still to come cost more life than we have: every tap of a painful land is one
        (tr-r15b ia-fresh-02: Starting Town was to give the {B}{R} of 26 activations at 32 life)."""
        each = 0
        for p in _cost(o.cost).pips:
            free = any(t.src.life == 0 and any(p & u for u in t.src.units) and t.id not in self.sick for t in self.b.tappers)
            each += 0 if free else min((s.life for s in self.b.ones if s.colours & p and not s.sac and s.entry not in ("crew", "grave") and s.group != i
                                        and s.group not in self.sick), default=0)
        return each > 0 and self.life - each * self.uses(o) <= LIFE_FLOOR

    def enrich(self, res: Counter) -> bool:
        """The engine makes mana without end but not a colour the kill asks for, or only for life we do not have: the searcher
        finds haste (or we cast it), then a legend that taps for every colour, and that one takes the engine's untaps when a
        colour is wanted."""
        if not self.b.search or self.asked:
            return False
        if not self.b.haste:
            m = self.find("haste")
            return bool(m and m.how in (("search",) if self.b.wild else ("search", "cast")) and self.paid(m, res))
        key = ("rich", len(self.lib))
        if key not in self.b.memo:
            self.b.memo[key] = ""
            for n in sorted(self.lib):
                c = self.b.pos.card(n)
                if _legend(c) and "several" in roles(c) and int(c.get("mana_value") or 0) < self.b.power() and \
                        not (self.b.pos.hate.cage and "Creature" in (c.get("types") or [])):
                    q = enter(self.b.pos, n)
                    if q is not None and any(t.name == n and all(u == R.ANY for u in t.src.units) for t in Board(q).tappers):
                        self.b.memo[key] = n
                        break
        n = self.b.memo[key]
        return bool(n) and self.paid(Piece("several", "search", n, self.b.search[1], True), res)

    def paid(self, m: Piece, res: Counter) -> bool:
        """``m`` enters, or one step is made towards a colour it costs."""
        if self.get(m, res):
            return True
        if self.b.wild:
            return False
        self.asked = True                       # what gives the colours is not itself looked for with them
        got = self.colour(m.cost, res)
        self.asked = False
        return got

    # -- growing
    def grow(self) -> bool:
        """One action of the best engine."""
        if not self.b.engines:
            return False
        net, kind, t, who, target = self.b.engines[0]
        _i, o = self.outlet()
        left = self.price() - self.mana
        gain, n = (0, "") if self.plain else self.b.boost(self.lib)
        if n and left / net - left / (net + gain) <= 5 / net + 1:
            self.plain, n = True, ""                    # the rest is too short for a faster engine to pay for its search
        res = self.reserve(o)
        if self.saving:
            res = Counter(next(iter(sorted(p))) for p in self.b.search[1].pips)     # these first, the outlet's later
            if not n or self.mana < who[1].total + 5:
                self.saving, self.plain, n = False, True, ""                      # it cost more than was there
        self.busy = busy = frozenset(who) if kind == "twiddle" else frozenset()
        for x in sorted((x for x in self.b.tappers if self.ready(x) and x.id not in busy),
                        key=lambda x: (x.src.cost.total, -x.net, x.name)):
            if self.tap(x, res, left):
                return True
        if kind == "twiddle":
            if n and self.mana >= 6 and self.faster(n, t, res):
                return True
            if t is None and target not in self.tapped:
                src = self.b.crewed(target)
                self.one(src, self.colour_for(src, res) if not self.b.wild else self.wild_colour(res, left))
                return True
            if t is not None and self.spark(t, who, res):
                return True
            a = next((a for a in who if a not in self.tapped and a not in self.sick), None)
            if a is None or (t is not None and target not in self.tapped):
                return False
            self.twiddle(a, tuple(x for x in who if x != a) + (target,))
            return True
        if t.id in self.sick:
            return False
        if not self.b.wild and self.mana >= 25 and o is not None and self.painful(_i, o) and self.enrich(res):
            return True                                 # the kill waits for it, and it makes more than what we have
        if t.id not in self.tapped:                     # untapped, and its own cost has no colour to pay it
            return self.colour(t.src.cost, res)
        if n and self.mana >= 5 + who[1].total + t.src.cost.total and self.faster(n, t, res):
            self.saving = False
            return True
        if n and kind == "blink" and not self.b.wild and (self.saving or self.mana >= 25) and left / net > (left + 20) / (net + gain) + 5:
            # the engine does not make the colours of the search: its untaps go to the sources of those colours for a while
            self.saving = True
            res = Counter(next(iter(sorted(p))) for p in self.b.search[1].pips)
            if self.colour(self.b.search[1], res):
                return True
        return self.blink(who, target, t.id if kind == "blink" else "", res, t.src.cost)

    def spark(self, t: Tapper, who: tuple, res: Counter) -> bool:
        """Nothing is left that pays the tapper's own cost (Selvala's {G}): one of the two untaps a spent source of it, while the other can
        still untap that one and the tapper. (tr-r22 ia-fresh-16 s2 row 221: every land was tapped, Ioreth and Marvin were not, and the
        pilot passed with mana without end on its board.)"""
        if any(a in self.tapped or a in self.sick for a in who) or self.copy().cover(t.src.cost, t.creature, res, avoid=t.id) is not None:
            return False
        spent = [s for s in self.b.ones if s.group in self.tapped and s.group not in (*who, t.id) and not s.sac and s.entry not in ("crew", "grave")
                 and not (s.creature and s.group in self.sick) and self.life - s.life > LIFE_FLOOR]
        for u in (a for a in who if a in self.b.turners):
            for s in sorted(spent, key=lambda s: (s.life, len(s.colours), s.name, s.group)):
                q = self.copy()
                if q._turn(u, s.group) and q.cover(t.src.cost, t.creature, res, avoid=t.id) is not None:
                    return self._turn(u, s.group)
        return False

    def faster(self, name: str, t: Tapper | None, res: Counter) -> bool:
        """The search that speeds the engine up, when the pool still starts its next turn afterwards."""
        trial = self.copy()
        if not trial.get(Piece("boost", "search", name, self.b.search[1], True), res) or (
                t is not None and not self.b.wild and not all(any(trial.tot[c] for c in p) for p in t.src.cost.pips)):
            return False
        self.__dict__.update(trial.__dict__)
        return True

    def wild_colour(self, res: Counter, left: int) -> str:
        tot = self.tot
        return next((c for c in "RWUGB" if tot[c] < res[c]), "B") if left <= res["R"] + res["W"] else "B"


def _wanted(line: str) -> str:
    """The part of an ability's text that names it among its permanent's (the engine writes the card's name for {this})."""
    return re.sub(r"<[^>]+>", "", line).split("{this}")[0].strip().lower()[:80]


def _mana_of(o: Any) -> int:
    """The most mana an opponent can still make: what may pay a tax."""
    n = 0
    for p in o.battlefield:
        if p.tapped:
            continue
        lines = R.mana_lines(p.rules or (p.card or {}).get("rules") or [])
        n += max((max(1, len(re.findall(r"\{[WUBRGC]\}", ln.split(":", 1)[1]))) for ln in lines), default=0)
    return n


IN_ORDER, FIRST_ONE, EVENLY = "in order", "the first one", "evenly"     # who draws: the first two of the order; its first and the fullest library; the two fullest
OWN_LIBRARY = 10                # cards our library keeps when an order asks us to draw beside the last opponent


def _drawing(libs: dict, order: tuple, course: str) -> list:
    """The two opponents who draw next, or the last one."""
    full = sorted((n for n in libs if libs[n] > 0), key=lambda n: (-libs[n], n))
    if course == EVENLY:
        return full[:2]
    first = [n for n in order if libs[n] > 0]
    return first[:2] if course == IN_ORDER else first[:1] + [n for n in full if n != first[0]][:1]


@lru_cache(maxsize=8192)
def drawn_out(libs: tuple, order: tuple, course: str) -> tuple[int, int]:
    """(uses of a draw for two players until every opponent has drawn from an empty library, the cards we draw beside the last of them)."""
    left, uses, own = dict(libs), 0, 0
    while who := _drawing(left, order, course):
        uses += 1
        own += len(who) == 1
        for n in who:
            left[n] -= 1
    return uses, own


# ---- the search ---------------------------------------------------------------------------------------

@dataclass
class LoopPlan:
    acts: list
    sigs: list
    why: str
    uses: int = 0
    nodes: int = 0

    def labels(self) -> list:
        return [a.label() for a in self.acts]


MAX_NODES = 160                 # openings tried before the engine turns (a count, so replays repeat exactly)
MAX_TURNED = 12                 # states with an engine in play that may be turned without a kill coming of it
ENGINE_ROLES = ("blinker", "untapper", "haste", "several", "search", "twiddler", "crew", "wild", "bonus")


def solve(pos: Any, banned: Iterable[tuple] = (), max_nodes: int = MAX_NODES) -> LoopPlan | None:
    """The actions that win from this position, or None: an engine in play is turned until the kill is paid for; without
    one, the openings that put one together are tried, shortest first. ``banned``: actions the engine refused. An opponent out
    of reach (The One Ring) makes it no win: None, unless ``pos.partial`` asks for the kill of the others (sis_ahead)."""
    if pos.hate.unknown or pos.shield and not getattr(pos, "partial", False):
        return None
    banned = set(banned)
    plan = _solve(pos, banned, max_nodes)
    if plan is None:
        from . import win_chain
        plan = win_chain.find(pos, banned, last=_ROLES)
    if plan is not None and pos.shield:
        plan.why = f"not yet a win, {' and '.join(sorted(pos.shield))} cannot be reached this turn: the others die; {plan.why}"
    return plan


def _solve(pos: Any, banned: set, max_nodes: int) -> LoopPlan | None:
    for damage in (True, False):
        start = Sim(pos, damage)
        if start.won() or not start.possible():
            continue
        heap: list = [(start.distance(), 0, start)]
        seen: set = set()
        nodes = pushed = turned = 0
        while heap and nodes < max_nodes and turned < MAX_TURNED:
            _f, _i, s = heapq.heappop(heap)
            k = s.key()
            if k in seen:
                continue
            seen.add(k)
            nodes += 1
            turned += bool(s.b.engines)
            plan = _run(s)
            if plan is not None and not any(a.key in banned for a in plan.acts):
                plan.nodes = nodes
                return plan
            if len(s.acts) > 14:
                continue
            for q in s.openings():
                if q.acts[len(s.acts)].key in banned:
                    continue
                pushed += 1
                heapq.heappush(heap, (q.distance() + 0.5 * len(q.acts), pushed, q))
    return None


def _run(s: Sim) -> LoopPlan | None:
    """Grow, then kill, from this state on; without the searches that only speed the engine up when those spoil it. A draw for two players at
    a time finishes one opponent after the other where the mana and our own library allow it: drawn evenly, all of them hold their whole
    decks and none is out (tr-r23 ia-fresh-23 rows 434 to 1245)."""
    for course in (IN_ORDER, FIRST_ONE) if s.order and s.course == EVENLY else ():
        if s.lib_size - drawn_out(tuple(s.libs.items()), s.order, course)[1] >= OWN_LIBRARY:
            q = s.copy()
            q.course = course
            got = _run(q)
            if got is not None:
                return got
    got = _play(s.copy())
    if got is None and s.b.engines and not s.plain and s.b.boost(s.lib)[1]:
        s = s.copy()
        s.plain = True
        got = _play(s)
    return got


def _play(s: Sim) -> LoopPlan | None:
    i, o = s.outlet()
    if o is None or s.won() or any(m.how == "none" for m in s.missing()):
        return None

    def have() -> int:
        return s.mana + sum(x.amount for x in s.ones()) + sum(t.net for t in s.b.tappers if s.ready(t))
    if not s.b.engines and have() < s.price():
        return None
    n = s.uses(o)
    tried = -1.0
    for _ in range(MAX_STEPS):
        h = have()
        if tried >= 0 and h > 3 * s.price() + 80:
            return None                             # mana is not what is lacking (asked once, however much there is: 44 Treasures, tr-r23 ia-fresh-23 row 1219)
        if h >= s.price() and h >= tried:
            k = s.kill()
            if k is not None:
                what = f"{n} times {s.b.names.get(i) or 'the outlet still to come'}" if o.damage else f"{n} times two draws"
                e = s.b.engines[0] if s.b.engines else None
                return LoopPlan(k.acts, k.sigs, f"{what}; " + (f"the {e[1]} engine nets {e[0]}" if e else "no engine needed")
                                + f"; {sum(a.kind == 'blink' for a in k.acts)} blinks", n)
            tried = h * 1.08 + 1
        if not s.grow():
            return None
    return None


USEFUL = re.compile(r"\bdraws? |search your library|can't cast|can't be countered|hexproof|indestructible|"
                    r"abilities you activate cost|cost \{\d\} less|untap ")


def useful(card: dict) -> tuple | None:
    """How soon a legend is wanted on a board with mana without end (lowest first): a part of a kill, what draws, finds or shields; None:
    it changes nothing there."""
    if not _legend(card):
        return None
    own = roles(card) - {"several"}
    text = " ".join(str(r) for r in card.get("rules") or []).lower()
    if not own and not USEFUL.search(text):
        return None
    return (not own, "draw" not in text, int(card.get("mana_value") or 0), str(card.get("name")))


def stock(pos: Any, banned: Iterable[tuple] = ()) -> LoopPlan | None:
    """The next search of an engine that makes mana without end and has no kill to pay for (``solve`` found none): the legend that helps
    most enters, and the board is asked again for a win. The engine must turn on afterwards. (tr-r16 ia-seen-03: with Selvala and Emiel
    turning, the pilot dug with Kinnan for what it had and used Sisay's search not once.)"""
    s = Sim(pos, True)
    if pos.hate.unknown or not s.b.engines or s.b.search is None or pos.hate.no_search:
        return None
    here = {p.name for p in pos.bf}
    want = sorted((k, n) for n in s.lib - here for k in [useful(pos.card(n))]
                  if k is not None and k[2] < s.b.power() and not (pos.hate.cage and "Creature" in (pos.card(n).get("types") or [])))
    if not want:
        return _drawn(s, banned)
    for _k, name in want[:3]:
        got = _stocked(s.copy(), Piece("stock", "search", name, s.b.search[1], True))
        if got is not None and not any(a.key in banned for a in got.acts):
            return LoopPlan(got.acts, got.sigs, f"mana without end and no kill yet: {name} enters, {len(want)} legends would help")
    return None


ENTERS_DRAWS = re.compile(r"^when \{this\} enters, (?:you )?draw a card", re.I)


def _drawn(s: Sim, banned: Iterable[tuple]) -> LoopPlan | None:
    """No legend is left to find and what ends the game is still in our library (Gleaming Splendor, which no search of a legend finds): a
    creature that draws as it enters is blinked until it comes."""
    pos, b = s.b.pos, s.b
    rest = [n for n in sorted(s.lib) if "outlet" in roles(pos.card(n)) and "Land" not in (pos.card(n).get("types") or [])]
    if not rest or not pos.main or s.lib_size < 2 or pos.hate.no_draw or pos.hate.draw_pain:
        return None
    draws = [str(p.id) for p in pos.bf if p.is_creature and not p.is_token and any(ENTERS_DRAWS.search(r) for r in b.rules[str(p.id)])]
    who = next(((w, i) for w in b.blinkers for i in draws if i != w[0]), None)
    s.plain = True
    for _ in range(MAX_STEPS if who is not None else 0):
        q = s.copy()
        if q.blink(who[0], who[1], "", Counter()) and _turns(q.copy()):
            return None if any(a.key in banned for a in q.acts) else \
                LoopPlan(q.acts, q.sigs, f"mana without end and no kill yet: {b.names[who[1]]} draws towards {rest[0]}")
        if not s.grow():
            break
    return None


def _stocked(s: Sim, m: Piece) -> Sim | None:
    s.plain = True
    s.want = pips = Counter(min(p) for p in m.cost.pips)
    for _ in range(MAX_STEPS):
        q = s.copy()
        if q.get(m, Counter()) and _turns(q.copy()):
            return q
        if s.mana > 80 and not s.colour(m.cost, pips) or s.mana <= 80 and not s.grow():
            return None
    return None


def _turns(s: Sim) -> bool:
    """The engine still makes more than it takes: a few turns on, there is more mana than now."""
    had = s.mana
    for _ in range(24):
        if s.mana > had + 5:
            return True
        if not s.grow():
            return False
    return False


# ---- pool order -----------------------------------------------------------------------------------------------------

class Pool(list):
    """The pool in the order it was made. ``held``: the part of it that pays for abilities of creatures alone (Shang-Chi's mana):
    the engine shows one pool, so what our plays made and spent of it is kept here. ``note``: the play sent last."""
    held: Any = None
    note: Any = None


def _held(items: Any, pool: Counter) -> Counter:
    """What is held of the pool we see: the last play spent its mana and made its own, or changed nothing yet."""
    n = getattr(items, "note", None)
    held = Counter((n.held if n is not None else getattr(items, "held", None)) or {})
    if n is not None and +Counter(pool) != n.pool:
        held = held - Counter(n.words) + n.made
    return +Counter({c: min(k, int(pool.get(c, 0))) for c, k in held.items()})


def note(ctx: Any, act: LoopAct) -> None:
    """``act`` is sent: what it takes from the held mana and what it adds is known when the pool is seen again."""
    mem = getattr(getattr(ctx, "memory", None), "__dict__", {})
    where, items = mem.get("csi_pool_items") or (None, None)
    if where is None:
        return
    p = next((p for p in ctx.view.me.battlefield if act.pid and str(p.id) == act.pid), None)
    made: Counter = Counter()
    if p is not None and act.kind == "tap":
        s = next((s for s in R.perm_sources(ctx, p, check_tap=False) if s.spend == "creature_ability"), None)
        if s is not None and act.text and act.text in _wanted(R.mana_lines(R._rules(p))[s.index]):
            made[act.colour] = len(s.units)
    out = Pool(items or [])
    out.held = Counter(getattr(items, "held", None) or {})
    if not out.held and not made and getattr(items, "note", None) is None:
        return
    out.note = SimpleNamespace(pool=sum((Counter(i) for i in out), Counter()), held=Counter(out.held), made=made,
                               words=tuple(act.words) if p is not None and p.is_creature else ())
    mem["csi_pool_items"] = (where, out)


def track(items: list | None, pool: Counter) -> list:
    """The pool in the order it was made, brought up to date with what we see: mana gone left from the oldest, mana new
    is the newest."""
    was = items
    items = [Counter(i) for i in items or []]
    have = sum(items, Counter())
    new = Counter()
    for c in ORDER:
        d = int(pool.get(c, 0)) - have[c]
        if d > 0:
            new[c] = d
        for it in items:
            if d >= 0:
                break
            k = min(it[c], -d)
            it[c] -= k
            d += k
    out = Pool([+it for it in items if +it] + ([new] if new else []))
    out.held, out.note = _held(was, pool), getattr(was, "note", None)
    return out


# ---- the engine's action and its prompts ----------------------------------------------------------------------------

def action(ctx: Any, act: LoopAct) -> dict | None:
    """The action in the engine's terms, or None when it is not offered. A tap for mana is never listed: it is named."""
    from ..generalist.core import choice_key
    if act.kind in ("tap", "crew", "food"):
        out = {"choice": MANA_TAP + act.pid}
    else:
        c = next((c for c in ctx.choices if (str(c.get("id")) == act.pid if act.pid else _norm(c.get("name")) == _norm(act.name))),
                 None)
        if c is None:
            return None
        out = {"choice": choice_key(c)}
    if act.text:
        out["text"] = act.text
    if act.words:
        out["mana_plan"] = ",".join(R.POOL_WORDS[c] for c in act.words)
    else:
        out["auto_tap"] = True
    note(ctx, act)
    return out


COLOUR = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless"}


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def answer(ctx: Any, act: LoopAct, pos: Any) -> tuple[dict, str] | None:
    """The answer to a prompt ``act`` raised, or None (not ours)."""
    from ..generalist.core import choice_key
    low = (ctx.req.message or "").lower()
    kind = ctx.kind
    if "distribute mana" in low:
        items = getattr(ctx.req.legal, "items", None) or []
        if not act.split:
            return None                             # another source, tapped to pay for this: whoever named it says what it makes
        want = [int(act.split.get(str(i.get("description") or "").strip().upper()[:1], 0)) for i in items]
        total = getattr(ctx.req.legal, "total_max", None)
        if want and total is not None and sum(want) != total:
            k = max(range(len(want)), key=lambda j: want[j])
            want[k] = max(0, want[k] + int(total) - sum(want))
        return ({"amounts": want}, "split " + act.label()) if sum(want) else None
    if kind == "amount":
        return ({"amount": act.x}, f"X={act.x}") if act.x or "{x}" in low or "value of x" in low else None
    clone = act.kind == "cast" and by_spent(pos.card(act.name))
    if kind == "ask":
        if clone and ("use effect" in low or "copy" in low):
            return {"choice": "yes" if act.picks else "no"}, f"copies {act.picks[0]}" if act.picks else "stays itself"
        if act.kind in ("cast", "search", "transmute", "crack") and re.search(r"copy|imprint|exile a nonartifact|discard a? ?land|search", low):
            return {"choice": "yes" if "copy" not in low else "no"}, "its own choice"
        if "2 life" in low:
            return {"choice": "yes" if pos.life > 6 else "no"}, "2 life"
        if "untap that permanent" in low or "tap or untap" in low:
            return {"choice": "yes"}, "untap it"
        if "tap that permanent" in low or "pay {g/w}" in low or "draw a card" in low or "exchange" in low:
            return {"choice": "no"}, "not needed"
        return None
    if not ctx.choices:
        return None

    def text(c: dict) -> str:
        return str(c.get("description") or c.get("name") or c.get("text") or "").lower()

    def name(c: dict) -> str:
        return _norm(c.get("name") or c.get("description"))

    def pick(ok: Any, why: str) -> tuple[dict, str] | None:
        c = next((c for c in ctx.choices if ok(c)), None)
        return ({"choice": choice_key(c)}, f"{why} {c.get('name') or ''}".strip()) if c is not None else None

    def each(key: Any, wanted: Iterable[str], why: str) -> tuple[dict, str] | None:
        c = next((c for c in ctx.choices if key(c) in wanted and key(c) not in act.done), None)
        if c is None:
            return None
        act.done.append(key(c))
        return {"choice": choice_key(c)}, f"{why} {c.get('name') or c.get('description')}"

    def ident(c: dict) -> str:
        return str(c.get("id"))
    if low.startswith("pick triggered ability"):
        return {"choice": choice_key(ctx.choices[0])}, "trigger order"
    if kind == "choose_ability" or low.startswith("choose spell or ability"):
        if (m := re.match(r"choose spell or ability to play:? *(.+?)(?: *\[|$)", low)) and act.name and _norm(m[1]) != _norm(act.name):
            return None                             # another plan's play went out instead of this one: the prompt is for that card
        if act.kind in ("land", "cast") and not act.text:       # a channel land or creature: its card, not its other abilities
            return pick(lambda c: text(c).startswith({"land": "play ", "cast": "cast "}[act.kind]), act.kind)
        return pick(lambda c: act.text in text(c), "ability") if act.text else None
    if re.search(r"mana color|color of mana|type of mana|which mana to produce|choose a? ?color", low):
        w = act.colour
        return pick(lambda c: COLOUR.get(w, "?") in text(c) or "{" + w.lower() + "}" in text(c), "colour " + w) if w else None
    if kind not in ("target", "choose_choice"):
        return None
    if clone and act.picks and "amount of mana spent" in low:
        return pick(lambda c: name(c) == _norm(act.picks[0]), "copies")
    if act.kind == "food":
        return each(ident, act.targets, "a Food:")
    if act.kind == "crew" or (act.kind == "blink" and "creature" in low):
        return pick(lambda c: ident(c) == act.target, act.kind)
    if act.kind in ("twiddle", "loyalty"):
        here = {ident(c) for c in ctx.choices}
        nxt = next((t for t in act.targets if t in here and t not in act.done), "")      # in the plan's order: Teferi's artifact first
        got = each(ident, (nxt,), "untap") if nxt else None
        # a type of target the plan has no use for (Teferi: up to one artifact, creature and land)
        return got if got is not None or act.kind == "twiddle" or "up to one" not in low else ({"choice": "no"}, "no more to untap")
    if act.kind == "outlet" and act.targets:
        return each(name, {_norm(t) for t in act.targets}, "draws:")
    if act.kind == "grave":
        return pick(lambda c: "Land" in (pos.card(str(c.get("name"))).get("types") or []), "exile")
    if act.kind == "cast" and ("imprint" in low or ("exile" in low and "from your hand" in low)):
        from .win_search import imprint
        return pick(lambda c: name(c) == _norm(act.picks[0] if act.picks else imprint(pos)), "imprint")
    if act.kind == "cast" and "discard" in low and "land" in low:
        got = pick(lambda c: name(c) in {_norm(p) for p in act.picks}, "discard")      # the land the line does without
        return got or ({"choice": choice_key(ctx.choices[0])}, "a land for its cost")
    # the enter trigger's target: our board is asked about, not the library (tr-r11d fresh-03: Derevi, just found, untapped herself)
    if act.untap and any(ident(c) == act.untap for c in ctx.choices):
        return pick(lambda c: ident(c) == act.untap, "untap")
    if act.picks:
        ours = {str(p.id) for p in getattr(pos, "bf", None) or ()}
        got = pick(lambda c: name(c) in {_norm(p) for p in act.picks} and ident(c) not in ours, "find")
        if got is not None:
            return got
    return None


__all__ = ["solve", "roles", "deck_can", "action", "answer", "track", "Pool", "LoopPlan", "LoopAct", "Sim", "enter", "refresh"]
