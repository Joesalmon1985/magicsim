"""The land of this turn, one question for every deck: which land lets us cast the most of our hand this turn and next.

Two failures came back round after round, each time mended for the case at hand (F-111: a land or a fetch that does not bring the colour our
hand needs; F-112: lands in the wrong order). Every case of round 23 has the same shape: the land was rated by what it makes in general, its
colours and its price, and nobody laid the turn out. Here it is laid out. For each land that can go down, or that a search can bring:

* this turn: what is untapped, with this land if it enters untapped;
* next turn: all that untaps, with this land and the best other land of our hand;
* what of our hand and the command zone the two turns cast together, a permanent that makes mana at work once it is there.

A cast counts by what it does for us (``worth_of``) and a little less next turn than now. Of lands that cast as much, a search takes the one that
pays for more of the colours still asked for, and the land drop the one that leaves the most mana for the next turns: a land that enters tapped goes
down when nothing needs mana. Where nothing is better the land chosen stays: its colours, its price and what a plan wants of it are others' to
weigh. Only what we see is read: hand, board and our own decklist.
"""
from __future__ import annotations

import re
from dataclasses import replace
from itertools import combinations
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.view import build_perm
from . import decks, fetch_colours, resources, searching, spend, turn_order

LATER = 0.75                    # a cast of next turn beside one of this turn
MARGIN = 0.2                    # a difference below this is none
SPELLS = 7                      # the cards laid out, the most useful first
OTHER = re.compile(r"add one mana of any color\. spend this mana only to cast a creature", re.I)
NO_COLOUR = frozenset("C")
UNLESS_BASIC = re.compile(r"unless you control an? (\w+)(?: or an? (\w+))?", re.I)
FLEETING = re.compile(r"at the beginning of the end step, sacrifice \{this\}|\byou win the game\b", re.I)
IDLE_USE = re.compile(r"\bsacrifice\b|\buntap \{this\}|\bequip\b", re.I)
RITUAL_WORTH = 2.0              # a ritual's colour beside those of the cards it helps to cast (``reach``)
NEW_HAND = re.compile(r"\bdraws? (?:\w+ )?cards\b", re.I)
FIND_X = 2                      # a spell with {X} does something from here on: Green Sun's Zenith for a creature of two mana
DIGS = re.compile(r"\bdraws? (?:two|three|four|five|six|seven|x|that many) cards|reveal the top card of your library and put that card into your hand", re.I)
HARM = re.compile(r"\b(?:destroy|exile|return|counter) (?:target|all|each)|can't cast|gets? -", re.I)


