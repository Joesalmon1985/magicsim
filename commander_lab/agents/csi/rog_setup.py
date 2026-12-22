"""RogThras's whole-turn set-up search: the land drop, casts, tutors and Snaps that leave one of the deck's engines
running this turn, found together instead of one step "towards" a line at a time (round 10: four seats held such a
turn and spent its first mana on a piece that did not start anything).

The state is the shared search position (win_search.Pos), paid by the shared payer. The goal is not this module's: a
position is good when the pilot's own ``rogthras.engines`` calls an engine ready on it, its next cycle can be paid,
and Thrasios (or a finisher in hand) is there to use the mana. The seat then replans after every step; once the engine
is live the ordinary executor plays the turn. Only the seat's own view is read, and no draw is assumed.
"""
from __future__ import annotations

import heapq
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any

from . import resources as R
from . import rogthras as rog
from . import win_search as W

CUB, KINNAN, CLOUD, HALFLING = "Badgermole Cub", "Kinnan, Bonder Prodigy", "Cloud of Faeries", "Delighted Halfling"
GRANT = "{T}: Add one mana of any color."
TOKEN = {"name": "Squirrel Token", "types": ["Creature"], "subtypes": ["Squirrel"], "power": 1, "toughness": 1,
         "rules": [], "mana_value": 0}
MAX_NODES = 260                 # positions expanded (a count, so replays repeat exactly)
MAX_STEPS = 9                   # actions before the engine runs
MAX_PLAYS = 24                  # set-up steps a turn: a plan that keeps moving without arriving is dropped
PIECES = (rog.GIRL, rog.VITALITY, rog.RITE, rog.SHANGCHI, rog.SAMUT, rog.EARTHCRAFT, rog.OBORO, rog.TALON, rog.CRADLE,
          rog.WITNESS, rog.SNAP)
HELP = (CUB, KINNAN) + rog.REDUCERS         # not pieces: they raise what each creature or activation makes


@dataclass
class Move:
    kind: str                       # land crack cast tutor snap
    name: str
    pid: str = ""
    cost: str = ""
    x: int = 0
    picks: tuple = ()               # what a search takes, or Eternal Witness returns
    targets: tuple = ()             # ids: what Snap returns and untaps
    give: str = ""                  # the land Crop Rotation sacrifices, the card discarded
    pay: Any = None

    @property
    def key(self) -> tuple:
        return self.kind, self.name, self.x, self.picks[:1], self.give

    def label(self) -> str:
        t = f"{self.kind} {self.name}" + (f" X={self.x}" if self.x else "")
        return t + (f" -> {self.picks[0]}" if self.picks else "") + (f" giving {self.give}" if self.give else "")


@dataclass
class Node:
    pos: Any
    moves: list = field(default_factory=list)


# ---- the position as the pilot's own board ------------------------------------------------------------------------------

def board_of(pos: Any, b: Any) -> Any:
    """``pos`` as a rogthras.Board (``b``: the real one, for what the search does not change)."""
    bf: dict[str, list] = {}
    for p in pos.bf:
        bf.setdefault(p.name, []).append(p)
    names = set(bf)
    return replace(b, bf=bf, hand={n: pos.ids.get(n, "~" + n) for n in pos.hand}, gy=set(pos.gy), command=set(pos.command),
                   library=set(pos.lib), library_size=pos.lib_size, creatures=sum(p.is_creature for p in pos.bf),
                   squirrels=sum(p.is_creature and rog.is_squirrel(p) for p in pos.bf), pool=Counter(pos.pool),
                   taps=rog.taps_of(pos.sources()), perms={str(p.id): p for p in pos.bf}, land_drop=pos.land_drop,
                   haste_all=rog.SAMUT in names, ability_haste=bool(names & {rog.SHANGCHI, rog.SAMUT}), choices=[], life=pos.life)


def live(pos: Any, b: Any) -> str:
    """The engine that runs from this position with something to spend its mana on, or ''."""
    q = board_of(pos, b)
    if not (q.has(rog.THRASIOS) or rog.THRASIOS in q.command or q.hand.keys() & {rog.FINALE, rog.THRASIOS}
            or q.has(rog.GIRL) and rog.samut_ready(q)):
        return ""
    if rog.FINALE not in q.hand and not rog.finisher_in_library(q) and not (q.has(rog.GIRL) and rog.samut_ready(q)):
        return ""                                   # nothing left to win with
    for e in rog.engines(q):
        if e.ready and rog.loop_survives(q, e.id, rog.Payment([], [], Counter(q.pool), set())) and \
                (e.id != "squirrel_vitality_shangchi" or rog.squirrel_payable(q)):
            return e.id
    return ""


