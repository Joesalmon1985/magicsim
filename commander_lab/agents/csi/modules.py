"""M2 (docs/cedh/architecture/AUDIT.md section 4 M2): the ``untap_loop`` module contract, and Mount Doom and Finale of
Devastation as consumers that compute the quantities they need.

The per-deck loop simulators stay where they are and keep running their loops (``sisay_convert.simulate``,
``sisay_loops.plan``, ``kinnan.engine`` with ``specialist._kinnan_step``, ``rogthras.engines``/``simulate``). This
module wraps each of them as a ``ModuleOffer``: what the engine needs (prerequisites), what starting it costs, what one
iteration nets (typed G, C or FLEX, the M1 resource types: unbounded green, colourless and any-colour mana stay
distinct), whether the output is unbounded, the cards an iteration draws, and its limits (library, life, interaction
caps). The executors read the offer for the decisions the contract owns:

* an infinite engine alone is not a win: an offer with no outlet (a mana sink, a dig or a win outlet) is reported as
  "engine, no outlet" and its executor develops the outlet instead of looping (round 9 seen-11);
* opposing taxes are paid only from mana outside the loop's requirement (``restart_need``: a tapped monolith's untap;
  round 9 fresh-09, fresh-11);
* the finishers (``ping_outlet`` for Mount Doom, ``finale_x`` for Finale of Devastation) compute what they need from the
  opponents' life totals, blockers, our costs and the opposing locks (Deafening Silence, Lavinia), and ``check`` says
  whether an offer covers that requirement, with the reason when it does not (a C-only engine cannot pay {B}{R} or
  {G}{G} without a filter).

Nothing here takes an action. ``note`` puts the offer and the verdict in the decision record (``untap_loop``) and counts
``untap_loop.<deck>`` in the M0 planning counters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from . import capability as K, parts

MEM = "csi_untap_loop"
G, C, FLEX, TOKENS = "G", "C", "FLEX", "tokens"


@dataclass
class Need:
    """One prerequisite of an engine: what, whether it holds now, and why not."""
    what: str
    ok: bool
    why: str = ""

    def text(self) -> str:
        return self.what if self.ok else f"{self.what}: {self.why or 'missing'}"


@dataclass
class ModuleOffer:
    """The ``untap_loop`` contract (AUDIT.md 3.2) for one engine on the current board."""
    deck: str
    engine: str                              # e.g. "derevi_emiel_cradle", "kinnan_basalt", "witness_snap_cradle"
    produces: str                            # G, C, FLEX (any colour) or tokens
    net_per_iteration: int                   # what one cycle nets (mana, or tokens for Squirrel Girl)
    unbounded: bool                          # a net-positive cycle: limited only by the limits below
    interactions_per_iteration: int          # bridge decisions per cycle
    per_iteration: dict = field(default_factory=dict)   # what one cycle costs, by colour
    cards_per_iteration: int = 0             # cards an iteration draws (0: none; the dig is the outlet's)
    prerequisites: list = field(default_factory=list)    # Need records
    cost: dict = field(default_factory=dict)  # mana ({colour: n}) and life to start
    consumes: frozenset = frozenset()        # permanents the loop taps or returns (another module may not use them)
    limits: list = field(default_factory=list)  # library, life, interaction cap, locks
    outlets: list = field(default_factory=list)  # outlets in place: "Mount Doom", "Thrasios", "Finale of Devastation"
    finishers: list = field(default_factory=list)  # finishers reachable: in hand or library (Finale, Samut + Girl)
    module: str = "untap_loop"
    source: str = ""                         # the simulator this offer wraps

    @property
    def live(self) -> bool:
        return all(n.ok for n in self.prerequisites)

    @property
    def has_outlet(self) -> bool:
        return bool(self.outlets)

    def missing(self) -> list[str]:
        return [n.text() for n in self.prerequisites if not n.ok]

    def summary(self) -> str:
        head = f"{self.deck}:{self.engine} " + ("live" if self.live else "not live")
        out = f"{self.produces} {'unbounded' if self.unbounded else 'bounded'}, net {self.net_per_iteration}/iteration"
        tail = f"outlets {', '.join(self.outlets) or 'none'}"
        if not self.live:
            tail += f"; missing {'; '.join(self.missing())}"
        return f"{head}: {out}; {tail}"

    def record(self) -> dict[str, Any]:
        return {"engine": self.engine, "deck": self.deck, "live": self.live, "produces": self.produces,
                "unbounded": self.unbounded, "net": self.net_per_iteration,
                "interactions": self.interactions_per_iteration, "cards": self.cards_per_iteration,
                "cost": dict(self.cost), "outlets": list(self.outlets), "finishers": list(self.finishers),
                "missing": self.missing(), "limits": list(self.limits), "source": self.source}


@dataclass
class Requirement:
    """What a finisher needs this turn, computed from life totals, blockers, costs and locks."""
    finisher: str                            # "ping_outlet" (Mount Doom) or "finale_x"
    n: int                                   # pings, or Finale's X
    pips: dict = field(default_factory=dict)  # coloured mana by colour
    generic: int = 0
    untaps: dict = field(default_factory=dict)  # permanent -> untaps the finisher needs
    attackers: int = 0                       # hasty attackers past blockers (Finale)
    have_attackers: int = 0
    search: str = ""                         # a search that brings the outlet (Sisay for Mount Doom)
    blocked: str = ""                        # why it cannot be cast this turn ('' when it can)
    targets: int = 0                         # opponents it must kill
    excluded: dict = field(default_factory=dict)   # opponents it cannot reach this turn, and why

    @property
    def mana(self) -> int:
        return sum(self.pips.values()) + self.generic

    def summary(self) -> str:
        if self.blocked:
            return f"{self.finisher}: blocked ({self.blocked})"
        pips = "".join(f"{{{k}}}x{v}" for k, v in sorted(self.pips.items()) if v)
        extra = f", {self.attackers} attackers ({self.have_attackers} now)" if self.finisher == "finale_x" else ""
        return f"{self.finisher}: n={self.n}, {pips} + {self.generic} generic{extra}"


# ---- the finishers as requirement functions ---------------------------------------------------------------------

def ping_outlet(lives: Iterable[int], excluded: dict | None = None, doom: str = "ready",
                can_fetch: bool = False) -> Requirement:
    """Mount Doom ({1}{B}{R}, {T}: 1 damage to each opponent): n pings = the highest life among the opponents our damage
    can reach (``lives`` already leaves out ``excluded``, e.g. The One Ring's protection). Each ping needs {B}, {R}
    and one generic, and Mount Doom untapped (n - 1 untaps when it starts untapped, n when tapped or not yet out); Sisay's
    search brings it when it is in the library."""
    lv = [int(x) for x in lives if int(x) > 0]
    n = max(lv, default=0)
    first = 1 if doom == "ready" else 0
    blocked = ""
    if not lv:
        blocked = "no opponent our damage can reach" if excluded else "no living opponent"
    elif doom == "absent" and not can_fetch:
        blocked = "Mount Doom is not on the battlefield and Sisay cannot fetch it"
    return Requirement("ping_outlet", n, {"B": n, "R": n}, n, {"Mount Doom": max(0, n - first)},
                       search="Sisay" if doom == "absent" else "", blocked=blocked, targets=len(lv),
                       excluded=dict(excluded or {}))


def finale_x(lives: Iterable[int], blockers: Iterable[int] = (), attackers: int = 0,
             locks: dict | None = None, cap: int | None = None) -> Requirement:
    """Finale of Devastation ({X}{G}{G}; X >= 10: +X/+X and haste): X = the highest life (10 at least), {G}{G}, and one
    hasty attacker per living opponent past its untapped blockers (Finale's own creature counts: ``have_attackers`` is
    ``attackers`` + 1). Blocked when Deafening Silence's one noncreature spell is spent, or Lavinia caps our noncreature
    spells below X + 2 (the mana value), or ``cap`` (the most X the mana allows) is below X."""
    lv = [int(x) for x in lives if int(x) > 0]
    x = max(10, max(lv, default=0))
    bl = list(blockers) or [0] * len(lv)
    need = sum(1 + int(k) for k in bl[:len(lv)]) if lv else 0
    lk = locks or {}
    blocked = ""
    if not lv:
        blocked = "no living opponent"
    elif lk.get("deafening") and int(lk.get("noncreature_left", 99)) < 1:
        who = lk["deafening"][1] if isinstance(lk.get("deafening"), (tuple, list)) else "an opponent"
        blocked = f"Deafening Silence ({who}): our one noncreature spell this turn is spent"
    elif lk.get("lavinia") is not None and x + 2 > int(lk["lavinia"]):
        blocked = f"Lavinia: Finale's mana value {x + 2} (X={x}) above our {int(lk['lavinia'])} lands"
    elif cap is not None and cap < x:
        blocked = f"X={x} needed, at most {cap} payable"
    return Requirement("finale_x", x, {"G": 2}, x, attackers=need, have_attackers=int(attackers) + 1,
                       blocked=blocked, targets=len(lv))


def finale_x_cap(locks: dict | None) -> int | None:
    """The largest X the opposing locks allow Finale of Devastation (None: no cap; -1: not castable at all)."""
    lk = locks or {}
    if lk.get("deafening") and int(lk.get("noncreature_left", 99)) < 1:
        return -1
    if lk.get("lavinia") is not None:
        return int(lk["lavinia"]) - 2
    return None


def check(offer: ModuleOffer | None, req: Requirement, coloured_from_outside: dict | None = None,
          filters: bool = False) -> tuple[bool, str]:
    """Whether ``offer`` (with mana from outside the loop, ``coloured_from_outside``: colour -> units) covers ``req``.
    An infinite engine alone is never a win: no offer, an offer that is not live, a blocked finisher, or coloured pips
    the engine cannot make (C-only without a filter, G-only for {B}{R}) each fail with the reason."""
    if req.blocked:
        return False, req.blocked
    if offer is None:
        return False, "no engine"
    if not offer.live:
        return False, "engine not live: " + "; ".join(offer.missing())
    if not offer.unbounded:
        return False, f"engine bounded (net {offer.net_per_iteration} an iteration)"
    if req.attackers and req.have_attackers < req.attackers:
        return False, f"{req.attackers} attackers needed past blockers, {req.have_attackers} available"
    outside = dict(coloured_from_outside or {})
    short = []
    for col, n in req.pips.items():
        if offer.produces == FLEX or offer.produces == col:
            continue
        if outside.get(col, 0) >= (n if req.finisher == "ping_outlet" else n):
            continue
        if offer.produces == C and filters:
            continue
        short.append(f"{{{col}}}x{n}")
    if short:
        kind = {C: "colourless only", G: "green only"}.get(offer.produces, offer.produces)
        return False, f"engine makes {kind}: {', '.join(short)} need " + \
            ("a filter" if offer.produces == C else "another source each iteration")
    return True, ""


# ---- wrappers around the existing simulators ----------------------------------------------------------------------

def sisay_offer(m: Any, plan: Any = None) -> ModuleOffer:
    """The Derevi + Emiel engine from ``sisay_convert``'s model (and its simulation, when given). Gaea's Cradle makes
    G, Bloom Tender and Selvala make FLEX (the colours among our permanents; Selvala's split); a blink costs {3}; Derevi
    untaps one permanent a blink (the repeatable source, Mount Doom or a colour source)."""
    from . import sisay_convert as sc
    reps = [s for s in m.sources if s.kind != "one"]
    best = max(reps, key=lambda s: (s.usable, sc._yield(s)), default=None)
    kind = best.kind if best is not None else ""
    produces = {"cradle": G, "bloom": FLEX, "selvala": FLEX}.get(kind, G)
    net = (sc._yield(best) - sc.BLINK) if best is not None else 0
    prereq = [Need("Derevi and Emiel on the battlefield", True),
              Need("a net-positive repeatable source", best is not None and net > 0,
                   "none" if best is None else f"{best.name} nets {net} a blink"),
              Need("the source can be tapped", best is None or best.usable, "summoning sick or locked"),
              Need("an outlet (Mount Doom)", m.doom != "absent" or m.can_fetch,
                   m.doom_gone and f"Mount Doom in the {m.doom_gone}" or "not on the battlefield, Sisay cannot fetch it")]
    if kind == "bloom":
        cols = "".join(sorted(best.colours))
        prereq.append(Need("Bloom Tender makes {B} and {R}", {"B", "R"} <= set(best.colours),
                           f"colours among our permanents: {cols}"))
    outlets = ["Mount Doom"] if m.doom != "absent" else (["Sisay's search for Mount Doom"] if m.can_fetch else [])
    limits = [f"interaction budget {m.budget}", f"life floor {m.floor} for painful sources"]
    if m.protected:
        limits += [f"{n}: {why}" for n, why in m.protected.items()]
    offer = ModuleOffer("sisay", f"derevi_emiel_{kind or 'none'}", produces, net, net > 0 and best is not None,
                        sc.COST["blink"], {"generic": sc.BLINK}, 0, prereq, {"mana": {"generic": sc.BLINK}},
                        frozenset({best.pid} if best is not None else ()), limits, outlets, [],
                        source="sisay_convert.simulate")
    if plan is not None:
        offer.limits.append(f"simulation: {plan.summary()}")
    return offer


def sisay_loops_offer(lp: Any) -> ModuleOffer:
    """The Ioreth / Marvin / Tyvar / Emiel untaps that build the Derevi + Emiel board this turn (``sisay_loops.plan``):
    a bounded module (untaps are finite) whose output is the loop board; its outlet is ``sisay_convert``'s engine."""
    win = bool(getattr(lp, "win", False))
    return ModuleOffer("sisay", "ioreth_marvin_tyvar", FLEX, 0, False, 6, {}, 0,
                       [Need("a loop board this turn", win, getattr(lp, "reason", ""))],
                       {"interactions": int(getattr(lp, "cost", 0) or 0)}, frozenset(), [],
                       ["sisay_convert (Derevi + Emiel)"] if win else [], [], source="sisay_loops.plan")


def kinnan_offer(s: Any, view: Any = None, locks: dict | None = None) -> ModuleOffer | None:
    """Kinnan's engines from the card model (``kinnan.engine``): Kinnan + Basalt Monolith (+1 a cycle), Nyxbloom
    Ancient + Basalt or Grim Monolith; all C only. Outlets: Thrasios on the battlefield (a dig: {4} a card), Finale of
    Devastation in hand (the finisher); a filter (Stonework Packbeast, a green rock the engine casts) turns C into
    Finale's {G}{G}. None without an engine maker and monolith on the battlefield."""
    from . import kinnan as kn
    bf = set(getattr(s, "battlefield", ()) or ())
    makers = [(lid, maker, rock) for lid, maker, rock in (("kinnan_basalt", kn.KINNAN, kn.BASALT),
                                                         ("nyxbloom_basalt", kn.NYX, kn.BASALT),
                                                         ("nyxbloom_grim", kn.NYX, kn.GRIM)) if maker in bf and rock in bf]
    if not makers:
        return None
    lid = kn.engine(s) or makers[0][0]
    rock, untap = kn.ENGINE_ROCK[lid]
    from .model import Src
    tap = kn.amount(s, Src(rock, "C", 4 if rock == kn.GRIM else 3))
    cost = int(untap.strip("{}"))
    net = tap - cost
    rock_up = any(x.name == rock for x in getattr(s, "sources", ()) or ())
    prereq = [Need(f"{rock} untapped or its untap payable", bool(kn.engine(s)), f"{rock} tapped, {untap} not payable"),
              Need("artifact abilities usable", not getattr(s, "artifact_lock", False), "Collector Ouphe / Null Rod")]
    outlets = []
    if kn.THRASIOS in bf:
        outlets.append("Thrasios")
    hand = set(getattr(s, "hand", ()) or ())
    if kn.FINALE in hand:
        outlets.append("Finale of Devastation")
    finishers = []
    if kn.FINALE in hand or kn.FINALE in (getattr(s, "library", ()) or ()):
        finishers.append(f"{kn.FINALE} ({'hand' if kn.FINALE in hand else 'library'})")
    limits = ["the library (Thrasios digs)", "interaction budget"]
    cap = finale_x_cap(locks)
    if cap is not None:
        limits.append("Finale not castable (Deafening Silence)" if cap < 0 else f"Finale X at most {cap} (Lavinia)")
    return ModuleOffer("kinnan", lid, C, net, net > 0, 3, {"C": cost}, 1 if kn.THRASIOS in bf else 0, prereq,
                       {"mana": {} if rock_up else {"C": cost}}, frozenset({rock}), limits, outlets, finishers,
                       source="kinnan.engine")


def rogthras_offers(b: Any) -> list[ModuleOffer]:
    """RogThras's engines from ``rogthras.engines``: Eternal Witness + Snap + Gaea's Cradle and Oboro + Talon Gates +
    Cradle make G (N - 4 / N - 5 an iteration); Squirrel Girl with a mana grant and ability haste makes tokens.
    Outlets: Thrasios on the battlefield (a dig), Finale of Devastation in hand, Samut with Squirrel Girl."""
    from . import rogthras as rg
    out = []
    outlets = []
    if b.has(rg.THRASIOS):
        outlets.append("Thrasios")
    if rg.FINALE in b.hand:
        outlets.append("Finale of Devastation")
    fins = ([f"{rg.FINALE} (hand)"] if rg.FINALE in b.hand else []) + \
        ([f"{rg.SAMUT} (hand)"] if rg.SAMUT in b.hand else []) + [f"{c} (library)" for c in rg.finisher_in_library(b)]
    for e in rg.engines(b):
        produces = TOKENS if e.id == "squirrel_vitality_shangchi" else G
        per = {"snap": 5, "oboro": 5}
        ints = rg.COST.get({"witness_snap_cradle": "snap", "oboro_talon_cradle": "oboro"}.get(e.id, "squirrel"), 5) * 2
        prereq = [Need("pieces in place", not e.why.startswith("missing"), e.why),
                  Need("a net-positive iteration", e.ready, e.why)]
        out.append(ModuleOffer("rogthras", e.id, produces, e.net, e.ready, ints, dict(per) if produces == G else {},
                               0, prereq, {}, frozenset(), [f"interaction budget {b.budget}"], list(outlets), list(fins),
                               source="rogthras.engines"))
    return out


# ---- what the loop must keep: taxes come from the rest --------------------------------------------------------------

def restart_need(ctx: Any, deck: str = "") -> tuple[int, str]:
    """Floating mana the running loop needs kept to make its next iteration (round 9 fresh-09, fresh-11: Smothering
    Tithe's and Esper Sentinel's taxes were paid from the pool, Basalt Monolith stayed tapped and the loop died). Kinnan:
    a tapped monolith's untap ({3} Basalt, {4} Grim) while Kinnan or Nyxbloom Ancient is out. Other decks: 0 (their
    loops pay each iteration from an untapped source: Gaea's Cradle, Bloom Tender, Selvala)."""
    if deck and deck != "kinnan":
        return 0, ""
    me = getattr(getattr(ctx, "view", None), "me", None)
    bf = list(getattr(me, "battlefield", []) or [])
    names = {getattr(p, "name", "") for p in bf}
    if not ({"Kinnan, Bonder Prodigy", "Nyxbloom Ancient"} & names):
        return 0, ""
    best = 0
    why = ""
    for p in bf:
        n = getattr(p, "name", "")
        if n in ("Basalt Monolith", "Grim Monolith") and getattr(p, "tapped", False):
            cost = 3 if n == "Basalt Monolith" else 4
            if n == "Grim Monolith" and "Nyxbloom Ancient" not in names:
                continue
            if best == 0 or cost < best:
                best, why = cost, f"{n}'s untap"
    return best, why


# ---- the record --------------------------------------------------------------------------------------------------

def note(ctx: Any, offer: ModuleOffer | None, req: Requirement | None = None, verdict: str = "") -> dict[str, Any]:
    """The offer, the requirement and the verdict for the decision record (``untap_loop``) and the M0 counter."""
    rec: dict[str, Any] = {}
    if offer is not None:
        rec["offer"] = offer.record()
        try:
            from .metrics import bump
            bump(f"untap_loop.{offer.deck}")
        except Exception:  # noqa: BLE001 - counters are optional
            pass
    if req is not None:
        rec["requirement"] = req.summary()
    if verdict:
        rec["verdict"] = verdict
    mem = getattr(getattr(ctx, "memory", None), "__dict__", None)
    if mem is not None:
        mem["untap_loop_record"] = rec          # player.py puts it in the decision JSON (details["untap_loop"])
    return rec


__all__ = ["Need", "ModuleOffer", "Requirement", "ping_outlet", "finale_x", "finale_x_cap", "check", "sisay_offer",
           "sisay_loops_offer", "kinnan_offer", "rogthras_offers", "restart_need", "note"]


# ---- card roles, read from rules text (combo-execution brief: roles come from card properties, never a name) -------
# Every parser takes the rules lines the bridge or the catalogue gives for a card, so an engine, colour maker, draw
# outlet, tutor or finisher another deck plays is recognised without a new entry here. The win search (win_search.py)
# composes them; an executor for another deck asks the same functions.
import re as _re
from functools import lru_cache as _lru_cache

_COST_TOKEN = (r"(?:\{[^}]+\}|sacrifice [^,:.]+|pay \d+ life|discard [^,:.]+|exile [^,:.]+|"
               r"tap an untapped [^,:.]+ you control|remove [^,:.]+|return [^,:.]+|[+\-\u2212]?[xX\d]+)")
_ABILITY = _re.compile(r"^\s*(?:<i>.*?</i>\s*)?(?:[A-Z][A-Za-z' ]+\s*&mdash;\s*)?(" + _COST_TOKEN +
                       r"(?:(?:, | )?" + _COST_TOKEN + r")*)\s*:\s*(.+)$", _re.I | _re.S)
_WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


@dataclass(frozen=True)
class Ability:
    """One activated ability: its mana cost, the other costs, its effect."""
    mana: str
    tap: bool
    sac: bool
    extra: str                      # costs besides mana, {T} and sacrificing the source ('' none)
    effect: str
    text: str

    @property
    def generic(self) -> int:
        return sum(int(x) for x in _re.findall(r"\{(\d+)\}", self.mana))


def _clean(r: Any) -> str:
    return _re.sub(r"<br>|<i>|</i>|&bull", " ", str(r)).strip()


@_lru_cache(maxsize=4096)
def _abilities(rules: tuple) -> tuple:
    out = []
    for r in rules:
        t = _clean(r)
        m = _ABILITY.match(t)
        if not m:
            continue
        cost, eff = m.group(1), m.group(2).strip()
        mana = "".join(s for s in _re.findall(r"\{[^}]+\}", cost) if s.upper() not in ("{T}", "{Q}", "{THIS}"))
        low = cost.lower()
        sac = bool(_re.search(r"sacrifice (\{this\}|this|it)", low))
        rest = _re.sub(r"\{[^}]+\}|sacrifice (\{this\}|this \w+|this|it)|[, ]", "", low)
        out.append(Ability(mana, "{t}" in low, sac, rest, eff, t))
    return tuple(out)


def abilities(rules: Iterable[Any]) -> tuple:
    return _abilities(tuple(str(r) for r in rules or ()))


@dataclass(frozen=True)
class Rock:
    """A permanent that taps for a fixed amount of mana and untaps for generic mana: the body of a mana engine."""
    makes: str                      # the symbols one tap makes: 'CCC'
    untap: int


def untap_rock(rules: Iterable[Any]) -> Rock | None:
    makes, untap = "", None
    for a in abilities(rules):
        low = a.effect.lower()
        if a.tap and not a.mana and not a.sac and not a.extra and low.startswith("add {"):
            syms = "".join(_re.findall(r"\{([WUBRGC])\}", a.effect.split(".")[0]))
            makes = syms if len(syms) > len(makes) else makes
        elif not a.tap and not a.sac and not a.extra and _re.match(r"untap (\{this\}|this|it)(?!\w)", low) and a.mana \
                and not _re.search(r"\{[WUBRGC]", a.mana):
            untap = a.generic
    return Rock(makes, untap) if makes and untap is not None else None


def tap_bonus(rules: Iterable[Any]) -> int:
    """Mana added each time we tap a nonland permanent for mana (Kinnan)."""
    return _tap_bonus(tuple(rules or ()))


@_lru_cache(maxsize=4096)
def _tap_bonus(rules: tuple) -> int:
    return sum(1 for r in rules or () if _re.search(
        r"whenever you tap a (nonland )?permanent for mana, add (one|an additional) mana", _clean(r).lower()))


def tap_multiplier(rules: Iterable[Any]) -> int:
    """What our taps for mana are multiplied by: 3 for 'it produces three times as much', else 1."""
    return _tap_multiplier(tuple(rules or ()))


@_lru_cache(maxsize=4096)
def _tap_multiplier(rules: tuple) -> int:
    for r in rules or ():
        low = _clean(r).lower()
        if _re.search(r"if you tap a permanent for mana, it produces three times as much", low):
            return 3
        if _re.search(r"if you tap a permanent for mana, it produces twice as much", low):
            return 2
    return 1


def engine_net(rock: Rock | None, bonus: int, multiplier: int) -> int:
    """Mana one tap-and-untap of ``rock`` nets under our tap bonuses and multipliers (0 or less: no engine)."""
    if rock is None:
        return 0
    return len(rock.makes) * multiplier + bonus - rock.untap


@dataclass(frozen=True)
class Converter:
    """Turns generic mana into coloured mana: ``repeat`` without tapping (Stonework Packbeast), or once by
    sacrificing itself for X Treasures (Treasure Vault, ``treasures``: X costs ``cost`` times X)."""
    cost: int
    repeat: bool = True
    treasures: bool = False
    colours: str = "WUBRG"
    land: bool = False


def converter(rules: Iterable[Any]) -> Converter | None:
    for a in abilities(rules):
        low = a.effect.lower()
        if not a.tap and not a.sac and not a.extra and a.generic and not _re.search(r"\{[WUBRG]", a.mana):
            if _re.match(r"add one mana of any colou?r\b", low):
                return Converter(a.generic)
            m = _re.match(r"add \{([wubrg])\}\.?$", low)
            if m:
                return Converter(a.generic, colours=m.group(1).upper())
        if a.sac and "{x}" in a.mana.lower() and _re.search(r"create x treasure tokens", low):
            return Converter(a.mana.lower().count("{x}"), repeat=False, treasures=True)
    return None


@dataclass(frozen=True)
class DrawOutlet:
    """A mana sink that draws: an ability without {T} (``cost`` a card), or a spell whose X draws (``x_per_card``)."""
    cost: str
    everyone: bool = False          # each player draws
    asks: bool = False              # the ability asks something each time (Thrasios' scry)
    x_per_card: int = 0             # X a card: Wan Shi Tong draws half X when he enters
    text: str = ""


def draw_outlet(rules: Iterable[Any]) -> DrawOutlet | None:
    for a in abilities(rules):
        low = a.effect.lower()
        if a.tap or a.sac or a.extra or not a.mana:
            continue
        if _re.match(r"draw (a|two|three|one) cards?\.?$", low):
            return DrawOutlet(a.mana, text=a.text)
        if _re.match(r"each player draws a card\.?$", low):
            return DrawOutlet(a.mana, everyone=True, text=a.text)
        if "reveal the top card of your library" in low and "draw a card" in low:
            return DrawOutlet(a.mana, asks="scry" in low, text=a.text)
    text = " ".join(_clean(r) for r in rules or ()).lower()
    m = _re.search(r"enters, .*?draw (half )?x cards", text)
    if m:
        return DrawOutlet("{X}", x_per_card=2 if m.group(1) else 1)
    return None


@dataclass(frozen=True)
class Digger:
    """'Look at the top N cards ... put a creature card from among them onto the battlefield' with the rest put on the
    bottom: repeated with unbounded mana it reaches every card it may take."""
    cost: str
    look: int
    not_subtype: str = ""
    text: str = ""


def digger(rules: Iterable[Any]) -> Digger | None:
    for a in abilities(rules):
        m = _re.search(r"look at the top (\w+) cards of your library\. you may put an? (?:non-(\w+) )?creature card from "
                       r"among them onto the battlefield\. put the rest on the bottom", a.effect.lower())
        if m and a.mana and not a.tap and not a.sac and not a.extra:
            return Digger(a.mana, _WORDS.get(m.group(1), 1), (m.group(2) or "").capitalize(), a.text)
    return None


@dataclass(frozen=True)
class Tutor:
    """A search of our library. ``mode``: 'spell', 'enters' (a creature's trigger), 'ability' (activated: Moonsilver
    Key), 'transmute', 'loyalty'. ``want``: predicates on the card found (types, colour, a mana ability, nonhuman,
    subtypes). ``mv``: None any, 'X' up to the X paid, 'same' this card's, or an exact number. ``dest``: 'hand' or
    'battlefield'. ``give``: what is sacrificed ('artifact', 'land', '')."""
    mode: str
    cost: str = ""
    types: tuple = ()
    colour: str = ""
    mana_ability: bool = False
    basic: bool = False
    not_subtype: str = ""
    mv: Any = None
    dest: str = "hand"
    give: str = ""
    difference: bool = False        # Transmute Artifact: the mana value difference is paid as {X}
    tap: bool = False
    text: str = ""

    def finds(self, card: dict[str, Any] | None, x: int = 10 ** 6, own_mv: int = 0) -> bool:
        if not card:
            return False
        types = set(card.get("types") or [])
        rules = card.get("rules") or []
        if self.mana_ability:
            basic = "Basic" in (card.get("supertypes") or [])
            has = any(a.effect.lower().startswith("add ") for a in abilities(rules))
            return ("Artifact" in types and has) or ("Land" in types and basic)
        if self.types and not set(self.types) & types:
            return False
        if self.colour and self.colour not in card_colours(card):
            return False
        if self.not_subtype and self.not_subtype in (card.get("subtypes") or []):
            return False
        v = int(card.get("mana_value") or 0)
        if self.mv == "X":
            return v <= x
        if self.mv == "same":
            return v == own_mv
        if isinstance(self.mv, int):
            return v == self.mv
        return True


def card_colours(card: dict[str, Any] | None) -> frozenset:
    """A card's colours: its mana cost's, none for devoid."""
    if parts.on("card_facts"):
        return K.of(card).colours
    return _card_colours(str((card or {}).get("mana_cost") or ""), tuple((card or {}).get("rules") or ()))


@_lru_cache(maxsize=4096)
def _card_colours(cost: str, rules: tuple) -> frozenset:
    if any(_clean(r).lower().startswith("devoid") for r in rules):
        return frozenset()
    return frozenset(c for c in "WUBRG" if _re.search(r"\{[^}]*" + c + r"[^}]*\}", cost))


_COLOUR_NAMES = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_SEARCH = _re.compile(r"search your library (?:and/or graveyard )?for an? (.*?)card(.*?)(?:, |\. )(.*)$", _re.S)


def _search(text: str, mode: str, cost: str, whole: str, tap: bool = False) -> Tutor | None:
    m = _SEARCH.search(text)
    if not m:
        return None
    what, limit, rest = m.group(1), m.group(2), m.group(3)
    if mode != "transmute" and "same mana value" not in limit and not what.strip() and not limit.strip():
        types: tuple = ()
    else:
        types = tuple(t.capitalize() for t in ("artifact", "creature", "enchantment", "land", "instant", "sorcery")
                      if _re.search(r"(?<!non)\b" + t, what))
    colour = next((s for w, s in _COLOUR_NAMES.items() if w in what), "")
    nots = _re.search(r"non-(\w+)", what)
    mv: Any = None
    if "same mana value" in limit:
        mv = "same"
    elif "mana value x or less" in limit:
        mv = "X"
    else:
        n = _re.search(r"mana value (\d+)$", limit.strip())
        mv = int(n.group(1)) if n else None
        if mv is None and "mana value" in limit:
            return None                     # a limit not understood is no tutor
    dest = "battlefield" if "onto the battlefield" in rest or "onto the battlefield" in limit else "hand"
    if dest == "hand" and "into your hand" not in rest and "into your hand" not in limit:
        return None                         # to the top of the library or the graveyard: not found this turn
    given = _re.search(r"(?:additional cost to cast this spell, |^|[.\s])sacrifice an? (artifact|land|creature)(?=[.\s])",
                       "" if "bargain" in whole else whole)
    give = given.group(1) if given else ""
    return Tutor(mode, cost, types, colour, "with a mana ability" in limit, "basic land" in limit,
                 (nots.group(1).capitalize() if nots else ""), mv, dest, give, "you may pay {x}" in whole, tap, whole[:80])


def tutors(card: dict[str, Any] | None) -> tuple:
    """Every way this card searches the library for a card we can use this turn."""
    if not card:
        return ()
    return _tutors(str(card.get("mana_cost") or ""), tuple(card.get("types") or []),
                   tuple(str(r) for r in card.get("rules") or []))


@_lru_cache(maxsize=2048)
def _tutors(cost: str, types: tuple, rules: tuple) -> tuple:
    texts = [_clean(r) for r in rules]
    whole = " ".join(texts).lower()
    if "discard a card at random" in whole:
        return ()                               # Gamble: the card found may be the one discarded
    out = []
    spell = bool({"Instant", "Sorcery"} & set(types))
    for t in texts:
        low = t.lower()
        if "search your library" not in low:
            continue
        m = _re.match(r"transmute ((?:\{[^}]+\})+)", low)
        if m:
            got = _search(low.replace("same mana value as this card", "same mana value"), "transmute", m.group(1).upper(), low)
            if got:
                out.append(got)
            continue
        ab = abilities([t])
        if ab:
            a = ab[0]
            if a.mana and not a.extra:
                got = _search(a.effect.lower(), "ability", a.mana, low, a.tap)
            elif _re.match(r"^[-\u2212]x$", a.extra):
                got = _search(a.effect.lower(), "loyalty", "", low)
            else:
                got = None
            if got:
                out.append(got)
            continue
        if spell:
            got = _search(low, "spell", cost, whole)
        elif _re.search(r"when \{this\} enters", low):
            got = _search(low, "enters", cost, low)
        else:
            got = None
        if got:
            out.append(got)
    return tuple(out)


@dataclass(frozen=True)
class Finisher:
    """A spell that gives our creatures +X/+X and haste from ``min_x`` on, and may put a creature onto the
    battlefield first (Finale of Devastation)."""
    cost: str
    min_x: int
    fetches: bool = False


def finisher(card: dict[str, Any] | None) -> Finisher | None:
    if not card or not {"Instant", "Sorcery"} & set(card.get("types") or []):
        return None
    whole = " ".join(_clean(r) for r in card.get("rules") or []).lower()
    m = _re.search(r"if x is (\d+) or more, creatures you control get \+x/\+x and gain haste", whole)
    if not m:
        return None
    return Finisher(str(card.get("mana_cost") or ""), int(m.group(1)),
                    bool(_re.search(r"for a creature card with mana value x or less and put it onto the battlefield", whole)))


@dataclass(frozen=True)
class Clone:
    """A permanent that enters (or becomes, for ``cost``) a copy: ``of`` the types it may copy (empty: any nonland
    permanent), ``theirs`` only an opponent's."""
    of: tuple = ()
    theirs: bool = False
    creature: bool = True           # the copy of a creature is a creature that can attack
    cost: str = ""                  # an activated copy (Mirage Mirror), '' for one that enters as a copy


def clone(rules: Iterable[Any]) -> Clone | None:
    for r in rules or ():
        low = _clean(r).lower()
        m = _re.search(r"you may have \{this\} enter as a copy of (?:any|a|an) (.+?)(?: on the battlefield|, except|\.|$)", low)
        cost = ""
        if not m:
            m = _re.match(r"((?:\{[^}]+\})+): \{this\} becomes a copy of target (.+?) until end of turn", low)
            if m:
                cost, what = m.group(1).upper(), m.group(2)
            else:
                continue
        else:
            what = m.group(1)
        theirs = "an opponent controls" in low
        types = tuple(t.capitalize() for t in ("artifact", "creature", "enchantment", "land") if _re.search(r"(?<!non)" + t, what))
        return Clone(types, theirs, "loses all other card types" not in low, cost)
    return None


def spell_bounce(rules: Iterable[Any]) -> bool:
    """'Whenever you cast a spell, choose up to one: ... return target nonland permanent to its owner's hand'
    (Hullbreaker Horror): one permanent returned a spell cast."""
    low = " ".join(_clean(r) for r in rules or ()).lower()
    return "whenever you cast a spell" in low and "return target nonland permanent to its owner's hand" in low


def untap_all(card: dict[str, Any] | None) -> bool:
    return bool(card) and any(_re.match(r"untap all (nonland )?permanents you control\.?$", _clean(r).lower())
                              for r in card.get("rules") or [])


# ---- blink engines and their outlets -------------------------------------------------------------------------------------
# Emiel with Derevi, a haste giver or two Ioreths; Mount Doom, Gleaming Splendor (csi/win_loops.py).

def blinker(rules: Iterable[Any]) -> str:
    """The mana of a repeatable 'Exile another target creature you control, then return it' ability ('' without one)."""
    return next((a.mana for a in abilities(rules) if a.mana and not a.tap and not a.sac and not a.extra and _re.match(
        r"exile another target creature you control, then return it to the battlefield", a.effect.lower())), "")


def enter_untapper(rules: Iterable[Any]) -> bool:
    """'Whenever {this} enters ..., you may tap or untap target permanent' (Derevi)."""
    return any(_re.search(r"when(ever)? \{this\} enters\b.*\byou may (tap or )?untap target permanent", _clean(r).lower())
               for r in rules or ())


@dataclass(frozen=True)
class Outlet:
    """A repeatable ability that ends the game a step at a time: ``damage`` to each opponent, or ``draws`` for two players."""
    cost: str
    tap: bool = False
    damage: int = 0
    draws: int = 0
    text: str = ""


def outlet(rules: Iterable[Any]) -> Outlet | None:
    for a in abilities(rules):
        low = a.effect.lower()
        if not a.mana or a.sac or a.extra:
            continue
        m = _re.match(r"(?:\{this\}|it) deals (\d+) damage to each opponent\.?$", low)
        if m:
            return Outlet(a.mana, a.tap, damage=int(m.group(1)), text=f"deals {m.group(1)} damage to each opponent")
        if not a.tap and _re.match(r"two target players each draw a card\.?$", low):
            return Outlet(a.mana, draws=2, text="target players each draw a card")
    return None


def legend_search(rules: Iterable[Any]) -> str:
    """The mana of 'Search your library for a legendary permanent card with mana value less than {this}'s power, put that card
    onto the battlefield' ('' without it)."""
    return next((a.mana for a in abilities(rules) if a.mana and not a.tap and not a.sac and not a.extra and _re.search(
        r"search your library for a legendary permanent card with mana value less than \{this\}'s power, put that card onto "
        r"the battlefield", a.effect.lower())), "")


def legend_twiddler(rules: Iterable[Any]) -> bool:
    """'{T}: Untap two other target legendary creatures' (Ioreth)."""
    return any(a.tap and not a.mana and not a.sac and a.effect.lower().startswith("untap two other target legendary creatures")
               for a in abilities(rules))


def grave_mana(rules: Iterable[Any]) -> bool:
    """'{T}: Exile target land card from a graveyard. Add one mana of any color' (Deathrite Shaman): it uses the stack."""
    return any(a.tap and not a.mana and not a.sac and _re.match(
        r"exile target land card from a graveyard\. add one mana of any color", a.effect.lower()) for a in abilities(rules))


def legend_crew(rules: Iterable[Any]) -> bool:
    """'Tap an untapped legendary creature you control: Add one mana of any color' (Relic of Legends)."""
    return any(_re.match(r"tap an untapped legendary creature you control: add one mana of any color", _clean(r).lower())
               for r in rules or ())


def creature_ability_wild(rules: Iterable[Any]) -> bool:
    """'You may spend mana as though it were mana of any color to activate abilities of creatures you control'."""
    return any("spend mana as though it were mana of any color to activate abilities of creatures you control" in _clean(r).lower()
               for r in rules or ())


def ability_haste(rules: Iterable[Any]) -> bool:
    """Our creatures' {T} abilities work the turn they enter (Samut, Shang-Chi, Tyvar)."""
    return any(_re.search(r"^creatures you control have haste|activate abilities of creatures you control as though those "
                          r"creatures had haste", _clean(r).lower()) for r in rules or ())


def borrows_abilities(rules: Iterable[Any]) -> bool:
    """Marvin: it has the activated abilities of our other creatures."""
    return any("has all activated abilities of creatures you control that don't have the same name" in _clean(r).lower()
               for r in rules or ())


def draw_tribute(rules: Iterable[Any]) -> int:
    """The {N} an opponent pays or we get a Treasure for each card it draws (Smothering Tithe: 2), 0 without it."""
    for r in rules or ():
        m = _re.search(r"whenever an opponent draws a card, that player may pay \{(\d+)\}\. if the player doesn't, you create a "
                       r"treasure token", _clean(r).lower())
        if m:
            return int(m.group(1))
    return 0


def no_enter_triggers(rules: Iterable[Any]) -> bool:
    """Torpor Orb and its kind: a creature entering causes no triggers."""
    return any(_re.search(r"creatures? entering( the battlefield)?( or dying)? (don't|doesn't) cause abilities", _clean(r).lower())
               for r in rules or ())