class Hand:
    """The two turns as they stand, read once for a prompt; ``of(land)`` lays them out with that land."""

    def __init__(self, player: Any, ctx: Any) -> None:
        self.ctx, self.view, self.race = ctx, ctx.view, bool(player.goldfish)
        v, self.lands = self.view, sorted({h.name for h in ctx.view.hand if h.is_land or "Land" in turn_order._types(ctx, h.name)})
        self.count = {n: sum(h.name == n for h in v.hand) for n in self.lands}
        self.no_search = bool(searching.stopped(v)[0])              # Opposition Agent takes what a fetch land finds
        self.here = {p.name for p in v.me.battlefield}
        self.creatures = sum(bool(p.is_creature) for p in v.me.battlefield)
        self.kept = [p for p in v.me.battlefield if not self.goes(p.name)]
        self.leaving = [p for p in v.me.battlefield if p not in self.kept]
        self.now = [u for p in v.me.battlefield if not p.tapped for u in self._units(p, True)] + [(frozenset(c), frozenset(c)) for c, n in resources.floating(ctx).items() for _ in range(n)]
        self.next = [u for p in self.kept if not (p.tapped and resources.stays_tapped(p)) for u in self._units(p, False)]
        self.if_kept = [u for p in self.leaving for u in self._units(p, False)]
        self.made: dict = {}
        self.sinks: list[int] = []                                  # what takes mana again and again
        self._limits()
        self.spells = self._spells()
        self.rituals = [resources.parse(str(turn_order._card(ctx, n).get("mana_cost") or "")) for n in sorted({h.name for h in v.hand}) if any(turn_order.RITUAL.match(r) for r in turn_order._rules(ctx, n))]
        self.paid: dict = {}

    # -- what the table forbids -------------------------------------------------------------------------------------------------------------
    def _limits(self) -> None:
        """What permanents in play say of our spells (win_search.read_hate): a mana value bound to our lands or fixed, and so many spells a turn. (tr-r24 ia-fresh-01 s1
        row 8: under Lavinia, City of Traitors went down for an Arcane Signet that one land does not allow; nothing was cast and the City was lost.)"""
        from .win_search import read_hate
        v, mem = self.view, self.ctx.memory.__dict__
        cast = {k: n for k in ("csi_noncreature", "csi_casts") for t, n in [mem.get(k) or (None, 0)] if t == v.turn}
        hate = read_hate(v, cast.get("csi_noncreature", 0), cast.get("csi_casts", 0))
        land = SimpleNamespace(is_land=True, rules=(), card=None, name="", id="")
        more = read_hate(SimpleNamespace(me=SimpleNamespace(name=v.me.name, battlefield=[*v.me.battlefield, land]), opponents=v.opponents))
        self.cap, self.by_lands = hate.mv_cap, more.mv_cap > hate.mv_cap
        self.left = {False: (hate.noncreature_left, hate.spells_left), True: tuple(99 if n > 90 else 1 for n in (more.noncreature_left, more.spells_left))}

    def _allowed(self, cast: tuple, lands: int, later: bool) -> bool:
        """These spells may be cast in one turn with ``lands`` more in play than now."""
        noncreature = [i for i in cast if not self.spells[i][4] and ": " not in self.spells[i][0]]
        cap, (few, spells) = self.cap + lands * self.by_lands, self.left[later]
        return len(noncreature) <= few and sum(": " not in self.spells[i][0] for i in cast) <= spells and (cap > 90 or all(
            int(turn_order._card(self.ctx, self.spells[i][0]).get("mana_value") or 0) <= cap for i in noncreature))

    # -- what makes mana ------------------------------------------------------------------------------------------------------------------
    def _units(self, p: Any, now: bool) -> list:
        """The mana of a permanent in one turn: each unit as (the colours, the colours for a creature spell)."""
        got = [s for s in resources.perm_sources(self.ctx, p, check_tap=now, later=not now) if not (s.sac and s.land)]
        if not got:
            f = None if self.no_search else resources.fetch_source(self.ctx, p)
            return [(f.units[0], f.units[0])] if f is not None else []
        most = max(len(s.units) + s.extra - s.cost.total for s in got)
        if most <= 0:
            return []
        best = [s for s in got if len(s.units) + s.extra - s.cost.total == most]
        free = [s for s in best if s.spend not in ("creature", "other")]
        colours = frozenset().union(*(s.colours for s in free)) if free else frozenset()
        body = colours | (frozenset("WUBRG") if any(OTHER.search(r) for r in resources._rules(p)) else frozenset())
        if most == 1:
            return [(colours, body)] if colours or body else []
        units = list(max(free or best, key=lambda s: len(s.colours)).units)
        units += [frozenset().union(*units)] * (most - len(units))
        return [(u, u | body) for u in units[:most]]

    def _perm(self, name: str) -> Any:
        c = turn_order._card(self.ctx, name)
        body = {"power": c.get("power") or 0, "toughness": c.get("toughness") or 1} if "Creature" in turn_order._types(self.ctx, name) else {}
        return build_perm({"id": f"~{name}", "name": name, "tapped": False, "types": sorted(turn_order._types(self.ctx, name)),
                           "rules": [str(r) for r in c.get("rules") or []], **body}, self.view.me.name, self.ctx.catalogue, [])

    def makes(self, name: str) -> list:
        """The units of a card once it is ours and awake."""
        if name not in self.made:
            self.made[name] = self._units(self._perm(name), False)
        return self.made[name]

    def ready(self, land: str, beside: tuple = ()) -> bool:
        """The land makes mana in the turn it comes, with the lands ``beside`` it that came before: untapped, and no creature that has to wait."""
        return not enters_tapped(self.ctx, land, beside) and "Creature" not in turn_order._types(self.ctx, land)

    def goes(self, land: str) -> bool:
        """The land leaves when we play another one (City of Traitors)."""
        return any(turn_order.LEAVES.search(r) for r in turn_order._rules(self.ctx, land))

    # -- what the mana is for --------------------------------------------------------------------------------------------------------------
    def worth_of(self, name: str) -> float:
        """What casting it does for us: again and again mana or cards, or a new hand, 3, another permanent, a search or a draw 2, an answer 1 where somebody is to be
        answered. A ritual, a piece of a line that does nothing before it (Underworld Breach, gone at the end of the turn; Thassa's Oracle) and a card no plan ever casts, nothing."""
        ctx, card = self.ctx, turn_order._card(self.ctx, name)
        types, text = turn_order._types(ctx, name), " ".join(turn_order._rules(ctx, name))
        if name in decks.COLOURS_ALONE or FLEETING.search(text):
            return 0.0
        from .specialist import draws_on
        if not types & {"Instant", "Sorcery"}:
            base = 3.0 if self.makes(name) or draws_on(ctx.catalogue, name) or turn_order.YIELDS.search(text) else 2.0
        elif spend.LOSES_HAND.search(text) and NEW_HAND.search(text):
            base = 3.0
        elif turn_order.SEEKS.search(text):
            base = 2.0
        elif not self.race and HARM.search(text) and (types & {"Sorcery"} or turn_order._useful(ctx, name)):
            base = 1.0
        else:
            return 0.0
        return base + 0.2 * min(4, int(card.get("mana_value") or 0))

    def _spells(self) -> list:
        from . import unpayable
        from .specialist import _commander_cost
        v, ctx, out = self.view, self.ctx, []
        names = [(h.name, str(turn_order._card(ctx, h.name).get("mana_cost") or "")) for h in v.hand if not h.is_land]
        names += [(c, _commander_cost(ctx, c)) for c in v.me.commanders or [] if c not in self.here]
        for n, cost in names:
            c = resources.parse(cost, FIND_X)
            if c.total and (w := self.worth_of(n)) > 0:
                body = "Creature" in turn_order._types(ctx, n)
                c = replace(c, generic=c.generic + unpayable.tax(ctx, turn_order._card(ctx, n)))
                out.append((n, c, w, self.makes(n) if not turn_order._types(ctx, n) & {"Instant", "Sorcery"} else [], body))
        for p in v.me.battlefield:                                  # what our permanents do for mana: Thrasios, Kinnan
            for r in turn_order._rules(ctx, p.name):
                m = turn_order.SINK.match(r)
                if m and not IDLE_USE.search(r) and (c := resources.parse(m[1])).total and "{X}" not in m[1]:
                    out.append((f"{p.name}: {m[1]}", c, 2.0, [], False))
                    self.sinks += [] if "{T}" in r.split(":", 1)[0] else [c.total]
        return sorted(out, key=lambda s: (-s[2], s[1].total, s[0]))[:SPELLS]

    def reach(self, land: str) -> float:
        """How far our lasting mana, the lands of our hand and ``land`` pay the colours of what we hold, each source for one symbol: a card by its worth, and by the
        part of its symbols paid (Necropotence's second black source counts as its first does). A ritual casts nothing by itself, and its colour is asked for all the same:
        Plateau left Dark Ritual without black (tr-r23 gf-fresh-09 s3 row 19)."""
        have = [set(u[0]) for u in self.next + self.if_kept] + [set(u[0]) for n in self.lands for u in self.makes(n)] + [set(u[0]) for u in self.makes(land)]
        asks = [(c, w) for _n, c, w, _m, _b in self.spells] + [(c, RITUAL_WORTH) for c in self.rituals]
        return round(sum(w * fetch_colours._matched([set(p) for p in c.pips], have) / len(c.pips) for c, w in asks if c.pips), 3)

    def wider(self, name: str, names: list[str]) -> str:
        """Of ``names`` one that does all ``name`` does at no higher price and makes a colour more that a card of our hand asks for, or ''. (tr-r23 gf-seen-05 s2 row 8,
        gf-seen-07 s1 row 35: Forest for an Earthcraft that was nowhere near, beside Force of Negation, Flusterstorm and Gilded Drake with one blue source.)"""
        def colours(n: str) -> frozenset:
            return frozenset().union(*(u[0] for u in self.makes(n))) - NO_COLOUR
        asked = {c for h in self.view.hand if not h.is_land for p in resources.parse(str(turn_order._card(self.ctx, h.name).get("mana_cost") or ""), FIND_X).pips for c in p}
        mine, price = colours(name), fetch_colours.land_cost_rank(name, self.ctx.catalogue)
        more = [n for n in names if colours(n) > mine and (colours(n) - mine) & asked and len(self.makes(n)) >= len(self.makes(name)) and self.ready(n) >= self.ready(name)
                and fetch_colours.land_cost_rank(n, self.ctx.catalogue) <= price]
        return max(more, key=lambda n: (len((colours(n) - mine) & asked), n), default="")

    # -- the two turns ---------------------------------------------------------------------------------------------------------------------
    def _pays(self, units: list, cast: tuple, unused: int = -1) -> bool:
        """One turn casts all of ``cast``: what makes mana first, each paid by what is there before it; a creature's own mana waits a turn. ``unused``: one whose own mana is not touched."""
        have, order = list(units), sorted(cast, key=lambda i: (not self.spells[i][3] or self.spells[i][4], self.spells[i][1].total))
        need = [self.spells[i] for i in order]
        if sum(s[1].total for s in need) > len(have) + sum(len(self.spells[i][3]) for i in order if not self.spells[i][4] and i != unused):
            return False
        # every unit reads as its colours for this spell: a land that helps creatures alone counts as such only where all are creatures
        body, pips, generic = all(s[4] for s in need), [], 0
        for i, (_n, cost, _w, makes, creature) in zip(order, need):
            pips, generic = pips + list(cost.pips), generic + cost.generic
            if resources.pay_units([u[1] if body else u[0] or NO_COLOUR for u in have], pips, generic) is None:
                return False
            if not creature and i != unused:
                have += makes
        return True

    def _later(self, units: list, first: tuple) -> list:
        """What the permanents cast this turn make next turn: a rock that does not untap (Grim Monolith) only where this turn's casts do without its mana. It was counted in
        both turns, and a land that paid for nothing but the rock looked better than the one that pays for the rock and, through it, for Timetwister (tr-r24 gf-seen-01 s0 row 38)."""
        return [u for i in first if self.spells[i][3] and (not resources.stays_tapped(self._perm(self.spells[i][0])) or self._pays(units, first, i)) for u in self.spells[i][3]]

    def _casts(self, units: list, left: tuple, lands: int = 0, later: bool = False) -> list[tuple]:
        """The sets of ``left`` that these units pay for and the table allows, none a part of a larger one; ``lands``: how many more than now are in play then."""
        key = (tuple(sorted(("".join(sorted(a)), "".join(sorted(b))) for a, b in units)), left, lands * self.by_lands, later)
        if key not in self.paid:
            out: list[tuple] = []
            for k in range(len(left), 0, -1):
                out += [c for c in combinations(left, k) if not any(set(c) <= set(o) for o in out) and self._allowed(c, lands, later) and self._pays(units, c)]
            self.paid[key] = out or [()]
        return self.paid[key]

    def _alone(self, units: list, lands: int = 0, later: bool = False) -> float:
        """The worth of all that these units could cast, each by itself: with more to choose from the better play is among them."""
        return sum(s[2] for i, s in enumerate(self.spells) if any(i in c for c in self._casts(units, tuple(range(len(self.spells))), lands, later)))

    def of(self, land: str = "", *, found: str = "", brings: str = "", drop: bool = False) -> tuple[float, float, int, int]:
        """(what two turns cast, what each of them could cast, our mana next turn, our mana the turn after) with ``land`` as the drop of this turn, or with ``found`` brought by a
        search; ``brings``: what ``land``, a fetch land, is cracked for; ``drop``: the land drop of this turn is still to come."""
        if drop:
            return max([self.of(n, found=found) for n in self.lands] + [self.of(found=found)])
        new = [n for n in (brings or land, found) if n]
        extra = [] if land else self.if_kept                                    # (a land that goes when another is played)
        now = self.now + [u for n in new if self.ready(n) for u in self.makes(n)]
        then = self.next + [u for n in new if n != land or not self.goes(n) for u in self.makes(n)]
        short = extra + [u for n in new if n == land and self.goes(n) for u in self.makes(n)]           # there next turn only without a land drop then
        others = [n for n in self.lands if n != land or self.count[n] > 1]
        here = len(new)                                                         # lands more than now, this turn; the next one, one more where one is played
        after = here - sum(self.goes(n) for n in new if n == land) - (0 if land else len(self.leaving))
        drops = [(u, after + 1) for n in others if (u := self.makes(n) if self.ready(n, tuple(new)) else [])]
        drops += [(short, here)] if short or not drops else []
        full, score = tuple(range(len(self.spells))), 0.0
        can = [max(self._alone(then + u, k, True) for u, k in drops), self._alone(now, here) if self.view.my_turn else 0.0]
        subsets = {tuple(c) for cast in (self._casts(now, full, here) if self.view.my_turn else [()]) for k in range(len(cast) + 1) for c in combinations(cast, k)
                   if k == len(cast) or not any(self.spells[i][3] for i in cast) or self._pays(now, c)}      # (without the rock that pays for it the rest is not cast)
        for first in subsets:
            got = sum(self.spells[i][2] for i in first)
            left = tuple(i for i in full if i not in first)
            made = self._later(now, first)
            for u, k in drops:
                score = max(score, got + max(LATER * sum(self.spells[i][2] for i in c) for c in self._casts(then + made + u, left, k, True)))
        at = max(len(then) + len(u) for u, _n in drops)
        return round(score, 3), round(sum(can), 3), at, max([at] + [len(then) + len(self.makes(a)) + len(self.makes(b)) for a in others for b in others if a != b and self.ready(b, (*new, a))])


