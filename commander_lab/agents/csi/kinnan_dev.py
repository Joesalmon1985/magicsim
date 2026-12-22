"""Kinnan development planner: works back from the win the Kinnan loop executor (specialist._kinnan_step) finishes,
and decides what the turn's mana and tutors are for (training round 5, tr-r05: F-060 / F-068, K5, K8, K10, K11).

The lines (decks/benchmark/cedh-pod-v1/kinnan.txt, data/cedh/lines.toml, kinnan.py)
-----------------------------------------------------------------------------------
* engine: Kinnan, Bonder Prodigy + Basalt Monolith (tap for 3, Kinnan adds 1, untap for 3: one more each cycle);
  Nyxbloom Ancient + Basalt Monolith or Grim Monolith. Colourless only.
* outlets: Thrasios, Triton Hero ({4}: scry, then a land onto the battlefield or a draw) draws the library down to
  Finale of Devastation; Finale of Devastation (X from the engine, {G}{G} from coloured sources or a filter):
  our creatures get +X/+X and haste. Stonework Packbeast ('{2}: Add one mana of any color') turns the engine's
  colourless into any colour: Kinnan's own dig ({5}{G}{U}, a non-Human creature from the top five onto the
  battlefield) then runs as often as wanted and finds Thrasios.
* tutors in the list: Reshape, Transmute Artifact, Tezzeret the Seeker (-X: onto the battlefield), Fabricate,
  Trophy Mage (mana value 3) for the monolith; Green Sun's Zenith, Chord of Calling, Nature's Rhythm, Invasion of
  Ikoria for Thrasios. Finale is the outlet and is never spent as a tutor while the engine line needs it.

Rules (our turn, main phase, our priority)
------------------------------------------
1. Kinnan is cast from the command zone as soon as the engine offers it.
2. A missing monolith: cast from hand; else Tezzeret the Seeker's -X when Tezzeret is on the battlefield with the
   loyalty for it (tr-r05 ia bf73, 5d18, 6327, gf 4db9: cast 'to tutor for Basalt' and the -X never activated);
   else the first offered artifact tutor.
3. A missing outlet (no Thrasios on the battlefield, no Finale in hand): Thrasios from hand, else a creature tutor.
4. With a step above available, speculative digs (Prophet of Distortion, Faerie Mastermind, Thrasios without the
   engine, Kinnan's dig) are vetoed (level 4). With none, Kinnan's dig is used while a piece is missing.
5. Every tutor's search picks the nearest missing piece (gf 4db9 row 241: Reshape took Arcane Signet).
6. Under Deafening Silence the turn's one noncreature spell is the plan's: Finale with the engine live, else the
   monolith, else the tutor for it (tr-r05 ia 075f row 611: Fellwar Stone mid-loop, Finale never castable).
7. A tapped monolith is not untapped with Finale's green sources unless {G}{G} is still there afterwards
   (tr-r05 gf 892b row 163).
8. Finale's search during the Kinnan loop takes an evasive creature (tr-r05 ia 7a81: Badgermole Cub; two of three
   opponents died behind blockers).
Steps are recommended at level 5 (above the reference's general development), Tezzeret's activation at level 3.
The plan is recorded in the decision details as `kinnan_dev` (line, missing, next step, turns to engine).
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import kinnan as kn

TEZZERET = "Tezzeret the Seeker"
PACKBEAST = "Stonework Packbeast"
MV = {kn.BASALT: 3, kn.GRIM: 2, PACKBEAST: 2, kn.THRASIOS: 2}
ARTIFACT_TUTORS = ("Reshape", "Transmute Artifact", "Fabricate", "Trophy Mage", TEZZERET)
CREATURE_TUTORS = ("Green Sun's Zenith", "Chord of Calling", "Nature's Rhythm", "Invasion of Ikoria")
SAC_TUTORS = ("Reshape", "Transmute Artifact")          # an artifact of ours is their additional cost
DIGS = ("Prophet of Distortion", "Faerie Mastermind")
STEP = 200.0
# library searches only (Reshape/Transmute/Fabricate 'Select an artifact card', Finale/Chord 'Select a creature card',
# Green Sun's Zenith, Kinnan's dig); never 'Select a card' (discards, graveyards)
_SEARCH = re.compile(r"^select an? (artifact|creature|green creature|non-human creature) card"
                     r"( with mana value .*| \(to put onto the battlefield\))?$", re.I)


def _name(c: dict) -> str:
    return str(c.get("name") or c.get("description") or "")


def _mem(ctx: Context) -> dict:
    m = ctx.memory.__dict__.setdefault("kinnan_dev", {})
    if m.get("turn") != ctx.view.turn:
        m.clear()
        m["turn"] = ctx.view.turn
    return m


def is_kinnan(ctx: Context) -> bool:
    st = getattr(getattr(ctx, "csi", None), "state", None)
    return getattr(st, "deck", "") == "kinnan" or getattr(getattr(ctx, "cedh", None), "deck", None) == "kinnan"


def _state(ctx: Context):
    return getattr(getattr(ctx, "csi", None), "state", None)


def _bf(ctx: Context) -> dict[str, Any]:
    return {p.name: p for p in ctx.view.me.battlefield}


def _library(ctx: Context, s) -> set[str]:
    if s is not None and s.library:
        return set(s.library)
    st = getattr(ctx, "cedh", None)
    return set(getattr(getattr(st, "zones", None), "library_assumed", ()) or ())


def _offered(ctx: Context, name: str, action: str | None = None, text: str = "") -> dict | None:
    for c in ctx.choices or []:
        if _name(c) != name or (action and c.get("action") != action):
            continue
        if text and not any(text in str(a) for a in c.get("playable_abilities") or []):
            continue
        return c
    return None


def kinnan_cast_choice(ctx: Context) -> dict | None:
    return _offered(ctx, kn.KINNAN, "activate", "Cast ")


def affordable(ctx: Context, s, name: str, extra: int = 0) -> bool:
    """The model can pay ``name`` (the commander with its tax) plus ``extra`` generic now. The engine offers spells
    its own payment check passes (tr-r05 gf 7d1f row 64 offered Kinnan with three mana and a filter); no model
    state: trust the offer."""
    from .model import card_cost, card_types, pay, parse, Cost
    if s is None:
        return True
    cmd = dict(getattr(s, "command", ()) or ())
    cost = parse(cmd[name]) if name in cmd else card_cost(name, getattr(ctx, "catalogue", None))
    if extra:
        cost = Cost(cost.pips, cost.generic + extra, cost.life_pips)
    if pay(s, cost) is not None:
        return True
    # the mana the model's sources leave out: this turn's land drop (an untapped land or a fetch in hand) and a
    # spirit guide in hand, toward the generic part (game 5 82bd Kinnan2 row 163: Breeding Pool and City of Brass
    # untapped, Scalding Tarn and Elvish Spirit Guide in hand; Basalt Monolith read as unaffordable and the ramp
    # adviser cast Stonework Packbeast instead)
    cat = getattr(ctx, "catalogue", None)
    hand = list(getattr(s, "hand", ()) or ())
    bonus = sum(1 for h in hand if h in ("Elvish Spirit Guide", "Simian Spirit Guide"))
    if getattr(s, "land_drop", False) and getattr(s, "my_turn", True) and any(
            "Land" in card_types(h, cat) and not ((cat.get(h) if cat is not None else None) or {}).get("enters_tapped")
            for h in hand):
        bonus += 1
    if bonus and cost.generic:
        cut = Cost(cost.pips, max(0, cost.generic - bonus), cost.life_pips)
        return pay(s, cut) is not None
    return False


def _pos(ctx: Context) -> Any:
    """The win search's reading of the board (exact payments), or None without a catalogue."""
    from . import win_search
    from .specialist import _commander_cost
    if getattr(ctx, "catalogue", None) is None:
        return None
    hit = getattr(ctx, "_kinnan_pos", None)
    if hit is None:
        deck = {h.name for h in ctx.view.hand} | set(_library(ctx, _state(ctx)))
        hit = ctx._kinnan_pos = win_search.position(ctx, deck, (kn.KINNAN,), commander_cost=_commander_cost,  # type: ignore[attr-defined]
                                                    goldfish=bool(ctx.p("csi_goldfish", 0)))
        hit.main = True
    return hit


