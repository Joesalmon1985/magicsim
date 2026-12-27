"""RogThras's whole-turn set-up search: the land drop, casts, tutors and Snaps that leave one of the deck's engines
running this turn, found together instead of one step "towards" a line at a time (round 10: four seats held such a
turn and spent its first mana on a piece that did not start anything).

The state is the shared search position (win_search.Pos), paid by the shared payer. The goal is not this module's: a
position is good when the pilot's own ``rogthras.engines`` calls an engine ready on it, its next cycle can be paid,
and Thrasios (or a finisher in hand) is there to use the mana. The seat then replans after every step; once the engine
is live the ordinary executor plays the turn. Only the seat's own view is read, and no draw is assumed.
"""
from __future__ import annotations

import copy
import heapq
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Any

from . import resources as R
from . import rogthras as rog
from . import win_search as W
from . import work

CUB, KINNAN, CLOUD, HALFLING = "Badgermole Cub", "Kinnan, Bonder Prodigy", "Cloud of Faeries", "Delighted Halfling"
GRANT = "{T}: Add one mana of any color."
TOKEN = {"name": "Squirrel Token", "types": ["Creature"], "subtypes": ["Squirrel"], "power": 1, "toughness": 1,
         "rules": [], "mana_value": 0}
MAX_NODES = 750                 # positions expanded (a count, so replays repeat exactly)
MAX_STEPS = 9                   # actions before the engine runs
ARMY_NODES, ARMY_STEPS = 300, 14        # the second search, for the army that attacks this turn (``army``)
SURE_NODES = 250                # the search past an engine that only digs, for one that wins with the cards we hold (``sure``)
SURE_LOOKS = 12                 # how often a turn that search is asked anew while an engine digs: a long dig draws a new hand each time
MAX_PLAYS = 24                  # set-up steps a turn: a plan that keeps moving without arriving is dropped
PIECES = (rog.GIRL, rog.VITALITY, rog.RITE, rog.SHANGCHI, rog.SAMUT, rog.EARTHCRAFT, rog.OBORO, rog.TALON, rog.CRADLE,
          rog.WITNESS, rog.SNAP)
ARMY = (rog.GIRL, rog.SAMUT, rog.CRADLE, rog.OBORO, rog.WITNESS)       # what the army that attacks at once is made with
HELP = (CUB, KINNAN) + rog.REDUCERS         # not pieces: they raise what each creature or activation makes


@dataclass
class Move:
    kind: str                       # land crack cast tutor snap float girl oboro untap harmonize
    name: str
    pid: str = ""
    cost: str = ""
    x: int = 0
    picks: tuple = ()               # what a search takes, or Eternal Witness returns
    targets: tuple = ()             # ids: what Snap returns and untaps
    give: str = ""                  # the land Crop Rotation sacrifices, the card discarded
    pay: Any = None
    first: tuple = ()               # (permanent id, plan entry, colour): what floats before it, one step at a time
    copy: bool | None = None        # Springheart Nantuko's landfall for the land that enters: a copy, or an Insect

    @property
    def key(self) -> tuple:
        return (self.kind, self.name, self.x, self.picks[:1], self.give) + ((True,) if self.copy else ())

    def label(self) -> str:
        t = f"{self.kind} {self.name}" + (f" X={self.x}" if self.x else "")
        return t + (f" -> {self.picks[0]}" if self.picks else "") + (f" giving {self.give}" if self.give else "") + \
            (" and a copy" if self.copy else "")


class SetupPos(W.Pos):
    """The search position with two kinds of mana the shared one does not know: a creature Earthcraft taps to untap a
    basic (``earth:`` sources, one {G} each), and floating mana only creatures' abilities may use (``apool``)."""

    apool: Counter = Counter()
    storm = 0                       # spells of ours cast this turn
    paid_for: dict | None = None    # payments worked out in this search (``_pays``)
    army = False                    # the second search's position (``army``)
    host = ""                       # our creature that Springheart Nantuko enchants
    basics = False                  # every basic counts for Earthcraft, not the Forest alone (``crowd``: no engine asks for {G})

    @classmethod
    def of(cls, pos: Any, pool: Any = None, apool: Any = None) -> "SetupPos":
        q = cls.__new__(cls)
        q.__dict__.update(pos.__dict__)
        q.bf, q.command, q._src = list(pos.bf), dict(pos.command), None
        q.pool = Counter(pos.pool if pool is None else pool)
        q.apool = Counter(apool if apool is not None else getattr(pos, "apool", None) or {})
        return q

    def copy(self) -> "SetupPos":
        return SetupPos.of(self)

    def sources(self) -> list:
        if self._src is None:
            key = ("setup", self.basics, self._board())         # a payment from the pool, a card drawn: the board makes what it made
            if (known := self._seen.get(key)) is not None:
                self._src = known[0]
                return self._src
            ctx = _view(self)
            traits = self._seen.setdefault("setup traits", {})      # what each permanent says for the whole board, read once
            says = [traits.get(id(p)) or traits.setdefault(id(p), (p.is_creature, p.name == KINNAN, R._cub(tuple(R._rules(p))), R._lands_c(
                tuple(map(str, p.rules or ()))), p.name in R.HASTE_FOR_ABILITIES, p)) for p in self.bf]
            n, cubs = sum(s[0] for s in says), sum(s[2] for s in says)
            kinnan = any(s[1] for s in says)            # his extra mana triggers: Cursed Totem does not stop it
            haste = any(s[4] for s in says)
            few = any(s[3] for s in says)
            if not few:
                theirs = self._seen.get(at := ("setup lands", id(self.opps)))
                if theirs is None:
                    theirs = self._seen[at] = (any(R._lands_c(tuple(map(str, p.rules or ()))) for o in self.opps for p in o.battlefield), self.opps)
                few = theirs[0]
            # a permanent whose mana the others do not change is read once (``R._alone``); what a decision may spend does not depend on that
            made = self._seen.setdefault(("setup perm", kinnan, cubs, haste, few, self.hate.artifacts_off, self.hate.creatures_off), {})
            legends, got = None, []
            for p in self.bf:
                own = id(p)
                if p.name == "Mox Amber":
                    legends = legends or frozenset((getattr(q, "body", q.name), q.is_creature, str((q.card or {}).get("mana_cost")),
                                                    "Legendary" in ((q.card or {}).get("supertypes") or [])) for q in self.bf)
                    own = (own, legends)
                known = made.get(own)
                if known is None:
                    if p.tapped or not (p.rules or not p.is_token) or self.off(p) or p.is_creature and p.summoning_sick and not (haste or p.has("haste")):
                        known = made[own] = ((), p)     # ``p`` is held, so that no other object takes over its id
                    else:
                        known = R.perm_sources(ctx, p, creatures=n, kinnan=kinnan, ouphe=False, check_tap=False, cubs=cubs), p, True      # (Ouphe: ``off``)
                        if legends and p.name == "Mox Amber" or R._alone(p.name, tuple(R._rules(p))):
                            made[own] = known
                elif len(known) > 2:
                    work.spend(work.READ)
                got += known[0]
            got += [R.Source(id=self.ids[h], name=h, entry=self.ids[h], units=(frozenset(c),), group=self.ids[h], sac=True,
                             rank=(9,)) for h, c in R.HAND_GUIDES.items() if h in self.hand and h in self.ids]
            self._src = got + earth_sources(self, got)
            self._seen[key] = (self._src, self.bf[:], self.opps)        # held, so that no other object takes over an id of the key
        return self._src

    def paid(self, pay: Any) -> None:
        crew = _drums(self, set(pay.used))
        super().paid(pay)
        for p in crew:
            if p is not None:
                self.tap(str(p.id))

    def spent(self, name: str) -> None:
        super().spent(name)
        self.storm += 1

    def key(self) -> tuple:
        return super().key() + (tuple(sorted((k, v) for k, v in self.apool.items() if v)), self.host)


def _drums(q, used: Any) -> list:
    """The untapped creatures that Springleaf Drums among ``used`` tap for their cost (one each; fewer: not payable)."""
    n = sum(1 for p in q.bf if str(p.id) in used and any("tap an untapped creature" in str(r).lower() for r in p.rules or []))
    if not n:
        return []
    own = {s.key for s in q.sources()}
    free = sorted((p for p in q.bf if p.is_creature and not p.tapped and str(p.id) not in used),
                  key=lambda p: (str(p.id) in own, p.name))
    return free[:n] if len(free) >= n else [None]


def _view(q: Any) -> Any:
    """What the shared mana reader asks of a context."""
    return SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=q.bf, name=q.name), opponents=q.opps),
                           catalogue=q.cat, cedh=None)


def earth_basic(q: Any) -> Any:
    """The basic land Earthcraft untaps for {G}."""
    if not any(p.name == rog.EARTHCRAFT for p in q.bf):
        return None
    return next((p for p in q.bf if p.is_land and "Basic" in ((p.card or {}).get("supertypes") or [])
                 and any("{G}" in str(r) for r in p.rules or [])), None)


def earth_colours(q: Any) -> frozenset:
    """What the basics Earthcraft untaps make."""
    if earth_basic(q) is not None and not getattr(q, "basics", False):
        return frozenset("G")
    if not getattr(q, "basics", False) or not any(p.name == rog.EARTHCRAFT for p in q.bf):
        return frozenset()
    return frozenset(m for p in q.bf if p.is_land and "Basic" in ((p.card or {}).get("supertypes") or [])
                     for r in p.rules or [] for m in re.findall(r"\{T\}: Add \{([WUBRG])\}", str(r)))


def earth_sources(q: Any, others: list) -> list:
    """An untapped creature that makes no mana itself, tapped for Earthcraft (no {T}: summoning sickness does not matter)."""
    makes = earth_colours(q)
    if not makes:
        return []
    own = {s.key for s in others}
    return [R.Source(id=str(p.id), name=p.name, entry=f"earth:{p.id}", units=(makes,), group=str(p.id),
                     creature=True, rank=(2,)) for p in q.bf if p.is_creature and not p.tapped and str(p.id) not in own]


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
                   taps=rog.taps_of([s for s in pos.sources() if not s.entry.startswith("earth:")]), perms={str(p.id): p for p in pos.bf}, land_drop=pos.land_drop,
                   haste_all=rog.SAMUT in names, ability_haste=bool(names & {rog.SHANGCHI, rog.SAMUT}), choices=[], filters=[], life=pos.life, host=getattr(pos, "host", ""),
                   locks={**(b.locks or {}), "noncreature_left": pos.hate.noncreature_left, "spells_left": pos.hate.spells_left,
                          "lavinia": None if (b.locks or {}).get("lavinia") is None else sum(p.is_land for p in pos.bf)})


def live(pos: Any, b: Any) -> str:
    """The engine that runs from this position with something to spend its mana on, or ''; "attack" when the creatures that
    can attack already kill every opponent past their blockers."""
    q = board_of(pos, b)
    if b.lives and sum(p.is_creature for p in pos.bf) > 3 and rog.already_lethal(q):
        return "attack"
    finale = rog.FINALE in q.hand and not rog.finale_ok(q)
    if not finale and pos.hate.creatures_off:
        return ""                                   # neither Thrasios's draws nor Squirrel Girl's army
    if not (finale or q.has(rog.THRASIOS) or rog.THRASIOS in q.command or rog.THRASIOS in q.hand
            or q.has(rog.GIRL) and rog.samut_ready(q)):
        return ""
    if not finale and not rog.finisher_in_library(q) and not (q.has(rog.GIRL) and rog.samut_ready(q)):
        return ""                                   # nothing left to win with
    for e in rog.engines(q):
        if e.id == rog.COPIES and pos.hate.creatures_off:
            continue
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
        q.bf = [replace(p, rules=list(p.rules or []) + [GRANT]) if p.is_creature and GRANT not in (p.rules or ()) and GRANT.lower() not in
                [str(r).lower() for r in p.rules or []] else p for p in q.bf]
        q._src = None