# ---- entering -----------------------------------------------------------------------------------------------------------

def earthbend(perms: Any) -> Any:
    """Badgermole Cub's land: an untapped land that taps for mana (as a creature it makes one more), never a fetch land;
    else a tapped one (it still counts for Gaea's Cradle)."""
    lands = [p for p in perms if p.is_land and not p.is_creature]
    def rank(p):
        text = " ".join(str(r) for r in p.rules or []).lower()
        return "sacrifice" not in text, not p.tapped and "add" in text, p.name != rog.CRADLE, "return a land" not in text, p.name
    return max(lands, key=rank, default=None)


def _grant(q: Any) -> None:
    """Creatures' mana ability from Enduring Vitality or Cryptolith Rite on the ones that lack it."""
    if any(p.name in (rog.VITALITY, rog.RITE) for p in q.bf):
        q.bf = [replace(p, rules=list(p.rules or []) + [GRANT]) if p.is_creature and GRANT.lower() not in
                [str(r).lower() for r in p.rules or []] else p for p in q.bf]
        q._src = None


def enter(q: Any, name: str) -> bool:
    """A permanent of ours enters, with the enter effects the engines use."""
    if "Land" in (q.card(name).get("types") or []):
        W._enter_land(q, name)
        return True
    if W._entered(q, name) is None:
        return False
    if name == rog.GIRL:
        q.add("Squirrel Token", card=dict(TOKEN))
        q.bf[-1] = replace(q.bf[-1], is_creature=True, power=1, toughness=1, subtypes={"Squirrel"})
    if name == CUB:
        land = earthbend(q.bf)
        if land is not None:
            q.bf = [replace(p, is_creature=True, power=1, toughness=1, summoning_sick=False,
                            keywords=set(p.keywords) | {"haste"}) if p is land else p for p in q.bf]
    if name == CLOUD:
        _untap(q, best_lands(q))
    _grant(q)
    q._src = None
    return True


def best_lands(q: Any) -> list[str]:
    """The two tapped lands worth most untapped."""
    n = sum(p.is_creature for p in q.bf)

    def worth(p):
        text = " ".join(str(r) for r in p.rules or []).lower()
        blue = "{u}" in text or "any color" in text
        return n if p.name == rog.CRADLE else 2 if "{c}{c}" in text else 1.5 if blue else 1 if "add" in text and "search" not in text else 0
    lands = sorted((p for p in q.bf if p.is_land and p.tapped and worth(p) > 0), key=lambda p: (-worth(p), p.name))
    return [str(p.id) for p in lands[:2]]


def _untap(q: Any, ids: list[str]) -> None:
    q.bf = [replace(p, tapped=False) if str(p.id) in ids else p for p in q.bf]
    q._src = None


# ---- moves --------------------------------------------------------------------------------------------------------------

def _payments(q: Any, cost: str, x: int = 0, legendary: bool = False) -> list:
    """A few distinct payments: as the payer likes, Gaea's Cradle first (its green floats), and without it."""
    cid = next((str(p.id) for p in q.bf if p.name == rog.CRADLE and not p.tapped), "")
    out = W.pays(q, cost, x=x, legendary=legendary, keeps=("", "{G}{G}", "{U}"))[:2]
    if cid:
        out += W.pays(q, cost, x=x, legendary=legendary, exclude=[cid], keeps=("",))[:1]
        out += W.pays(q, cost, x=x, legendary=legendary, prefer=[cid], keeps=("",))[:1]
    seen, kept = set(), []
    for p in out:
        k = (frozenset(p.used), tuple(sorted(p.left.items())))
        if k not in seen:
            seen.add(k)
            kept.append(p)
    return kept


def _mv(q: Any, name: str) -> int:
    return int(q.card(name).get("mana_value") or 0)


def wanted(q: Any) -> set:
    """Library cards a search may usefully take from here."""
    have = {p.name for p in q.bf} | set(q.hand)
    out = {n for n in PIECES + HELP if n not in have}
    if rog.VITALITY in have or rog.RITE in have:
        out -= {rog.RITE}
    return out & set(q.lib)