def tutor_way(ctx: Context, s, tutor: str, target: str) -> Any:
    """How ``tutor`` reaches ``target`` now with its whole cost paid (win_search.Step), True when only the land drop
    still to come decides it, or None. tr-r10: five Kinnan seats cast Transmute Artifact, Nature's Rhythm or Invasion
    of Ikoria with nothing left for the difference or X, and the tutor (once Basalt Monolith too) was gone."""
    from . import win_search
    pos = _pos(ctx)
    if pos is None:
        return affordable(ctx, s, tutor, MV.get(target, 0) if tutor in ("Green Sun's Zenith", "Reshape") else 0) or None
    ways = win_search.tutor_ways(pos, tutor, target)
    if ways:
        return ways[0]
    if any(c.get("action") == "land" for c in ctx.choices or []):
        for n in sorted({_name(c) for c in ctx.choices if c.get("action") == "land"}):
            q = pos.copy()
            q.drop(n)
            win_search._enter_land(q, n)
            if win_search.tutor_ways(q, tutor, target):
                return True
    return None


def kinnan_dig_choice(ctx: Context) -> dict | None:
    return _offered(ctx, kn.KINNAN, "activate", "{5}{G}{U}")


def rock_needed(bf: dict) -> str | None:
    """The monolith the engine lacks ('' when the engine's rock is out), Basalt for Kinnan, Grim also with Nyxbloom."""
    if kn.BASALT in bf or (kn.NYX in bf and kn.GRIM in bf):
        return None
    return kn.BASALT