def enter(q: Any, name: str) -> bool:
    """A permanent of ours enters, with the enter effects the engines use."""
    if "Land" in (q.card(name).get("types") or []):
        W._enter_land(q, name)
        return True
    if name == CUB:                 # its land is ours to choose, once (``earthbend``: the one the prompt's answer takes)
        q.add(name, tapped=q.hate.enter_tapped)
    elif W._entered(q, name) is None:
        return False
    _effects(q, name)
    return True


def _effects(q: Any, name: str) -> None:
    """The enter effects of ``name``, the last permanent to enter (a copy of it too)."""
    if name == rog.GIRL:
        q.add("Squirrel Token", card=dict(TOKEN))
        q.bf[-1] = replace(q.bf[-1], is_creature=True, power=1, toughness=1, subtypes={"Squirrel"})
    if name == CUB:
        land = earthbend(q.bf)
        if land is not None:
            q.bf = [replace(p, is_creature=True, power=1, toughness=1, summoning_sick=False,
                            keywords=set(p.keywords) | {"haste"}) if p is land else p for p in q.bf]
    if name == CLOUD:
        q.last_untapped = best_lands(q)
        _untap(q, q.last_untapped)
    _grant(q)
    q._src = None


def returns(q: Any, name: str) -> list[tuple[str, Any]]:
    """(card taken, position) after ``name`` entered: Eternal Witness's return, Spellseeker's search, else the position as it is."""
    if name == rog.SPELLSEEKER and not q.hate.no_search:
        t, out = rog.table()[1][name], []
        for g in (g for g in (rog.SNAP, rog.CROP) if g in q.lib and rog.tutor_finds(t, g, q.cat)):
            u = q.copy()
            u.lib, u.lib_size, u.hand = u.lib - {g}, u.lib_size - 1, u.hand + (g,)
            out.append((g, u))
        return out or [("", q)]
    backs = [g for g in sorted(q.gy) if g == rog.SNAP or g in rog.table()[1] or g in PIECES or g == rog.CHATTERSTORM and at_once(q)
             ][:4] if name == rog.WITNESS else []
    out = []
    for g in backs:
        t = q.copy()
        t.gy, t.hand = t.gy - {g}, t.hand + (g,)
        out.append((g, t))
    return out or [("", q)]


def best_lands(q: Any) -> list[str]:
    """The two tapped lands worth most untapped."""
    n, cubs = sum(p.is_creature for p in q.bf), sum(p.name == CUB for p in q.bf)

    def worth(p):
        text = " ".join(str(r) for r in p.rules or []).lower()
        blue = "{u}" in text or "any color" in text
        made = n if p.name == rog.CRADLE else 2 if "{c}{c}" in text else 1.5 if blue else 1 if "add" in text and "search" not in text else 0
        return made + cubs * (made > 0 and bool(p.is_creature))
    lands = sorted((p for p in q.bf if p.is_land and p.tapped and worth(p) > 0), key=lambda p: (-worth(p), p.name))
    return [str(p.id) for p in lands[:2]]


def _untap(q: Any, ids: list[str]) -> None:
    q.bf = [replace(p, tapped=False) if str(p.id) in ids else p for p in q.bf]
    q._src = None


# ---- moves --------------------------------------------------------------------------------------------------------------

def _pays(q: Any, cost: str, **kw: Any) -> list:
    """``win_search.pays``, each question answered once a search (``paid_for``, shared by the search's positions): most positions
    differ only in what is in hand."""
    memo = getattr(q, "paid_for", None)
    memo = {} if memo is None else memo
    k = (cost, tuple(sorted((a, tuple(v) if isinstance(v, (list, set)) else v) for a, v in kw.items())), q.life,
         tuple((s.entry, s.units, s.life, s.extra) for s in q.sources()), tuple(sorted(q.pool.items())))
    if k not in memo:
        memo[k] = [p for p in W.pays(q, cost, **kw) if None not in _drums(q, set(p.used))]
        drum = [str(p.id) for p in q.bf if p.name == "Springleaf Drum"] if not memo[k] else []
        if drum:
            memo[k] = W.pays(q, cost, **{**kw, "exclude": list(kw.get("exclude") or []) + drum})
    return memo[k]


def _followed(q: Any, cost: str, x: int, p: Any, **kw: Any) -> Any:
    """``p`` as the bridge carries it out: it taps one entry at a time and stops once the cost is paid. What makes only colourless
    mana goes first, or Gaea's Cradle pays {1}{G}{G} alone and Sol Ring behind it is never tapped (tr-tryrog-17 fresh-09: a {G} short
    three moves later). A tap that is still not reached is no part of the payment. The payer's own ``order`` reaches them all."""
    if p.order or len(p.taps) < 2 or len(p.taps) != len(p.entries) or any(s.cost.total for s, _c in p.taps):
        return p
    colours, items = list(p.colours), []
    for (src, c), entry in zip(p.taps, p.entries):
        items.append(((src, c), entry, [colours.pop(0)] if src.prompt and colours else []))
    if colours:
        return p
    items.sort(key=lambda it: bool(it[0][0].colours - {"C"}))
    p = replace(p, taps=[t for t, _e, _c in items], entries=[e for _t, e, _c in items], colours=[c for _t, _e, cs in items for c in cs])
    last = p.taps[-1][0].key
    others = [s for s in q.sources() if s.key in p.used and s.key != last]
    less = R.pay(cost, others, q.pool, x=x, life=q.life, floor=W.LIFE_FLOOR, **kw)
    return _followed(q, cost, x, less, **kw) if less is not None and less.explicit else p


def _ability_only(q: Any) -> list[str]:
    """Sources that make more for creatures' abilities than for a spell (Shang-Chi with creature mana: two or one)."""
    return sorted({s.key for s in q.sources() if s.spend == "creature_ability"})


def _payments(q: Any, cost: str, x: int = 0, legendary: bool = False, maker: bool = False) -> list:
    """A few distinct payments: as the payer likes, Gaea's Cradle first (its green floats), and without it."""
    cid = next((str(p.id) for p in q.bf if p.name == rog.CRADLE and not p.tapped), "")
    if getattr(q, "army", False):                      # Gaea's Cradle waits for more creatures, and Samut's {R} is kept while she is to come
        red = () if any(p.name == rog.SAMUT for p in q.bf) else ("{R}",)
        out = _pays(q, cost, x=x, legendary=legendary, exclude=[cid] if cid else [], keeps=red + ("",))
        out += _pays(q, cost, x=x, legendary=legendary, keeps=red + ("",)) if cid else []
    else:
        out = _pays(q, cost, x=x, legendary=legendary, keeps=("", "{G}{G}", "{U}"))[:2]
    if cid and not getattr(q, "army", False):
        out += _pays(q, cost, x=x, legendary=legendary, exclude=[cid], keeps=("",))[:1]
        out += _pays(q, cost, x=x, legendary=legendary, prefer=[cid], keeps=("",))[:1]
    crew = _ability_only(q) if rog.GIRL in q.hand or any(p.name == rog.GIRL for p in q.bf) else []
    if crew:                        # that mana waits for Squirrel Girl's ability (tr-r13 ia-fresh-06 row 149)
        out += _pays(q, cost, x=x, legendary=legendary, exclude=crew, keeps=("",))[:1]
    if maker:                       # Kinnan doubles what is no land: the lands pay for him
        out = _pays(q, cost, x=x, legendary=legendary, keeps=("",), maker=True, exclude=[cid] if cid else [])[:2] + out
    seen, kept = set(), []
    for p in out:
        p = _followed(q, cost, x, p, legendary=legendary)
        k = (frozenset(p.used), tuple(sorted(p.left.items())))
        if k not in seen:
            seen.add(k)
            kept.append(p)
    return kept


def _ability_pays(q: Any, cost: str, by: str = "") -> list[tuple[Any, Any]]:
    """(payment, position after it) for a creature's ability: mana only such abilities may use goes first, and what is left
    of it stays theirs. ``by``: the creature, which is not tapped for its own ability (the bridge cannot)."""
    self_ = [str(p.id) for p in q.bf if p.name == by]
    cid = next((str(p.id) for p in q.bf if p.name == rog.CRADLE and not p.tapped), "")
    own = [s.key for s in q.sources() if s.spend == "creature_ability"]
    out, seen = [], set()
    for off in ([cid], []) if cid else ([],):
        p = R.pay(cost, q.sources(), q.pool + q.apool, exclude=off + self_, ability=True, creature_ability=True, prefer=own,
                  life=q.life, floor=W.LIFE_FLOOR)
        if p is None or not p.explicit or None in _drums(q, set(p.used)):
            continue
        k = (frozenset(p.used), tuple(sorted(p.left.items())))
        if k in seen:
            continue
        seen.add(k)
        made = sum(len(s.units) for s, _c in p.taps if s.spend == "creature_ability") + sum(q.apool.values())
        s = q.copy()
        s.paid(p)
        kept: Counter = Counter()
        for c, n in sorted(s.pool.items()):             # the most it can be: no spell may count on it
            kept[c] = min(n, made)
            made -= kept[c]
        s.apool, s.pool = +kept, s.pool - kept
        out.append((p, s))
    return out


def _float_first(q: Any, pid: str) -> tuple | None:
    """(permanent, plan entry, colour) of an untapped land's mana, or None when it makes none for free."""
    got = [s for s in q.sources() if s.key == pid and not s.cost.total and not s.life and s.units and not s.spend]
    if not got:
        return None
    s = max(got, key=lambda s: (s.amount, "G" in s.colours, s.entry))
    return pid, s.entry, "G" if "G" in s.colours else sorted(s.colours)[0]


def _floats_of(q: Any, p: Any) -> list[tuple]:
    """``_float_first`` in every colour the land may be tapped for (an earthbent Volcanic Island: {U}{G} or {R}{G})."""
    if p.name == rog.CRADLE:
        f = _float_first(q, str(p.id))
        return [f] if f is not None else []
    got = [s for s in q.sources() if s.key == str(p.id) and not s.cost.total and not s.life and s.units and not s.spend]
    most = max((s.amount for s in got), default=0)
    return sorted({(str(p.id), s.entry, c) for s in got if s.amount == most for c in s.units[0]}, key=lambda f: ("GURWBC".index(f[2]), f[1]))[:3]


def _floated(q: Any, first: tuple) -> Any:
    t = q.copy()
    src = next(s for s in q.sources() if s.key == first[0] and s.entry == first[1])
    t.tap(first[0])
    for u in src.units:                 # an additional {G} stays green whatever the first one is
        t.pool[first[2] if first[2] in u else sorted(u)[0]] += 1
    return t


def _mv(q: Any, name: str) -> int:
    return int(q.card(name).get("mana_value") or 0)