def enters_tapped(ctx: Any, name: str, beside: tuple = ()) -> bool:
    """As turn_order reads it, with the lands ``beside`` in play too and both types of 'unless you control a Mountain or a Forest'."""
    for r in turn_order._rules(ctx, name):
        m = UNLESS_BASIC.search(r) if turn_order.TAPPED.search(r) else None
        if m is not None:
            kinds = {k.capitalize() for k in m.groups() if k}
            return not any(kinds & {p.name, *(turn_order._card(ctx, p.name).get("subtypes") or [])} for p in ctx.view.me.battlefield) and \
                not any(kinds & {n, *(turn_order._card(ctx, n).get("subtypes") or [])} for n in beside)
    return turn_order.enters_tapped(ctx, name)


def targets(ctx: Any, fetch: str) -> list[str]:
    """The lands this fetch land can still find, by our own decklist."""
    m = resources.FETCH_RE.search(" ".join(turn_order._rules(ctx, fetch)).lower())
    st = getattr(ctx, "cedh", None)
    if m is None or st is None or searching.stopped(ctx.view)[0]:
        return []
    kinds = {m[1].capitalize(), m[2].capitalize()}
    return sorted(n for n in st.zones.library_assumed if "Land" in turn_order._types(ctx, n) and kinds & set(turn_order._card(ctx, n).get("subtypes") or []))