def tezzeret_step(ctx: Context, s) -> tuple[dict, str, int] | None:
    """(choice, monolith, X) when Tezzeret the Seeker's -X can put the missing monolith onto the battlefield now."""
    bf = _bf(ctx)
    tz = bf.get(TEZZERET)
    if tz is None:
        return None
    lib = _library(ctx, s)
    loyalty = int((tz.counters or {}).get("loyalty", 0) or 0)
    rock = rock_needed(bf)
    want = [r for r in ((rock,) if rock else ()) + ((kn.GRIM,) if kn.NYX in bf and kn.GRIM not in bf else ())
            if r in lib and MV[r] <= loyalty]
    if not want:
        return None
    c = _offered(ctx, TEZZERET, "activate")
    if c is None:
        return None
    return c, want[0], MV[want[0]]


def plan(ctx: Context, s) -> dict[str, Any]:
    """The line, its missing pieces and the next step this decision (a choice from ctx.choices or None)."""
    bf = _bf(ctx)
    hand = {h.name for h in ctx.view.hand}
    lib = _library(ctx, s)
    maker = kn.KINNAN in bf or kn.NYX in bf
    rock = rock_needed(bf)
    finale = kn.FINALE in hand
    outlet = kn.THRASIOS in bf or finale
    missing = [p for p, ok in ((kn.KINNAN, maker), (rock or "", rock is None), ("outlet", outlet)) if not ok and p]
    line = "kinnan_basalt_finale" if finale else "kinnan_basalt_thrasios"
    if kn.NYX in bf and kn.GRIM in bf:
        line = line.replace("kinnan_basalt", "nyxbloom_grim")
    nxt: tuple[str, dict | None, str] = ("", None, "")      # (label, choice, why)
    reach = set()
    c = kinnan_cast_choice(ctx)
    if not maker and c is not None and affordable(ctx, s, kn.KINNAN):
        nxt = (f"cast {kn.KINNAN}", c, "Kinnan as early as mana allows: the deck's mana engine and half the combo")
        reach.add(kn.KINNAN)
    if rock:
        tz = tezzeret_step(ctx, s)
        cast = _offered(ctx, rock, "cast") if affordable(ctx, s, rock) else None
        tut = next((t for t in ARTIFACT_TUTORS if _offered(ctx, t, "cast") and rock in lib
                    and (tutor_way(ctx, s, t, rock) if t != TEZZERET else affordable(ctx, s, t))
                    and (t not in SAC_TUTORS or _sac_ok(bf)) and not (t == "Trophy Mage" and MV[rock] != 3)), None)
        step = None
        if tz is not None:
            step = (f"activate {TEZZERET} -X={tz[2]} -> {tz[1]}", tz[0], "Tezzeret on the battlefield is a step: "
                    f"-X puts {tz[1]} onto the battlefield")
        elif cast is not None:
            step = (f"cast {rock}", cast, "the engine's monolith from hand")
        elif tut is not None:
            step = (f"cast {tut} -> {rock}", _offered(ctx, tut, "cast"), f"the nearest missing piece is {rock}")
        if step is not None:
            reach.add(rock)
            if nxt[1] is None:
                nxt = step
    if not outlet:
        cast = _offered(ctx, kn.THRASIOS, "cast") if affordable(ctx, s, kn.THRASIOS) else None
        tut = next((t for t in CREATURE_TUTORS if _offered(ctx, t, "cast") and kn.THRASIOS in lib
                    and tutor_way(ctx, s, t, kn.THRASIOS)), None)
        step = None
        if cast is not None:
            step = (f"cast {kn.THRASIOS}", cast, "the outlet from hand")
        elif tut is not None:
            step = (f"cast {tut} -> {kn.THRASIOS}", _offered(ctx, tut, "cast"), "the nearest missing piece is the "
                    "outlet (Thrasios)")
        if step is not None:
            reach.add("outlet")
            if nxt[1] is None:
                nxt = step
    if nxt[1] is None and missing and kn.KINNAN in bf:
        dig = kinnan_dig_choice(ctx)
        if dig is not None and dig_affordable(ctx, s):
            nxt = ("activate Kinnan's dig", dig, "nothing better: Kinnan's dig for a non-Human creature (Thrasios, "
                   "Nyxbloom Ancient)")
    unreachable = [m for m in missing if m not in reach]
    turns = 0 if not missing else (0 if not unreachable else 1 + max(0, len(unreachable) - 1))
    return {"line": line, "missing": missing, "next": nxt[0], "why": nxt[2], "turns_to_engine": turns,
            "_choice": nxt[1]}