def wanted(q: Any) -> set:
    """Library cards a search may usefully take from here."""
    have = {p.name for p in q.bf} | set(q.hand)
    out = {n for n in (ARMY if getattr(q, "army", False) else PIECES + HELP) if n not in have}
    if rog.VITALITY in have or rog.RITE in have:
        out -= {rog.RITE}
    if rog.CROP in q.hand and (rog.THRASIOS in q.command or rog.SNAP in q.hand):
        out |= set(sorted(BLUE_NOW & set(q.lib))[:1])           # the outlet's or Snap's blue, untapped (fresh-09: Command Tower)
    if not getattr(q, "army", False) and not (rog.SNAP in have and rog.CROP in have):
        out |= {rog.SPELLSEEKER} - have                         # put onto the battlefield, she finds Snap, which returns her
    if q.land_drop and rog.CRADLE in {p.name for p in q.bf} and not q.hate.no_search:
        out |= {n for n in UNTAPS if "Land" in (q.card(n).get("types") or [])} - have           # a land that untaps Gaea's Cradle
    if getattr(q, "basics", False) and "Forest" not in have:
        out |= {"Forest"}
    if getattr(q, "host", ""):
        out |= {CLOUD} - have                                   # it untaps two lands that Badgermole Cub's copies made worth more
    return out & set(q.lib)


DRAKE, MOCKINGBIRD = "Gilded Drake", "Mockingbird"
BLUE_NOW = {"City of Brass", "Command Tower"}
COPIED = (KINNAN, CUB, rog.GIRL, rog.VITALITY, rog.SHANGCHI, rog.SAMUT, rog.OBORO, CLOUD, rog.WITNESS) + rog.REDUCERS


def _theirs(q: Any) -> list:
    return [p for o in q.opps for p in o.battlefield if p.is_creature]


def _wanted_bodies(q: Any, perms: list) -> list:
    """The creatures among ``perms`` that are pieces or raise our mana, one of each name, no legend we control already."""
    legends = {p.name for p in q.bf if "Legendary" in ((p.card or {}).get("supertypes") or [])}
    seen, out = set(), []
    for p in sorted(perms, key=lambda p: (COPIED.index(p.name) if p.name in COPIED else 99, p.name, str(p.id))):
        if p.name in COPIED and p.name not in legends and p.name not in seen:
            seen.add(p.name)
            out.append(p)
    return out


def _exchanges(q: Any, cost: str) -> list[tuple[Move, Any]]:
    """Gilded Drake for a creature of an opponent that is a piece of ours or raises our mana (tr-r11e fresh-09: Kinnan, and Sol Ring
    made three); any other creature is a body for a body."""
    safe = [p for p in _theirs(q) if not {"hexproof", "shroud"} & set(p.keywords) and not any(
        str(k).startswith(("ward", "protection")) for k in p.keywords)]
    out = []
    for t in _wanted_bodies(q, safe)[:2] or sorted(safe, key=lambda p: (-int(p.power or 0), p.name, str(p.id)))[:1]:
        for p in _payments(q, cost, maker=t.name == KINNAN):
            s = _after(q, p)
            s.drop(DRAKE)
            s.spent(DRAKE)
            s.opps = tuple(_without(o, t) for o in s.opps)
            s.bf = s.bf + [replace(t, tapped=t.tapped, summoning_sick=True)]
            _grant(s)
            s._src = None
            out.append((Move("cast", DRAKE, cost=cost, picks=(t.name,), targets=(str(t.id),), pay=p), s))
    return out


def _without(o: Any, t: Any) -> Any:
    if not any(p is t for p in o.battlefield):
        return o
    n = copy.copy(o)
    n.battlefield = [p for p in o.battlefield if p is not t]
    return n


def _clones(q: Any, name: str) -> list[tuple[Move, Any]]:
    """A clone as one of the creatures worth copying on any battlefield; Mockingbird's X is what the copy asks, or 0 for a 1/1 body."""
    out: list = []
    ways = [(t, max(0, int((t.card or {}).get("mana_value") or 0) - 1) if name == MOCKINGBIRD else 0)
            for t in _wanted_bodies(q, [p for p in list(q.bf) + _theirs(q) if p.card])[:4 if getattr(q, "host", "") else 3]]
    for t, x in ways + ([(None, 0)] if name == MOCKINGBIRD else []):
        for p in _payments(q, W.cost_of(q, name), x, maker=t is not None and t.name == KINNAN):
            s = _after(q, p)
            s.drop(name)
            s.spent(name)
            if t is None:
                s.add(name)
                _grant(s)
                backs = [("", s)]
            else:
                s.add(t.name, card=dict(t.card), tapped=s.hate.enter_tapped)
                _effects(s, t.name)
                backs = returns(s, t.name)
            for g, v in backs:
                out.append((Move("cast", name, cost=W.cost_of(q, name), x=x, picks=((t.name, g) if g else (t.name,)) if t is not None else (),
                                 targets=(str(t.id),) if t is not None else (), pay=p), v))
    return out + _clone_searches(q, name)


def _searcher(q: Any) -> Any:
    """A Formidable Speaker on any battlefield: a copy of it searches as it enters. (Goldfish games are planned as they were.)"""
    return None if getattr(q, "goldfish", False) else next((p for p in list(q.bf) + _theirs(q) if p.name == rog.SPEAKER and p.card), None)


def _clone_searches(q: Any, name: str) -> list[tuple[Move, Any]]:
    """The clone as Formidable Speaker, for the card a discard then finds. (F-274, tr-r22 ia-seen-13 row 162: Squirrel Girl and Phantasmal
    Image in hand, the Speaker and mana for all of it in play, and Samut, Hazoret's Champion in the library; Chord of Calling was too dear
    under Lavinia.)"""
    t = _searcher(q)
    give = given(q, [h for h in q.hand if h != name], True)
    if t is None or not give or q.hate.no_search or not q.lib:
        return []
    x = max(0, int(t.card.get("mana_value") or 0) - 1) if name == MOCKINGBIRD else 0
    finds, out = [w for w in sorted(wanted(q)) if rog.tutor_finds(rog.table()[1][rog.SPEAKER], w, q.cat)], []
    for p in _payments(q, W.cost_of(q, name), x) if finds else []:
        s = _after(q, p)
        s.drop(name)
        s.spent(name)
        s.add(t.name, card=dict(t.card), tapped=s.hate.enter_tapped)
        _effects(s, t.name)
        s.drop(give)
        s.gy = s.gy | {give}
        for w in finds:
            u = s.copy()
            u.lib, u.lib_size, u.hand = u.lib - {w}, u.lib_size - 1, u.hand + (w,)
            out.append((Move("cast", name, cost=W.cost_of(q, name), x=x, picks=(t.name, w), targets=(str(t.id),), give=give, pay=p), u))
    return out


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
        if n in rog.COPIERS:
            out += _clones(q, n)
            continue
        if n == DRAKE:                          # a creature of theirs for it, or it is sacrificed
            out += _exchanges(q, cost)
            continue
        if "{X}" in cost or _mv(q, n) > 5:
            continue
        for p in _payments(q, cost, legendary="Legendary" in (c.get("supertypes") or []), maker=n == KINNAN):
            s = q.copy()
            s.paid(p)
            s.drop(n)
            s.spent(n)
            if not enter(s, n):
                continue
            up = tuple(s.last_untapped) if n == CLOUD else ()
            for g, t in returns(s, n):
                out.append((Move("cast", n, cost=cost, picks=(g,) if g else (), targets=up, pay=p), t))
    return out


def _spared(q: Any, h: str) -> tuple:
    """What a discard takes last: what raises our mana or makes bodies. A goldfish game gives up what answers opponents first (F-037:
    tr-r17 gf-fresh-01 row 33, Formidable Speaker took Biomancer's Familiar for its cost with Swan Song in hand); against opponents that play, an
    answer goes last (F-191: tr-r21 ia-fresh-13 row 70, Force of Negation given up with Phantasmal Image in hand)."""
    from .goldfish import interaction_cards
    alone = getattr(q, "goldfish", False)
    answers = h in interaction_cards() and (alone or "Land" not in (q.card(h).get("types") or []))      # a land that answers has a rule of its own (F-103)
    if not alone and h == _last_land(q):
        return True, True, True
    return h in HELP or h in (CLOUD, rog.CHATTERSTORM) or answers and not alone, answers != alone, False


FEW_LANDS = 3                    # below it in play, moxen and rocks that stay counted too, the only land of the hand is the next turn's mana


def _last_land(q: Any) -> str:
    """The only land in hand while we control few: no answer in the hand is paid for without it, so it goes last of all
    (F-355, tr-r23 ia-seen-02 row 41: Shifting Woodland went beside Commandeer and Force of Negation, and no land came for two turns)."""
    def land(c: Any) -> bool:
        return "Land" in ((c or {}).get("types") or [])

    def stays(p: Any) -> bool:
        return not p.is_creature and any(str(r).startswith("{T}: Add") for r in p.rules or (q.card(p.name) or {}).get("rules") or ())
    held = [h for h in getattr(q, "hand", ()) if land(q.card(h))]
    return held[0] if len(held) == 1 and sum(1 for p in getattr(q, "bf", ()) if p.is_land or stays(p)) < FEW_LANDS else ""


def given(q: Any, names: Any, searches: bool) -> str:
    """The card a discard of ours takes, "" when every one is a piece. ``searches``: a Formidable Speaker is there to be copied, and a copier is a
    tutor too (by the names alone Flesh Duplicate went before a land that answers nothing, Gemstone Caverns)."""
    return min((h for h in names if h not in PIECES), key=lambda h: (h in rog.table()[1] or searches and h in rog.COPIERS, *_spared(q, h), h), default="")