def _more(a: tuple, b: tuple) -> bool:
    """``a`` casts more in the two turns than ``b``, or as much with more to choose from."""
    return a[0] > b[0] + MARGIN or a[0] >= b[0] and a[1] > b[1] + MARGIN


def _said(lay: tuple) -> str:
    return f"{lay[0]:.1f} of {lay[1]:.1f}"


def drop(player: Any, ctx: Any, name: str, names: Iterable[str]) -> tuple[str, str]:
    """(the land that goes down in place of ``name``, why), or ('', '')."""
    names = sorted(set(names) - {name})
    if not names:
        return "", ""
    hand = Hand(player, ctx)
    if not hand.spells and not any(enters_tapped(ctx, n) for n in names):
        return "", ""

    def lay(n: str) -> tuple:
        ways = [(hand.of(n, brings=t)) for t in targets(ctx, n) or [""]]
        return max(ways)
    mine, rated = lay(name), {n: lay(n) for n in names}
    ahead = [n for n in names if _more(rated[n], mine)]
    if ahead:
        best = max(ahead, key=lambda n: (rated[n], -fetch_colours.land_cost_rank(n, ctx.catalogue), n))
        return best, f"two turns with {best} cast more of our hand than with {name} ({_said(rated[best])} to {_said(mine)})"
    if hand.ready(name) and not any(len(hand.now) + 1 >= cost for cost in hand.sinks):
        slow = [n for n in names if not hand.ready(n) and not hand.ready(n, (name,)) and rated[n][0] >= mine[0] and rated[n][2:] >= mine[2:]]
        if slow:
            best = max(slow, key=lambda n: (rated[n], n))
            return best, f"{best} makes no mana this turn, and nothing needs the mana of {name}"
    return "", ""