def _dig_payment(ctx: Context) -> Any:
    """Kinnan's dig as an ability: mana that only casts spells (Delighted Halfling's colour) is no part of it. tr-r10:
    three digs of two seats were paid with it and rolled back."""
    from . import win_search
    pos = _pos(ctx)
    ways = win_search.pays(pos, "{5}{G}{U}", ability=True) if pos is not None else []
    return ways[0] if ways else None


def dig_affordable(ctx: Context, s) -> bool:
    """Kinnan's dig ({5}{G}{U}) payable now: the model's sources plus an untapped Basalt Monolith's {C}{C}{C} and
    Kinnan's extra {C} (the model leaves the monolith out of its sources)."""
    from .model import pay, parse, Cost
    if _pos(ctx) is not None:
        return _dig_payment(ctx) is not None
    if s is None:
        return True
    cost = parse("{5}{G}{U}")
    bf = _bf(ctx)
    if kn.BASALT in bf and not bf[kn.BASALT].tapped:
        cost = Cost(cost.pips, max(0, cost.generic - 4), cost.life_pips)
    return pay(s, cost) is not None


def engine_live(ctx: Context) -> bool:
    """From the view: a mana maker and its monolith on the battlefield, the monolith untapped or its untap in our
    pool (the model leaves an untapped Basalt out of its sources: tr-r05 ia 075f row 611 mid-loop read 'no engine')."""
    from ..competitive.combo import pool
    bf = _bf(ctx)
    floating = sum(pool(ctx).values())
    for maker, rock, untap in ((kn.KINNAN, kn.BASALT, 3), (kn.NYX, kn.BASALT, 3), (kn.NYX, kn.GRIM, 4)):
        if maker in bf and rock in bf and (not bf[rock].tapped or floating >= untap):
            return True
    return False


def _sac_ok(bf: dict) -> bool:
    return any(n in kn.SACRIFICEABLE for n in bf)


def _record(ctx: Context, p: dict[str, Any], acted: str = "") -> None:
    rec = {k: v for k, v in p.items() if not k.startswith("_")}
    if acted:
        rec["acted"] = acted
    ctx.kinnan_dev = rec  # type: ignore[attr-defined]