def _casts(q: Any) -> list[tuple[Move, Any]]:
    out = []
    for n in sorted(set(q.hand) | set(q.command)):
        c = q.card(n)
        types = set(c.get("types") or [])
        if "Land" in types or types & {"Instant", "Sorcery"} or n in rog.table()[1] or not W.castable_now(q, n):
            continue
        roles = W.roles(c)
        if n not in PIECES + HELP + (CLOUD, rog.THRASIOS, rog.ROGRAKH) and "Creature" not in types and "mana" not in roles:
            continue
        cost = W.cost_of(q, n)
        if "{X}" in cost or _mv(q, n) > 5:
            continue
        for p in _payments(q, cost, legendary="Legendary" in (c.get("supertypes") or [])):
            s = q.copy()
            s.paid(p)
            s.drop(n)
            s.spent(n)
            if not enter(s, n):
                continue
            backs = [""]
            if n == rog.WITNESS:
                useful = [g for g in sorted(s.gy) if g == rog.SNAP or g in rog.table()[1] or g in PIECES]
                backs = useful[:4] or [""]
            for g in backs:
                t = s.copy() if g else s
                if g:
                    t.gy, t.hand = t.gy - {g}, t.hand + (g,)
                out.append((Move("cast", n, cost=cost, picks=(g,) if g else (), pay=p), t))
    return out


def _tutors(q: Any) -> list[tuple[Move, Any]]:
    if q.hate.no_search or not q.lib:
        return []
    out, want = [], wanted(q)
    for n, t in rog.table()[1].items():
        if n not in q.hand or n == rog.GAMBLE:                  # Gamble's random discard is no part of a plan
            continue
        body = "Creature" in (q.card(n).get("types") or [])
        finds = [w for w in sorted(want | ({rog.FINALE, rog.CROP} & set(q.lib) if n == rog.SPELLSEEKER else set()))
                 if rog.tutor_finds(t, w, q.cat)]
        for w in finds:
            x = _mv(q, w) if t.x else 0
            if not W.castable_now(q, n, x) or q.hate.cage and t.kind == "battlefield" and "Creature" in (q.card(w).get("types") or []):
                continue
            for p in _payments(q, t.cost, x):
                s = q.copy()
                s.paid(p)
                s.drop(n)
                s.spent(n)
                gives = [""]
                if n == rog.CROP:
                    lands = sorted((l for l in s.bf if l.is_land and not l.is_creature and l.name != rog.CRADLE),
                                   key=lambda l: (not l.tapped, l.name in PIECES, l.name))
                    gives = [str(l.id) for l in lands[:2]]
                elif "discard" in t.extra:
                    cards = sorted((h for h in s.hand if h not in PIECES), key=lambda h: (h in rog.table()[1], h))
                    gives = cards[:1]
                for g in gives:
                    u = s.copy()
                    name = g
                    if n == rog.CROP:
                        name = next(l.name for l in u.bf if str(l.id) == g)
                        # what is sacrificed makes its mana first (fresh-07: an untapped Island was given up)
                        if any(k.key == g for k in u.sources()):
                            src = next(k for k in u.sources() if k.key == g)
                            if not src.cost.total:
                                continue
                        u.leave(g)
                        u.gy = u.gy | {name}
                    elif g:
                        u.drop(g)
                        u.gy = u.gy | {g}
                    if body and not enter(u, n):
                        continue
                    if not body and n != rog.GSZ:
                        u.gy = u.gy | {n}
                    u.lib, u.lib_size = u.lib - {w}, u.lib_size - 1
                    if t.kind == "hand":
                        u.hand = u.hand + (w,)
                    elif not enter(u, w):
                        continue
                    out.append((Move("tutor", n, cost=t.cost, x=x, picks=(w,), give=name, pay=p), u))
    return out


def _snaps(q: Any) -> list[tuple[Move, Any]]:
    """Snap on a creature of ours that comes back for free or for value, untapping the two lands worth most."""
    if rog.SNAP not in q.hand or not W.castable_now(q, rog.SNAP):
        return []
    out = []
    for c in (p for p in q.bf if p.name in (rog.ROGRAKH, rog.WITNESS, CLOUD) and not str(p.id).startswith("?")):
        for p in _payments(q, "{1}{U}"):
            s = q.copy()
            s.paid(p)
            s.drop(rog.SNAP)
            s.spent(rog.SNAP)
            s.gy = s.gy | {rog.SNAP}
            s.leave(str(c.id))
            if c.name == rog.ROGRAKH:
                s.command[c.name] = "{0}"
            s.hand = s.hand if c.name == rog.ROGRAKH else s.hand + (c.name,)
            lands = best_lands(s)
            _untap(s, lands)
            if lands:
                out.append((Move("snap", rog.SNAP, cost="{1}{U}", targets=(str(c.id), *lands), give=c.name, pay=p), s))
    return out


