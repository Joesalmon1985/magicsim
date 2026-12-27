"""CSI-001 strategic planner: backward planning from Blue Farm's winning routes, bounded forward search, and the
value of a state (brief sections 9 and 10).

Routes (deck-specific combination knowledge) are stated as their requirements: the pieces, where each must be,
and the mana. ``route_status`` works backwards from each route to the current state and classifies it:

  complete        every piece castable now with the mana we have
  one_prep        a win this turn after exactly one preparatory action (a land, fast mana, a tutor)
  multi_prep      a win this turn after several preparatory actions
  draw_dependent  no win this turn; the missing pieces are in the library (a draw or a later tutor)
  uncertain       a win this turn that rests on a random or opponent-chosen outcome (Gamble, Intuition)
  blocked         a piece is exiled or otherwise unreachable

``search_win`` verifies a winning sequence by depth-bounded search over the model (model.py). ``value`` scores a
state: a verified win now, else the probability of winning next turn (enumerating, card by card, what the next
draw could be, from the *set* of cards still in the library), plus a small progress term so early turns are not
all equal. Every number here is a parameter the configuration can override (``csi_*`` params).
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .knowledge import knowledge
from ...replay_mode import deterministic


def _rock_in_hand(name: str) -> int:
    """A mana rock or mox in hand as the sources it will be, like a land in hand (held-out g76: with Sol Ring
    worth nothing in hand, Gemstone Caverns' exile and cleanup discards gave it up before a spare land)."""
    k = knowledge(name)
    if k is None or k.fx not in ("rock", "mox_chrome", "mox_diamond", "mox_opal") or k.params.get("once"):
        return 0
    return int(k.params.get("amount", 1))
from . import attempt, bf_dig, bf_station, kinnan as kn, life, model, turbo, work
from .model import (NECRO, replace, discards, lasting, pending, random_discard, draws, cast_from_command, parse, any_split, pile_in, pile_splits, _piece_rank, RECLAIM, BREACH, CONSULT, FREEZE, LED, ORACLE, PACT, PARTNERS, STATION, Act, AState, card_cost,
                    card_types, dig_probability, next_turn, pay, relevant_cards, src_colours, tymna_draws, TYMNA)
from .bf_model import actions, apply, in_reach, may_win, mills_out

COMPLETE, ONE_PREP, MULTI_PREP, DRAWS, UNCERTAIN, BLOCKED = (
    "complete", "one_prep", "multi_prep", "draw_dependent", "uncertain", "blocked")


@dataclass(frozen=True)
class Route:
    id: str
    pieces: tuple[str, ...]
    summary: str
    mana: str = ""
    zones: tuple[str, ...] = ()        # where each piece must be at the start ("hand" unless stated)


ROUTES: tuple[Route, ...] = (
    Route("oracle_consultation", (ORACLE, CONSULT), "Thassa's Oracle, Demonic Consultation in response", "{U}{U}{B}"),
    Route("oracle_pact", (ORACLE, PACT), "Thassa's Oracle, Tainted Pact in response", "{U}{U}{1}{B}"),
    Route("breach_led_brainfreeze", (BREACH, LED, FREEZE, ORACLE), "Underworld Breach, then escape Lion's Eye "
          "Diamond and Brain Freeze until the library is milled; Thassa's Oracle", "{1}{R}"),
    Route("breach_oracle_recursion", (BREACH, ORACLE), "Underworld Breach: escape Thassa's Oracle or its partner "
          "from the graveyard", "{1}{R}"),
    Route("photo_oracle", (ORACLE, "Flash Photography"), "a token copy of Thassa's Oracle after the library is "
          "exiled (recursion-assisted)", "{2}{U}{U}"),
)
ROUTE_BY_ID = {r.id: r for r in ROUTES}
EMPTIES = (CONSULT, PACT, FREEZE, STATION)
DIG = {"Ad Nauseam": "ad_nauseam", "Necropotence": "necro", "Wheel of Fortune": "wheel"}


@dataclass
class Params:
    depth: int = 6
    budget: int = 2500                # nodes per search
    draw_budget: int = 400            # nodes per enumerated next-turn draw
    progress_weight: float = 1.0
    win_now: float = 1000.0
    win_next: float = 100.0
    dig_life_floor: int = 12
    necro_hand: int = 18               # Necropotence pays for cards up to this hand size (Joe, 16 Dec: 15-20)
    necro_life_floor: int = life.NECRO         # ... while life stays at this or more (Joe: not below 10)
    route_breadth: float = 0.5
    no_route: float = 6.0              # progress lost when every route has a piece in exile (Thassa's Oracle exiled)
    tymna_draw: float = 1.5            # progress per card Tymna draws each turn after combat
    decision_nodes: int = 15000        # search nodes one decision may spend before searches are cut short
    decision_ms: int = 0               # wall time (ms) a decision's next-turn searches may take (win-now: uncut);
                                       # 0: off (deterministic replays; csi-001.toml sets it)
    goldfish: bool = False             # nobody answers us
    spent_budget: int = 40          # Ad Nauseam / Necropotence stop paying life here

    @classmethod
    def from_config(cls, get) -> "Params":
        p = cls()
        for f in ("depth", "budget", "draw_budget", "dig_life_floor", "necro_hand", "necro_life_floor", "decision_nodes", "spent_budget", "decision_ms"):
            setattr(p, f, int(get(f"csi_{f}", getattr(p, f))))
        if get("csi_goldfish", 0):
            p.goldfish = True
            p.necro_hand = max(p.necro_hand, 20)            # what specialist._necro pays for in a race (NECRO_HAND_MAX)
        for f in ("progress_weight", "win_now", "win_next", "route_breadth", "tymna_draw", "no_route"):
            setattr(p, f, float(get(f"csi_{f}", getattr(p, f))))
        return p


@dataclass
class SearchResult:
    won: str = ""
    sequence: tuple[str, ...] = ()
    acts: tuple[Act, ...] = ()
    risk: float = 0.0
    nodes: int = 0
    exhausted: bool = False
    apart: int = 0                  # nodes of `_one_goal`, from an allowance of their own
    wide: int = 0            # of the nodes, those of the second search, without the cheap gate
    partial: bool = False    # the second search was due and had no nodes left
    fail_next: float = 0.0
    length: int = 0          # steps including a pile's proven continuation (tr-r05 g01-3222: a two-step Gifts pile
                             # whose worst split needs four more casts beat the three-step Oracle + Tainted Pact in hand)

    def steps(self) -> int:
        return self.length or len(self.acts)


PILE_PROOFS = 3          # piles proved against every split per search position (bounded: each costs searches)


STATION_LOOP = "breach_grinding_station"
FREEZE_LOOP = "breach_led_brainfreeze"
LOOP_STEPS = 60              # its length, the same for every library: lines into the loop differ by their casts alone
LOOP_LOOK = 150              # nodes spent, once a sure win by the loop is found, on a shorter one


DISCARD_NODES = 400          # nodes one search may spend on finding another win after a random discard
DISCARD_LOOK = 60            # ... of them for one state
DISCARD_LINES = 30           # winning lines with a random discard weighed in one search
DISCARD_STEPS = 2000         # positions one search may open to weigh them, once it has a win: a safer order of it is not worth more


def _known(memo: dict, k: tuple) -> Any:
    """What this decision has found for a question whose last part is how closely the loop was proved: a full proof answers a glance."""
    r = memo.get(k)
    return memo.get((*k[:-1], 0)) if r is None and k[-1] else r


class _Node:
    """One position the lines of a decision pass through, with what has been asked of it: compared once, then known by itself."""
    __slots__ = ("s", "nexts", "states", "rests", "loop")

    def __init__(self, s: AState):
        self.s = s
        self.nexts: dict[Act, _Node | None] = {}                       # an act -> the position after it, None when it is not to be had
        self.states: list[tuple[float, _Node]] | None = None           # after the random discard it waits for
        self.loop: float | None = None                                 # Breach's loop runs from here (looped)
        self.rests: dict[tuple, float] = {}                            # (the rest of a line, depth) -> how often it, or another, wins


LOOP_PIECES = frozenset({FREEZE, LED, "Lotus Petal", "Thassa's Oracle"})
WEIGHED = 8                  # cards in hand up to which a loop in place is weighed discard by discard: of more, one card is a small share, and each costs a look


def looped(s: AState) -> str:
    """Underworld Breach lies there, and its loop runs with the pieces where they are: a discard after Breach loses no piece, and before it can take Breach itself
    (F-149, tr-r24 gf-fresh-02 s2 row 52: Gamble for Brain Freeze with {R}{R}{R}, then Breach, and Breach was discarded)."""
    if not s.kit or not s.breach or s.won:
        return ""
    return model._breach_loop(s).won or ("breach_led_brainfreeze" if mills_out(s) else "")


class _Chances:
    """The chance that a line with a random discard in it (Gamble) wins: over the whole hand at that moment, the share of
    discards after which the rest of the line, or else another short one, still does. (tr-trybf-16 fresh-10 row 158:
    'Gamble for Brain Freeze, 14% to fail' counted the found card alone; the discard took Demonic Tutor, the line's next
    card, and six discards of the seven would have ended it.)

    With two Gambles in a line (one cast again from the graveyard) the same rest of it is asked for after twenty times twenty discards,
    for every line and order of a search: each is played once a decision (tr-r20 ia-fresh-01 row 104 took 300 s)."""

    def __init__(self, catalogue: Any, p: Params, rel: set[str], memo: dict | None, deep: bool):
        self.catalogue, self.p, self.rel = catalogue, p, rel
        self.memo = memo if memo is not None else {}
        self.left = DISCARD_NODES if deep else 0
        self.lines = DISCARD_LINES
        self.nodes = 0
        self.steps = 0                   # positions opened
        # the lines weighed share most of their steps, and so do a decision's searches
        self.known: dict[AState, _Node] = self.memo.setdefault(("played", frozenset(rel), bf_station.FEW.orders), {})
        self.refused = 0                 # searches for another win that were due and not made ...
        self.short: dict = {}            # ... and what was found without them, which holds here alone

    def node(self, s: AState) -> _Node:
        n = self.known.get(s)
        if n is None:
            n = self.known[s] = _Node(s)
        return n

    def after(self, n: _Node, acts: tuple[Act, ...], depth: int, floor: float = 0.0) -> float:
        """``floor``: a line already found wins this often; 0 as soon as the discards still to be read cannot bring this one to it."""
        got, rest = 0.0, 1.0
        k = (acts, depth)
        for q, x in self.states(n):
            r = x.rests.get(k)
            if r is None:
                r = self.short.get((x, k))
            if r is None:
                was = self.refused
                r = self.line(x, acts, depth) or (len(n.s.hand) <= WEIGHED and self.loops(x)) or self.other(x.s, depth)
                if self.refused == was:
                    x.rests[k] = r
                else:
                    self.short[(x, k)] = r
            got += q * r
            rest -= q
            if got + rest < floor - 1e-9:
                return 0.0
        return got

    def loops(self, x: _Node) -> float:
        """How often Breach's loop wins from here, where it lies there."""
        if x.loop is None:
            x.loop = 1.0 - x.s.risk if x.s.breach and looped(x.s) else 0.0
        return x.loop

    def states(self, n: _Node) -> list:
        """The positions after the random discard that ``n`` waits for."""
        if n.states is None:
            n.states = [(q, self.node(replace(x, won="") if x.won else x)) for q, x in discards(n.s)]
        return n.states

    def line(self, s: AState | _Node, acts: tuple[Act, ...], depth: int, floor: float = 0.0) -> float:
        n: _Node | None = s if isinstance(s, _Node) else self.node(s)
        for i, a in enumerate(acts):
            if pile_in(a) is not None:
                return self.other(n.s, depth - i)         # proved against the opponent's splits, by a search
            n = self._step(n, a)
            if n is None:
                return 0.0
            if n.s.won and not (n.s.kit and n.s.breach and len(n.s.hand) <= WEIGHED and random_discard(a) and pending(n.s)):
                return 1.0 - n.s.risk                     # (a loop seen in place while the discard is still to come: weighed over the hand like any other)
            if random_discard(a) and pending(n.s):
                return self.after(n, acts[i + 1:], depth - i - 1, floor)
        return 0.0

    def other(self, s: AState, depth: int) -> float:
        if depth <= 0 or not may_win(s, self.catalogue):
            return 0.0
        k = ("discard", s.key(), s.library_size // 10, depth, round(s.risk, 6), bf_station.FEW.orders)
        r = _known(self.memo, k)
        if r is None:
            if self.left <= 0:
                self.refused += 1
                return 0.0
            out = search_win(s, self.catalogue, replace(self.p, depth=depth), min(DISCARD_LOOK, self.left), self.rel, self.memo,
                             look=False, deep=False, wide=0, sure=True)
            self.left -= out.nodes
            self.nodes += out.nodes
            r = self.memo[k] = 1.0 - out.risk if out.won else 0.0
        return r

    def best(self, s: AState, path: tuple[Act, ...], now: bool, floor: float = 0.0) -> tuple[tuple[Act, ...], float]:
        """The line and its risk; the same line with the random discard as late as it still wins, when that is safer: what
        has left the hand cannot be discarded. ``now``: the discard comes before the line's first act.
        ``floor``: a line that wins less often than this is not wanted, and reads as none."""
        self.lines -= 1
        depth, n = self.p.depth, self.node(s)
        if now:
            return path, 1.0 - self.after(n, path, depth, floor)
        out, p = path, self.line(n, path, depth, floor)
        i = next(i for i, a in enumerate(path) if random_discard(a))
        for j in range(len(path) - 1, i, -1):
            later = path[:i] + path[i + 1:j + 1] + (path[i],) + path[j + 1:]
            if any(a.card == path[i].target for a in path[i + 1:j + 1]) or not self._wins(n, later):
                continue
            q = self.line(n, later, depth, floor)
            if q > p + 1e-9:
                out, p = later, q
            break
        return out, 1.0 - p

    def _wins(self, n: _Node, acts: tuple[Act, ...]) -> bool:
        for a in acts:
            if pile_in(a) is not None:
                return True                               # as proved as before: `line` proves it again
            n = self._step(n, a)
            if n is not None and n.s.breach and not n.s.won and len(n.s.hand) <= WEIGHED and a.target in LOOP_PIECES and random_discard(a) and pending(n.s) and any(self.loops(x) for _q, x in self.states(n)):
                return True                               # the loop runs from the graveyard: `line` weighs each discard
            if n is None or n.s.won:
                return n is not None
        return False

    def _play(self, s: AState, a: Act) -> AState | None:
        n = self._step(self.node(s), a)
        return None if n is None else n.s

    def _step(self, n: _Node, a: Act) -> _Node | None:
        """`a` applied, or None when it is not to be had any more (its card, or the card it imprints, was discarded)."""
        if a not in n.nexts:
            work.spend(work.STATE)
            self.steps += 1
            nxt = apply(n.s, a, self.catalogue) if a in actions(n.s, self.catalogue, self.rel) else None
            n.nexts[a] = None if nxt is None else self.node(nxt)
        return n.nexts[a]


RISKY = 0.35                 # a win this turn that fails more often is weighed against waiting (`Valuer._better_later`)
LATER, GO_MARGIN = 2.0, 0.15 # turns a win takes when it comes neither now nor next turn; turns a long shot must gain
LOST = 4.0                   # against opponents: the turns that stand for no win at all, once the failed one left no route. As much as the later win
#                              it cost is worth among four seats (turbo.SHARE)
NO_LANDS = 0.3               # further turns it takes when the failed win sacrificed our lands
NECRO_DEALS = 10             # hands Necropotence's payments are dealt out to beside a card we know (`Valuer._dealt`)
SEVEN = 7                    # what cleanup leaves of them
EXPOSED = 0.02               # a card on top of the library may be milled, exiled or shuffled away before we draw it; one in hand is ours
OUTLOOKS = 2                 # of these, how many may be played out into our next turn as well (`Valuer.dug_next`), some 15000 nodes each
DIGS = 3                     # positions with Ad Nauseam on the stack each allowance may deal out (`Valuer.dig_chance`), some 4000 nodes each
# nodes each allowance may spend on second searches (`search_win`), beside its own: for a win this turn (True), for the next
# turn's, asked for every card we might draw (False)
WIDE_NODES = {True: 5000, False: 1000}
GOAL_NODES = {True: 5000, False: 3000}          # the same for the turbo kit's searches of one finish at a time


def _rain(w: "SearchResult") -> bool:
    """The line's mana is our lands, sacrificed (Rain of Filth)."""
    return any((k := knowledge(a.card)) is not None and k.fx == "rain_of_filth" for a in w.acts)


def search_win(s: AState, catalogue: Any, p: Params, budget: int | None = None, relevant: set[str] | None = None,
               memo: dict | None = None, look: bool = True, deep: bool = True, wide: int | None = None, sure: bool = False,
               goals: int | None = None) -> SearchResult:
    """A winning sequence this turn. First with the cheap gate (`may_win`) at every step, which finds the usual lines in few nodes;
    when that finds none and the pieces are in reach all the same (`in_reach`: a tutor cast again from the graveyard, a piece
    Beseech the Mirror casts free), once more without it, for what is left of the budget, at most ``wide`` nodes."""
    if sure and not s.deck and not bf_station.FEW.orders:
        with bf_station.glance():
            return search_win(s, catalogue, p, budget, relevant, memo, look, deep, wide, sure, goals)
    if s.kit:
        p, budget = turbo.widened(p, budget)
    budget = p.budget if budget is None else budget
    first = _search(s, catalogue, p, budget, relevant, memo, look, deep, sure=sure)
    if s.kit and not first.won and not s.pact and turbo.pact_near(s, catalogue):
        # Tainted Pact as a search costs half the library: only where nothing else wins, and with nodes of its own
        out = _search(replace(s, pact=True), catalogue, p, budget, relevant, memo, look, deep, sure=sure)
        if out.won:
            out.nodes = first.nodes
            return out
    if s.kit and first.exhausted and not first.won and not s.pact and p.spent_budget < budget and (goals is None or goals > 0):
        # a large hand that the search did not get through: one goal at a time, with nodes of its own (turbo.directed)
        out = _one_goal(s, catalogue, p, min(4 * turbo.GOAL_NODES, budget, goals or 1 << 30), relevant, memo, deep)
        first.apart, out.apart, out.nodes = out.nodes, out.nodes, first.nodes
        if out.won:
            return out
    left = budget - first.nodes if wide is None else min(wide, budget - first.nodes)
    if first.won or s.deck or left <= 1 or not in_reach(s, catalogue):
        return first
    out = _search(s, catalogue, p, left, relevant, memo, look, deep, gated=False, sure=sure)
    out.wide, out.apart = out.nodes, first.apart
    out.nodes += first.nodes
    return out


def _one_goal(s: AState, catalogue: Any, p: Params, limit: int, relevant: set[str] | None, memo: dict | None, deep: bool) -> SearchResult:
    """The surest win `turbo.directed` finds; with a random discard in the line, at the odds the whole hand gives it."""
    best = SearchResult()
    for acts, risk, nodes in turbo.directed(s, catalogue, limit, lambda x, n, rel, depth: _search(
            x, catalogue, replace(p, depth=depth), n, rel, None, False, False, sure=True)):
        best.nodes = nodes
        if not acts:
            continue
        if any(random_discard(a) for a in acts):
            weigh = _Chances(catalogue, p, relevant if relevant is not None else _tutor_relevance(s, catalogue), memo, deep)
            acts, risk = weigh.best(s, acts, False)
            best.nodes += weigh.nodes
        if risk < 1.0 and (not best.won or risk < best.risk):
            end = s
            for a in acts:
                end = apply(end, a, catalogue) or end
            best = SearchResult(end.won or "win", tuple(a.label() for a in acts), acts, risk, nodes=best.nodes, fail_next=end.fail_next)
    return best


def _search(s: AState, catalogue: Any, p: Params, budget: int, relevant: set[str] | None = None, memo: dict | None = None,
            look: bool = True, deep: bool = True, gated: bool = True, sure: bool = False) -> SearchResult:
    """Depth-first search for a winning sequence this turn; the safest (lowest risk), then shortest, wins. ``look``: once the
    Station loop is a sure win, search a little further for a shorter one.
    ``deep``: after a random discard, look for another win than the line's own.
    ``sure``: only whether and how surely it wins is asked, not how: the first win that adds no risk and discards nothing at random ends the search.
    Bounded by depth and node budget; repeated states are skipped (no cycles)."""
    if s.deck == "kinnan" and not s.won:
        s = kn.check_win_cached(s, catalogue)   # an engine and outlet already in place
    if gated and not may_win(s, catalogue):
        return SearchResult(nodes=1)
    rel = relevant if relevant is not None else _tutor_relevance(s, catalogue)
    sure = sure and not s.deck
    best = SearchResult()
    seen: set = set()
    nodes = 0
    tails: dict[int, int] = {}       # a won state -> the steps still to play: a pile's worst split, a loop's cycles
    found = 0                        # the node at which a sure win by the loop was first found
    chances = _Chances(catalogue, p, rel, memo, deep)
    # the loops counted as one step but played act by act (RogSi's own searches are tuned to its Brain Freeze loop as one step)
    loops = (STATION_LOOP,) if s.kit else (STATION_LOOP, FREEZE_LOOP)
    now = pending(s)                 # a random discard comes before anything this search plays

    def done() -> bool:
        """A win that adds no risk, and none through a random discard: those who ask want to know whether there is a plain one."""
        return bool(best.won) and best.risk <= s.risk and not any(random_discard(a) for a in best.acts)

    def dfs(st: AState, path: tuple[Act, ...], depth: int, past: bool = False) -> None:
        nonlocal nodes, best, found
        if nodes >= budget or found and nodes >= found + LOOP_LOOK or sure and done():
            return
        nodes += 1
        work.spend(work.STATE)
        if gated and not st.won and depth < p.depth and not may_win(st, catalogue):
            return
        if st.won:
            n = len(path) + tails.get(id(st), 0)
            risk = st.risk
            if now or any(random_discard(a) for a in path):
                if chances.lines <= 0 or best.won and (best.risk == 0 and n >= best.steps() or chances.steps > DISCARD_STEPS):
                    return
                path, risk = chances.best(s, path, now, 1.0 - best.risk if best.won else 0.0)
                if risk >= 1.0:
                    return
            if not best.won or (risk, n) < (best.risk, best.steps()):
                best = SearchResult(st.won, tuple(a.label() for a in path), path, risk, fail_next=st.fail_next,
                                    length=n)
                if best.risk or best.won not in loops:
                    found = 0
                elif look and not found:
                    found = nodes
            return
        if depth <= 0:
            return
        k = st.key()
        if k in seen:
            return
        seen.add(k)
        proved: Counter = Counter()          # by the card that makes the pile: a free one leaves the hand's own their proofs
        unpaid: set[tuple] = set()           # a pile tutor costs the same whatever the pile
        for a in _ordered(actions(st, catalogue, rel), st):
            pile = pile_in(a) is not None
            if pile and (proved[a.card] >= PILE_PROOFS or (a.kind, a.card, a.target) in unpaid):
                continue
            nxt = apply(st, any_split(a) if pile else a, catalogue, not past)
            if nxt is None:
                if pile:
                    unpaid.add((a.kind, a.card, a.target))
                continue
            if pile and not nxt.won:
                # a pile is proved against every split the opponent can choose; the plan ends at the pile and the
                # next decision plays the split the opponent chose (research note 1). The likeliest failing split
                # (the opponent's static ranking) first, and a few piles per position: each costs searches
                splits = [replace(x, at_risk="") for x in pile_splits(st, a, nxt)]
                if not all((may_win if gated else in_reach)(x, catalogue) for x in splits):
                    continue
                proved[a.card] += 1
                splits.sort(key=lambda x: sum(_piece_rank(c, st) for c in x.hand if c in a.extra))
                worst = None
                for x in splits:
                    if nodes >= budget:
                        worst = None
                        break
                    mk = ("pile", x.key(), x.library_size // 10, depth, gated, bf_station.FEW.orders)
                    sub_r = _known(memo, mk) if memo is not None else None
                    if sub_r is None:
                        sub_r = search_win(x, catalogue, replace(p, depth=depth - 1),
                                           min(200, max(1, budget - nodes)), rel, memo, look=False, deep=False, wide=None if not gated else 0)
                        nodes += sub_r.nodes
                        if memo is not None:
                            memo[mk] = sub_r
                    if not sub_r.won:
                        worst = None
                        break
                    if worst is None or sub_r.risk > worst.risk:
                        worst = sub_r
                if worst is not None:
                    won = replace(nxt, won=f"pile ({worst.won})", risk=max(nxt.risk, worst.risk))
                    # of two sure wins, the one that asks no opponent to choose
                    tails[id(won)] = worst.steps() + (0 if a.target == "pile" else LOOP_STEPS)
                    dfs(won, path + (a,), depth - 1)
                    tails.pop(id(won), None)
                continue
            if nxt.won in loops and not st.won:
                # the loop is played act by act: a line of a few casts that wins as surely gives the opponents less to answer (g01-5190:
                # a tutor was spent on Brain Freeze to begin the loop with Demonic Consultation in the library)
                tails[id(nxt)] = LOOP_STEPS
            if s.kit and nxt.breach and not nxt.won and len(nxt.hand) <= WEIGHED and a.target in LOOP_PIECES and random_discard(a) and pending(nxt):
                loop = next(filter(None, (looped(x) for _q, x in discards(nxt))), "")       # the search brought the loop's last piece: how often it wins is `best`'s to say
                nxt = replace(nxt, won=loop) if loop else nxt
            dfs(nxt, path + (a,), depth - 1, past)
            tails.pop(id(nxt), None)
            if found and nxt.won in loops and FREEZE not in (a.card, a.target):
                on = apply(st, a, catalogue, False)
                if on is not None and not on.won:
                    dfs(on, path + (a,), depth - 1, True)
            if sure and done() or best.won and best.risk == 0 and best.steps() <= (2 if look or best.won not in loops else LOOP_STEPS + 2):
                return

    dfs(s, (), p.depth)
    if best.won and best.risk > s.risk and not s.deck and not now and not any(random_discard(a) or pile_in(a) is not None for a in best.acts):
        acts = _chance_first(s, best.acts, best.risk, catalogue, rel)
        best.acts, best.sequence = acts, tuple(a.label() for a in acts)
    best.nodes = nodes + chances.nodes
    best.exhausted = nodes >= budget
    return best


def _chance_first(s: AState, acts: tuple[Act, ...], risk: float, catalogue: Any, rel: set[str]) -> tuple[Act, ...]:
    """`acts` with the step that may fail as early as it can be played: what does not depend on it is still in hand if it fails
    (Demonic Consultation for Lion's Eye Diamond before Underworld Breach, not after it)."""
    st = s
    for i, a in enumerate(acts):
        nxt = apply(st, a, catalogue)
        if nxt is None or nxt.won:
            return acts
        if nxt.risk > st.risk:
            break
        st = nxt
    else:
        return acts
    for j in range(i):
        new = (*acts[:j], acts[i], *acts[j:i], *acts[i + 1:])
        st = s
        for a in new:
            # (a card a later step finds cannot come before it)
            st = apply(st, a, catalogue) if a in actions(st, catalogue, rel) else None
            if st is None or st.won:
                break
        if st is not None and st.won and st.risk <= risk:
            return new
    return acts


def _ordered(acts: list[Act], s: AState) -> list[Act]:
    """Search order: win pieces, then mana, then tutors, then the rest (finds short wins first)."""
    last = (turbo._loop_missing(s) or (FREEZE,)) if s.kit and s.breach else ()
    last = last if len(last) == 1 else ()

    def rank(a: Act) -> tuple:
        k = turbo.entry(a.card) if s.kit else knowledge(a.card)
        fx = turbo.LIKE.get(k.fx, k.fx) if k else ""
        if last and (a.target if fx == "tutor" else a.card) in last and a.kind in ("cast", "escape", "activate"):
            r = -1                      # Breach is there, and this is the piece its loop still waits for
        elif fx in ("oracle", "breach", "photo") or a.kind in ("escape", "crack", "flashback") \
                or (fx == "reclamation" and a.target == ORACLE):
            r = 0
        elif fx == "oracle_partner":
            r = 0 if s.oracle_trigger else 1.5
        elif a.kind in ("land", "fetch"):
            r = 1.0                     # land drops first: they cost nothing a later turn needs
        elif fx in ("rock", "mox_opal", "mox_diamond", "mox_chrome"):
            r = 1.2
        elif a.kind == "guide" or fx == "petal":
            r = 1.4                     # one-shot mana last among mana: keep it for the colour that is short
        elif fx.startswith("ritual") or fx == "rain_of_filth":
            r = 2
        elif fx == "tutor":
            r = 3
        else:
            r = 4
        return (r, a.card, a.target)
    return sorted(acts, key=rank)


KINNAN_MANA = ("Sol Ring", "Mana Vault", "Lotus Petal", "Grim Monolith", "Mox Diamond", "Chrome Mox", "Mox Opal")


def _tutor_relevance(s: AState, catalogue: Any) -> set[str]:
    """Tutor targets the search may branch on: the route pieces, Lion's Eye Diamond/Breach fuel cards and the best
    fast mana (bounded branching)."""
    if s.deck == "kinnan":
        return {c for c in s.library if c in kn.PIECES or c in KINNAN_MANA}
    if s.kit:
        return turbo.relevant(s)
    keep = {ORACLE, CONSULT, PACT, BREACH, LED, FREEZE, "Flash Photography", "Dark Ritual", "Lotus Petal",
            "Cabal Ritual", "Mana Vault", "Sol Ring", "Ad Nauseam", "Necropotence", "Borne Upon a Wind"}
    if ORACLE in s.graveyard or BREACH in s.graveyard:
        # Sevinne's Reclamation returns a binned Oracle or Breach (research notes 1 and 3; pile tutors always
        # consider it: model._cast_options)
        keep.add(RECLAIM)
    if s.breach or BREACH in s.hand or BREACH in s.graveyard:
        keep.add(STATION)                 # the Station route's other half
    return {c for c in s.library if c in keep}


# ---- value ------------------------------------------------------------------------------------------------
@dataclass
class Valuation:
    value: float
    win_now: SearchResult
    p_next: float
    progress: float
    detail: dict[str, Any] = field(default_factory=dict)


class Valuer:
    """Values states with memoisation (one instance per decision; states are hashable keys)."""

    def __init__(self, catalogue: Any, p: Params):
        self.catalogue = catalogue
        self.p = p
        self.holding = False           # a win of this turn is held for later (pace.py): nothing is planned as if it began
        self.least: float | None = None          # the chance from which a win that may fail is tried without a look at the next turn (pace.py, ``fast``)
        self.led = False               # the Station loop runs under a tax: its executor, not a committed plan, takes each step
        self.cache: dict = {}
        self.next_cache: dict = {}
        self.nodes = 0
        self.mark = 0                  # nodes at the start of the current allowance (evaluations, then actions)
        self.strict = True             # the card-evaluation phase (a new valuer starts one): searches stop at one allowance
        self.pile_mean = 0.0           # share of the mean over an opponent's splits in a pile's worth, beside the worst one
        self.wide = dict(WIDE_NODES)   # nodes left for second searches, without the cheap gate
        self.goals = dict(GOAL_NODES)
        self.nauseam_floor: float | None = None      # against opponents: the life our reveals leave us; None: the race's, as ever
        self.outlooks = OUTLOOKS
        self.own: Any = None           # the key of the position the decision is asked at (context.build_context)
        self.held_again = 1.0
        self.held = 0.0                # the next turn's chance if we do nothing there: a step towards a long shot gives it up
        self.digs, self.dug_nodes = DIGS, 0        # Ad Nauseams still to be dealt out, and the nodes they took
        self.exhausted = 0             # searches cut short by the decision budget
        self.late_cuts = 0             # of those, cut by wall time alone (the node budget not yet spent)
        self.t0 = time.perf_counter()
        self.t_mark = self.t0          # start of the current decision (wall-time allowance)

    def start_decision(self, whole: bool = True) -> None:
        """A new allowance of decision_nodes; `whole` marks a new decision (the specialist renews only the
        allowance, after the card evaluations)."""
        self.mark = self.nodes
        self.strict = whole
        self.wide = dict(WIDE_NODES)
        self.goals = dict(GOAL_NODES)
        self.digs, self.outlooks = DIGS, OUTLOOKS
        if whole:
            self.t_mark = time.perf_counter()

    def late(self, factor: float = 1.0) -> bool:
        """The decision has used `factor` times its wall-time allowance (csi-dev40e: node budgets left 2.7% of
        decisions over 1 s, up to 6.4 s, as node costs vary with the state)."""
        if self.p.decision_ms <= 0 or deterministic():
            return False               # exact replays (COMMANDER_LAB_DETERMINISTIC): only the node budget cuts
        return (time.perf_counter() - self.t_mark) * 1000 > self.p.decision_ms * factor

    def win(self, s: AState, budget: int | None = None, sure: bool = False) -> SearchResult:
        """The win this search finds. A look at the next turn, and ``sure``, ask only whether and how surely there is one: not the
        shortest line, which on a board with the Station loop is a hundred more proofs of it (tr-r15 ia-fresh-05 row 148: 20 s)."""
        own = budget is None and self.own is not None and s.key() == self.own and s.kit and not self.p.goldfish and turbo.nauseam_near(s, self.catalogue)
        k = ("own" if own else "w", s.key(), s.library_size // 10, budget, s.risk, pending(s))        # (valued before as what a play leads to, without that look)
        r = self.cache.get(k)
        if sure and budget is None and not s.deck and r is None:
            k = ("sure", *k)
            r = self.cache.get(k)
        sure = sure or budget is not None
        if r is None or r.partial and self.wide[budget is None] > 0:
            used = self.nodes - self.mark
            # while the cards are evaluated a win-now search also stops at one allowance (csi-dev40c g04: with
            # stacked Necropotence activations each priority took 5-9 s, evaluations searching up to four)
            cap = self.p.decision_nodes if self.strict else 2 * self.p.decision_nodes
            # wall time cuts only next-turn searches: a win this turn can need seconds (csi-dev40a g09 row 331: the
            # Flash Photography win took 2.9 s, and a 1.5 s cut lost it)
            if (budget is not None and (used > self.p.decision_nodes or self.late() or work.out())) or used > cap:
                # next-turn searches once the decision's node budget is spent get a token budget (not cached); a
                # search for a win this turn keeps its full budget up to four times the decision budget
                self.exhausted += 1
                if used <= self.p.decision_nodes and used <= cap:
                    self.late_cuts += 1
                r = search_win(s, self.catalogue, self.p, min(budget or self.p.budget, self.p.spent_budget), memo=self.cache, wide=0,
                               sure=sure)
                self.nodes += r.nodes
                return r
            if self.strict:
                # an evaluation's search ends with the allowance (not cached: a later search may go deeper)
                left = max(self.p.spent_budget, cap - used)
                if left < (budget or self.p.budget):
                    r = self._search(s, left, sure)
                    return r
            r = self._search(s, budget, sure)
            if own and not r.won:
                r = self._by_nauseam(s) or r
            self.cache[k] = r
        return r

    def _search(self, s: AState, budget: int | None, sure: bool = False) -> SearchResult:
        """A search, its second pass (without the cheap gate) paid from an allowance of its own: the lines found before are
        found as before, with as many nodes left for the next."""
        r = search_win(s, self.catalogue, self.p, budget, memo=self.cache, wide=max(0, self.wide[budget is None]), sure=sure, goals=max(0, self.goals[budget is None]))
        r.partial = not r.won and self.wide[budget is None] <= 0 and in_reach(s, self.catalogue)
        self.nodes += r.nodes - r.wide
        self.wide[budget is None] -= r.wide
        self.goals[budget is None] -= r.apart
        if s.deck or not r.won or not r.acts:
            return r
        if budget is not None:
            # next turn's plan holds nothing back for a dig that fails more often than it wins (bf_station.LEAST)
            long = r.risk > 0.5 and any(a.card == PACT and a.target in (BREACH, STATION) for a in r.acts)
            return SearchResult(nodes=r.nodes, wide=r.wide) if long else r
        return self._surer(s, self._dug(s, r)) if r.won == "ad_nauseam" else self._kept(s, r)

    def _kept(self, s: AState, r: SearchResult) -> SearchResult:
        """`r`, or the same win with Tainted Pact in place of Demonic Consultation when a permanent of ours may be made to draw: the Pact
        stops with a card left (own_draws.py). With no Pact to pay for the win goes on: in rounds 16 to 19 no opponent cast a spell
        under an Oracle whose library was gone, in 24 such moments, and a turn's wait costs more than that."""
        if not s.forced or self.p.goldfish or not any(a.card == CONSULT for a in r.acts) or not any(PACT in z for z in (s.hand, s.graveyard)):
            return r
        no = replace(s, hand=tuple(h for h in s.hand if h != CONSULT), graveyard=s.graveyard - {CONSULT}, library=s.library - {CONSULT})
        w = search_win(no, self.catalogue, self.p, None, memo=self.cache, wide=0)
        self.nodes += w.nodes
        return w if w.won and w.risk <= r.risk and any(a.card == PACT for a in w.acts) else r

    def _surer(self, s: AState, r: SearchResult) -> SearchResult:
        """`r`, Ad Nauseam at its real odds, or the win without it that the formula's price kept the search from looking for."""
        if r.won and r.risk <= s.risk:
            return r
        no = replace(s, hand=tuple(h for h in s.hand if h != bf_dig.AD_NAUSEAM), library=s.library - {bf_dig.AD_NAUSEAM})
        w = search_win(no, self.catalogue, self.p, None, memo=self.cache, wide=0)
        self.nodes += w.nodes
        return w if w.won and (not r.won or w.risk < r.risk) else r

    def _dug(self, s: AState, r: SearchResult) -> SearchResult:
        """A line that ends in Ad Nauseam with the chance its cards really have (bf_dig), not the formula's."""
        x = bf_dig.on_the_stack(s, r.acts, self.catalogue, apply)
        if x is None:
            return r
        p = self.dig_chance(x)
        if p is None:
            return r
        if p[0] <= 0.0:
            return SearchResult(nodes=r.nodes, wide=r.wide, exhausted=r.exhausted)
        acts = r.acts
        if p[1] and LED in s.hand and not any(a.card == LED for a in acts):
            acts = (*acts[:-1], Act("cast", LED), acts[-1])      # it has to be in play when Ad Nauseam is on the stack
        return replace(r, risk=round(1.0 - p[0] * (1.0 - s.risk), 3), acts=acts, sequence=tuple(a.label() for a in acts))

    def dug_value(self, s: AState, a: Act, val: Valuation) -> Valuation:
        """``val``, Ad Nauseam cast from `s`, at the odds its cards really have: the plays before it are worth what it wins by those
        (`_dug`), so the cast has to be too. (tr-r15 ia-fresh-05 rows 148-160: a fetch, Borne Upon a Wind and Dark Ritual were
        bought for an Ad Nauseam that won three times in four; cast, it read 7% by the formula, and was vetoed.) A win better
        waited for (`_better_later`) stays at the formula's."""
        x = bf_dig.on_the_stack(s, (a,), self.catalogue, apply) if LED not in s.hand else None      # the Diamond goes first
        p = self.dig_chance(x) if x is not None else None
        later = self.dug_next(x) if x is not None and p is not None and self.nauseam_floor is not None else 0.0
        if p is None or p[0] <= 0.0 and later <= 0.0:
            return val
        w = SearchResult(won="ad_nauseam", risk=round(1.0 - p[0] * (1.0 - s.risk), 3),
                         fail_next=max(later, val.win_now.fail_next if val.win_now.won else val.p_next))
        if w.risk > RISKY and self._better_later(s, w):
            return val
        fail = w.risk * w.fail_next
        if p[0] <= 0.0:
            return Valuation(self.p.win_next * fail, SearchResult(), round(fail, 3), 0.0, {"after": "ad_nauseam"})
        return Valuation(self.p.win_now * (1.0 - w.risk) + self.p.win_next * fail, w, round(1.0 - w.risk + fail, 3), 0.0,
                         {"win": w.won, "sequence": [], "risk": w.risk})

    def _by_nauseam(self, s: AState) -> SearchResult | None:
        """Tainted Pact for Ad Nauseam this turn, and what its failure leaves the next. What waiting is worth (`_better_later`) is asked before the
        cards are dealt out: after them the decision's nodes, work and time were spent, and the next turn counted for nothing. All three are put
        back, so a decision to wait is made as if this had not been asked."""
        t, used, spent, t_mark = time.perf_counter(), self.nodes - self.mark, work.NOW.spent, self.t_mark
        self.mark, self.t_mark, got = self.nodes, t, None
        self.p_next(self._end_of_turn(replace(s, at_risk="") if pending(s) else s))         # (kept: next_cache)
        for way in turbo.BY_NAUSEAM:
            got = _search(replace(s, pact=way), self.catalogue, self.p, self.p.budget, memo=None)
            self.dug_nodes += got.nodes
            if got.won:
                break
        if got is not None and got.won == "ad_nauseam":
            got = self._dug(s, got)
            x = bf_dig.on_the_stack(s, got.acts, self.catalogue, apply) if got.won and s.table is not None else None
            got = got if x is None else replace(got, fail_next=self.dug_next(x))            # (the formula has the whole library)
        self.mark, work.NOW.spent, self.t_mark = self.nodes - used, spent, t_mark + time.perf_counter() - t
        return got if got is not None and got.won else None

    def dig_chance(self, x: AState) -> tuple[float, str] | None:
        """The chance that Ad Nauseam, on the stack in `x`, wins this turn, and the colour to crack Lion's Eye Diamond for
        ('' for none). Asked once for what decides it: the mana left, the life, the pieces held. None when this decision has
        asked for DIGS already."""
        k = ("dig", x.pool, tuple(sorted((y.amount, "".join(sorted(y.colours)), y.one_shot) for y in x.sources)), x.life, x.land_drop,
             tuple(sorted(h for h in x.hand if (n := knowledge(h)) is not None and n.fx not in ("", "none"))),
             frozenset({LED, BREACH, STATION}) & x.battlefield, x.creatures > 0, self.nauseam_floor, *((x.gone, x.library_size) if x.gone else ()))
        if k not in self.cache:
            if self.digs <= 0:
                return None
            self.digs -= 1

            def spend(n: int) -> None:
                self.dug_nodes += n
            self.cache[k] = bf_dig.chance(x, self.catalogue, lambda y, b: search_win(y, self.catalogue, self.p, b, memo=self.cache, sure=True),
                                          spend, self.nauseam_floor or bf_dig.FLOOR)
        return self.cache[k]

    def dug_next(self, x: AState) -> float:
        """The chance that the seven cards we keep of what Ad Nauseam, on the stack in `x`, reveals win on our next turn. Dealt out like
        `dig_chance`, on an allowance of its own. By the formula it was 32%, played out 49 to 72% (tr-r17 ia-fresh-03 rows 52 and 83)."""
        k = ("dug next", x.key(), x.sources, x.life, self.nauseam_floor)
        if k not in self.cache:
            if self.outlooks <= 0:
                return 0.0
            self.outlooks -= 1

            def spend(n: int) -> None:
                self.dug_nodes += n
            self.cache[k] = bf_dig.next_turn_share(x, self.catalogue, lambda y, b: search_win(y, self.catalogue, self.p, b, memo=self.cache, sure=True),
                                                   lambda y: next_turn(self._end_of_turn(y), None), spend, self.nauseam_floor or bf_dig.FLOOR)
        return self.cache[k]

    def p_next(self, s: AState) -> tuple[float, dict[str, Any]]:
        """Probability of a verified win on our next turn from end-of-turn state `s` (no further actions now)."""
        k = (s.key(), s.risk)
        hit = self.next_cache.get(k)
        if hit is not None:
            return hit
        detail: dict[str, Any] = {}
        dig = self._dig(s)
        if dig is not None:
            detail["dig"] = dig
        if s.top:
            r = self.win(next_turn(s), self.p.draw_budget)
            p = 1.0 - r.risk if r.won else 0.0
            if p and "Necropotence" not in s.battlefield and not s.deck:        # Necropotence puts it into our hand this turn
                sure = 0.0
                if s.top[0] not in {x for a in r.acts for x in (a.card, a.target)}:
                    # no step names it, but a loop or a random discard may count on it: do we win as surely without it?
                    other = self.win(next_turn(replace(s, top=()), None), self.p.draw_budget)
                    sure = 1.0 - other.risk if other.won else 0.0
                p = max(p * (1.0 - EXPOSED), min(p, sure))
            # Necropotence's cards come on top of the known draw (tr-r11 fresh-03 row 160)
            out = (max(p, (dig or 0.0) * (1.0 - s.risk)), {"top": s.top[0], "wins_with": r.won,
                                                                                                    "random": any(map(random_discard, r.acts))})
            self.next_cache[k] = out
            return out
        lib = max(1, s.library_size)
        # the cards that come before our next turn's plays: the draw step's and Tymna's. Under Necropotence a card it still takes a life
        # for, once Tymna's are paid, stands in for the draw step; the others it takes are the dig's (`_dig`): each counted as a draw of
        # its own, a pile that waits on them read as sure as one that wins without (tr-r14 gf-fresh-03 row 150)
        extra = tymna_draws(s)
        bought = NECRO in s.battlefield
        come = extra + (not bought or s.main and self._bought(replace(s, life=s.life - extra)) > 0)
        if s.kit and not bought:
            come += s.dug               # an unknown card drawn already is as good as the one our next draw step brings
        rel = sorted(relevant_cards(s, self.catalogue)) if come else []
        blank = self.win(next_turn(s, None), self.p.draw_budget)
        p_blank = 1.0 - blank.risk if blank.won else 0.0
        if not p_blank and (self.nodes - self.mark > self.p.decision_nodes or self.late() or work.out()):
            # the decision's budget is spent: no per-draw enumeration (a lower bound, not cached)
            self.exhausted += 1
            if self.nodes - self.mark <= self.p.decision_nodes:
                self.late_cuts += 1
            return (dig or 0.0), {"budget_spent": True}
        wins: list[str] = []
        p = p_blank * max(0, lib - len(rel)) / lib
        for c in rel:
            nxt = next_turn(replace(s, hand=s.hand + (c,), library=s.library - {c}, library_size=lib - 1) if bought else s, None if bought else c)
            r = self.win(nxt, self.p.draw_budget) if not p_blank else blank
            if r.won:
                p += (1.0 - r.risk) / lib
                wins.append(c)
        if come > 1 and 0.0 < p < 1.0 and not p_blank:
            # only a win that waits on a draw: when we win without one, what fails is a random outcome already taken
            # (Gamble's discard) that more draws do not undo (lel-dev40d g36: Gamble with Thassa's Oracle in a
            # seven-card hand, 14% to discard it, scored 1.00 against 0.98 and discarded it)
            # Tymna's draws after combat (csi-dev40e: Tymna never reached play in 12 of 35 games; the model valued her
            # at nothing): k draws win about 1 - (1 - p)^k when one draw wins with p
            p = 1.0 - (1.0 - p) ** come
            detail["cards_to_come"] = come
        if dig is not None:
            # the dig estimate knows nothing of a random discard already taken this turn
            p = max(p, dig * (1.0 - s.risk))
        detail.update({"draws_that_win": wins[:12], "n_winning_draws": len(wins), "without_draw": bool(p_blank)})
        out = (min(1.0, p), detail)
        self.next_cache[k] = out
        return out

    def _bought(self, s: AState) -> int:
        """The cards the specialist pays for this turn (specialist._necro), not every life point above the floor."""
        return max(0, min(s.life - (s.table.necro_floor if s.table is not None else self.p.necro_life_floor), self.p.necro_hand - len(s.hand), s.library_size))

    def _dig(self, s: AState) -> float | None:
        """Unknown cards coming: Necropotence on the battlefield (the cards paid for at our end step), or the
        cards Ad Nauseam / Wheel of Fortune already put in hand."""
        n = 0
        if "Necropotence" in s.battlefield:
            n = self._bought(s)
        if n == 0 and s.dug == 0:
            return None
        p = dig_probability(s, n, self.catalogue)
        if s.kit:           # dealt out: the formula knows Thassa's Oracle's routes alone, and is good where we hold a half of one already
            p = max(p if {ORACLE, CONSULT, PACT} & {*s.hand, *s.top} else 0.0, turbo.fresh(n + s.dug, sum(x.amount for x in lasting(s) if not x.one_shot), NECRO in s.battlefield)[0])
        return max(p, self._dealt(s, n)) if n and s.top and not s.dug and not s.deck else p

    def _dealt(self, s: AState, n: int) -> float:
        """Necropotence takes the cards we know first, and they are in our hand before anyone else's turn: the share of hands, the
        rest of the ``n`` cards dealt from the library's names, that win next turn with at most the seven cleanup leaves. (tr-r15
        gf-fresh-06 row 45: Imperial Seal had put Underworld Breach on top, and the formula, which knows Thassa's Oracle's routes
        alone, gave Necropotence 8% where every hand dealt wins. Ragavan took the Breach.)"""
        known, lib, got = s.top[:n], s.library - set(s.top[:n]), 0.0
        for order in bf_dig.deals(lib, NECRO_DEALS):
            if work.out() or self.nodes - self.mark > self.p.decision_nodes:
                return got / NECRO_DEALS            # what the hands read so far promise
            drawn = tuple(order[:n - len(known)])
            hand = s.hand + known + drawn
            r = self.win(next_turn(replace(s, hand=hand, library=lib - set(drawn), top=s.top[n:],
                                           library_size=max(0, s.library_size - n + 1))), self.p.draw_budget)
            if r.won and len({a.card for a in r.acts} & set(hand)) <= SEVEN:
                got += 1.0 - r.risk
        return got / NECRO_DEALS

    def necro_value(self, x: AState, val: Valuation) -> Valuation:
        """What casting Necropotence is worth, `x` the position it leaves: the hands its cards make are dealt out, as for Ad Nauseam,
        since the formula knows the Oracle's routes alone. (tr-r19 ia-fresh-05 row 44: 18% by the formula, 32% over sixty hands; Tymna
        was cast before it.) The search nodes are its own, not the decision's."""
        e = self._end_of_turn(x)
        n = self._bought(e)
        if val.win_now.won or "Necropotence" not in e.battlefield or not n or e.dug:
            return val
        k = ("necro", e.key(), e.sources, n)
        if k not in self.cache:
            spent = self.nodes - self.mark
            self.mark = self.nodes
            self.cache[k] = self._dealt(e, n)
            self.mark = self.nodes - spent
        p = self.cache[k]
        return val if p <= val.p_next else replace(val, value=val.value + self.p.win_next * (p - val.p_next), p_next=p)

    def progress(self, s: AState) -> float:
        """A small term for early turns: route pieces held, tutors held, mana sources, cards in hand."""
        if s.deck == "kinnan":
            return kn.progress(s, self.catalogue) * self.p.progress_weight
        hand = set(s.hand)
        # Thassa's Oracle on the battlefield has had its trigger: it is no longer a piece of the Oracle routes
        reach = hand | (s.battlefield - {ORACLE})
        score = 0.0
        fractions = []
        for r in ROUTES[:4]:
            have = sum(1 for x in r.pieces if x in reach or (s.breach and x in s.graveyard)
                       or (x == ORACLE and x in s.graveyard and RECLAIM in hand | s.graveyard))
            blocked = any(x in s.exile for x in r.pieces)
            n = len(r.pieces)
            if r.id == "breach_oracle_recursion" and have == n and not (s.deck or s.kit) and not any(x in reach or x in s.graveyard for x in EMPTIES):
                # Breach and the Oracle win nothing until the library is gone: what empties it is still missing (tr-r18 gf-seen-04 row 13:
                # with the Oracle in hand Vampiric Tutor took Breach over Demonic Consultation, which was all that was missing)
                n += 1
            if not blocked:
                fractions.append(have / n)
        best_route = max(fractions, default=0.0)
        if not fractions:
            # no route can be completed any more: not a slower game but a lost one (lel-dev40e g40)
            score -= self.p.no_route
        # the other routes count a little: a piece shared by several routes (Thassa's Oracle) keeps more ways to win
        score += self.p.route_breadth * (sum(fractions) - best_route)
        tutors = 0 if s.no_search else sum(1 for h in hand if (knowledge(h) and knowledge(h).fx == "tutor"))
        digs = sum(1 for h in hand if h in DIG)
        # a rock counts the same in play as in hand (tr-r16 gf-fresh-03 row 19: Sol Ring was two in hand and one in play, so Tymna was
        # cast without it, and it stayed in hand all game)
        mana = sum(max(1, _rock_in_hand(x.name)) for x in lasting(s)) \
            + sum(1 for h in hand if "Land" in card_types(h, self.catalogue)) \
            + sum(_rock_in_hand(h) for h in s.hand)
        score += 3.0 * best_route + 1.2 * min(tutors, 2) + 1.0 * min(digs, 1) + 0.5 * min(mana, 6) + 0.05 * len(hand)
        colours, stuck = colour_fit(s), min(uncastable_next(s, self.catalogue), 3)
        if s.kit and not s.land_drop and "City of Traitors" not in s.battlefield:      # (which that land would cost us)
            # the drop is made: next turn brings a land of our hand, and its colours need no other source (tr-r16 gf-seen-06 row 8: Arid
            # Mesa found Volcanic Island beside Steam Vents, and Vampiric Tutor stayed in hand)
            for h in sorted(set(s.hand)):
                x = apply(replace(s, land_drop=True, sorcery=True), Act("land", h), self.catalogue) if "Land" in card_types(h, self.catalogue) else None
                if x is not None:
                    colours, stuck = max((colours, stuck), (colour_fit(x), min(uncastable_next(x, self.catalogue), 3)), key=lambda t: 1.5 * t[0] - 0.6 * t[1])
        score += 1.5 * colours
        # Tymna's draws each turn: p_next counts them only when one draw can already win, so with no piece in hand
        # she was worth nothing (lel-dev40a g02 turn 3: Voice of Victory was cast and Tymna came a turn late)
        score += self.p.tymna_draw * tymna_draws(s)
        # setup spells in hand next turn's sources could not cast: a small cost per card, so a land or fetch choice
        # covers them, while a castable card found by a tutor changes nothing
        score -= 0.6 * stuck
        return score * self.p.progress_weight

    def value(self, s: AState, *, horizon: bool = True, sure: bool = False) -> Valuation:
        w = self.win(s, sure=sure)
        if self.holding and w.won:              # the win waits (pace.py): this turn is worth what it leaves of it for the next one
            w = SearchResult(nodes=w.nodes)
        if self.led and w.won == "breach_grinding_station":
            w = replace(w, acts=())
        if not w.won and s.library_size == 0 and not s.top:
            # the library is gone and no win this turn: we lose at our next draw
            return Valuation(-self.p.win_now / 2, w, 0.0, 0.0, {"loses": "draw from an empty library"})
        if w.won and w.risk > (RISKY if self.least is None else 1.0 - self.least) and horizon and not s.deck and self._better_later(s, w):
            if _rain(w):                    # a line we do not take now is not one to prepare for next turn either
                s = replace(s, hand=tuple(h for h in s.hand if (k := knowledge(h)) is None or k.fx != "rain_of_filth"))
            w = SearchResult(nodes=w.nodes)
        if w.won:
            # a risky win (Gamble, Ad Nauseam, an unprotected Oracle) is worth its chance of winning now, plus, when it
            # fails, only the next-turn chance the failure leaves (csi-dev10c g09: a 7% Ad Nauseam was valued as a
            # sure next-turn win)
            fail = w.risk * w.fail_next
            v = self.p.win_now * (1.0 - w.risk) + self.p.win_next * fail
            return Valuation(v, w, round(1.0 - w.risk + fail, 3), 0.0,
                             {"win": w.won, "sequence": list(w.sequence), "risk": w.risk})
        end = self._end_of_turn(replace(s, at_risk="") if pending(s) else s) if horizon else s
        pn, det = self.p_next(end) if horizon else (0.0, {})
        if horizon and s.key() == self.own:
            self.held, self.held_again = pn, self._again(end, pn, det) if s.table is not None else 1.0
        if pn and pending(s):
            # the discard comes first, then the rest of this turn and the next one's draw: the mean over the hand. Once the
            # decision's nodes are well spent, none for the discards after which no route is left at all
            spent = self.nodes - self.mark > 1.5 * self.p.decision_nodes
            pn = sum(q * (pn * may_win(next_turn(x), self.catalogue) if spent else self.p_next(self._end_of_turn(x))[0])
                     for q, x in discards(s))
        # a known top card is next turn's draw: count it as held (otherwise every card a top-tutor finds ties)
        pr = self.progress(replace(s, hand=s.hand + s.top[:1], top=s.top[1:]) if s.top and draws(s) else s)
        if pending(s):
            # the progress term counted the whole hand as safely held: the mean over what the discard may take (exiled under
            # Necropotence). lel-dev40e g40: Gamble for Thassa's Oracle with five cards in hand and Necropotence out exiled
            # the Oracle on turn 5, and every route was blocked for the five turns left
            pr = sum(q * self.progress(x) for q, x in discards(s))
        return Valuation(self.p.win_next * pn + pr, w, pn, pr, det)

    def _better_later(self, s: AState, w: SearchResult) -> bool:
        """Whether holding a win that likely fails is the sooner win on average: the turns until we win when we go now (0, or
        what the failure leaves next turn, or LATER more), against holding it for the next turn's chance. A failure that spends what a
        later win is made of (attempt.py) is no slower win but a lost one."""
        end = self._end_of_turn(replace(s, at_risk="") if pending(s) else s)
        hold, how = self.p_next(end)
        routes, goods = (1.0, 1.0) if self.p.goldfish else self._left(s, w.acts)
        if s.table is not None:             # opponents who play: their clocks, their attackers and their mana count too
            again = self._again(end, hold, how)
            if s.key() == self.own:
                self.held, self.held_again = hold, again
            # a step already taken lowers what waiting is worth, and the long shot after it looked the better for it (tr-v9 ia-fresh-18 s1
            # row 24: Chrome Mox took Demonic Consultation out of the next turn's win for an Ad Nauseam that fails nine times in ten)
            hold, again = max((hold, again), (self.held, self.held_again))
            pact = any(a.card == PACT and a.target == bf_dig.AD_NAUSEAM for a in w.acts)
            return s.table.waits(s.life, w.risk, w.fail_next, hold, any(a.card == bf_dig.AD_NAUSEAM for a in w.acts), turbo.DEALT if pact else turbo.SURER,
                                 routes * goods, again)
        # Rain of Filth's mana is our lands: when that fails nothing is left for the next turn, and the turns after it are slower
        # (80 shuffled libraries each: tr-r11 seen-06, 1 win at once, 4.45 turns against 3.50 for waiting; tr-r12 fresh-02,
        # 17% at once, 3.68 against 4.35)
        later = LATER * routes + LOST * (1.0 - routes)
        fails = 1 + later + NO_LANDS if _rain(w) else 1 + later * (1 - w.fail_next)
        return w.risk * fails > 1 + LATER * (1 - hold) - GO_MARGIN

    def _left(self, s: AState, acts: tuple[Act, ...]) -> tuple[float, float]:
        return attempt.left(s, acts, self.catalogue, apply, turbo.LIFE_LEFT if s.kit else self.nauseam_floor or bf_dig.FLOOR)

    def _again(self, end: AState, hold: float, how: dict[str, Any]) -> float:
        """How often a failure of next turn's win leaves a route to a later one, where that win is a gamble that waits on no draw (tr-r21 "pact": Tainted Pact
        for the pieces of the Breach loop wins 47% now and as often next turn; nothing is left after it on either)."""
        if self.p.goldfish or not how.get("without_draw") or 1.0 - hold <= RISKY:
            return 1.0
        n = next_turn(end, None)
        r = self.win(n, self.p.draw_budget)
        return self._left(n, r.acts)[0] if r.won and r.acts else 1.0        # the cards an attempt spends are spent by any plan: the routes alone

    def _end_of_turn(self, s: AState) -> AState:
        """Before the turn passes, play the land drop and deploy permanent mana the model knows is free to keep
        (it does not spend cards a later turn may need)."""
        st = s
        for _ in range(4):
            acts = [a for a in actions(st, self.catalogue, set()) if a.kind == "land"
                    or (a.kind == "cast" and knowledge(a.card) and knowledge(a.card).fx in ("rock", "mox_opal"))]
            if not acts:
                break
            best = None
            for a in acts:
                nxt = apply(st, a, self.catalogue)
                if nxt is not None:
                    score = len(nxt.sources) + len(set("".join(x.colours for x in nxt.sources + nxt.tapped)))
                    if best is None or score > best[0]:
                        best = (score, nxt)
            if best is None:
                break
            st = best[1]
        return st


# ---- route status (backward planning) ---------------------------------------------------------------------
@dataclass
class RouteStatus:
    route: str
    cls: str
    missing: list[str]
    where: dict[str, str]
    obstacle: str
    steps: list[str] = field(default_factory=list)
    eta_turns: int | None = None

    def compact(self) -> dict[str, Any]:
        d = {"route": self.route, "class": self.cls, "obstacle": self.obstacle}
        if self.missing:
            d["missing"] = self.missing
        if self.steps:
            d["steps"] = self.steps[:6]
        if self.eta_turns is not None:
            d["eta"] = self.eta_turns
        return d


def where_is(s: AState, card: str) -> str:
    if card in s.hand:
        return "hand"
    if card in s.battlefield:
        return "battlefield"
    if card in s.graveyard:
        return "graveyard"
    if card in s.exile:
        return "exile"
    if card in s.top:
        return "library_top"
    if card in s.library:
        return "library"
    return "absent"


def route_status(s: AState, valuer: Valuer, win: SearchResult | None = None) -> list[RouteStatus]:
    win = win if win is not None else valuer.win(s)
    tutors = [h for h in s.hand if knowledge(h) and knowledge(h).fx == "tutor"]
    out: list[RouteStatus] = []
    for r in ROUTES:
        where = {x: where_is(s, x) for x in r.pieces}
        usable = {"hand", "battlefield"} | ({"graveyard"} if s.breach else set())
        missing = [x for x, z in where.items() if z not in usable]
        if r.id == "breach_oracle_recursion":
            missing = [x for x in missing if x != ORACLE] if where[ORACLE] in ("graveyard", "hand") else missing
        steps: list[str] = []
        if any(where[x] == "exile" for x in r.pieces) and not (r.id == "breach_led_brainfreeze" and False):
            cls, obstacle = BLOCKED, "exiled: " + ", ".join(x for x in r.pieces if where[x] == "exile")
        elif win.won and win.won.startswith(_route_prefix(r.id)):
            extra = [a for a in win.acts if a.card not in r.pieces]
            steps = list(win.sequence)
            if win.risk > 0:
                cls, obstacle = UNCERTAIN, f"rests on a random outcome ({win.risk:.0%} to fail)"
            elif not extra:
                cls, obstacle = COMPLETE, "none: cast the pieces"
            elif len(extra) == 1:
                cls, obstacle = ONE_PREP, f"one preparatory action: {extra[0].label()}"
            else:
                cls, obstacle = MULTI_PREP, f"{len(extra)} preparatory actions"
        else:
            cls = DRAWS
            gy_only = [x for x in missing if where[x] == "graveyard"]
            if gy_only and BREACH not in (set(s.hand) | s.battlefield):
                obstacle = "in the graveyard without Underworld Breach: " + ", ".join(gy_only)
            elif missing:
                lib = [x for x in missing if where[x] in ("library", "library_top")]
                obstacle = ("missing " + ", ".join(missing)
                            + (f" ({len(tutors)} tutor(s) in hand)" if tutors and lib else ""))
            else:
                obstacle = "mana: " + r.mana
            if r.id == "photo_oracle" and ORACLE not in s.battlefield:
                obstacle = "needs Thassa's Oracle on the battlefield and the library exiled"
        out.append(RouteStatus(r.id, cls, missing, where, obstacle, steps))
    return out


# what each colour is worth to Blue Farm's routes, per source able to make it: Thassa's Oracle's {U}{U} first, a
# partner's {B}, then Underworld Breach's {R} and the commanders' {W}
COLOUR_WORTH = {"U": (3.0, 2.0), "B": (2.5, 0.8), "R": (1.0, 0.3), "W": (0.6, 0.2)}
# a first white source while Tymna is still in the command zone: with {B} it casts her, up to three cards a turn
# (csi-dev40e: Tymna never reached play in 12 of 35 games, rarely castable for want of {W})
W_FOR_TYMNA = 2.0
FIT_MAX = sum(a + b for a, b in COLOUR_WORTH.values()) - COLOUR_WORTH["W"][0] + W_FOR_TYMNA


# the spells cast to set up a win: the Oracle and its partners are left out, cast on the win turn with its mana
# (counting them had Demonic Tutor find Diabolic Intent over a Thassa's Oracle not yet castable)
KEY_FX = ("tutor", "ad_nauseam", "necro", "wheel")


def uncastable_next(s: AState, catalogue: Any) -> int:
    """How many setup spells in hand (tutors, Ad Nauseam, Necropotence, Wheel of Fortune) next turn's sources could not pay
    for, each alone (csi-dev40e g37: Arid Mesa fetched Volcanic Island with Necropotence and Enlightened Tutor in
    hand and one {B} source; Scrubland covered both)."""
    nt = replace(s, sources=lasting(s), tapped=(),
                 pool=())
    n = 0
    for h in set(s.hand):
        k = knowledge(h)
        if k is None or k.fx not in KEY_FX:
            continue
        cost = card_cost(h, catalogue)
        if cost.total and pay(nt, cost) is None:
            n += 1
    return n


def colour_fit(s: AState) -> float:
    """How well our mana sources (untapped next turn) cover the colours the routes ask for, 0..1: for each colour
    the worth of a first and a second source able to make it (csi-dev40a: fetches took Badlands over Underground
    Sea, every pip counting alike)."""
    srcs = list(lasting(s))
    score = 0.0
    for c, (first, second) in COLOUR_WORTH.items():
        if c == "W" and TYMNA not in s.battlefield:
            first = W_FOR_TYMNA
        n = sum(1 for x in srcs if c in src_colours(x, s.opp_colours))
        score += (first if n >= 1 else 0.0) + (second if n >= 2 else 0.0)
    return score / FIT_MAX


def _route_prefix(rid: str) -> str:
    return {"oracle_consultation": "oracle_consultation", "oracle_pact": "oracle_pact",
            "breach_led_brainfreeze": "breach_led", "breach_oracle_recursion": "oracle (",
            "photo_oracle": "flash_photography"}.get(rid, rid)


__all__ = ["BLOCKED", "COMPLETE", "DRAWS", "MULTI_PREP", "ONE_PREP", "Params", "ROUTES", "RouteStatus",
           "SearchResult", "UNCERTAIN", "Valuer", "dig_probability", "route_status", "search_win", "where_is",
           "replace"]


# ---- opening hands (research-notes heuristic 1: keep on an executable plan) ----------------------------------------
def _develop(V: "Valuer", s: AState, steps: int = 8) -> AState:
    """A development turn for the look-ahead, played greedily by the progress term (pieces, tutors, permanent mana,
    colours, Tymna's draws): the land drop, fetches, permanent mana, creatures, tutors for the nearest pattern's
    missing piece; then Tymna and Kraum from the command zone, and Necropotence. One-shot mana (rituals, Petal,
    LED, spirit guides) is kept for a win, not spent on development."""
    keep_for_win = ("ritual", "petal", "led", "guide", "ad_nauseam", "wheel", "oracle", "oracle_partner",
                    "brain_freeze", "breach")
    def prog(x: AState) -> float:
        # a known top card is next turn's draw (as in value())
        return V.progress(replace(x, hand=x.hand + x.top[:1], top=x.top[1:]) if x.top and draws(x) else x)

    st = s
    for _ in range(steps):
        base = prog(st)
        best = None
        cands = []
        for name, cost in ((TYMNA, "{1}{W}{B}"), ("Kraum, Ludevic's Opus", "{3}{U}{R}")):
            if name not in st.battlefield:
                nxt = cast_from_command(st, name, cost)
                if nxt is not None:
                    cands.append((nxt, 2.0 if name == TYMNA else 0.5))   # Tymna's draws, a body for them
        if TYMNA in st.battlefield:
            # a creature the model has no effect for is still a body for Tymna's draws (one per opponent it hits)
            for h in sorted(set(st.hand)):
                k = knowledge(h)
                if "Creature" in card_types(h, V.catalogue) and (k is None or k.fx == "none") and tymna_draws(st) < 3:
                    paid = pay(st, card_cost(h, V.catalogue))
                    if paid is not None:
                        hand = list(paid.hand)
                        hand.remove(h)
                        cands.append((replace(paid, hand=tuple(hand), battlefield=paid.battlefield | {h},
                                              creatures=paid.creatures + 1), 0.0))
        for act in actions(st, V.catalogue, relevant_cards(st, V.catalogue)):
            if act.kind in ("crack", "guide", "escape"):
                continue
            k = knowledge(act.card)
            if act.kind == "cast" and k is not None and k.fx in keep_for_win:
                continue
            nxt = apply(st, act, V.catalogue)
            if nxt is None or nxt.won:
                continue
            bonus = 0.3 if act.kind == "cast" and "Creature" in card_types(act.card, V.catalogue) \
                and TYMNA in st.battlefield else 0.0
            cands.append((nxt, bonus))
        for nxt, bonus in cands:
            g = prog(nxt) - base + bonus
            if g > 0.05 and (best is None or g > best[0]):
                best = (g, nxt)
        if best is None:
            break
        st = best[1]
    if "Necropotence" in st.hand and "Necropotence" not in st.battlefield:
        paid = pay(st, parse("{B}{B}{B}"))
        if paid is not None:
            hand = list(paid.hand)
            hand.remove("Necropotence")
            st = replace(paid, hand=tuple(hand), battlefield=paid.battlefield | {"Necropotence"})
    return V._end_of_turn(st)


class _Shuffler:
    """A seeded xorshift64* Fisher-Yates shuffle: the agents package imports no random module (the gameplay rules
    require deterministic decisions; the draws the look-ahead samples are fixed by the seed)."""

    def __init__(self, seed: int):
        self.x = (seed * 0x9E3779B97F4A7C15 + 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF or 1

    def below(self, n: int) -> int:
        x = self.x
        x ^= x >> 12
        x ^= (x << 25) & 0xFFFFFFFFFFFFFFFF
        x ^= x >> 27
        self.x = x
        return ((x * 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF) % n

    def shuffle(self, xs: list) -> None:
        for i in range(len(xs) - 1, 0, -1):
            j = self.below(i + 1)
            xs[i], xs[j] = xs[j], xs[i]


def rollout_turns(V: "Valuer", s: AState, library: list[str], samples: int = 24, turns: int = 5,
                  budget: int = 300, seed: int = 0) -> list[int | None]:
    """Monte Carlo look-ahead: for each of `samples` random draw orders from `library`, develop each turn (_develop)
    and search each turn for a verified win. Draws: one a turn, plus Tymna's (a creature each, up to three, from the
    turn after she arrives), plus Necropotence's (ten cards a turn, life allowing). Returns each sample's first winning
    turn (1 = this turn), None when none by `turns`. Deterministic for a seed."""
    rng = _Shuffler(seed)
    out: list[int | None] = []
    for _ in range(samples):
        order = list(library)
        rng.shuffle(order)
        pos = 0
        st = s
        first = None
        for t in range(1, turns + 1):
            if V.win(st, budget).won:
                first = t
                break
            tymna_ready = TYMNA in st.battlefield
            e = _develop(V, st)
            n = 1 + (tymna_draws(e) if tymna_ready else 0)
            life = e.life
            if "Necropotence" in e.battlefield:
                k = max(0, min(10, life - (st.table.necro_floor if st.table is not None else V.p.necro_life_floor)))
                n += k
                life -= k
            drawn = order[pos:pos + n]
            pos += n
            st = next_turn(e, None)
            st = replace(st, hand=st.hand + tuple(drawn), library=st.library - set(drawn),
                         library_size=max(0, e.library_size - len(drawn)), life=life)
        out.append(first)
    return out


def opening_hand_plan(V: "Valuer", hand: tuple[str, ...], library: list[str], samples: int = 16,
                      turns: int = 7, budget: int = 1500) -> dict[str, Any]:
    """The planner's view of an opening hand: the chance of a verified win by own turn 4 and the expected winning
    turn (turns + 1 when none by `turns`) over random draws. The pilot does not draw on turn 1 in multiplayer."""
    s = AState(hand=tuple(hand), sources=(), library=frozenset(library), library_size=len(library),
               battlefield=frozenset(), land_drop=True, life=40, sorcery=True, my_turn=True, own_turn=1, main=True)
    seed = sum(ord(c) for h in sorted(hand) for c in h)
    firsts = rollout_turns(V, s, library, samples, turns, budget=budget, seed=seed)
    by4 = sum(1 for f in firsts if f is not None and f <= 4) / len(firsts)
    exp = sum((f if f is not None else turns + 1) for f in firsts) / len(firsts)
    return {"p_by4": round(by4, 3), "expected_turn": round(exp, 2),
            "lands": sum(1 for h in hand if "Land" in card_types(h, V.catalogue))}


def expected_turn(V: "Valuer", s: AState, samples: int = 8, turns: int = 4) -> float:
    """Research note 8: the expected number of our turns from now until a verified win, from the position this turn
    leaves (it ends as _end_of_turn plays it), over random draws (rollout_turns); turns + 1 counts no win in reach.
    Deterministic: the draws are seeded from the position."""
    e = V._end_of_turn(s)
    nxt = next_turn(e, None)
    library = sorted(nxt.library)
    if not library:
        return float(turns + 1)
    seed = sum(ord(c) for h in sorted(nxt.hand) for c in h) + 31 * len(nxt.sources)
    firsts = rollout_turns(V, nxt, library, samples, turns, budget=300, seed=seed)
    return 1.0 + sum((f if f is not None else turns + 1) for f in firsts) / len(firsts)