def guards(spec: Any, ctx: Context) -> list[Recommendation]:
    """Vetoes that hold at any priority: Deafening Silence's one noncreature spell, Finale's green kept from an
    untap (rules 6, 7)."""
    if not is_kinnan(ctx) or ctx.kind != "priority":
        return []
    s = _state(ctx)
    out: list[Recommendation] = []
    out += _silence(spec, ctx, s)
    out += _green_untap(spec, ctx, s)
    out += _short_tutors(spec, ctx, s)
    return out


def _short_tutors(spec: Any, ctx: Context, s) -> list[Recommendation]:
    """A tutor whose whole cost reaches no part of a win now is held, whoever proposes it (another adviser cast
    Transmute Artifact with no artifact to sacrifice, tr-r10 fresh-04)."""
    if not ctx.p("kinnan_hold_tutors", 1) or not ctx.view.my_turn or _pos(ctx) is None or engine_live(ctx):
        return []
    out = []
    for c in ctx.choices or []:
        n = _name(c)
        if c.get("action") == "cast" and n in SAC_TUTORS + CREATURE_TUTORS and n != kn.FINALE \
                and tutor_way(ctx, s, n, "") is None:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {n} is held: its whole cost reaches "
                                "no part of the win yet", csi_level=2))
    return out


def _silence(spec: Any, ctx: Context, s) -> list[Recommendation]:
    from .rogthras import read_locks
    lk = read_locks(ctx)
    if not lk.get("deafening") or lk.get("noncreature_left", 0) < 1:
        return []
    hand = {h.name for h in ctx.view.hand}
    bf = _bf(ctx)
    key = None
    if kn.FINALE in hand and (engine_live(ctx) or (s is not None and kn.engine(s))):
        key = kn.FINALE
    elif rock_needed(bf) and rock_needed(bf) in hand:
        key = rock_needed(bf)
    elif rock_needed(bf):
        key = next((t for t in ARTIFACT_TUTORS if t in hand and t not in ("Trophy Mage", TEZZERET)), None)
    if key is None:
        return []
    cat = getattr(ctx, "catalogue", None) or {}
    out = []
    for c in ctx.choices or []:
        n = _name(c)
        if c.get("action") != "cast" or n == key:
            continue
        types = set((cat.get(n) or {}).get("types") or [])
        if not types or "Creature" in types or "Land" in types:
            continue
        out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: Deafening Silence allows one "
                            f"noncreature spell this turn: it is {key}, not {n}", csi_level=2))
    return out