def _lands(q: Any) -> list[tuple[Move, Any]]:
    out = []
    for st, s in W._land_moves(q):
        _grant(s)
        out.append((Move(st.kind, st.name, pid=st.pid, picks=tuple(st.picks)), s))
    return out


def _floats(q: Any) -> list[tuple[Move, Any]]:
    """A land tapped for its mana before Crop Rotation gives it up."""
    if rog.CROP not in q.hand:
        return []
    out = []
    for s in q.sources():
        p = next((p for p in q.bf if str(p.id) == s.key), None)
        if p is None or not p.is_land or p.name == rog.CRADLE or s.cost.total or s.life or len(s.units) != 1:
            continue
        for c in sorted(s.colours)[:2]:
            t = q.copy()
            t.tap(s.key)
            t.pool[c] += 1
            out.append((Move("float", p.name, pid=s.entry, picks=(c,)), t))
    return out


def moves(q: Any) -> list[tuple[Move, Any]]:
    return _lands(q) + _casts(q) + _tutors(q) + _snaps(q) + _floats(q)


# ---- the search ---------------------------------------------------------------------------------------------------------

def missing(q: Any) -> int:
    """Pieces the nearest engine lacks on the battlefield."""
    bf, hand = {p.name for p in q.bf}, set(q.hand)
    basic = any("Basic" in ((p.card or {}).get("supertypes") or []) for p in q.bf)
    mana = min((not bf & {rog.VITALITY, rog.RITE}) + (not bf & {rog.SHANGCHI, rog.SAMUT}), (rog.EARTHCRAFT not in bf) + (not basic))
    girl = (rog.GIRL not in bf) + mana
    oboro = (rog.OBORO not in bf) + (rog.TALON not in bf | hand) + (rog.CRADLE not in bf)
    snap = (rog.WITNESS not in bf | hand) + (rog.SNAP not in hand | set(q.gy)) + (rog.CRADLE not in bf)
    return min(girl, oboro, snap)


def reachable(q: Any) -> bool:
    """A cheap necessary condition: no more pieces lacking than cards in hand can supply."""
    supply = sum(1 for n in q.hand if n in PIECES or n in rog.table()[1])
    return missing(q) <= supply + 1 and (supply > 0 or bool(q.hand))


def _mana(q: Any) -> int:
    best: dict = {}
    for s in q.sources():
        best[s.key] = max(best.get(s.key, 0), s.amount - s.cost.total)
    return sum(best.values()) + sum(q.pool.values())


def solve(pos: Any, b: Any, hint: tuple = (), max_nodes: int = MAX_NODES) -> tuple[list, str, int]:
    """(the moves that leave an engine running, the engine, positions expanded); no moves when none was found."""
    if pos.hate.unknown or not reachable(pos):
        return [], "", 0
    if hint:                                        # the plan of the last decision, while it still works
        q, done = pos, []
        for key in hint:
            got = next(((m, s) for m, s in moves(q) if m.key == key), None)
            if got is None:
                break
            done.append(got[0])
            q = got[1]
            line = live(q, b)
            if line:
                return done, line, len(done)
    heap: list = [(0.0, 0, Node(pos))]
    seen: set = set()
    nodes = pushed = 0
    while heap and nodes < max_nodes:
        _f, _i, n = heapq.heappop(heap)
        k = n.pos.key()
        if k in seen:
            continue
        seen.add(k)
        nodes += 1
        if n.moves:
            line = live(n.pos, b)
            if line:
                return n.moves, line, nodes
        if len(n.moves) >= MAX_STEPS:
            continue
        for m, q in moves(n.pos):
            if q.key() in seen:
                continue
            pushed += 1
            lack, mana = missing(q), _mana(q)
            heapq.heappush(heap, (3.0 * lack + 0.6 * len(n.moves) - 0.45 * min(mana, 12) - 0.3 * min(8, sum(p.is_creature for p in q.bf)),
                                  pushed, Node(q, n.moves + [m])))
    return [], "", nodes


# ---- the step the seat plays --------------------------------------------------------------------------------------------

def step(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """The next step of a set-up that ends in a running engine this turn (a rogthras.Step), or None."""
    pos = W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0)))
    _grant(pos)
    st = mem.setdefault("setup", {"n": 0, "hint": (), "none": set(), "bad": set()})
    k = pos.key()
    if st["n"] >= MAX_PLAYS or k in st["none"]:
        return None
    plan, line, nodes = solve(pos, b, st["hint"])
    while plan:
        m = plan[0]
        s = _as_step(b, m, pos)
        if s is not None and (m.key, k) not in st["bad"]:
            st["bad"].add((m.key, k))               # the same step from the same position again: the engine refused it
            st["n"] += 1
            st["hint"] = tuple(x.key for x in plan[1:])
            s.text += f" [set-up for {line}: " + "; ".join(x.label() for x in plan) + f"; {nodes} positions]"
            return s
        break
    st["none"].add(k)
    st["hint"] = ()
    return None