def search(player: Any, ctx: Any, name: str, names: Iterable[str], colours: bool = True) -> tuple[str, str]:
    """(the land a search brings in place of ``name``, why), or ('', ''). ``colours``: of lands that cast as much, the one that pays for more of what our
    hand and commanders ask for (not where a planner has weighed them)."""
    names = sorted(set(names) - {name})
    if not names:
        return "", ""
    hand, need = Hand(player, ctx), fetch_colours.Need(ctx)
    drop_left = bool(ctx.view.my_turn) and not ctx.view.land_drops_used

    def lay(n: str) -> tuple:
        return hand.of(found=n, drop=drop_left)[:2], (hand.reach(n), len(need.paid(n)), len(need.paid(n, need.goal)))
    mine, rated = lay(name), {n: lay(n) for n in names}

    def rank(n: str) -> tuple:
        (casts, choice), reach = mine if n == name else rated[n]
        return (casts, reach, choice) if colours else (casts, choice, reach)
    better = [n for n in names if (casts := rated[n][0][0] - mine[0][0]) > MARGIN
              or casts >= 0 and (rank(n)[1:] > rank(name)[1:] if colours else rated[n][0][1] > mine[0][1] + MARGIN)]
    if not better:
        wider = hand.wider(name, names) if colours else ""
        return (wider, f"{wider} makes all that {name} makes, and a colour more that our hand asks for") if wider else ("", "")
    best = max(better, key=lambda n: (rank(n), -fetch_colours.land_cost_rank(n, ctx.catalogue), n))
    return best, f"two turns with {best} cast more of our hand than with {name} ({_said(rated[best][0])} to {_said(mine[0])})" if _more(rated[best][0], mine[0]) else \
        f"{best} pays for more of the colours our hand asks for than {name}"