def _green_untap(spec: Any, ctx: Context, s) -> list[Recommendation]:
    """A tapped monolith's untap that spends the {G}{G} Finale in hand needs (rule 7)."""
    from .model import pay, parse, replace
    hand = {h.name for h in ctx.view.hand}
    if kn.FINALE not in hand or s is None:
        return []
    out = []
    for c in ctx.choices or []:
        if c.get("action") != "activate" or _name(c) not in (kn.BASALT, kn.GRIM):
            continue
        perm = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None) or \
            next((p for p in ctx.view.me.battlefield if p.name == _name(c)), None)
        if perm is None or not perm.tapped:
            continue
        untap = "{4}" if perm.name == kn.GRIM else "{3}"
        rest = replace(s, sources=tuple(x for x in s.sources if x.name != perm.name))
        if pay(rest, parse(untap + "{G}{G}")) is not None or pay(rest, parse(untap)) is None:
            continue                       # green survives the untap, or the untap is the pool's anyway
        out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: untapping {perm.name} spends the "
                            "{G}{G} Finale of Devastation needs (no Finale after the loop)", csi_level=2))
    return out


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    """Our main phase with an empty stack: the plan's next step (level 5; Tezzeret level 3) and the vetoes on
    speculative digs while a step is available. Records the plan."""
    if not is_kinnan(ctx) or ctx.kind != "priority":
        return []
    v = ctx.view
    if not (v.my_turn and v.is_main_phase) or v.stack:
        return []
    s = _state(ctx)
    p = plan(ctx, s)
    c = p.get("_choice")
    if c is None:
        _record(ctx, p)
        return []
    lands = [x for x in ctx.choices or [] if x.get("action") == "land"]
    if lands and not p["next"].startswith(f"activate {TEZZERET}"):
        # the land drop first, then the step: the land's mana may pay it (tr-r05 scan, ab59 r92 dug before Tropical
        # Island); an untapped land before one that enters tapped
        cat = getattr(ctx, "catalogue", None) or {}
        land = min(lands, key=lambda x: bool((cat.get(_name(x)) or {}).get("enters_tapped")))
        _record(ctx, p, acted=f"play {_name(land)}, then {p['next']}")
        return [spec.rec({"choice": choice_key(land)}, STEP, f"kinnan dev: play {_name(land)} before {p['next']}",
                         csi_level=5)]
    _record(ctx, p, acted=p["next"])
    out: list[Recommendation] = []
    if p["next"].startswith(f"activate {TEZZERET}"):
        tz = tezzeret_step(ctx, s)
        m = _mem(ctx)
        m.update(tezz=tz[1], x=tz[2])
        out.append(spec.rec({"choice": choice_key(c)}, 500.0, f"kinnan dev: {p['next']} ({p['why']})", csi_level=3))
    else:
        act = {"choice": choice_key(c)}
        tut = next((t for t in ARTIFACT_TUTORS + CREATURE_TUTORS if p["next"].startswith(f"cast {t} -> ")), None)
        pay = None
        if tut:
            m = _mem(ctx)
            m["target"] = p["next"].split(" -> ", 1)[1]
            m.pop("way", None)
            way = tutor_way(ctx, s, tut, m["target"]) if tut != TEZZERET else None
            if way is not None and way is not True:
                pay = way.pay
                m["way"] = {"turn": ctx.view.turn, "card": tut, "x": way.x, "give": way.give}
        elif p["next"].startswith("activate Kinnan's dig"):
            pay = _dig_payment(ctx)
        if pay is not None:
            from .resources import plan_of
            if plan_of(pay):
                act["mana_plan"] = plan_of(pay)
        out.append(spec.rec(act, STEP, f"kinnan dev: {p['next']} ({p['why']}; missing "
                            f"{', '.join(p['missing']) or 'nothing'})", csi_level=5))
    if not p["next"].startswith("activate Kinnan's dig"):
        engine = engine_live(ctx) or (s is not None and bool(kn.engine(s)))
        for d in ctx.choices or []:
            n = _name(d)
            if d is c or d.get("action") != "activate":
                continue
            if n in DIGS or (n == kn.THRASIOS and not engine) or (n == kn.KINNAN and kinnan_dig_choice(ctx) is d):
                out.append(spec.rec({"choice": choice_key(d)}, -100.0, f"kinnan dev: no speculative dig ({n}) while "
                                    f"{p['next']} is available", csi_level=4))
    return out