def _tutors(q: Any) -> list[tuple[Move, Any]]:
    if q.hate.no_search or not q.lib:
        return []
    out, want = [], wanted(q)
    tutors = set(rog.table()[1]) - {rog.GAMBLE}                 # a search that finds the next search
    for n, t in rog.table()[1].items():
        if n not in q.hand or n == rog.GAMBLE:                  # Gamble's random discard is no part of a plan
            continue
        evoked = t.extra == "evoke"                             # it is sacrificed as it enters
        body = "Creature" in (q.card(n).get("types") or []) and not evoked
        finds = [w for w in sorted(want | (tutors & set(q.lib) if n == rog.SPELLSEEKER else set()))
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
                    gives = [c for c in [given(q, s.hand, not getattr(q, "goldfish", False) and n == rog.SPEAKER)] if c]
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
                    for g2, v in returns(u, w) if t.kind != "hand" else [("", u)]:
                        out.append((Move("tutor", n, cost=t.cost, x=x, picks=(w, g2) if g2 else (w,), give=name, pay=p), v))
    return out


ENTER_TUTORS = (rog.SPELLSEEKER, rog.SPEAKER, rog.PIA)         # creatures whose enter trigger searches: worth casting again
TOWN = "This Town Ain't Big Enough"


def _towns(q: Any) -> list[tuple[Move, Any]]:
    """This Town Ain't Big Enough at two permanents of ours ({1}{U} then) that are worth casting again."""
    if TOWN not in q.hand or not W.castable_now(q, TOWN):
        return []
    mine = sorted((p for p in q.bf if p.name in (rog.WITNESS, CLOUD, rog.MYCOSPAWN) + ENTER_TUTORS), key=lambda p: p.name)
    out = []
    for i, a in enumerate(mine):
        for c in mine[i + 1:] or ([None] if len(mine) == 1 else []):
            back = [x for x in (a, c) if x is not None]
            for p in _payments(q, "{1}{U}")[:2]:
                s = _after(q, p)
                s.drop(TOWN)
                s.spent(TOWN)
                s.gy = s.gy | {TOWN}
                for x in back:
                    s.leave(str(x.id))
                    s.hand = s.hand + (x.name,)
                out.append((Move("town", TOWN, cost="{1}{U}", targets=tuple(str(x.id) for x in back),
                                 give=" and ".join(x.name for x in back), pay=p), s))
    return out


def at_once(q: Any) -> bool:
    """A creature that enters taps for mana the same turn: a grant of the ability, and haste for it."""
    names = {p.name for p in q.bf}
    return bool(names & {rog.VITALITY, rog.RITE} and names & {rog.SHANGCHI, rog.SAMUT})


def _storm(q: Any) -> list[tuple[Move, Any]]:
    """Chatterstorm: a Squirrel, and one more for each spell cast before it this turn. Without The Unbeatable Squirrel Girl where each
    Squirrel taps for mana as it enters (F-037)."""
    n = rog.CHATTERSTORM
    if n not in q.hand or not W.castable_now(q, n) or q.storm < 1 or not (any(p.name == rog.GIRL for p in q.bf) or at_once(q)):
        return []
    out = []
    for p in _payments(q, "{1}{G}")[:2]:
        s = _after(q, p)
        s.drop(n)
        k = 1 + s.storm
        s.spent(n)
        s.gy = s.gy | {n}
        s.bf += [enter_token(s) for _ in range(k)]
        _grant(s)
        s._src = None
        out.append((Move("chatter", n, cost="{1}{G}", pay=p), s))
    return out


def _snaps(q: Any) -> list[tuple[Move, Any]]:
    """Snap on a creature of ours that comes back for free or for value, untapping the two lands worth most."""
    if rog.SNAP not in q.hand or not W.castable_now(q, rog.SNAP):
        return []
    out = []
    for c in (p for p in q.bf if p.name in (rog.ROGRAKH, rog.WITNESS, CLOUD) or p.name in ENTER_TUTORS):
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
    for st, s in W._land_moves(q) + _basic_fetched(q):
        _grant(s)
        out.append((Move(st.kind, st.name, pid=st.pid, picks=tuple(st.picks)), s))
    return out


def _basic_fetched(q: Any) -> list:
    """A fetch land for the basic that Earthcraft untaps, with Earthcraft in play or in hand and no such basic in play: the shared moves take the
    two lands with the most colours (tr-r22 ia-fresh-13 s0 row 164: Misty Rainforest, The Unbeatable Squirrel Girl and Spellseeker in hand)."""
    if getattr(q, "goldfish", False) or rog.EARTHCRAFT not in {p.name for p in q.bf} | set(q.hand) or "Forest" not in q.lib or q.hate.no_search or any(
            p.is_land and "Basic" in ((p.card or {}).get("supertypes") or []) and any("{G}" in str(r) for r in p.rules or []) for p in q.bf):
        return []
    out = []
    for p in q.bf:
        text = " ".join(str(r) for r in q.rules(p)).lower()
        m = R.FETCH_RE.search(text)
        if p.is_land and not p.tapped and m and "sacrifice" in text and "forest" in m.groups():
            s = q.copy()
            s.leave(str(p.id))
            s.life -= 1
            s.lib, s.lib_size = s.lib - {"Forest"}, s.lib_size - 1
            W._enter_land(s, "Forest")
            out.append((W.Step("crack", p.name, pid=str(p.id), picks=("Forest",), text="Search your library"), s))
    return out


def _floats(q: Any) -> list[tuple[Move, Any]]:
    """A land tapped for its mana before Crop Rotation gives it up; and Shang-Chi tapped for the additional {G} Badgermole Cub
    makes of it: only his own two are kept for creatures' abilities."""
    out = []
    for s in q.sources():
        if s.spend == "creature_ability" and s.plus and not s.cost.total and "G" in s.colours:
            t = q.copy()
            t.tap(s.key)
            t.pool["G"] += s.plus
            t.apool["G"] += len(s.units) - s.plus
            out.append((Move("float", s.name, pid=s.entry, picks=("G",)), t))
    if rog.CROP not in q.hand:
        return out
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


def _reduced(q: Any) -> bool:
    return any(p.name in rog.REDUCERS for p in q.bf)


SQUIRRELS = 130                 # an army this large needs no more


def _girl(q: Any) -> list[tuple[Move, Any]]:
    """Squirrel Girl's ability once, and as often as it can be paid: more creatures before Gaea's Cradle is tapped, and an
    army when creatures have haste."""
    if not any(p.name == rog.GIRL for p in q.bf) or q.hate.creatures_off:
        return []
    cost = "{G}{G}{G}" if _reduced(q) else "{1}{G}{G}{G}"

    def once(at):
        for p, s in _ability_pays(at, cost, rog.GIRL):
            n = sum(c.is_creature and rog.is_squirrel(c) for c in s.bf)
            if n > SQUIRRELS:
                continue
            one = enter_token(s)
            s.bf += [_named(one, f"{one.id}.{i}") for i in range(n)]
            _grant(s)
            s._src = None
            yield p, s
    names = {p.name for p in q.bf}
    fresh = earth_basic(q) is not None or bool(names & {rog.VITALITY, rog.RITE} and names & {rog.SHANGCHI, rog.SAMUT})
    out, first = [], ()
    got = list(once(q))
    if not got:                                 # her own mana floats first
        me = next(p for p in q.bf if p.name == rog.GIRL)
        f = _float_first(q, str(me.id)) if not me.tapped else None
        if f is not None:
            first, got = (f,), list(once(_floated(q, f)))
    for p, s in got:
        k, last = 1, s
        out.append((Move("girl", rog.GIRL, cost=cost, x=1, pay=p, first=first), s))
        while not fresh and names & {rog.SAMUT, rog.CRADLE}:    # (Squirrels that make mana at once are the engine: ``live`` counts those)
            nxt = next(once(last), None)
            if nxt is None:
                break
            k, last = k + 1, nxt[1]
        if k > 1:
            out.append((Move("girl", rog.GIRL, cost=cost, x=k, pay=p, first=first), last))
    return out


def _named(p: Any, pid: str) -> Any:
    """``replace(p, id=pid)``, for an army of them."""
    q = object.__new__(type(p))
    q.__dict__.update(p.__dict__, id=pid)
    return q


def enter_token(q: Any) -> Any:
    q.serial += 1
    p = W.build_perm({"id": f"~{q.serial}", "name": "Squirrel Token", "tapped": q.hate.enter_tapped, "rules": [],
                      "summoning_sick": True, "power": 1, "toughness": 1}, q.name, q.cat, [])
    p.card = dict(TOKEN)
    return replace(p, is_creature=True, power=1, toughness=1, subtypes={"Squirrel"})


def _yield(q: Any, p: Any) -> int:
    """Mana land ``p`` makes when it is tapped, tapped or not now."""
    return max((s.amount - s.cost.total for s in R.perm_sources(_view(q), p, check_tap=False) if not s.spend), default=0)


def _best_land(q: Any) -> Any:
    """The land worth untapping: Gaea's Cradle, or without it the one that makes most (Badgermole Cub's makes two)."""
    lands = [p for p in q.bf if p.is_land]
    return next((p for p in lands if p.name == rog.CRADLE), None) or max(lands, key=lambda p: (_yield(q, p), not p.tapped, p.name), default=None)


def _oboro(q: Any) -> list[tuple[Move, Any]]:
    """Oboro Breezecaller: a land returned to hand (its mana made first), Gaea's Cradle untapped (its mana made first)."""
    if q.hate.creatures_off or not any(p.name == rog.OBORO for p in q.bf):
        return []
    cradle = _best_land(q)
    if cradle is None or _yield(q, cradle) < 3:
        return []
    # the land that makes least; with the land drop free, one that can be played again untapped
    lands = sorted((p for p in q.bf if p.is_land and p is not cradle),
                   key=lambda p: (p.is_creature, not p.tapped and _yield(q, p) == 0, p.name in PIECES, _yield(q, p), p.name))
    return [m for back in lands[:2] for m in _untapping(q, "oboro", rog.OBORO, "{1}" if _reduced(q) else "{2}", cradle, back=back)]


# permanents that untap Gaea's Cradle once: cost, and whether they tap themselves
UNTAPS = {rog.CANDELABRA: "{1}", rog.MAGUS: "{1}", "Deserted Temple": "{1}", "Minamo, School at Water's Edge": "{U}",
          rog.SPEAKER: "{1}"}


def _untapping(q: Any, kind: str, name: str, cost: str, target: Any, back: Any = None, by: Any = None,
               before: tuple = ()) -> list[tuple[Move, Any]]:
    """An ability that untaps ``target``, with that land's mana floating first; ``back`` is returned to hand for it."""
    ways = _floats_of(q, target) if not target.tapped and target.name != rog.CRADLE else []
    if len(ways) > 1:
        return [m for f in ways for m in _untapping(_floated(q, f), kind, name, cost, target, back, by, (f,))]
    s, first = q, list(before)
    for land in (target, back):
        if land is not None and not land.tapped and not any(f[0] == str(land.id) for f in before):
            f = _float_first(s, str(land.id))
            if f is not None:
                first.append(f)
                s = _floated(s, f)
            elif land is target:
                return []                       # it is untapped and makes nothing: no use
    if by is not None:                          # its own {T} is a cost
        s = s.copy()
        s.tap(str(by.id))
    paid = _ability_pays(s, cost, name) if by is None or by.is_creature else \
        [(p, _after(s, p)) for p in _pays(s, cost, keeps=("",), ability=True, exclude=_ability_only(s)) or _pays(s, cost, keeps=("",), ability=True)]
    out = []
    for p, t in paid[:1]:
        if back is not None:
            t.leave(str(back.id))
            t.hand = t.hand + (back.name,)
        _untap(t, [str(target.id)])
        out.append((Move(kind, name, pid=str(by.id) if by is not None else "", cost=cost, x=0 if back is not None else 1,
                         targets=(str(target.id),) + ((str(back.id),) if back is not None else ()),
                         give=back.name if back is not None else "", pay=p, first=tuple(first)), t))
    return out


def _after(q: Any, p: Any) -> Any:
    s = q.copy()
    s.paid(p)
    return s


def _untaps(q: Any) -> list[tuple[Move, Any]]:
    cradle = _best_land(q)
    if cradle is None or _yield(q, cradle) < (3 if cradle.name == rog.CRADLE else 2):
        return []
    ready = bool({p.name for p in q.bf} & {rog.SHANGCHI, rog.SAMUT})
    out = []
    for p in q.bf:
        if p.name in UNTAPS and not p.tapped and not q.off(p) and not (p.is_creature and p.summoning_sick and not ready):
            out += _untapping(q, "untap", p.name, UNTAPS[p.name], cradle, by=p)
    return out


def _talon(q: Any) -> list[tuple[Move, Any]]:
    """Talon Gates of Madara's {4}: from hand onto the battlefield, the land drop not used."""
    if rog.TALON not in q.hand or q.land_drop:
        return []
    out = []
    for p in _pays(q, "{4}", keeps=("", "{U}"), ability=True)[:2]:
        s = _after(q, p)
        s.drop(rog.TALON)
        W._enter_land(s, rog.TALON)
        _grant(s)
        out.append((Move("talon", rog.TALON, cost="{4}", pay=p), s))
    return out


HARMONIZE = re.compile(r"^harmonize ((?:\{[^}]+\})+)", re.I)


def _harmonizes(q: Any) -> list[tuple[Move, Any]]:
    """Nature's Rhythm from the graveyard: one creature tapped takes its power off the generic part, and it is exiled."""
    if q.hate.no_search or not q.lib or q.hate.cage or q.hate.spells_left < 1 or q.hate.noncreature_left < 1:
        return []
    out = []
    for n in sorted(q.gy & set(rog.table()[1])):
        t = rog.table()[1][n]
        cost = next((m.group(1) for r in q.card(n).get("rules") or [] for m in (HARMONIZE.match(str(r)),) if m), "")
        if not cost or t.kind != "battlefield":
            continue
        for w in sorted(w for w in wanted(q) if rog.tutor_finds(t, w, q.cat)):
            x = _mv(q, w)
            if x + _mv(q, n) > q.hate.mv_cap:
                continue
            own = {s.key for s in q.sources()}
            crew = sorted((p for p in q.bf if p.is_creature and not p.tapped and int(p.power or 0) > 0),
                          key=lambda p: (str(p.id) in own, -min(x, int(p.power or 0)), p.name))
            for c in crew[:1] + sorted(crew[1:], key=lambda p: (-min(x, int(p.power or 0)), p.name))[:1] or [None]:
                s = q.copy()
                if c is not None:
                    s.tap(str(c.id))
                for p in _pays(s, cost, x=x - min(x, int(c.power or 0)) if c is not None else x, keeps=("",))[:1]:
                    u = _after(s, p)
                    u.spent(n)
                    u.gy = u.gy - {n}
                    u.lib, u.lib_size = u.lib - {w}, u.lib_size - 1
                    if not enter(u, w):
                        continue
                    for g, v in returns(u, w):
                        out.append((Move("harmonize", n, cost=cost, x=x, picks=(w, g) if g else (w,),
                                         targets=(str(c.id),) if c is not None else (), pay=p), v))
    return out


def _entering(q: Any) -> list[tuple[Move, Any]]:
    """The land drop, a fetch land, Talon Gates' own ability; with Springheart Nantuko, its landfall for each. The {1}{G} of a copy
    floats before the land enters, so it is still in the pool when the trigger asks."""
    if not any(p.name == rog.NANTUKO for p in q.bf):
        return _lands(q) + _talon(q)
    out = []
    for m, s in _lands(q) + _talon(q):
        s.add("Insect Token", card=dict(TOKEN, name="Insect Token", subtypes=["Insect"]), tapped=q.hate.enter_tapped)
        s.bf[-1] = replace(s.bf[-1], is_creature=True, power=1, toughness=1, subtypes={"Insect"})
        _grant(s)
        s._src = None
        out.append((replace(m, copy=False), s))
    host = next((p for p in q.bf if str(p.id) == q.host), None)
    if host is None or host.name != CUB:
        return out
    plain = [str(p.id) for p in q.bf if p.is_land and not p.is_creature]
    seen = set()
    for p in _pays(q, "{1}{G}", keeps=("",), exclude=plain)[:1] + _pays(q, "{1}{G}", keeps=("", "{U}"))[:2]:
        if frozenset(p.used) in seen or any(s.cost.total or s.spend or s.life for s, _c in p.taps):
            continue
        seen.add(frozenset(p.used))
        t, first = q, []
        for src, _c in p.taps:
            first.append((src.key, src.entry, "G" if "G" in src.colours else sorted(src.colours)[0]))
            t = _floated(t, first[-1])
        for m, s in _lands(t) + _talon(t):
            paid = R.pay("{1}{G}", [], s.pool)
            if paid is None:
                continue
            s.pool = Counter(paid.left)
            s.add(CUB, card=dict(host.card or q.card(CUB)), tapped=q.hate.enter_tapped)
            _effects(s, CUB)
            out.append((replace(m, first=tuple(first) + m.first, copy=True), s))
    return out


def landfall(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """Nothing else is planned: a land that enters now with {1}{G} for a copy of the Badgermole Cub (a rogthras.Step), or None. The
    land the hand needs first, then the one that leaves most mana."""
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host, pos.paid_for = b.storm, b.host, {}
    _grant(pos)
    if pos.hate.unknown:
        return None
    got = rog.land_choice(b)
    want = str(got[0].get("name")) if got is not None else ""
    ms = [(m, s) for m, s in _entering(pos) if m.copy]
    tried = mem.setdefault("landfalls", set())
    for m, _s in sorted(ms, key=lambda e: (e[0].name != want, -_mana(e[1]), len(e[0].first), e[0].name, e[0].first)):
        step = _as_step(b, m, pos)
        if step is not None and (m.key, pos.key()) not in tried:
            tried.add((m.key, pos.key()))
            step.text += " [landfall]"
            return step
    return None


def _bestow(q: Any) -> list[tuple[Move, Any]]:
    """Springheart Nantuko as an Aura on our Badgermole Cub: from then on a land that enters copies it."""
    cub = next((p for p in q.bf if p.name == CUB and p.is_creature), None)
    if cub is None or rog.NANTUKO not in q.hand or q.hate.spells_left < 1 or q.hate.noncreature_left < 1:
        return []
    out = []
    for p in _payments(q, "{1}{G}"):
        s = _after(q, p)
        s.drop(rog.NANTUKO)
        s.spent(rog.NANTUKO)
        s.add(rog.NANTUKO)
        s.bf[-1] = replace(s.bf[-1], is_creature=False)
        s.host, s._src = str(cub.id), None
        out.append((Move("bestow", rog.NANTUKO, cost="{1}{G}", targets=(str(cub.id),), pay=p), s))
    return out


def moves(q: Any) -> list[tuple[Move, Any]]:
    return _entering(q) + _bestow(q) + _casts(q) + _tutors(q) + _snaps(q) + _floats(q) + _girl(q) + _oboro(q) + _untaps(q) + _harmonizes(q) + \
        _towns(q) + _storm(q)


# ---- the search ---------------------------------------------------------------------------------------------------------

def missing(q: Any) -> int:
    """Pieces the nearest engine lacks on the battlefield."""
    bf, hand = {p.name for p in q.bf}, set(q.hand)
    basic = any("Basic" in ((p.card or {}).get("supertypes") or []) for p in q.bf)
    mana = min((not bf & {rog.VITALITY, rog.RITE}) + (not bf & {rog.SHANGCHI, rog.SAMUT}), (rog.EARTHCRAFT not in bf) + (not basic))
    girl = (rog.GIRL not in bf) + mana
    oboro = (rog.OBORO not in bf) + (rog.TALON not in bf | hand) + (rog.CRADLE not in bf)
    snap = (rog.WITNESS not in bf | hand) + (rog.SNAP not in hand | set(q.gy)) + (rog.CRADLE not in bf)
    army = (rog.GIRL not in bf) + (rog.SAMUT not in bf) + (rog.CRADLE not in bf) + (not bf & ({rog.OBORO} | set(UNTAPS)))
    if getattr(q, "host", ""):
        return min(girl, oboro, snap, army, (rog.OBORO not in bf) + (rog.TALON not in bf | hand))
    return min(girl, oboro, snap, army)


def reachable(q: Any) -> bool:
    """A cheap necessary condition: no more pieces lacking than cards in hand can supply."""
    supply = sum(1 for n in set(q.hand) | (q.gy & {rog.RHYTHM}) if n in PIECES or n in rog.table()[1])
    return missing(q) <= supply + 1 and (supply > 0 or bool(q.hand))


def _mana(q: Any) -> int:
    best: dict = {}
    for s in q.sources():
        best[s.key] = max(best.get(s.key, 0), s.amount - s.cost.total)
    return sum(best.values()) + sum(q.pool.values())


class Seen:
    """The positions already expanded: one is not looked at again when an equal one had at least its mana and its untapped permanents
    (the same plays paid from other sources, or in another order)."""

    def __init__(self) -> None:
        self.by: dict = {}

    def known(self, q: Any, add: bool = False) -> bool:
        names = Counter(p.name for p in q.bf)
        ready = Counter((p.name, p.summoning_sick and p.is_creature) for p in q.bf if not p.tapped)
        k = (frozenset(names.items()), tuple(sorted(q.hand)), q.gy, frozenset(q.command.items()), q.land_drop,
             q.storm if rog.CHATTERSTORM in q.hand else 0, sum(p.is_creature for p in q.bf), q.lib_size)
        old = self.by.setdefault(k, [])
        mine = (ready, +q.pool, +q.apool, q.life > 10)
        if any(all(o[i][x] >= n for i in (0, 1, 2) for x, n in mine[i].items()) and o[3] >= mine[3] for o in old):
            return True
        if add:
            old.append(mine)
        return False


def _score(q: Any, steps: int) -> float:
    """What the search looks at first: pieces in place, mana at hand and what another untap of Gaea's Cradle nets, bodies, few
    moves (the weights that reached most of 64 recorded turns in the fewest positions)."""
    return 3.0 * missing(q) + 0.3 * steps - 0.45 * min(_mana(q) + max(0, _cradle_left(q) - 2), 16) \
        - 0.6 * min(8, sum(p.is_creature for p in q.bf))


def wins(q: Any, b: Any) -> bool:
    """The pilot's own plan from this position is a kill this turn, not a look at the library for one."""
    return rog.simulate(replace(board_of(q, b), dig=None)).kind == "win"


def follow(q: Any, b: Any, hint: tuple, surely: bool = False) -> tuple[list, str]:
    """The moves of ``hint`` (their keys) from here up to the position that is live (``surely``: that wins), or none when they no longer
    lead to one."""
    done: list = []
    for key in hint:
        got = next(((m, s) for m, s in moves(q) if m.key == key), None)
        if got is None:
            break
        done.append(got[0])
        q = got[1]
        line = live(q, b)
        if line and (not surely or line == "attack" or wins(q, b)):
            return done, line
    return [], ""


def solve(pos: Any, b: Any, hint: tuple = (), max_nodes: int = MAX_NODES, visited: list | None = None, surely: bool = False
          ) -> tuple[list, str, int]:
    """(the moves that leave an engine running, the engine, positions expanded); no moves when none was found. ``visited``
    takes every position expanded. ``surely``: only an engine that kills this turn with what we hold ends the search."""
    if pos.hate.unknown or not reachable(pos):
        return [], "", 0
    pos = SetupPos.of(pos)
    pos.paid_for = {}
    if hint:                                        # the plan of the last decision, while it still works
        done, line = follow(pos, b, hint, surely)
        if line:
            return done, line, len(done)
    heap: list = [(0.0, 0, Node(pos))]
    seen = Seen()
    nodes = pushed = 0
    while heap and nodes < max_nodes:
        _f, _i, n = heapq.heappop(heap)
        if seen.known(n.pos, add=True):
            continue
        nodes += 1
        if visited is not None:
            visited.append(n)
        if n.moves:
            line = live(n.pos, b)
            if line and (not surely or line == "attack" or wins(n.pos, b)):
                return n.moves, line, nodes
        if len(n.moves) >= MAX_STEPS:
            continue
        for m, q in moves(n.pos):
            if seen.known(q):
                continue
            pushed += 1
            heapq.heappush(heap, (_score(q, len(n.moves)), pushed, Node(q, n.moves + [m])))
    return [], "", nodes


def sure(pos: Any, b: Any) -> tuple[list, str, int, bool]:
    """The moves to a kill this turn with the cards we hold: (moves, engine, positions, whether ``army`` found it). An engine that runs is
    not yet a win, its mana still has to find a finisher (tr-r22 ia-seen-13 s2 row 162: the first engine found, Eternal Witness's, dug for
    Samut, while Chord of Calling or a copied Formidable Speaker brought her beside the Squirrel Girl in hand)."""
    plan, line, nodes = army(pos, b)
    if plan:
        return plan, line, nodes, True
    plan, line, more = solve(pos, b, max_nodes=SURE_NODES, surely=True)
    return plan, line, nodes + more, False


def lacks_army(q: Any) -> int:
    return sum(n not in {p.name for p in q.bf} for n in (rog.GIRL, rog.SAMUT, rog.CRADLE))


def army(pos: Any, b: Any, hint: tuple = (), max_nodes: int = ARMY_NODES) -> tuple[list, str, int]:
    """``solve`` for one end only, Squirrel Girl's army with Samut's haste: its lines are longer than an engine's (tr-r11e: a
    Witness for Samut, three untaps of Gaea's Cradle and five activations, 13 plays), so the first search's limits and its
    taste for any engine's pieces hide them. It looks for these pieces only, and dives once both are there."""
    if pos.hate.unknown or pos.hate.creatures_off or not b.lives:
        return [], "", 0
    held = set(pos.hand) | set(pos.command)
    supply = sum(n in ARMY or n in rog.table()[1] for n in held) + (rog.RHYTHM in pos.gy) + (_searcher(pos) is not None and any(n in rog.COPIERS for n in held))
    if lacks_army(pos) > supply or not (rog.SAMUT in held | pos.lib | pos.gy or lacks_army(pos) == 0):
        return [], "", 0
    pos = SetupPos.of(pos)
    pos.army, pos.paid_for = True, {}
    if hint:
        done, line = follow(pos, b, hint)
        if line == "attack":
            return done, line, len(done)
    heap: list = [(0.0, 0, Node(pos))]
    seen = Seen()
    nodes = pushed = 0
    while heap and nodes < max_nodes:
        _f, _i, n = heapq.heappop(heap)
        if seen.known(n.pos, add=True):
            continue
        nodes += 1
        if n.moves and lacks_army(n.pos) == 0 and live(n.pos, b) == "attack":
            return n.moves, "attack", nodes
        if len(n.moves) >= ARMY_STEPS:
            continue
        for m, q in moves(n.pos):
            if seen.known(q):
                continue
            pushed += 1
            bodies = sum(p.is_creature for p in q.bf)
            heapq.heappush(heap, (3.0 * lacks_army(q) + 0.3 * len(n.moves) - 0.35 * min(_mana(q) + _cradle_left(q), 40)
                                  - 1.5 * math.log2(1 + bodies), pushed, Node(q, n.moves + [m])))
    return [], "", nodes


def _cradle_left(q: Any) -> int:
    """What Gaea's Cradle makes once more, tapped or not, when something untaps it."""
    n = {p.name for p in q.bf}
    return sum(p.is_creature for p in q.bf) if rog.CRADLE in n and n & ({rog.OBORO} | set(UNTAPS)) else 0


# ---- a lock goes first ----------------------------------------------------------------------------------------------------

def freed_board(ctx: Any, q: Any, b: Any) -> Any:
    """``board_of`` where an opponent's permanent has left as well: the locks, blockers and gifts are read from what is there."""
    from .combat import blockers_of
    view = copy.copy(ctx.view)
    view.opponents, view.me = list(q.opps), replace(ctx.view.me, battlefield=list(q.bf))
    there = {o.name: o for o in q.opps}
    opps = [there[o.name] for o in b.opps]
    found = tuple(rog.gifts(view))
    b = replace(b, opps=opps, blockers=[len(blockers_of(o)) for o in opps], locks=rog.read_locks(SimpleNamespace(view=view, memory=ctx.memory)),
                gifts=found, tithes=sum(1 for g in found if g.tax), draw_pain=rog.draw_damage(view))
    return board_of(q, b)


def unlock(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any, plan: Any) -> Any:
    """An answer in hand takes away the permanent that forbids our line, and the pilot's own plan then wins (or, where nothing else runs, digs for
    the win) with the mana that is left: the answer as this turn's plan (csi/unlock.py), or None. ``plan``: what there is without it."""
    from . import unlock as lock
    if b.attacked or not any(o.battlefield for o in b.opps):
        return None
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)

    def prove(q: Any) -> Any:
        z = replace(freed_board(ctx, q, b), dig=None)
        got = rog.simulate(z)
        if got.kind == "win" or plan.kind == "none" and got.kind == "dig" and got.line and got.finisher != "army":
            return got if rog.loop_survives(z, got.line, rog.Payment([], [], Counter(z.pool), set())) else None
        return None

    def cast(q: Any, name: str) -> list:
        return [(W.Step("cast", name, cost=W.cost_of(q, name), pay=p), z) for p in _payments(q, W.cost_of(q, name)) for z in [_after(q, p)] for _ in [z.drop(name), z.spent(name)]]

    got = lock.first(pos, prove, cast, pays=_payments)
    if got is None:
        return None
    (first, *more), then = got
    m = Move("land", first.name) if first.kind == "land" else Move("crack", first.name, pid=first.pid, picks=first.picks) if first.kind == "crack" else \
        Move("channel" if first.kind == "transmute" else "cast", first.name, cost=first.cost, targets=(first.clear,), give=first.text, pay=first.pay)
    s = _as_step(b, m, pos)
    if s is None:
        return None
    answer = (more or [first])[0]
    if s.kind == "setup":
        s.kind = "unlock"
    s.text = f"{answer.name}: {answer.picks[0]} goes" + (f" (after {m.name})" if more else "")
    return rog.Plan("dig", then.line, "unlock", f"{answer.name} takes {answer.picks[0]} away first, then {then.finisher}: {then.reason}", route=answer.name, step=s,
                    sure=then.kind == "win")


# ---- the step the seat plays --------------------------------------------------------------------------------------------

def step(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any, digs: bool = False) -> Any:
    """The next step of a set-up that ends in a running engine this turn (a rogthras.Step), or None. A kill with the cards we hold goes
    before an engine that has to look for its finisher. ``digs``: such an engine runs already, only a kill will do."""
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    st = mem.setdefault("setup", {"n": 0, "hint": (), "none": set(), "bad": set()})
    k = pos.key()
    held = (tuple(sorted(pos.hand)), pos.gy, tuple(sorted({p.name for p in pos.bf})), _mana(pos) // 8) if digs else k
    if st["n"] >= MAX_PLAYS or held in st["none"]:
        return None
    visited: list = []
    plan, line, nodes = army(pos, b, st["hint"], 0) if st.get("army") else ([], "", 0)
    if not plan and (st.get("sure") or digs):
        plan, line, nodes = solve(pos, b, st["hint"] if st.get("sure") else (), 0, surely=True)
    if not plan and digs:
        st["looks"] = st.get("looks", 0) + 1
        plan, line, nodes, st["army"] = sure(pos, b) if st["looks"] <= SURE_LOOKS else ([], "", 0, False)
        st["sure"] = bool(plan)
    elif not plan:
        hint = () if st.get("army") else st["hint"]
        plan, line, nodes = solve(pos, b, hint, visited=visited)
        st["army"] = st["sure"] = False
        if plan and line != "attack" and (not hint or nodes != len(plan)) and not follow(pos, b, tuple(m.key for m in plan), True)[0]:
            # the engine only digs (a plan that is followed was weighed when it was made)
            better, end, more, large = sure(pos, b)
            nodes += more
            if better:
                plan, line, st["army"], st["sure"] = better, end, large, True
    ctx.rog_seen = visited              # what this decision's search saw, for ``ahead``
    if not plan and not digs:
        plan, line, more = army(pos, b)
        st["army"], nodes = bool(plan), nodes + more
    while plan:
        m = plan[0]
        s = _as_step(b, m, pos)
        if s is not None and (m.key, k) not in st["bad"]:
            st["bad"].add((m.key, k))               # the same step from the same position again: the engine refused it
            part = s.kind in ("earth", "float")     # mana for this move: the move itself is still to come
            st["n"] += not part
            st["hint"] = tuple(x.key for x in (plan if part and m.kind != "float" else plan[1:]))
            if m.kind == "girl" and m.x > 1 and not part:
                st["hint"] = (("girl", m.name, m.x - 1) + m.key[3:],) + st["hint"]
            s.text += f" [set-up for {line}: " + "; ".join(x.label() for x in plan) + f"; {nodes} positions]"
            return s
        break
    st["none"].add(held)
    st["hint"] = ()
    return None


# ---- next turn ----------------------------------------------------------------------------------------------------------

AHEAD_ENDS, AHEAD_NODES, AHEAD_TURN = 12, 90, 2400        # end positions tried, positions for each, positions a turn
HOLD_NODES = 250                # for the cards held as they are


def next_turn(q: Any, first: Any) -> Any:
    """``q`` as our next turn starts: untapped, no summoning sickness, an empty pool, a land drop. No card is drawn, and the
    opponents' boards stay as they are."""
    s = SetupPos.of(q)
    s.bf = [replace(p, tapped=False, summoning_sick=False) for p in s.bf]
    s.pool, s.apool, s.storm, s.land_drop = Counter(), Counter(), 0, True
    h = first.hate                          # what was cast this turn does not count next turn
    s.hate = replace(s.hate, spells_left=99 if h.spells_left > 90 else 1, noncreature_left=99 if h.noncreature_left > 90 else 1)
    s.last_untapped = []
    s._src = None
    return s


def _worth(q: Any) -> float:
    return 3.0 * missing(q) - 0.45 * min(_mana(q), 14) - 0.3 * min(8, sum(p.is_creature for p in q.bf))


def plan_ahead(pos: Any, b: Any, visited: list, budget: int) -> tuple[list, tuple, str, int]:
    """(this turn's moves, next turn's move keys, the engine, positions expanded): the best end position among those this turn's
    search saw from which the set-up search succeeds next turn with the cards then in hand."""
    best: dict = {}
    for n in visited:
        if any(p.name.startswith("~") for p in n.pos.bf) or len(n.pos.hand) > 7:
            continue
        q = next_turn(n.pos, pos)
        k = q.key()
        if k not in best or len(n.moves) < len(best[k][1].moves):
            best[k] = (_worth(q), n, q)
    ends = sorted(best.values(), key=lambda e: (e[0], len(e[1].moves)))[:AHEAD_ENDS]
    used, second = 0, None
    for _w, n, q in ends:
        if used >= budget:
            break
        plan, line, nodes = solve(q, b, (), min(AHEAD_NODES, budget - used))
        used += nodes
        if plan or live(q, b):
            got = n.moves, tuple(m.key for m in plan), line or live(q, b)
            if "snap" in got[2] and rog.SNAP in pos.hand and rog.SNAP not in q.hand:
                second = second or got              # the loop's own Snap is spent now: only when no end holds it (29e9 row 305)
                continue
            return *got, used
    return (*second, used) if second else ([], (), "", used)


LATER_ENDS, LATER_MID, LATER_NODES = 5, 60, 120    # the same for the turn after next, once a position and only where the turn would be passed


def _supply(q: Any) -> int:
    """Pieces the cards at hand can still search for: tutors, Nature's Rhythm in the graveyard, Spellseeker returned to be cast again."""
    names = {p.name for p in q.bf}
    return sum(n in rog.table()[1] for n in q.hand) + (rog.RHYTHM in q.gy) + (rog.SPELLSEEKER in names and bool({rog.SNAP, TOWN} & set(q.hand)))


def plan_later(pos: Any, b: Any, visited: list) -> tuple[list, str, int]:
    """(this turn's moves, the engine, positions expanded) when the cards at hand start an engine the turn after next with nothing
    drawn (tr-r11e fresh-01: Nature's Rhythm for Spellseeker, who finds Snap, two turns before the loop; r10 seen-03: a Cub now, Enduring
    Vitality next turn). Asked only where the turn would be passed, so this turn has to spend a search."""
    def worth(q):
        return 3.0 * max(0, missing(q) - _supply(q)) - 0.45 * min(_mana(q), 14) - 0.3 * min(8, sum(p.is_creature for p in q.bf))

    def ends(nodes, wants):
        best: dict = {}
        for n in nodes:
            if any(p.name.startswith("~") for p in n.pos.bf) or len(n.pos.hand) > 7 or not wants(n):
                continue
            q = next_turn(n.pos, pos)
            k = tuple(sorted(p.name for p in q.bf)), tuple(sorted(q.hand)), tuple(sorted(q.gy))
            if k not in best or len(n.moves) < len(best[k][0].moves):
                best[k] = (n, q, worth(q))
        return sorted(best.values(), key=lambda e: (e[2], len(e[0].moves)))

    used = 0
    for n, q, _w in ends(visited, lambda n: any(m.kind == "tutor" for m in n.moves))[:LATER_ENDS]:
        mid: list = []
        q.paid_for = {}
        plan, line, k = solve(q, b, (), LATER_MID, mid)
        used += k
        if plan:
            return n.moves, line, used
        left = LATER_NODES
        for _m, q2, _v in ends(mid, lambda n: True):
            if left <= 0:
                break
            q2.paid_for = {}
            plan, line, k = solve(q2, b, (), min(left, 60))
            used, left = used + k, left - k
            if plan:
                return n.moves, line, used
    return [], "", used


def later(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """Where the turn would be passed with mana unspent: the search now that starts an engine the turn after next (a rogthras.Step), or
    None."""
    st = mem.setdefault("later", {"none": set(), "moves": ()})
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    k = pos.key()
    if pos.hate.unknown or k in st["none"] or len(st["none"]) >= 3:
        return None
    st["none"].add(k)
    pos.paid_for = {}
    m = next((m for m, _s in moves(pos) if m.key == st["moves"][0]), None) if st["moves"] else None
    plan, line = ([m], "the plan above") if m is not None else ([], "")
    if not plan:
        visited: list = []
        solve(pos, b, (), MAX_NODES // 2, visited)
        plan, line, _n = plan_later(pos, b, visited)
        st["moves"] = tuple(m.key for m in plan)
    step = _as_step(b, plan[0], pos) if plan else None
    if step is not None:
        if step.kind not in ("earth", "float"):
            st["moves"] = st["moves"][1:]
        step.text += f" [the turn after next turn: {line}]"
    return step


RUSH, RUSH_LAST = 0.6, 5        # the chance to find the last piece this turn worth the cards spent on it; the mana that piece takes


def _finds(q: Any) -> float:
    """The chance that Thrasios's draws, paid by all this position's mana, find the one piece its engine lacks with its cost left over.
    Our own list, never the order; his scry shows nearly a second card."""
    if not any(p.name == rog.THRASIOS for p in q.bf) or q.hate.no_draw or missing(q) != 1 or not q.lib_size:
        return 0.0
    names = {p.name for p in q.bf}
    if rog.GIRL in names or not at_once(q):
        return 0.0
    outs = sum(n == rog.GIRL or n in rog.table()[1] and n != rog.GAMBLE and rog.tutor_finds(rog.table()[1][n], rog.GIRL, q.cat) for n in q.lib)
    n = 1.9 * max(0, (_mana(q) - RUSH_LAST) // (2 if _reduced(q) else 4))
    return 1 - (1 - min(1.0, outs / q.lib_size)) ** n


def rush(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """Creatures' mana with haste for the whole board makes every creature and Squirrel token a mana at once: the next move (a
    rogthras.Step) of the turn whose draws most likely find The Unbeatable Squirrel Girl now, or None below RUSH (F-037: tr-r17
    gf-fresh-01 row 33, about 8 in 10 on turn 3, and one draw was paid). Only positions the set-up search saw are looked at."""
    st = mem.setdefault("rush", {"moves": (), "bad": set()})
    if not st["moves"] and not any(_mana(n.pos) > 10 for n in getattr(ctx, "rog_seen", None) or []):
        return None
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    if pos.hate.unknown:
        return None
    pos.paid_for = {}
    plan = _walk(pos, st["moves"])
    if not plan:
        now = _finds(pos)
        best = max(((_finds(n.pos), -len(n.moves), i, n) for i, n in enumerate(ctx.rog_seen or []) if n.moves), default=None)
        plan = best[3].moves if best is not None and best[0] >= RUSH and best[0] > now + 0.05 else []
    k = pos.key()
    s = _as_step(b, plan[0], pos) if plan else None
    if s is None or (plan[0].key, k) in st["bad"]:
        st["moves"] = ()
        return None
    st["bad"].add((plan[0].key, k))
    st["moves"] = tuple(m.key for m in (plan if s.kind in ("earth", "float") and plan[0].kind != "float" else plan[1:]))
    s.text += " [mana for the draws: " + "; ".join(m.label() for m in plan) + "]"
    return s


CROWD_NODES = 120


def _own_growth(q: Any) -> list[tuple[Move, Any]]:
    """What stays on our board: creatures that answer nothing and are not kept for what they do as they enter, mana, and a creature that
    brings a land."""
    from .goldfish import interaction_cards
    inter = interaction_cards()
    out = [(m, s) for m, s in _casts(q) if m.name not in inter and m.name not in ("Chrome Mox", rog.SPELLSEEKER) and (m.name != rog.WITNESS or m.picks)]
    return out + [(m, s) for m, s in _tutors(q) if "Creature" in (q.card(m.name).get("types") or []) and "Land" in (q.card(m.picks[0]).get("types") or [])]


def crowd(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """No engine is near and Earthcraft is in play: every creature is a mana as it enters, so the casts of the turn are planned together,
    the dear one first where it pays for the cheap one (F-024: tr-r17 gf-seen-04 row 31, Birds of Paradise took the only green mana, and
    Sowing Mycospawn, Birds and Thrasios were all payable). The next move (a rogthras.Step), or None where Earthcraft pays for nothing."""
    st = mem.setdefault("crowd", {"moves": (), "none": set(), "bad": set()})
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host, pos.basics = b.storm, b.host, True
    _grant(pos)
    k = pos.key()
    if pos.hate.unknown or k in st["none"]:
        return None
    pos.paid_for = {}
    plan: list = []
    q = pos
    for key in st["moves"]:
        got = next(((m, s) for m, s in _own_growth(q) if m.key == key), None)
        if got is None:
            plan = []
            break
        plan, q = plan + [got[0]], got[1]
    if not plan:
        base = _worth(next_turn(pos, pos))
        best: tuple = (base - 0.2, 0, None)
        heap: list = [(base, 0, Node(pos))]
        seen, nodes, pushed = Seen(), 0, 0
        while heap and nodes < CROWD_NODES:
            _f, _i, n = heapq.heappop(heap)
            if seen.known(n.pos, add=True):
                continue
            nodes += 1
            for m, s in _own_growth(n.pos):
                if seen.known(s):
                    continue
                pushed += 1
                w = _worth(next_turn(s, pos))
                node = Node(s, n.moves + [m])
                best = min(best, (w, len(node.moves), node), key=lambda t: t[:2])
                heapq.heappush(heap, (w, pushed, node))
        plan = best[2].moves if best[2] is not None else []
        if not any(m.pay is not None and _earth_colours_of(m.pay) for m in plan):
            plan = []
    s = _as_step(b, plan[0], pos) if plan else None
    if s is None or (plan[0].key, k) in st["bad"]:
        st["none"].add(k)
        st["moves"] = ()
        return None
    st["bad"].add((plan[0].key, k))
    st["moves"] = tuple(m.key for m in (plan if s.kind in ("earth", "float") else plan[1:]))
    s.text += " [Earthcraft pays: " + "; ".join(m.label() for m in plan) + "]"
    return s


GATHER = 2                      # pieces one turn's moves must bring for the turn to be planned as a whole
SPELLS = {"cast", "tutor", "snap", "harmonize", "town", "chatter", "bestow"}


def _walk(pos: Any, keys: Any) -> list:
    """The moves with these keys, one after another from here, or [] when one of them cannot be made."""
    out: list = []
    for key in keys:
        got = next(((m, s) for m, s in moves(pos) if m.key == key), None)
        if got is None:
            return []
        out.append(got[0])
        pos = got[1]
    return out


def gather(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """No engine runs this turn or next: the next move (a rogthras.Step) of a turn that brings two or more missing pieces, or None. One
    piece at a time, the first spell takes the mana of the second and a land untap is never seen (tr-r18 ia-seen-04 row 75: Invasion of
    Ikoria for Oboro alone, with Deserted Temple, Gaea's Cradle and Sowing Mycospawn for Talon Gates beside it). Only positions that this
    decision's set-up search already saw are looked at, so it costs no search."""
    st = mem.setdefault("gather", {"moves": (), "bad": set()})        # (the executor's memory is this turn's)
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    if pos.hate.unknown:
        return None
    pos.paid_for = {}
    plan = _walk(pos, st["moves"])              # what is left of it, while every move can still be made
    if not plan:
        now = missing(pos)
        ends = []
        for n in getattr(ctx, "rog_seen", None) or []:
            brought = now - missing(n.pos)
            # every spell brings a piece itself: a chain through other cards ends with the first counterspell (tr-r17 ia-seen-05 row 91:
            # Nature's Rhythm for Badgermole Cub and four more spells, where it finds The Unbeatable Squirrel Girl)
            if n.moves and brought >= GATHER and sum(m.kind in SPELLS for m in n.moves) <= brought \
                    and not any(p.name.startswith("~") for p in n.pos.bf):
                ends.append(n)
        end = min(ends, key=lambda n: (missing(n.pos), _worth(next_turn(n.pos, pos)), len(n.moves)), default=None)
        plan = end.moves if end is not None else []
        land = next((m for m in plan if m.kind == "land"), None)
        if land is not None and plan[0] is not land:        # the land drop first, if the rest goes as well after it
            plan = _walk(pos, [land.key, *(m.key for m in plan if m is not land)]) or plan
    k = pos.key()
    s = _as_step(b, plan[0], pos) if plan else None
    if s is None or (plan[0].key, k) in st["bad"]:
        st["moves"] = ()
        return None
    st["bad"].add((plan[0].key, k))
    st["moves"] = tuple(m.key for m in (plan if s.kind in ("earth", "float") and plan[0].kind != "float" else plan[1:]))
    s.text += " [pieces this turn: " + "; ".join(m.label() for m in plan) + "]"
    return s


def _draws(pos: Any, cost: str) -> bool:
    """Thrasios can draw now, and no land waits for its drop."""
    return any(p.name == rog.THRASIOS for p in pos.bf) and not (pos.land_drop and any(
        "Land" in (pos.card(n).get("types") or []) for n in pos.hand)) and bool(_ability_pays(pos, cost, rog.THRASIOS))


def ahead(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """Nothing starts this turn: the next move of the plan whose end position runs an engine next turn (a rogthras.Step), a
    sentence once this turn's moves are played, or None when no such plan was found."""
    st = mem.setdefault("ahead", {"used": 0, "none": set(), "moves": None, "next": (), "line": "", "bad": set()})
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    if pos.hate.unknown:
        return None
    plan = None
    if st["moves"] is not None:                     # the plan stands while its moves can be made and next turn still runs
        q, done = pos, []
        for key in st["moves"]:
            got = next(((m, s) for m, s in moves(q) if m.key == key), None)
            if got is None:
                break
            done.append(got[0])
            q = got[1]
        else:
            nxt = next_turn(q, pos)
            again, line, nodes = solve(nxt, b, st["next"], AHEAD_NODES)
            st["used"] += nodes
            if again or live(nxt, b):
                plan, st["next"] = done, tuple(m.key for m in again)
    k = pos.key()
    if plan is None:
        if k in st["none"] or st["used"] >= AHEAD_TURN:
            return None
        if _draws(pos, rog.draw_ability(b)):
            # held as they are the cards win next turn: the mana draws now, each card may start the engine this turn, and no search
            # is spent for it (tr-r10 fresh-04: Finale for Spellseeker instead of four draws, for the same next turn)
            again, line, nodes = solve(next_turn(pos, pos), b, (), min(HOLD_NODES, AHEAD_TURN - st["used"]))
            st["used"] += nodes
            if again:
                st["moves"], st["next"], st["line"] = None, (), ""
                return f"the cards held run {line} next turn"
        visited = getattr(ctx, "rog_seen", None) or []
        if not visited:
            solve(pos, b, (), MAX_NODES // 2, visited)
        plan, st["next"], st["line"], used = plan_ahead(pos, b, visited, min(AHEAD_ENDS * AHEAD_NODES, AHEAD_TURN - st["used"]))
        st["used"] += used
        if not st["line"]:
            st["none"].add(k)
            st["moves"] = None
            return None
    st["moves"] = [m.key for m in plan]
    why = f"[next turn: {st['line']} by " + "; ".join(" ".join(str(x) for x in (*key[:2], *key[3])) for key in st["next"]) + "]"
    if not plan:
        return f"this turn is played {why}"
    m = plan[0]
    s = _as_step(b, m, pos)
    if s is None or (m.key, k) in st["bad"]:
        st["none"].add(k)
        st["moves"] = None
        return None
    st["bad"].add((m.key, k))
    if s.kind not in ("earth", "float") or m.kind == "float":
        st["moves"] = st["moves"][1:]
    s.text += " [towards next turn: " + "; ".join(x.label() for x in plan) + "] " + why
    return s


def kinnan(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """Mockingbird as a Kinnan any player controls (a rogthras.Step), or with ``rog_kinnan_own`` Kinnan from our hand, when two
    permanents of ours that are no lands make mana: each taps for one more, which is more than an elf, so it comes before Thrasios and
    his draws. None when he is here already or cannot be paid. The other clones wait for a piece of a line: spent on a Kinnan they
    gained nothing in play-ons with sampled draws, and Mockingbird did; the one in our hand not clearly (0.19 of a turn, give or take
    0.21). Gilded Drake is not asked: it takes a permanent, it copies none."""
    cards = {MOCKINGBIRD} | ({KINNAN} if ctx.p("rog_kinnan_own", 0) else set())
    if b.has(KINNAN) or rog.kinnan_gain(b) < 2 or not b.hand.keys() & cards:
        return None
    pos = SetupPos.of(W.position(ctx, deck, commanders, commander_cost=cost_of, goldfish=bool(ctx.p("csi_goldfish", 0))),
                      pool=b.pool, apool=mem.get("stuck"))
    pos.storm, pos.host = b.storm, b.host
    _grant(pos)
    if pos.hate.unknown:
        return None
    pos.paid_for = {}
    tried = mem.setdefault("kinnan", set())
    ways = [(m.name != KINNAN, -_mana(q), m.name, i, m) for i, (m, q) in enumerate(_casts(pos))
            if m.name in cards and any(p.name == KINNAN and not p.is_token for p in q.bf)]
    for *_rank, m in sorted(ways, key=lambda w: w[:4]):
        s = _as_step(b, m, pos)
        if s is None or (m.key, pos.key()) in tried:            # the same cast from the same position again: the engine refused it
            continue
        tried.add((m.key, pos.key()))
        s.text += " [mana: Kinnan]"
        return s
    return None


HASTE_NODES, HASTE_STEPS = 80, 4


def haste(ctx: Any, b: Any, mem: dict, deck: Any, commanders: Any, cost_of: Any) -> Any:
    """With Squirrel Girl's engine running, the shortest way to Samut, Hazoret's Champion on the battlefield: her {R} from
    a rock, a land or a creature-mana grant in hand first, or a creature tutor for her; Earthcraft's green pays the rest
    (bench rp15: Samut and Mox Amber were in hand with 72 idle Squirrels, and the dig drew 28 more cards). A
    rogthras.Step, or None."""
    held = b.hand.keys() & {rog.SAMUT, rog.CHORD, rog.RHYTHM, rog.GSZ, rog.FINALE} or any(
        w.zone == "graveyard" for w in rog.ways(b, rog.SAMUT))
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
        return out + [(m, s) for m, s in _tutors(q) + _harmonizes(q) if m.picks[:1] == (rog.SAMUT,)]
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
    if m.pay is None or m.kind == "harmonize":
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
                    give=m.give)


def _as_step(b: Any, m: Move, pos: Any) -> Any:
    """The move as the seat's next step. Mana that must float first is a step of its own: a land that is about to be untapped
    or returned, and one {G} at a time from Earthcraft."""
    if m.first:
        pid, entry, colour = m.first[0]
        return _float_step(b, pid, entry, colour, f"{m.name}'s ability")
    if m.pay is not None and (earth := _earth_colours_of(m.pay)):
        have = rog.earth_lands(b)
        return rog.earth_step(b, next((c for c in earth if c in have), "" if "G" in have else min(have, default="")))
    words, entries, colours = rog.fed(m.pay) if m.pay is not None else ([], [], [])
    pay = rog.Payment(words, [e for e in entries if e], Counter(m.pay.left), set(m.pay.used), colours) if m.pay is not None else None
    if m.pay is not None:
        n = sum(len(s.units) for s, _c in m.pay.taps if s.spend == "creature_ability")
        for c, k in sorted(pay.pool.items()):           # restricted mana left floating (rogthras._stuck)
            pay.stuck[c] = min(k, n)
            n -= pay.stuck[c]
        pay.stuck = +pay.stuck
        pay.pool = pay.pool - pay.stuck
    ability = ""
    if m.kind == "land":
        c = b.choice(m.name, "land")
    elif m.kind == "crack":
        c = next((c for c in b.choices if str(c.get("id")) == m.pid), None)
    elif m.kind == "float":
        pid, s = m.pid.split(":")[0], next((s for s in pos.sources() if s.entry == m.pid), None)
        if s is None or s.spend != "creature_ability":
            return _float_step(b, pid, m.pid, m.picks[0], "it is given up")
        step = _float_step(b, pid, m.pid, "G", "the next spell")
        step.payment.pool, step.payment.stuck = Counter({"G": s.plus}), Counter({"G": len(s.units) - s.plus})
        return step
    elif m.kind == "talon":
        c, ability = b.choice(m.name, "land") or b.choice(m.name, "activate"), "from your hand"
    elif m.kind == "girl":
        c, ability = b.choice(m.name, "activate"), "create x"
    elif m.kind == "oboro":
        c, ability = b.choice(m.name, "activate"), "untap target land"
    elif m.kind == "channel":
        c = next((c for c in b.choices if str(c.get("name")) == m.name and any("channel" in str(a).lower() for a in c.get("playable_abilities") or [])), None)
        ability = m.give
    elif m.kind == "untap":
        c, ability = next((c for c in b.choices if str(c.get("id")) == m.pid and c.get("action") == "activate"), None), "untap"
    elif m.kind == "harmonize":
        c = next((c for c in b.choices if str(c.get("name")) == m.name and any(
            str(a).lower().startswith("harmonize") for a in c.get("playable_abilities") or [])), None)
        ability = "harmonize"
    else:
        c = b.castable(m.name)
    if c is None and m.kind in ("cast", "tutor", "snap", "bestow") and m.pay is not None:
        # payable and not listed: the engine does not count what Kinnan adds to a tap (tr-r10f seen-10: Spellseeker's {U}{U} for Snap), nor what
        # Badgermole Cub adds (tr-tryrog-31 fresh-08: Flesh Duplicate off two earthbent lands, two Cubs).
        # Its mana floats first, and the spell is listed once the pool holds it
        f = next(((src, colour, e) for (src, colour), e in zip(m.pay.taps, m.pay.entries)
                  if not (src.cost.total or src.life or src.sac or src.spend) and (src.extra or src.plus)), None)
        if f is not None:
            src, colour, entry = f
            return _float_step(b, src.key, entry, colour if colour in src.colours else sorted(src.colours)[0], f"{m.name}, which is not listed")
    if c is None:
        return None
    kind = "witness" if m.name == rog.WITNESS and m.picks or m.name in rog.COPIERS and m.picks[:1] == (rog.WITNESS,) else {"cast": "setup", "girl": "squirrel"}.get(m.kind, m.kind)
    return rog.Step(kind, c, pay, m.label(), targets=list(m.targets), names=[n for n in m.picks if n], x=m.x, ability=ability,
                    give=m.give, copy=m.copy, tail=rog._copy_words(m.pay.left if m.pay is not None else b.pool) if m.copy else ())


def _earth_colours_of(pay: Any) -> list[str]:
    """The colour of each mana a payment takes from Earthcraft, '' where any does; a named one first."""
    got = [str(c or "") for s, c in pay.taps if str(s.entry).startswith("earth:")]
    return sorted(got or [""] * any(str(e).startswith("earth:") for e in pay.entries), reverse=True)


def _float_step(b: Any, pid: str, entry: str, colour: str, why: str) -> Any:
    p = b.perms.get(str(pid))
    name = p.name if p is not None else pid
    return rog.Step("float", {"id": f"mana:{pid}", "name": name}, rog.Payment([], [], Counter(), set(), [colour]),
                    f"{name}'s {colour} floats before {why}", ability="add {" + colour.lower() + "}" if ":" in str(entry) else "add")