def spares(player: Any, ctx: Any, n: int) -> str:
    """What {n} paid now, whichever sources pay it, takes from the casts of this turn, its land drop and its rituals counted; '' for nothing. (tr-r23 gf-fresh-06
    row 42 (Sisay): Mystic Remora went for {1} that "develops the board", with Force of Will and Derevi in hand and one land that makes {C}.)"""
    hand = Hand(player, ctx)
    known = {s[0] for s in hand.spells}
    for h in ctx.view.hand:
        text, cost = " ".join(turn_order._rules(ctx, h.name)), resources.parse(str(turn_order._card(ctx, h.name).get("mana_cost") or ""), FIND_X)
        if h.is_land or h.name in known or not cost.total:
            continue
        known.add(h.name)
        ritual = next((m[1] for r in turn_order._rules(ctx, h.name) if (m := turn_order.RITUAL.match(r))), "")
        if ritual:
            hand.spells.append((h.name, cost, -1.0, [(frozenset(k), frozenset(k)) for k in re.findall(r"\w", ritual)], False))
        elif DIGS.search(text):
            hand.spells.append((h.name, cost, 2.0, [], False))
    everything = tuple(range(len(hand.spells)))

    def best(units: list) -> tuple[float, tuple]:
        ways = [w for c in hand._casts(units, everything) for w in {c, tuple(i for i in c if hand.spells[i][2] > 0)}]        # a ritual is spent for what needs it
        return max((round(sum(hand.spells[i][2] for i in w), 2), w) for w in ways if hand._pays(units, w))
    drops = [[]] if ctx.view.land_drops_used else [hand.makes(x) for x in hand.lands if hand.ready(x)] or [[]]
    whole, cast = max(best(hand.now + u) for u in drops)
    if len(hand.now) < n:
        return "all we have"
    left = min(max(best([u for i, u in enumerate(hand.now) if i not in gone] + d)[0] for d in drops) for gone in combinations(range(len(hand.now)), n))
    return " and ".join(hand.spells[i][0] for i in cast) if whole > left else ""