def prompt(spec: Any, ctx: Context) -> list[Recommendation]:
    """The prompts of the plan's steps: Tezzeret's -X (ability, X, target), a tutor's search (nearest missing
    piece), Finale's search during the Kinnan loop (an evasive creature)."""
    if not is_kinnan(ctx) or not ctx.choices and ctx.kind != "amount":
        return []
    m = _mem(ctx)
    msg = ctx.req.message or ""
    low = msg.lower()
    if m.get("tezz"):
        if ctx.kind == "choose_ability" and ctx.choices:
            # the loyalty ability by its text ('-X: Search your library for an artifact card with mana value X or
            # less...'; the bridge's description may carry the cost in brackets)
            c = next((c for c in ctx.choices if re.match(r"^\W*-x\b", str(c.get("description") or c.get("text")
                      or "").strip().lower()) or "search your library for an artifact card" in str(
                      c.get("description") or c.get("text") or "").lower()), None)
            if c is not None:
                return [spec.rec({"choice": choice_key(c)}, 1000.0, f"kinnan dev: Tezzeret's -X for {m['tezz']}",
                                 csi_level=1)]
        if ctx.kind == "amount" and "tezzeret" in low:
            return [spec.rec({"amount": int(m["x"])}, 1000.0, f"kinnan dev: Tezzeret -X={m['x']} for {m['tezz']}",
                             csi_level=1)]
    way = m.get("way") or {}
    if way.get("turn") == ctx.view.turn and any(str(it.get("name")) == way["card"] for it in ctx.view.stack or []) or \
            way.get("turn") == ctx.view.turn and way.get("card", "?").lower() in low:
        if ctx.kind == "amount" and way["x"]:
            return [spec.rec({"amount": int(way["x"])}, 900.0, f"kinnan dev: X={way['x']} for {m.get('target')}",
                             csi_level=2)]
        if way["give"] and "sacrifice" in low and ctx.choices:
            g = next((c for c in ctx.choices if _name(c) == way["give"]), None)
            if g is not None:
                return [spec.rec({"choice": choice_key(g)}, 900.0, f"kinnan dev: sacrifice {way['give']} (its mana is "
                                 "spent, the rest pays the difference)", csi_level=2)]
    if not ctx.choices or not _SEARCH.match(msg):
        return []
    names = {_name(c): c for c in ctx.choices}
    want: list[str] = []
    kl = ctx.memory.__dict__.get("csi_kinnan") or {}
    finale_up = any(str(it.get("name")) == kn.FINALE and str(it.get("owner")) == ctx.view.me.name
                    for it in ctx.view.stack or [])
    bf0 = _bf(ctx)
    loop = (kl.get("turn") == ctx.view.turn and kl.get("finale_cast")) or (
        finale_up and kn.KINNAN in bf0 and rock_needed(bf0) is None)
    if loop and "creature" in low:
        want = evasive(ctx, list(names))
        why = "Finale's creature: evasive, past the blockers"
    else:
        bf = _bf(ctx)
        rock = rock_needed(bf)
        if m.get("tezz"):
            want.append(m["tezz"])
        if m.get("target"):
            want.append(m["target"])
        if rock and "creature" not in low:
            want.append(rock)
        if kn.THRASIOS not in bf and "artifact" not in low:
            want.append(kn.THRASIOS)
        if not rock and kn.KINNAN in bf and PACKBEAST not in bf and "creature" not in low:
            want.append(PACKBEAST)
        why = "the nearest missing piece"
    pick = next((w for w in want if w in names), None)
    if pick is None:
        return []
    if m.get("tezz") == pick:
        m.pop("tezz", None)
    return [spec.rec({"choice": choice_key(names[pick])}, 900.0, f"kinnan dev: search for {pick} ({why})",
                     csi_level=2)]


def blockers(ctx: Context) -> int:
    """Untapped creatures of living opponents (each can block one of Finale's attackers)."""
    return sum(1 for o in ctx.view.opponents if getattr(o, "alive", True) for p in o.battlefield
               if p.is_creature and not p.tapped)


def body_first(ctx: Context, s) -> tuple[dict, int, str | None] | None:
    """With the engine running and Finale of Devastation in hand: a creature the pool's colourless casts, offered
    now, while opponents have untapped blockers: (choice, generic cost, mana plan). Every body is one more hasty
    +X/+X attacker (tr-r05 ia 7a81 row 310: Finale with five attackers into eight untapped blockers killed two of
    three; Spellskite stayed in hand, castable from 25 colourless)."""
    from ..competitive.combo import pool_mana_plan
    if blockers(ctx) == 0 or kn.creatures_enter_tapped(ctx.view):
        return None                             # a body that enters tapped is no attacker (Spider-Woman)
    for c in ctx.choices or []:
        n = _name(c)
        if c.get("action") == "cast" and n in kn.GENERIC_BODIES and n in s.hand:
            cost = kn.GENERIC_BODIES[n]
            return c, cost, pool_mana_plan(ctx, "{%d}" % cost)
    return None


def evasive(ctx: Context, names: list[str]) -> list[str]:
    """Offered creatures, flyers without defender first, then by power."""
    cat = getattr(ctx, "catalogue", None) or {}

    def key(n: str):
        e = cat.get(n) or {}
        rules = " ".join(str(r) for r in e.get("rules") or []).lower()
        fly = ("flying" in rules or "can't be blocked" in rules) and "defender" not in rules
        try:
            power = int(e.get("power") or 0)
        except (TypeError, ValueError):
            power = 0
        return (not fly, "defender" in rules, -power, n)
    return sorted(names, key=key)