HASTE_NODES, HASTE_STEPS = 80, 4


def haste(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """With Squirrel Girl's engine running, the shortest way to Samut, Hazoret's Champion on the battlefield: her {R} from
    a rock, a land or a creature-mana grant in hand first, or a creature tutor for her; Earthcraft's green pays the rest
    (bench rp15: Samut and Mox Amber were in hand with 72 idle Squirrels, and the dig drew 28 more cards). A
    rogthras.Step, or None."""
    held = b.hand.keys() & {rog.SAMUT, rog.CHORD, rog.RHYTHM, rog.GSZ, rog.FINALE}
    if not held or not (rog.SAMUT in b.hand or rog.SAMUT in b.library):
        return None
    st = mem.setdefault("haste", {"plan": (), "none": set(), "n": 0})
    k = (frozenset(b.hand), b.land_drop, frozenset(b.bf))
    if k in st["none"] or st["n"] >= 8 * MAX_PLAYS:
        return None
    pos = W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0)))
    _grant(pos)
    pos.pool = Counter(pos.pool) + Counter({"G": rog.earth_mana(b)})

    def options(q):
        out = [(m, s) for m, s in _lands(q) + _casts(q) if m.name != "Chrome Mox"]       # its imprint is another layer's
        return out + [(m, s) for m, s in _tutors(q) if m.picks[:1] == (rog.SAMUT,)]
    layer, seen, plan, nodes = [Node(pos)], set(), [], 0
    for _depth in range(HASTE_STEPS):
        following = []
        for n in layer:
            if plan or nodes >= HASTE_NODES:
                break
            nodes += 1
            for m, q in options(n.pos):
                if any(p.name == rog.SAMUT for p in q.bf):
                    plan = n.moves + [m]
                    break
                key = (tuple(sorted(q.hand)), tuple(sorted(p.name for p in q.bf)))
                if key not in seen:
                    seen.add(key)
                    following.append(Node(q, n.moves + [m]))
        if plan:
            break
        layer = following
    step = _haste_step(b, plan[0], pos) if plan else None
    if step is None:
        st["none"].add(k)
        return None
    st["n"] += 1
    step.text += " [haste for the Squirrels: " + "; ".join(m.label() for m in plan) + "]"
    return step


def _haste_step(b: Any, m: Move, pos: Any) -> Any:
    """The move paid from what is really there; while its mana is not, one more {G} from Earthcraft."""
    if m.pay is None:
        return _as_step(b, m, pos)
    legend = "Legendary" in (pos.card(m.name).get("supertypes") or [])
    keep = {sid for sid, p in b.perms.items() if p.is_creature}
    pay = rog.pay(b, m.cost, x=m.x, legendary=legend, avoid=keep) or rog.pay(b, m.cost, x=m.x, legendary=legend)
    if pay is None:
        return rog.earth_step(b)
    c = b.castable(m.name)
    if c is None:
        return None
    return rog.Step("setup" if m.kind == "cast" else m.kind, c, pay, m.label(), names=[n for n in m.picks if n], x=m.x,
                    ability=m.give)


def _as_step(b: Any, m: Move, pos: Any) -> Any:
    pay = rog.Payment(list(m.pay.words), [e for e in m.pay.entries if e], Counter(m.pay.left), set(m.pay.used),
                      list(m.pay.colours)) if m.pay is not None else None
    if m.kind == "land":
        c = b.choice(m.name, "land")
    elif m.kind == "crack":
        c = next((c for c in b.choices if str(c.get("id")) == m.pid), None)
    elif m.kind == "float":
        c = {"id": "mana:" + m.pid.split(":")[0], "name": m.name}
        return rog.Step("float", c, rog.Payment([], [], Counter(), set(), [m.picks[0]]), f"{m.name} for {m.picks[0]} before it is given up")
    else:
        c = b.castable(m.name)
    if c is None:
        return None
    kind = "witness" if m.name == rog.WITNESS and m.picks else {"cast": "setup"}.get(m.kind, m.kind)
    return rog.Step(kind, c, pay, m.label(), targets=list(m.targets),
                    names=[n for n in m.picks if n], x=m.x, ability=m.give)
