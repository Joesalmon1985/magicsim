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
from dataclasses import replace
from itertools import combinations
from typing import Any, Iterator

from ..generalist.core import Context, Recommendation, choice_key
from . import kinnan as kn, work

TEZZERET = "Tezzeret the Seeker"
PACKBEAST = "Stonework Packbeast"
MV = {kn.BASALT: 3, kn.GRIM: 2, PACKBEAST: 2, kn.THRASIOS: 2}
ARTIFACT_TUTORS = ("Reshape", "Transmute Artifact", "Fabricate", "Trophy Mage", TEZZERET)
CREATURE_TUTORS = ("Green Sun's Zenith", "Chord of Calling", "Nature's Rhythm", "Invasion of Ikoria")
SAC_TUTORS = ("Reshape", "Transmute Artifact")          # an artifact of ours is their additional cost
DIGS = ("Prophet of Distortion", "Faerie Mastermind")
STEP = 200.0
VAULT_SETS = 40         # payments of Mana Vault's upkeep looked at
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
    """From the command zone, or from hand after a bounce (tr-r14 ia-fresh-06)."""
    return _offered(ctx, kn.KINNAN, "activate", "Cast ") or _offered(ctx, kn.KINNAN, "cast")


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
    if nxt[1] is None and missing:
        free = _free_draw(ctx)
        if free is not None:
            nxt = (f"activate {_name(free)}", free, "a card that costs no mana comes before a look that does")
    if nxt[1] is None and missing and kn.KINNAN in bf:
        dig = kinnan_dig_choice(ctx)
        held = _held_engine(ctx)
        if held is not None:
            nxt = (f"cast {_name(held)}", held, "it draws from now on, and a look at five cards may find nothing")
        elif dig is not None and (more := _pays_for_itself(ctx, rock in missing)) is not None:
            nxt = (f"cast {_name(more)}", more, "with its mana the turn has as many looks as without it")
        elif dig is not None and dig_affordable(ctx, s):
            nxt = ("activate Kinnan's dig", dig, "nothing better: Kinnan's dig for a non-Human creature (Thrasios, "
                   "Nyxbloom Ancient)")
        elif (more := _untapped_look(ctx)) is not None:
            nxt = (f"cast {_name(more)}", more, "with its mana the turn has a look, and none without it")
    unreachable = [m for m in missing if m not in reach]
    turns = 0 if not missing else (0 if not unreachable else 1 + max(0, len(unreachable) - 1))
    return {"line": line, "missing": missing, "next": nxt[0], "why": nxt[2], "turns_to_engine": turns,
            "_choice": nxt[1]}


def _free_draw(ctx: Context) -> dict | None:
    """An offered permanent of ours that draws for a tap alone (The One Ring)."""
    pos = _pos(ctx)
    if pos is None or pos.hate.no_draw or pos.hate.draw_pain:
        return None
    ids = {str(p.id) for p in pos.bf if not p.tapped and not pos.off(p) and (t := _drawer(pos, p.card)) is not None and _leaves_one(pos, p, t)}
    return next((c for c in ctx.choices or [] if c.get("action") == "activate" and str(c.get("id")) in ids), None)


DRAWS_ON = re.compile(r"^(?:whenever an opponent|at the beginning of)\b.*(?:\byou (?:may )?|[,;] )draw (?:a|one|two|three) ", re.I | re.S)


def _held_engine(ctx: Context) -> dict | None:
    """A permanent offered from our hand that draws again and again, against opponents who act (tr-r21 ia-seen-09 s3 row 72: Consecrated
    Sphinx, for which Dramatic Reversal was cast, waited while the mana went into a dig)."""
    if ctx.p("csi_goldfish", 0) or not ctx.view.my_turn:
        return None
    hand = {h.name for h in ctx.view.hand}
    return next((c for c in ctx.choices or [] if c.get("action") == "cast" and _name(c) in hand
                 and any(DRAWS_ON.match(str(r)) for r in (ctx.catalogue.get(_name(c)) or {}).get("rules") or [])), None)


def _looks(pos: Any) -> tuple[int, Any]:
    """How many of Kinnan's looks the mana of this turn pays, one after the other, and the board they leave."""
    from . import win_search
    q, n = pos.copy(), 0
    while n < 9 and (ways := win_search.pays(q, DIG_COST, ability=True)):
        q.paid(ways[0])
        n += 1
    return n, q


def _looks_next(pos: Any) -> int:
    """How many looks the mana of our next turn pays from the board this turn leaves."""
    return _looks(next_turn(pos))[0]


def _pays_for_itself(ctx: Context, far: bool = False) -> dict | None:
    """A permanent offered from our hand after which this turn pays as many of Kinnan's looks as before it, and which those looks would leave unpaid
    (tr-v9 ia-fresh-06 s2 rows 155 to 161: two looks for a creature, and Nyxbloom Ancient, which triples the mana, stayed in the hand)."""
    from . import win_search
    pos = _pos(ctx)
    if pos is None or pos.goldfish or ctx.p("csi_goldfish", 0) or not ctx.view.my_turn:
        return None
    now, left = _looks(pos)
    if not now:
        return None
    out = []
    for c in ctx.choices or []:
        n = _name(c)
        if c.get("action") != "cast" or n not in pos.hand or {"Land", "Instant", "Sorcery"} & set(pos.card(n).get("types") or ["Land"]):
            continue
        after, pay = max(((_looks(q)[0], getattr(st, "pay", None)) for st, q in win_search._permanent(pos, n)), key=lambda x: x[0], default=(0, None))
        if win_search._permanent(left, n) or not _develops(pos)[0] & {n}:
            continue
        # what a look finds is a creature, and this one is in the hand: over this turn and the next it brings more than the looks it costs (F-292, tr-r23
        # ia-fresh-03 s3 row 117: eight mana, one look paid for, and Nyxbloom Ancient waited for what that look might find). ``far``: the engine itself is
        # missing; where only its outlet is, a look may win this turn. Where the next turn pays two looks without the card, mana is not what we lack (tr-v9
        # ia-fresh-06 s2 row 161)
        there = max((q for _st, q in win_search._permanent(pos, n)), key=lambda q: (_looks(q)[0], _looks_next(q)))
        later = _looks_next(left)
        if after >= now or far and later < 2 and "Creature" in pos.card(n).get("types", ()) and after + _looks_next(there) + 1 > now + later:
            out.append((after, _name(c), c, pay))
    best = max(out, key=lambda x: x[:2]) if out else None
    # the looks were counted with this payment: another one takes both green sources from them (F-016, tr-r23 ia-fresh-20 s2 row 75)
    _mem(ctx)["looks_pay"] = (ctx.view.turn, best[1], best[3]) if best else None
    return best[2] if best else None


def _untapped_look(ctx: Context) -> dict | None:
    """An untap spell offered from our hand after which this turn pays a look that it does not pay before (tr-r23 ia-fresh-14 s2 row 50: Dramatic Reversal
    beside Birds of Paradise, Chrome Mox and Kinnan, six mana before it and eight after, and the turn was passed)."""
    from . import modules, win_search
    pos = _pos(ctx)
    if pos is None or not ctx.view.my_turn or _looks(pos)[0]:
        return None
    for c in ctx.choices or []:
        n = _name(c)
        if c.get("action") != "cast" or n not in pos.hand or not modules.untap_all(pos.card(n)):
            continue
        ways = [st for st, q in win_search._untaps(pos, n) if _looks(q)[0]]
        if ways:
            _mem(ctx)["looks_pay"] = (ctx.view.turn, n, ways[0].pay)
            return c
    return None


def _float_for_untap(ctx: Context) -> tuple[Any, str]:
    """(the next tap, for which untap spell) when the look is only paid with the mana that several nonland sources make before the spell untaps them."""
    from . import modules, win_deckout, win_search
    pos = _pos(ctx)
    spells = [_name(c) for c in ctx.choices or [] if c.get("action") == "cast" and modules.untap_all((ctx.catalogue.get(_name(c)) or {}))]
    if pos is None or not spells or pos.inf or kn.KINNAN not in _bf(ctx) or _looks(pos)[0]:
        return None, ""
    land = {str(p.id) for p in pos.bf if p.is_land}
    best: dict[str, Any] = {}
    for s in pos.sources():
        if s.key not in land and s.entry and s.colours and not (s.sac or s.cost.total or s.life or s.spend or s.crew) and s.amount > 1 and \
                s.amount > getattr(best.get(s.key), "amount", 0):
            best[s.key] = s
    first, q = None, pos.copy()
    for s in sorted(best.values(), key=lambda s: (-s.amount, s.key)):
        colour = "U" if "U" in s.colours else sorted(s.colours)[0]
        first = first or win_deckout._tap(pos, s, colour)
        q.tap(s.key)
        q.pool[colour] += s.amount
        q._src = None
        n = next((n for n in spells if n in q.hand and any(_looks(after)[0] for _st, after in win_search._untaps(q, n))), None)
        if n is not None:
            return first, f"{n} and a look"
    return None, ""


def _dig_payment(ctx: Context) -> Any:
    """Kinnan's dig as an ability: mana that only casts spells (Delighted Halfling's colour) is no part of it. tr-r10:
    three digs of two seats were paid with it and rolled back."""
    from . import win_search
    pos = _pos(ctx)
    ways = win_search.pays(pos, DIG_COST, ability=True) if pos is not None else []
    me = _digger(pos)
    if ways and me in ways[0].used:         # the engine takes no mana from a permanent whose own ability is being paid
        ways = win_search.pays(pos, DIG_COST, ability=True, exclude=[me]) or (ways if _own_mana_first(pos, ways[0]) is not None else [])
    return ways[0] if ways else None


DIG_COST = "{5}{G}{U}"


def _digger(pos: Any) -> str:
    return next((str(p.id) for p in getattr(pos, "bf", None) or () if p.name == kn.KINNAN), "")


def _own_mana_first(pos: Any, pay: Any) -> Any:
    """Kinnan's own mana (Enduring Vitality, Cryptolith Rite), wanted for his own look, is floated before the look is activated: the tap,
    or None when the payment does without it. tr-r16 ia-seen-05 rows 525 and 530: the looks were undone with 9 mana in him."""
    from . import win_exec
    from .win_search import Step
    return win_exec._own_tap(pos, Step("activate", kn.KINNAN, pid=_digger(pos), cost=DIG_COST, pay=pay)) if pay is not None else None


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
    waits = _let_it_resolve(spec, ctx) or _the_plan_comes_next(spec, ctx)
    if waits:
        return waits
    s = _state(ctx)
    out: list[Recommendation] = []
    out += _silence(spec, ctx, s)
    out += _green_untap(spec, ctx, s)
    out += _short_tutors(spec, ctx, s)
    out += _over_our_own(spec, ctx)
    out += _no_payment(spec, ctx)
    out += _once_only(spec, ctx)
    out += _land_for_a_card(spec, ctx)
    out += _kept_for_the_win(spec, ctx)
    out += _tutor_as_a_body(spec, ctx)
    out += _rock_for_a_body(spec, ctx)
    out += _nothing_to_copy(spec, ctx)
    out += _kill_on_the_board(spec, ctx)
    return out


def _let_it_resolve(spec: Any, ctx: Context) -> list[Recommendation]:
    """An ability our view does not show keeps every spell and land from us (the owner's race of 23 Dec: a player conceded, their
    Selvala under our control went with them, and her trigger stayed on the stack below one dig after another while Finale for 38
    waited in hand): one pass, and it resolves."""
    from .win_search import unseen_stack
    if not unseen_stack(ctx):
        return []
    ctx.memory.__dict__.pop("csi_win_no", None)         # the same board with an empty stack is another question
    return [spec.rec({"choice": "no"}, 900.0, "kinnan dev: an ability we are not shown is on the stack: it resolves first", csi_level=1)]


def _the_plan_comes_next(spec: Any, ctx: Context) -> list[Recommendation]:
    """The land was played for a spell that waits for an empty stack, and the land's own trigger is on it: nothing else takes the mana
    meanwhile (tr-r14 ia-fresh-06: Endurance was cast over Hedge Maze's surveil, and Basalt Monolith beside Kinnan was not)."""
    v = ctx.view
    after = _mem(ctx).get("after")
    if not after or not (v.my_turn and v.is_main_phase) or not v.stack or \
            any((it.get("owner") or it.get("controller")) != v.me.name or not it.get("ability_text") for it in v.stack) or \
            after not in {h.name for h in v.hand} and (after != kn.KINNAN or after in _bf(ctx)):
        return []
    return [spec.rec({"choice": "no"}, 900.0, f"kinnan dev: our trigger resolves first, then {after} is cast", csi_level=1)]


def kill_on_the_board(ctx: Any) -> tuple[str, int, int] | None:
    """(opponents, damage, their life) when our untapped attackers already kill every opponent after blocks: combat comes next, whatever loop runs and whoever cast the
    finisher (tr-r13 fresh-06 row 629: Finale of Devastation was cast by a general rule, so the loop saw "no kill this turn" and
    drew sixty cards at the cost of 28 life first)."""
    from .combat import our_lethal_attack, shielded
    if ctx.view.stack or not ctx.view.opponents:
        return None
    hit = our_lethal_attack(ctx.view)
    return hit if hit is not None and not any(o.alive and o.name in shielded(ctx) for o in ctx.view.opponents) else None


def _kill_on_the_board(spec: Any, ctx: Context) -> list[Recommendation]:
    hit = kill_on_the_board(ctx)
    return [] if hit is None else [spec.rec({"choice": "no"}, 2000.0, f"kinnan dev: the attack kills {hit[0]} ({hit[1]} damage after blocks): to combat", csi_level=1)]


def _nothing_to_copy(spec: Any, ctx: Context) -> list[Recommendation]:
    """A copy card is held while no battlefield has anything for it to be: nothing of its types at all (tr-r12 fresh-09: Copy
    Enchantment with no enchantment in play), or in goldfish only what makes no mana, draws, tutors or combines (Phyrexian
    Metamorph as Rograkh). A plan that wants a plain body casts it by its own step."""
    from . import modules as M
    from . import win_search as W
    cards = [c for c in ctx.choices or [] if c.get("action") == "cast"]
    pos = _pos(ctx) if cards else None
    if pos is None:
        return []
    out = []
    for c in cards:
        card = pos.card(_name(c))
        cl = M.clone(card.get("rules")) if W._enters_as_copy(card) else None
        if cl is None:
            continue
        t = W.best_copy(pos, cl, card.get("rules"))
        if t is None or pos.goldfish and not W.roles(t.card) and not re.search(r"\bdraws?\b|\badds? ", " ".join(map(str, (t.card or {}).get("rules") or [])).lower()):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {_name(c)} is held: "
                                + ("nothing to copy" if t is None else f"{t.name} is the best it could be"), csi_level=4))
    return out


def _idle_copy(card: dict | None) -> bool:
    return not [r for r in (card or {}).get("rules") or [] if len(str(r).split()) > 2]


def _tap_use(card: dict | None) -> int:
    """What a permanent's own tap gives: mana (0), a card (1), nothing (9)."""
    text = [re.sub(r"<[^>]+>", "", str(r)).lower() for r in (card or {}).get("rules") or []]
    if any(re.match(r"\{t\}: .*\badd ", r) for r in text):
        return 0
    return 1 if any(re.match(r"\{t\}: .*\bdraw|whenever \{this\} becomes tapped, draw", r) for r in text) else 9


def _what_to_copy(spec: Any, ctx: Context) -> list[Recommendation]:
    """A copy card of ours asks what to be, whatever cast or found it: the card is on top of the stack, or the engine has just named
    it ("Use effect of Clever Impersonator?") when an ability or a tutor put it into play."""
    from . import modules as M
    from . import win_search as W
    m = _mem(ctx)
    low = (ctx.req.message or "").lower()
    if ctx.kind == "ask":
        m.pop("copying", None)
        named = re.match(r"use effect of (.+)\?$", (ctx.req.message or "").strip(), re.I)
        if named and W._enters_as_copy((getattr(ctx, "catalogue", None) or {}).get(named.group(1)) or {}):
            m["copying"] = [ctx.view.turn, named.group(1)]
        return []
    if ctx.kind not in ("target", "choose_choice") or not low.startswith("select a"):
        return []
    top = (ctx.view.stack or [None])[-1]
    said = m.pop("copying", None)
    if said and said[0] == ctx.view.turn:
        name = said[1]
    elif isinstance(top, dict) and not top.get("ability_text") and str(top.get("owner") or ctx.view.me.name) == ctx.view.me.name:
        name = str(top.get("name"))
    else:
        return []
    pos = _pos(ctx)
    if pos is None:
        return []
    card = pos.card(name)
    cl = M.clone(card.get("rules")) if W._enters_as_copy(card) else None
    t = W.best_copy(pos, cl, card.get("rules"), {_name(c) for c in ctx.choices}) if cl is not None else None
    if t is not None and not pos.goldfish and _idle_copy(t.card):
        # a body that does nothing: rather one whose own tap adds mana or draws; a Vehicle's copy taps at once (F-216, tr-r21 ia-fresh-12 s0
        # row 147: Imposter Mech became a Bird Token beside Deathrite Shaman and Gran-Gran)
        offered = {_name(c) for c in ctx.choices}
        t = min((p for o in pos.opps for p in o.battlefield if p.name in offered and _tap_use(p.card) < 9), key=lambda p: (_tap_use(p.card), p.name), default=t)
    c = next((c for c in ctx.choices if t is not None and _name(c) == t.name), None)
    return [spec.rec({"choice": choice_key(c)}, 900.0, f"kinnan dev: {name} copies {t.name}", csi_level=2)] if c is not None else []


def _rock_for_a_body(spec: Any, ctx: Context) -> list[Recommendation]:
    """A rock that does not untap (Mana Vault) is not spent on a creature that makes no mana, draws nothing, untaps no permanent
    of ours for mana and is no part of the win, while a dig or a card in hand has a use for its mana next turn (tr-r11e fresh-06)."""
    from . import win_search as W
    pos = _pos(ctx)
    if pos is None or pos.inf or not ctx.view.my_turn or W.engines(pos):
        return []
    once = {str(p.id) for p in pos.bf if not p.is_creature and not p.is_land and not p.tapped and stays(pos.rules(p))}
    if not once or not (any("digger" in W.roles(p.card) for p in pos.bf) or any(W.roles(pos.card(n)) for n in pos.hand)):
        return []
    bodies = [c for c in ctx.choices or [] if c.get("action") == "cast" and "Creature" in (pos.card(_name(c)).get("types") or [])
              and not W.roles(pos.card(_name(c))) and not W._enters_as_copy(pos.card(_name(c)))
              and not re.search(r"\bdraws?\b|untap all|untap target", " ".join(str(r) for r in pos.card(_name(c)).get("rules") or []).lower())]
    ramp = _develops(pos)[0] if bodies else set()
    out = []
    for c in bodies:
        n = _name(c)
        paid = [q for _st, q in W._cast(pos, n)]
        if n not in ramp and paid and all(any(p.tapped for p in q.bf if str(p.id) in once) for q in paid):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, "kinnan dev: the mana of a rock that stays tapped is worth more next turn "
                                f"than {n} now", csi_level=4))
    return out


def _tutor_as_a_body(spec: Any, ctx: Context) -> list[Recommendation]:
    """A card that transmutes is a tutor, not a blocker (tr-r11d seen-01: Drift of Phantasms was cast with Grim Monolith's only
    mana; the turn 3 win it finds came a turn later). The search transmutes it by its own step."""
    from . import modules as M
    pos = _pos(ctx)
    if pos is None:
        return []
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {_name(c)} is kept for its transmute", csi_level=4) for c in ctx.choices or []
            if c.get("action") == "cast" and any(t.mode == "transmute" for t in M.tutors(pos.card(_name(c))))]


def _over_our_own(spec: Any, ctx: Context) -> list[Recommendation]:
    """Goldfish: our own spell resolves before the next is cast; what it finds decides where the mana goes (tr-r11 fresh-03,
    fresh-07: Valley Floodcaller and Faerie Mastermind were flashed in over our own tutor)."""
    from .specialist import _ours_item
    if not ctx.p("csi_goldfish", 0) or not ctx.view.my_turn or not ctx.view.stack or not all(_ours_item(ctx, it) for it in ctx.view.stack):
        return []
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {_name(c)} waits: our own spell resolves first", csi_level=4)
            for c in ctx.choices or [] if c.get("action") == "cast"]


_PAID_OTHERWISE = re.compile(r"rather than pay|without paying|convoke|delve|improvise|affinity|less to cast|assist|evoke|surge|spectacle|prowl|overload|\bemerge\b", re.I)


def _no_payment(spec: Any, ctx: Context) -> list[Recommendation]:
    """The engine offers a spell whenever the mana looks enough in number; one no exact payment covers would be undone (tr-r11
    fresh-04: Mirrormade from {G}, Ancient Tomb and Stonework Packbeast). A spell with another way to pay is left alone."""
    from . import resources as R
    pos = _pos(ctx)
    if pos is None or pos.inf:
        return []
    srcs = list(pos.sources())
    # Kinnan's extra mana from a source that only casts legends (Delighted Halfling) is free of that limit
    srcs += [R.Source(id=s.id, name=s.name, entry=s.entry, units=s.units[:1], group=s.key) for s in srcs if s.spend == "legendary" and s.extra]
    for p in pos.bf:                        # a filter without {T} (Stonework Packbeast) is no source there: it may be paid again and again
        m = next((m for r in pos.rules(p) if (m := re.match(r"((?:\{[0-9WUBRGC]+\})+): add one mana of any color", str(r), re.I))), None)
        if m and not pos.off(p):
            srcs += [R.Source(id=str(p.id), name=p.name, entry=str(p.id), units=(frozenset("WUBRG"),), group=f"{p.id}+{i}", cost=R.parse(m[1]))
                     for i in range(4)]
    out = []
    for c in ctx.choices or []:
        n = _name(c)
        cost = str(c.get("mana_cost") or "")
        if c.get("action") == "activate" and n in pos.command and [str(a) for a in c.get("playable_abilities") or []] == [f"Cast {n}"]:
            cost = pos.command[n]           # the commander is listed so, without its cost (tr-r10e seen-09: cast with nothing to pay it)
        elif c.get("action") == "activate":
            out += _no_activation(spec, c, pos, srcs)
            continue
        if not cost or c.get("action") != "cast" and n not in pos.command or _PAID_OTHERWISE.search(" ".join(str(r) for r in pos.card(n).get("rules") or [])):
            continue
        cost = re.sub(r"\{[WUBRG]/P\}", "", cost)              # life pays those
        if R.pay(cost, srcs, pos.pool, legendary="Legendary" in (pos.card(n).get("supertypes") or [])) is None:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: no payment for {n} ({cost})", csi_level=4))
    return out


def _no_activation(spec: Any, c: dict, pos: Any, srcs: list) -> list[Recommendation]:
    """An ability is offered on the strength of its own permanent's mana, which cannot pay for it (tr-r10c seen-01: Waterlogged
    Grove's '{1}, {T}, Sacrifice' with nothing else untapped). Vetoed when none of the listed abilities can be paid."""
    from . import resources as R
    costs = [m[1] if (m := re.match(r"((?:\{[^}]+\})+)", str(a))) else "" for a in c.get("playable_abilities") or []]
    costs = [re.sub(r"\{(?:T|Q|X|[WUBRG]/P)\}", "", k) for k in costs]
    if not costs or not all(costs) or any("less to activate" in str(r).lower() for p in pos.bf for r in pos.rules(p)):
        return []
    others = [s for s in srcs if s.id != str(c.get("id"))]
    if any(R.pay(k, others, pos.pool, ability=True, life=pos.life) is not None for k in costs):
        return []
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: no payment for {_name(c)}'s ability ({costs[0]}) without its own mana",
                     csi_level=4)]


def _once_only(spec: Any, ctx: Context) -> list[Recommendation]:
    """A rock that does not untap is not tapped for nothing, for a draw, or for a cheap spell nothing else pays (tr-r10b
    fresh-08, tr-r11 fresh-09 and fresh-11: Basalt Monolith and Mana Vault stood tapped on the turn that needed them)."""
    from . import resources as R
    from . import win_search as W
    if not ctx.view.my_turn or not ctx.view.is_main_phase or ctx.view.stack or _pos(ctx) is None:
        return []
    pos = _pos(ctx)
    rocks = {str(p.id): p for p in pos.bf if not p.tapped and stays(pos.rules(p)) and R.mana_lines(pos.rules(p))}
    if not rocks:
        return []
    out = []
    for c in ctx.choices or []:
        n, pid = _name(c), str(c.get("id"))
        if pid in rocks:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {n} stays untapped: it does not untap by itself "
                                "and nothing asks for its mana", csi_level=4))
            continue
        cost, cheap = "", False
        if c.get("action") == "cast":
            cost = W.cost_of(pos, n)
            cheap = "{X}" not in cost and R.parse(cost).total <= 2
        elif c.get("action") == "activate":
            from . import modules as M
            perm = next((p for p in pos.bf if str(p.id) == pid), None)
            d = M.draw_outlet(pos.rules(perm)) if perm is not None else None
            cost, cheap = (d.cost, True) if d is not None and not d.x_per_card and not W.M.digger(pos.rules(perm)) else ("", False)
        if cheap and cost and not W.pays(pos, cost, exclude=rocks, ability=c.get("action") == "activate", keeps=("",)) and \
                W.pays(pos, cost, ability=c.get("action") == "activate", keeps=("",)):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {n} would take the mana of a rock that does not "
                                "untap by itself", csi_level=4))
    return out


def _land_for_a_card(spec: Any, ctx: Context) -> list[Recommendation]:
    """A land is not given up for a card ('{1}, {T}, Sacrifice: draw a card') while no land in hand takes its place and the looks our
    abilities take, this turn and the next, are worth as much with it: Waterlogged Grove went for a card on turn 3 with Kinnan and
    Thrasios in play, and with it Kinnan's look of turn 4 (F-110: tr-r16 gf-seen-05 s3 row 61)."""
    from . import modules as M
    from . import resources as R
    from . import win_search as W
    pos = _pos(ctx)
    if pos is None or pos.inf or not ctx.view.my_turn or any("Land" in (pos.card(n).get("types") or []) for n in pos.hand):
        return []
    lands = [str(p.id) for p in pos.bf if p.is_land and not p.tapped and any(
        a.sac and a.tap and not a.extra and "draw a card" in a.effect.lower() for a in M.abilities(pos.rules(p)))]
    looks = [(k.cost, w) for p in pos.bf if not pos.off(p) for k, w in ((M.digger(pos.rules(p)), DIG), (M.draw_outlet(pos.rules(p)), DRAW)) if k is not None]
    if not lands or not looks:
        return []

    def worth(q: Any, less: int, once: bool) -> float:
        """The looks the board's mana pays, ``less`` of it spent; ``once``: with the rocks that stay tapped afterwards."""
        by: dict = {}
        idle = frozenset() if once else _once(q)
        for x in q.sources():
            if x.key not in idle:
                by[x.key] = max(by.get(x.key, 0), x.amount - x.cost.total)
        n = sum(by.values()) + sum(q.pool.values()) - less
        best = [0.0] * (max(n, 0) + 1)
        for cost, w in looks:
            k = R.parse(cost).total
            if k and W.pays(q, cost, ability=True, exclude=idle):
                for i in range(k, len(best)):
                    best[i] = max(best[i], best[i - k] + w)
        return max(best)
    out = []
    for c in ctx.choices or []:
        if str(c.get("id")) not in lands or c.get("action") != "activate":
            continue
        gone = pos.copy()
        gone.leave(str(c.get("id")))
        gone._src = None
        if worth(pos, 0, True) + worth(next_turn(pos), 0, False) >= worth(gone, 1, True) + DRAW + worth(next_turn(gone), 0, False):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {_name(c)} stays a land: its mana pays for looks of our own "
                                "abilities, and no land in hand replaces it", csi_level=4))
    return out


def _kept_for_the_win(spec: Any, ctx: Context) -> list[Recommendation]:
    """The next turn wins with what we hold: the spells that win needs are not spent now, and no spell takes the mana of an answer to an
    opponent's win (port.worth_keeping): cast next turn it wins as soon."""
    if not ctx.view.my_turn or not ctx.view.is_main_phase or ctx.view.stack or _pos(ctx) is None:
        return []
    from . import coordinator
    from . import win_search as W
    if not {"maker", "digger"} <= W._commander_roles(_pos(ctx)):
        return []
    held = coordinator.worth_keeping(spec, ctx)
    keep = held[0] if held else ()
    _w, _idle, steps, route = setup(_pos(ctx), keep)
    if steps or route is None:
        return []
    from .card_worth import note_promise
    need = _needed(route)
    note_promise(ctx, need, _stands_on(route))
    out = []
    for c in ctx.choices or []:
        n = _name(c)
        once = {"Instant", "Sorcery"} & set(_pos(ctx).card(n).get("types") or []) or W.roles(_pos(ctx).card(n)) & {"clone", "tutor", "xoutlet"}
        if c.get("action") == "cast" and n in need and once:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {n} is kept: the next turn wins with it", csi_level=4))
        elif c.get("action") == "cast" and keep and n not in dict(held) and W.still_pays(_pos(ctx), *keep) and not any(
                W.still_pays(q, *keep) for _st, q in (W._cast if once else W._permanent)(_pos(ctx), n)):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"kinnan dev: {n} waits: the next turn wins, and its mana pays for {keep[0]}",
                                csi_level=4))
    return out if out and W.prove(_pos(ctx)) is None else []       # a win now is not kept waiting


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
    _mem(ctx).pop("float", None)
    if not (v.my_turn and v.is_main_phase) or v.stack:
        return []
    s = _state(ctx)
    p = plan(ctx, s)
    c = p.get("_choice")
    if c is None:
        tap, what = _unlisted_look(ctx, p), "Kinnan's look"
        if tap is None:
            tap, what = _unlisted_permanent(ctx) if not ctx.choices else _float_for_untap(ctx)
        _record(ctx, p, acted=tap.label() if tap is not None else "")
        if tap is None:
            return []
        from .win_loops import action
        _mem(ctx)["float"] = (v.turn, tap.act)
        return [spec.rec(action(ctx, tap.act), STEP, f"kinnan dev: {tap.label()} for {what}, which our mana pays and the engine does not list", csi_level=5)]
    lands = [x for x in ctx.choices or [] if x.get("action") == "land"]
    if lands and not p["next"].startswith(f"activate {TEZZERET}"):
        # the land drop first, then the step: the land's mana may pay it (tr-r05 scan, ab59 r92 dug before Tropical
        # Island); an untapped land before one that enters tapped
        cat = getattr(ctx, "catalogue", None) or {}
        land = min(lands, key=lambda x: bool((cat.get(_name(x)) or {}).get("enters_tapped")))
        _record(ctx, p, acted=f"play {_name(land)}, then {p['next']}")
        if p["next"].startswith("cast "):
            _mem(ctx)["after"] = _name(c)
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
            own = _own_mana_first(_pos(ctx), pay)
            if own is not None:
                from .win_loops import action
                _mem(ctx)["float"] = (ctx.view.turn, own.act)
                return [spec.rec(action(ctx, own.act), STEP, f"kinnan dev: {own.label()} before his own look, which cannot tap him", csi_level=5)]
        elif p["why"].startswith("with its mana the turn") and (_mem(ctx).get("looks_pay") or (0, ""))[:2] == (ctx.view.turn, _name(c)):
            pay = _mem(ctx)["looks_pay"][2]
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


def _unlisted_look(ctx: Context, p: dict[str, Any]) -> Any:
    """The next tap for Kinnan's look when nothing better is offered, our mana pays for it and the engine does not list it: the engine's count
    leaves out what Kinnan adds to some taps, and finds it once the mana floats (tr-r23 ia-fresh-01 s2 rows 59 to 66: Mox Diamond, Lotus Petal
    and Fellwar Stone made six of the seven, and the turn ended with all of them unused). A permanent offered from our hand goes before it."""
    from . import win_exec
    from .win_search import Step
    if not p["missing"] or kn.KINNAN not in _bf(ctx) or kinnan_dig_choice(ctx) is not None or \
            any(c.get("action") == "land" or c.get("action") == "cast" and not {"Instant", "Sorcery"} & set((ctx.catalogue.get(_name(c)) or {}).get("types") or [])
                for c in ctx.choices or []) or _pos(ctx) is None:
        return None
    pos = _pos(ctx)
    pay = _dig_payment(ctx) if pos.main and not pos.inf else None
    if pay is None:
        return None
    return _own_mana_first(pos, pay) or win_exec.float_next(pos, Step("activate", kn.KINNAN, pid=_digger(pos), cost=DIG_COST, pay=pay))


def _unlisted_permanent(ctx: Context) -> tuple[Any, str]:
    """(the next tap, for which card) when the engine lists nothing, yet our mana with what Kinnan adds casts a card of our hand that makes mana (tr-r23
    ia-fresh-13 s0 row 32: Springleaf Drum and Kinnan make two, Fellwar Stone and Talisman of Curiosity stayed in the hand). An answer that the same
    mana would pay for keeps it."""
    from . import win_exec, win_search
    pos = _pos(ctx)
    if ctx.choices or pos is None or kn.KINNAN not in _bf(ctx) or not pos.main or pos.inf:
        return None, ""
    hand = [n for n in sorted(set(pos.hand)) if "Land" not in (pos.card(n).get("types") or ["Land"])]
    if not pos.goldfish and any("Instant" in pos.card(n)["types"] and win_search.castable_now(pos, n) for n in hand):
        return None, ""
    best = None
    for n in hand:
        if {"Instant", "Sorcery"} & set(pos.card(n)["types"]) or n not in _develops(pos)[0]:
            continue
        for st, q in win_search._permanent(pos, n)[:1]:
            tap = win_exec.float_next(pos, st) if st.pay is not None else None
            if tap is not None and (best is None or _output(next_turn(q)) > best[0]):
                best = (_output(next_turn(q)), tap, n)
    return best[1:] if best else (None, "")


def _one_vault(pos: Any, q: Any) -> list:
    """The board with the Vault untapped that was tapped before the price was paid: a second one that paid for it stays tapped (tr-r23 gf-fresh-03 s3 rows
    23 to 40: "2 more mana this turn", and it was one less, with the only green land gone)."""
    back = next((str(p.id) for p in pos.bf if p.name == "Mana Vault" and p.tapped), "")
    return [replace(p, tapped=False) if str(p.id) == back else p for p in q.bf]


def vault_paid(pos: Any, cost: int = 4) -> Any:
    """Our upkeep's board after the engine paid ``cost`` its own way (sources in battlefield order) and untapped Mana Vault, or
    None when the mana is short. What a tap makes over the cost is gone before the main phase."""
    q, left = pos.copy(), cost - sum(pos.pool.values())
    for p in pos.bf:
        got = next((x for x in q.sources() if x.key == str(p.id) and not x.cost.total and not x.sac and x.spend != "legendary"), None)
        if left <= 0:
            break
        if got is not None:
            left -= got.amount
            q.tap(str(p.id))
            q.life -= got.life
    if left > 0:
        return None
    q.pool = type(q.pool)()
    q.bf = _one_vault(pos, q)
    q._src = None
    return q


def _digs(pos: Any) -> int:
    """How often the coloured sources pay a digger's ability with the engine that runs this turn (0 without one)."""
    from . import win_search as W
    return max((W.digs_paid(q, d) for _st, q in W._live(pos)[:1] for p in q.bf
                if (d := W.M.digger(q.rules(p))) is not None and not q.off(p)), default=0)


def _vault_taps(pos: Any, cost: int = 4) -> Iterator[Any]:
    """The boards after {``cost``} was paid, for every set of whole sources the engine may tap for it (it takes them as they entered,
    and the view does not say when), the most coloured sources first."""
    most: dict[str, Any] = {}
    for s in pos.sources():
        if not s.cost.total and not s.sac and s.crew is None and s.spend != "legendary" and s.amount > getattr(most.get(s.key), "amount", 0):
            most[s.key] = s
    colours = {s.key for s in pos.sources() if s.colours - {"C"}}
    left, sets = cost - sum(pos.pool.values()), []
    for n in range(1, max(left, 0) + 1):
        for some in combinations(most.values(), n):
            total = sum(s.amount for s in some)
            if total >= left and not any(total - s.amount >= left for s in some):
                sets.append(some)
    for some in sorted(sets, key=lambda x: -sum(s.key in colours for s in x))[:VAULT_SETS]:
        q = pos.copy()
        for s in some:
            q.tap(s.key)
        q.pool = type(q.pool)()
        q.bf = _one_vault(pos, q)
        q._src = None
        yield q


def _vault_offer(spec: Any, ctx: Context) -> list[Recommendation]:
    """Mana Vault's upkeep offer, taken when the turn is worth more with it (Nyxbloom Ancient and Kinnan make ten of its three:
    tr-r11e fresh-06); no answer leaves the older rules to decline or pay."""
    low = (ctx.req.message or "").lower()
    if not low.startswith("pay {4} to untap mana vault") or "icon_good" in low or not ctx.view.my_turn:
        return []
    pos = _pos(ctx)
    paid = vault_paid(pos) if pos is not None else None
    if paid is None or not any(p.name == "Mana Vault" and p.tapped for p in pos.bf):
        return []

    digs = _digs(pos)
    if digs and any(_digs(q) < digs for q in _vault_taps(pos)):
        # endless mana needs no Vault, and the coloured sources are the looks it pays for (tr-r16 ia-fresh-03 rows 109 and 142: Kinnan
        # and Basalt Monolith in play, four lands went into the Vault two turns running, and nothing was ever looked at)
        return [spec.rec({"choice": "no"}, 300.0, f"kinnan dev: the engine runs, and the coloured mana is for its looks at the library ({digs})", csi_level=2)]

    def now(q: Any) -> int:
        best: dict[str, int] = {}
        for x in q.sources():
            best[x.key] = max(best.get(x.key, 0), x.amount - x.cost.total)
        return sum(best.values())
    more = now(paid) - now(pos)
    from . import win_search as W

    def worth(q: Any) -> float:
        return 2 * WIN_NEXT if W.prove(q, max_nodes=SETUP_PROOF_NODES) is not None else setup(q)[0]
    with work.share(2):                 # as much work for the one answer as for the other
        kept = worth(pos)
    spent = worth(paid)
    if more <= 0 and min(kept, spent) >= WIN_NEXT:
        # the next turn wins either way, and the plays of this one are made now (tr-r19 ia-fresh-02 row 114: two lands and a Talisman went
        # into the Vault, four mana came back without a colour, and nothing was cast that turn)
        return [spec.rec({"choice": "no"}, 300.0, "kinnan dev: Mana Vault stays tapped, the next turn wins without it", csi_level=2)]
    if spent < kept - 0.3:
        return [spec.rec({"choice": "no"}, 300.0, f"kinnan dev: Mana Vault stays tapped, its price is worth more this turn ({kept:.1f} "
                         f"to {spent:.1f})", csi_level=2)]
    # the same plays either way: more mana for the card about to be drawn
    if more <= 0 or spent <= kept + 0.3 and not (more > 1 and spent >= kept):
        return []
    return [spec.rec({"choice": "yes"}, 300.0, f"kinnan dev: untap Mana Vault, {more} more mana this turn", csi_level=2)]


def _paid_look(spec: Any, ctx: Context) -> list[Recommendation]:
    """Each activation of an ability we paid mana for asks its own question: what it found is taken the ninth time as well (tr-r16
    ia-seen-05 rows 497 to 524: seven looks were paid for and their creatures declined as "the same optional question")."""
    from .specialist import _ours_item
    top = (ctx.view.stack or [None])[-1]
    if not top or not _ours_item(ctx, top) or not re.match(r"put an? .*card onto the battlefield\?", (ctx.req.message or "").lower()) or \
            not re.match(r"[^:]*\{(\d+|[WUBRG])\}[^:]*:", str(top.get("ability_text") or "")):
        return []
    return [spec.rec({"choice": "yes"}, 30.0, "kinnan dev: the ability was paid for this", csi_level=4)]


def prompt(spec: Any, ctx: Context) -> list[Recommendation]:
    """The prompts of the plan's steps: Tezzeret's -X (ability, X, target), a tutor's search (nearest missing
    piece), Finale's search during the Kinnan loop (an evasive creature)."""
    float_of = _mem(ctx).get("float") if is_kinnan(ctx) and not ctx.view.stack else None
    if float_of is not None and re.search(r"mana color|color of mana|distribute mana", (ctx.req.message or "").lower()):
        from .win_loops import answer
        got = answer(ctx, float_of[1], _pos(ctx))
        return [spec.rec(got[0], STEP, f"kinnan dev: {got[1]} ({float_of[1].label()})", csi_level=3)] if got is not None else []
    if ctx.kind == "ask" and is_kinnan(ctx):
        return _what_to_copy(spec, ctx) or _vault_offer(spec, ctx) or _paid_look(spec, ctx)
    if not is_kinnan(ctx) or not ctx.choices and ctx.kind != "amount":
        return []
    copied = _what_to_copy(spec, ctx)
    if copied:
        return copied
    back = _own_rock_back(spec, ctx)
    if back:
        return back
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
        return _any_card(spec, ctx) if low.strip() == "select a card" else []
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


def _own_rock_back(spec: Any, ctx: Context) -> list[Recommendation]:
    """Outside a plan and with nobody to hold up, our spell-bounce trigger returns a tapped rock of ours that makes more than its cast
    costs, if we can cast it now (tr-r16 gf-seen-01 row 113: Hullbreaker Horror returned Tymna, Grim Monolith stayed tapped)."""
    from . import modules as M
    from . import win_search as W
    from .specialist import _ours_item
    top = (ctx.view.stack or [None])[-1]
    if ctx.kind != "target" or not ctx.p("csi_goldfish", 0) or not top or not _ours_item(ctx, top) or not M.spell_bounce([str(top.get("ability_text") or "")]):
        return []
    pos = _pos(ctx)
    if pos is None:
        return []
    gain, best = W._gains(pos), None
    offered = {str(c.get("id")): c for c in ctx.choices}
    coming = [str(it.get("name")) for it in ctx.view.stack[:-1] if _ours_item(ctx, it) and not it.get("ability_text") and gain.get(str(it.get("name")), W.tap_yield(pos, str(it.get("name")))) > 0]
    for p in pos.bf:
        if not p.tapped or str(p.id) not in offered or str(p.id) in pos.copies or gain.get(p.name, 0) <= 0:
            continue
        q = pos.copy()
        q.leave(str(p.id))
        q.hand = q.hand + (p.name,)
        for n in coming:                        # the rock whose cast this is pays for the next one
            q.add(n)
        if W.pays(q, W.cost_of(q, p.name), keeps=("",)) and (best is None or gain[p.name] > gain[best.name]):
            best = p
    return [spec.rec({"choice": choice_key(offered[str(best.id)])}, 900.0, f"kinnan dev: {best.name} comes back untapped, {gain[best.name]} mana more",
                     csi_level=4)] if best is not None else []


_TO_HAND, _TO_TOP = re.compile(r"search\w* (?:your|their) library for a card.*into (?:your|their) hand"), re.compile(r"search\w* (?:your|their) library for a card.*on top")


def _any_card(spec: Any, ctx: Context) -> list[Recommendation]:
    """A search for any card at all takes the half of the engine that is missing when that has the engine running next turn and we would
    not have it otherwise (tr-r16 gf-fresh-06 row 12: Scheming Symmetry on turn 1 took Finale of Devastation, Basalt Monolith was there)."""
    from . import win_search as W
    top = (ctx.view.stack or [None])[-1]
    text = " ".join(str(r) for r in ((ctx.catalogue.get(str(top.get("name"))) if top and ctx.catalogue else None) or {}).get("rules") or []).lower()
    pos = _pos(ctx) if _TO_HAND.search(text) or _TO_TOP.search(text) else None
    if pos is None or pos.hate.unknown:
        return []
    names = {_name(c): c for c in ctx.choices}
    miss = W.missing_half(pos)
    half = [n for n in sorted(names) if n in pos.lib and W.roles(pos.card(n)) & miss]
    if not half:
        return []
    base = pos if ctx.view.my_turn and not _TO_TOP.search(text) else next_turn(pos)
    least = setup(base)[0] + ENGINE_NEXT / 2
    best = None
    for i, n in enumerate(half):
        q = base.copy()
        q.hand, q.lib, q.lib_size = q.hand + (n,), q.lib - {n}, max(0, q.lib_size - 1)
        with work.share(len(half) - i):
            v = setup(q)[0]
        if v >= least and (best is None or v > best[0]):
            best = (v, n)
    return [spec.rec({"choice": choice_key(names[best[1]])}, 900.0, f"kinnan dev: {best[1]} has the engine running next turn",
                     csi_level=4)] if best else []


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


# ---- the set-up turn (runs/tr-r10b/verdicts/kinnan.md) ---------------------------------------------------------------
# No win this turn: the orders of the plays we know are compared by the board they leave for our next turn. That board is
# ours untapped (what does not untap stays tapped), with no card drawn: what it proves needs no luck. ``win_search.look``
# hands the best one to the committed executor, which pays and answers it step by step and compares afresh after each.

SETUP_NODES = 120               # positions of this turn looked at (counts, so a replay repeats exactly)
SETUP_MOVES = 350               # and moves made from them: a full hand has many at every position
SETUP_PROOFS = 40               # boards proved for the next turn, the most promising first
SETUP_PROOF_NODES = 400         # positions of the next turn, all proofs together
OUT_BOARDS = 4                  # boards without a proof compared by the draws that would win from them
OUT_NODES = 400                 # positions of the next turn for all those draws together
NEXT_BOARDS, NEXT_NODES = 6, 30    # boards compared by the turn after the next one, and positions looked at for each
OUTS = 120.0                    # what the share of winning draws is worth: every card of the library, over a tapped-out engine
WIN_NEXT, ENGINE_UP, ENGINE_NEXT = 1000.0, 100.0, 60.0
DIG, DRAW = 3.0, 1.2            # a look at the library this turn, in mana of the next one
OUTLET_IDLE = 2.0               # an outlet in play that next turn's mana does not use; in hand it counts 1.5
MAKER = 4.0                     # Kinnan in play, over what it already adds: rule 1
BIG_GAIN = 3                    # mana a creature must add for a tutor to be spent on it
STAYS = "doesn't untap during your untap step"
_GRANT = re.compile(r'^creatures you control have "(\{t\}: add .*)"', re.I)


def next_turn(pos: Any) -> Any:
    """The board as our next untap step leaves it, nothing drawn and nothing changed by an opponent."""
    from collections import Counter
    from dataclasses import replace
    from .win_search import next_hate
    q = pos.copy()
    grants = [m[1] for p in q.bf for r in pos.rules(p) if (m := _GRANT.match(str(r)))]
    bf = []
    for p in q.bf:
        rules = [str(r) for r in pos.rules(p)]
        if p.is_creature:
            rules += [g for g in grants if not any(g.lower() in r.lower() for r in rules)]
        bf.append(replace(p, tapped=p.tapped and stays(rules), summoning_sick=False, rules=rules,
                          keywords=set(p.keywords) - {"used loyalty"}))
    q.bf, q.pool, q.items, q._src, q.spare = bf, Counter(), [], None, frozenset()
    q.land_drop, q.shared_draws, q.inf, q.rock, q.casts_now = True, 0, False, "", 0
    q.hate = next_hate(q)
    return q


def stays(rules: Any) -> bool:
    """It does not untap in our untap step (Basalt and Grim Monolith, Mana Vault)."""
    return any(STAYS in str(r).lower() for r in rules)


def _output(pos: Any) -> float:
    """Mana the untapped permanents make at once, what an activation costs taken off; half of what makes it only once."""
    once = {str(p.id) for p in pos.bf if stays(pos.rules(p))}
    best: dict[str, float] = {}
    for x in pos.sources():
        if x.spend != "legendary" and x.rank != (9,):
            best[x.key] = max(best.get(x.key, 0), (x.amount - x.cost.total) * (0.5 if x.key in once or x.sac else 1))
    drums = {x.key for x in pos.sources() if x.crew is not None} & set(best)
    if drums:                       # each taps a creature: one that makes no mana, else the weakest maker's own mana is lost
        for p in pos.crew(())[:len(drums)]:
            own = best.pop(str(p.id), 0)
            k = min(drums, key=lambda k: (best[k], k))
            drums.remove(k)
            best[k] = max(best[k], own)
        for k in drums:
            best.pop(k)
    return sum(best.values())


def _engine_looks(pos: Any) -> int:
    """Digs the coloured mana pays while an engine makes the rest (at most three)."""
    from . import modules as M
    from . import win_search as W
    q = pos
    if not q.inf:
        start = W._live(pos)
        if not start or start[0][0].kind != "engine":
            return 0
        q = start[0][1]
    d = next((d for p in q.bf if (d := M.digger(q.rules(p))) and not q.off(p)), None)
    if d is None or q.hate.cage:
        return 0
    n = W.digs_paid(q, d, 3)
    # a rock still in hand that the engine pays for counts with all it adds: Talisman of Curiosity went down before Basalt Monolith, which then
    # took every coloured source, where two digs could follow (tr-r23 gf-fresh-05 s1 row 63)
    return min(3, W.digs_with(q, d)[0]) if n < 3 else n


def _worth(pos: Any, nxt: Any) -> float:
    """How good a board is for the next turn, short of a proof: its mana, the pieces of the win on it, the cards kept."""
    from . import win_search as W
    m = _output(nxt) + _next_land(pos, nxt)
    out = min(m, 12) + 0.2 * max(0, m - 12) + getattr(pos, "looked", 0.0)
    out += 0.1 * any(p.is_land and p.tapped and str(p.id).startswith("~") for p in pos.bf)      # it enters tapped while its mana is not missed
    roles = [W.roles(p.card) for p in pos.bf]
    if not any("maker" in r for r in roles) and any("maker" in W.roles(pos.card(n)) for n in pos.command) and _commander_next(nxt):
        out += MAKER / 2
    out += MAKER * any("maker" in r for r in roles) + any("converter" in r for r in roles)
    # an outlet that next turn's mana cannot use yet is hardly more than the same card in hand: a creature that makes mana comes before it (F-292, tr-r24 ia-fresh-10
    # s0 rows 4 to 8: Prophet of Distortion for the one green of turn 1, and Llanowar Elves a turn late)
    out += max((2.5 + 0.5 * any("scry" in str(r).lower() for r in pos.rules(p)) if _use(p.card) <= m or W.engines(nxt) else OUTLET_IDLE
                for p in pos.bf if "outlet" in W.roles(p.card)), default=0)
    out += 2.5 * any(_drawer(pos, p.card) is not None for p in pos.bf)
    if W.engines(nxt):
        out += ENGINE_UP + DIG * _engine_looks(pos)
    elif (loop := W.rock_loop(nxt)) is not None and {*loop[:2]} <= {p.name for p in nxt.bf}:
        out += ENGINE_UP / 2                        # any spell drawn starts it
    for n in pos.hand:
        r = W.roles(pos.card(n))
        out += 1.5 if r & {"tutor", "finisher", "rock", "outlet"} else 0.8 if r else 0.4
    return out


def _use(card: dict | None) -> int:
    """The mana that an outlet asks for one card."""
    from . import modules as M
    from . import resources as R
    d = M.draw_outlet((card or {}).get("rules") or [])
    return R.parse(d.cost).total if d is not None else 0


def _next_land(pos: Any, nxt: Any) -> float:
    """What our next land drop adds: a mana, and nearly all of what a land in hand makes beyond that. Ancient Tomb was played over Command
    Tower and Llanowar Elves, as if the Tomb made one mana the turn after (F-007: tr-r20 gf-seen-01 s0 row 5)."""
    from . import win_search as W
    lands = {n for n in pos.hand if "Land" in (pos.card(n).get("types") or [])}
    if not lands:
        return 0
    rich = [n for n in sorted(lands) if any("{T}: Add {C}{C}" in str(r) for r in pos.card(n).get("rules") or [])]
    if not rich:
        return 1
    here = _output(nxt)
    best = 1.0
    for n in rich:
        q = nxt.copy()
        q.drop(n)
        W._enter_land(q, n)
        q._src = None
        best = max(best, 1 + 0.9 * (_output(q) - here - 1))
    return best


def _still_casts(pos: Any) -> bool:
    """With an engine running from here, the coloured mana left untapped still pays for a tutor or a finisher we hold: Basalt Monolith took
    the one blue source and Fabricate stayed in hand, the land drop unused (F-016: tr-r20 ia-seen-08 s3 rows 95 and 129)."""
    from . import win_search as W
    held = [n for n in sorted(set(pos.hand)) if W.roles(pos.card(n)) & {"tutor", "finisher"}]
    start = W._live(pos) if held and not pos.inf else []
    q = start[0][1] if start and start[0][0].kind == "engine" else None
    return q is not None and any(W.pays(q, W.cost_of(q, n)) for n in held if not re.search(r"\{X\}", W.cost_of(q, n)))


def _commander_next(nxt: Any) -> bool:
    """The commander is payable next turn, with a land we hold if it takes one."""
    from . import win_search as W
    for q in [nxt] + [q for _st, q in W._land_moves(nxt)]:
        if any(W.pays(q, c, legendary=True, keeps=("",)) for c in nxt.command.values()):
            return True
    return False


def _promise(pos: Any) -> float:
    """What a running engine without a proof has: digs, and the cards in hand that lead on to the win."""
    from . import win_search as W
    return DIG * _engine_looks(pos) + 1.5 * sum(bool(W.roles(pos.card(n)) & {"tutor", "finisher", "outlet", "xoutlet", "converter"}) for n in pos.hand)


def _leaves_one(pos: Any, p: Any, a: Any) -> bool:
    """This draw leaves a card for our next draw step, or for the draw that follows: a set-up does not win this turn."""
    from .combat import sure_draws
    return max(1, sure_draws(a.effect, p.counters)) < pos.lib_size


def _drawer(pos: Any, card: dict | None) -> Any:
    """The ability of a permanent that draws for a tap alone (The One Ring)."""
    from . import modules as M
    return next((a for a in M.abilities((card or {}).get("rules") or []) if a.tap and not a.mana and not a.sac and not a.extra
                 and re.search(r"\bdraw a card\b", a.effect.lower()) and "each player" not in a.effect.lower()), None)


def _develops(pos: Any) -> tuple[set[str], set[str]]:
    """Cards in hand that raise our next turn's mana once in play (rocks, dorks, Nyxbloom Ancient, Badgermole Cub ...) or draw
    for a tap, and creatures of the library that raise it enough to spend a tutor on, the best two."""
    from . import win_search as W
    q = pos.copy()
    for n in list(q.command):
        q.drop(n)
        W._entered(q, n)
    base = _output(next_turn(q))

    def gain(n: str) -> int:
        t = q.copy()
        t.drop(n)
        return _output(next_turn(t)) - base if W._entered(t, n) is not None else 0
    out = {n for n in sorted(set(pos.hand)) if not {"Land", "Instant", "Sorcery"} & set(pos.card(n).get("types") or ["Land"])
           and (_drawer(pos, pos.card(n)) is not None or gain(n) > 0)}
    find = []
    if any("tutor" in W.roles(pos.card(n)) for n in pos.hand) and not pos.hate.no_search:
        find = sorted((-g, n) for n in sorted(pos.lib) if "Creature" in (pos.card(n).get("types") or []) and (g := gain(n)) >= BIG_GAIN)
    return out, {n for _g, n in find[:2]}


def _once(pos: Any) -> frozenset:
    """Our untapped rocks that would stay tapped (Grim Monolith, Mana Vault)."""
    return frozenset(str(p.id) for p in pos.bf if not p.tapped and stays(pos.rules(p)))


def _look_moves(pos: Any) -> list[tuple[Any, Any]]:
    """What the mana of this turn sees of the library: a dig, a draw, a draw for a tap. The board stays as it is known."""
    from . import modules as M
    from . import win_search as W
    out = []
    if not pos.lib or pos.hate.unknown:
        return out

    def seen(st: Any, worth: float) -> None:
        q = pos.copy()
        starts = getattr(pos, "starts", 0.0) if st.kind == "draw" else 0.0
        if starts:                          # the loop waits for a spell: the chance that this card is the first one
            miss = getattr(q, "miss", 1.0)
            worth, q.miss = worth + OUTS * miss * starts, miss * (1 - starts)
        if st.pay is not None:
            q.paid(st.pay)
        else:
            q.tap(st.pid)
        q.looked = getattr(q, "looked", 0.0) + worth
        out.append((st, q))
    once = _once(pos)

    def ways(cost: str) -> list:
        """The payments of a look, one that leaves the rocks that would stay tapped among them."""
        got = W.pays(pos, cost, ability=True)[:3]
        if once and all(set(g.used) & once for g in got):
            got += W.pays(pos, cost, ability=True, exclude=once)[:1]
        return got
    for p in pos.bf:
        rules = pos.rules(p)
        if pos.off(p):
            continue
        d, o, t = M.digger(rules), M.draw_outlet(rules), _drawer(pos, p.card)
        if d is not None and not pos.hate.cage and W.dig_takes(pos, d):
            for pay in ways(d.cost):
                seen(W.Step("dig", p.name, pid=str(p.id), cost=d.cost, picks=W.dig_picks(pos, d), pay=pay, text=d.text), DIG)
        if pos.hate.no_draw or pos.hate.draw_pain:
            continue
        if o is not None and not o.x_per_card and not o.everyone and pos.lib_size > 1:
            for pay in ways(o.cost):
                seen(W.Step("draw", p.name, pid=str(p.id), cost=o.cost, pay=pay, text=o.text), DRAW)
        if t is not None and not p.tapped and not (p.is_creature and p.summoning_sick) and _leaves_one(pos, p, t):
            seen(W.Step("draw", p.name, pid=str(p.id), text=t.effect), 2 * DRAW)
    return out


def _burst_lands(pos: Any) -> set[str]:
    """Lands of the library whose tap alone makes two mana: what Crop Rotation is for where our rocks wait for a second mana (F-231, tr-r21
    ia-fresh-18 s1 rows 31, 56, 180: City of Brass alone for three rounds, with Grim Monolith and two Signets in hand). A land that counts our
    creatures is one with two of them in play (tr-r23 ia-seen-06 s2 row 64: Treasure Vault, where Gaea's Cradle made five for Nyxbloom Ancient)."""
    from . import win_search as W
    bodies, here = sum(p.is_creature for p in pos.bf), {p.name for p in pos.bf}

    def two(n: str) -> bool:
        c = pos.card(n)
        rules = [str(r) for r in c.get("rules") or []]
        if any(re.search(r"enters tapped|sacrifice (?:it|\{this\})|when you control no", r, re.I) for r in rules):
            return False
        if bodies > 1 and n not in here and any(r.lower().startswith("{t}:") and W._BODIES.search(r) for r in rules):
            return True
        return "Legendary" not in (c.get("supertypes") or []) and any(re.match(r"\{t\}: add \{\w\}\{\w\}", r, re.I) for r in rules)
    return {n for n in pos.lib if "Land" in (pos.card(n).get("types") or []) and two(n)}


def _setup_moves(pos: Any, ramp: set[str], find: set[str]) -> list[tuple[Any, Any]]:
    from . import modules as M
    from . import win_search as W
    pos.spare = _once(pos)
    inplay = {p.name for p in pos.bf}
    out = []
    half = W.missing_half(pos)
    wanted = half | find
    if not any("outlet" in W.roles(p.card) for p in pos.bf):
        wanted.add("outlet")
        if not any("finisher" in W.roles(pos.card(n)) for n in pos.hand):
            wanted |= {"converter", "treasures"}
    if W._rocks(pos) >= 2:
        wanted.add("bounce")
    if not pos.goldfish and any(t.give == "land" and t.dest == "battlefield" for n in pos.hand for t in M.tutors(pos.card(n))):
        wanted |= _burst_lands(pos)
    for n in sorted(set(pos.hand) | set(pos.command)):
        r = W.roles(pos.card(n))
        types = pos.card(n).get("types") or []
        if "Land" in types or n in inplay and "Legendary" in (pos.card(n).get("supertypes") or []):
            continue
        if "untap_all" in r:
            out += W._untaps(pos, n)
        elif n in ramp or r & {"rock", "maker", "mana", "bounce", "outlet", "converter"} or \
                any(t.mode in ("ability", "loyalty") for t in M.tutors(pos.card(n))):
            out += W._permanent(pos, n)
    out += [m for m in W._tutor_moves(pos, wanted) if "finisher" not in W.roles(pos.card(m[0].name))]
    if half:
        out += W._copies(pos, half)
    out += W._spell_mana(pos)
    lands = W._land_moves(pos)
    if not pos.goldfish:
        spared = _spared_lands(pos)
        lands = [m for m in lands if m[0].name not in spared]
    return out + _look_moves(pos) + lands


_ANSWERS = re.compile(r"discard \{?this[^:]*:\s*(?:destroy|return|exile) target", re.I)


def _spared_lands(pos: Any) -> set[str]:
    """Lands in hand whose channel answers a permanent, while another land there makes the same mana at once: they stay in hand (F-080:
    Boseiju went for Birds of Paradise with Yavimaya Coast beside it)."""
    from . import resources as R
    lands = {n: (pos.card(n).get("rules") or []) for n in pos.hand if "Land" in (pos.card(n).get("types") or [])}
    answers = {n for n, r in lands.items() if any(_ANSWERS.search(str(x)) for x in r)}
    plain = [R._produced(r) for n, r in lands.items() if n not in answers and not any("enters tapped" in str(x).lower() for x in r)]
    return {n for n in answers if any(R._produced(lands[n]) <= p for p in plain)}


_MEMO: list = [None, None, 0.0]     # the last position compared, its answer (all that the comparison reads is in the key) and the
                                    # work it took: one decision asks more than once, and so does the next with the same board


def setup(pos: Any, keep: tuple = ()) -> tuple[float, float, list, Any]:
    """(the best set-up's value, the value of doing nothing, its steps, the next turn's proof or None). ``keep``: (a card in hand, its
    mana), an answer to an opponent's win that is worth its mana (port.worth_keeping): among set-ups that win next turn one that leaves
    it payable is taken."""
    key = (pos.key(), pos.hand, tuple(sorted(pos.lib)), tuple(sorted(pos.command.items())), str(pos.hate), pos.goldfish, keep,
           tuple((str(p.id), p.name, p.tapped, p.summoning_sick, tuple(p.rules), tuple(sorted(p.counters.items()))) for p in pos.bf),
           tuple((o.name, o.life, tuple((p.name, p.tapped, p.toughness) for p in o.battlefield)) for o in pos.opps))
    new = not work.met(key)
    if _MEMO[0] != key or new and _MEMO[2] > work.NOW.limit - work.NOW.spent:
        was = work.NOW.spent
        got = _setup(pos, keep)
        if work.out():                  # cut short: the next decision, with work of its own, looks again
            _MEMO[:] = [None, None, 0.0]
            return got
        _MEMO[:] = [key, got, work.NOW.spent - was]
    elif new:
        work.spend(_MEMO[2])            # a decision's own work does not depend on what the one before it left here
    return _MEMO[1]


def _setup(pos: Any, keep: tuple = ()) -> tuple[float, float, list, Any]:
    import heapq
    from . import win_search as W
    ramp, find = _develops(pos)
    if W.waits_for_a_spell(pos) and pos.lib:
        pos = pos.copy()
        pos.starts = sum(W.starts_loop(pos, n) for n in pos.lib) / len(pos.lib)
    heap: list = [(0.0, 0, pos, [], 0.0)]
    seen: set = set()
    boards: dict = {}
    kept: dict = {}                     # the same, of the positions that still pay for the answer
    n = pushed = 0
    idle: Any = None
    while heap and n < SETUP_NODES and pushed < SETUP_MOVES and not (n and work.out()):
        _f, _i, p, steps, early = heapq.heappop(heap)
        k = (p.key(), getattr(p, "looked", 0.0))
        if k in seen:
            continue
        seen.add(k)
        n += 1
        nxt = next_turn(p)
        w = _worth(p, nxt) + 0.5 * _still_casts(p)
        if not steps:
            idle = (w, nxt)
        k = nxt.key()
        if k not in boards or (w + early, -len(steps)) > (boards[k][0] + boards[k][3], -len(boards[k][1])):
            boards[k] = (w, steps, nxt, early)
        if keep and (k not in kept or (w + early, -len(steps)) > (kept[k][0] + kept[k][3], -len(kept[k][1]))) and W.still_pays(p, *keep):
            kept[k] = (w, steps, nxt, early)
        for st, q in _setup_moves(p, ramp, find):
            if q.life < W.LIFE_FLOOR:
                continue
            pushed += 1
            # a look as early as it can be paid without giving anything up: it may show a better use of the rest
            e = early + (0.05 / (len(steps) + 1) if st.kind in ("dig", "draw") else 0)
            heapq.heappush(heap, (-w + 0.01 * len(steps), pushed, q, steps + [st], e))
    left = [SETUP_PROOF_NODES * 10 // max(10, len(pos.hand))]          # each position of a full hand costs more

    def proved(w: float, nxt: Any) -> tuple[float, Any]:
        note: dict = {}
        route = W.prove(nxt, max_nodes=max(1, min(left[0], W.MAX_NODES // 5)), note=note) if left[0] > 0 else None
        left[0] -= note.get("nodes", 0)
        if route is not None:
            return w + WIN_NEXT, route
        live = note.get("engine") or []
        return (w + ENGINE_NEXT + max(map(_promise, live)) if live and w < ENGINE_UP else w), None
    order = sorted(boards.values(), key=lambda b: (-b[0] - b[3], len(b[1])))
    base, route = proved(*idle)
    best = (base, base, [], route)
    for w, steps, nxt, _e in order[:SETUP_PROOFS]:
        if not steps or best[3] is not None and w + WIN_NEXT <= best[0]:
            continue
        w, route = proved(w, nxt)
        if w > best[0]:
            best = (w, base, steps, route)
        if route is not None:
            break
    if best[3] is not None and best[2] and not pos.goldfish:
        best = _less_to_stop(best, order[:SETUP_PROOFS], proved)
    if best[3] is not None and kept and not any(b[1] is best[2] for b in kept.values()) and (best[2] or kept.get(idle[1].key(), (0, 0))[1] != []):
        left[0] = max(left[0], SETUP_PROOF_NODES // 2)
        for w, steps, nxt, _e in sorted(kept.values(), key=lambda b: (not b[1], -b[0] - b[3], len(b[1])))[:SETUP_PROOFS]:
            w, route = proved(w, nxt)
            if route is not None and _spells(route) <= _spells(best[3]) + 1:       # the same turn, hardly more to counter, and the answer's mana is there on theirs
                best = (w, base, steps, route)
                break
    if best[3] is None and best[0] >= ENGINE_UP and best[2] and not any(st.kind == "land" for st in best[2]):
        best = _land_before(pos, best, ramp, find)
    if best[3] is None and best[0] < ENGINE_NEXT:
        best = _by_draws(pos, best, base, [(idle[0], [], idle[1])] + [b[:3] for b in order[:SETUP_PROOFS] if b[1]])
    if getattr(pos, "starts", 0.0) and best[3] is None and any(st.kind == "draw" for st in best[2]):
        first = _starting_draw(pos)             # before the digs: what it draws may win now, and the mana left pays for that
        if first is not None:
            return best[0], best[1], [first] + [st for st in best[2] if st.kind != "draw"], None
    have = {str(p.id) for p in pos.bf}
    free = [st for st in best[2] if st.kind == "draw" and st.pay is None and st.pid in have]        # a free card before anything is spent
    return best[0], best[1], free + [st for st in best[2] if st not in free], best[3]


def _land_before(pos: Any, best: tuple, ramp: set[str], find: set[str]) -> tuple:
    """The same steps behind the land drop, where its mana leaves a tutor or a finisher payable once the engine is up (F-016)."""
    from . import win_search as W
    for land, q in W._land_moves(pos):
        steps = [land]
        for st in best[2]:
            same = [(s, t) for s, t in _setup_moves(q, ramp, find) if (s.kind, s.name, s.picks) == (st.kind, st.name, st.picks)]
            if not same:
                break
            s, q = max(same, key=lambda x: _still_casts(x[1]))
            steps.append(s)
        else:
            if _still_casts(q) and (w := _worth(q, next_turn(q)) + 0.5) > best[0]:
                best = (w, best[1], steps, None)
    return best


NEAR_WORTH = 2.0                    # what a set-up may give up in mana of the next turn for a win with fewer spells before the engine


def _less_to_stop(best: tuple, order: list, proved: Any) -> tuple:
    """Of the set-ups that win next turn, one that leaves fewer spells to cast before the engine runs, for hardly less mana: what this turn's mana finds needs
    no search on the turn of the win. Trophy Mage waited beside a land drop and four mana, and met two answers a turn later (tr-r23 ia-seen-18 s0 row 29)."""
    def before(route: Any) -> int:
        end = next((i for i, st in enumerate(route.steps) if st.kind == "engine"), None)
        return sum(st.kind in ("cast", "copy", "transmute", "activate") for st in route.steps[:end])
    n = before(best[3])
    for w, steps, nxt, _e in order:
        if n < 2:
            break
        if not steps or steps is best[2] or w < best[0] - WIN_NEXT - NEAR_WORTH:
            continue
        v, route = proved(w, nxt)
        if route is not None and before(route) < n:
            best, n = (v, best[1], steps, route), before(route)
    return best


def _spells(route: Any) -> int:
    """The spells and searches a win still needs: each is one an opponent may stop."""
    return sum(st.kind in ("cast", "copy", "transmute", "cycle", "drawx", "finish", "activate") for st in route.steps)


def _starting_draw(pos: Any) -> Any:
    """The cheapest draw we can pay for now, with the loop's two rocks left untapped if there is a way."""
    from . import resources as R
    from . import win_search as W
    pair = set(W._pair_in_play(pos) or ())
    rocks = {str(p.id) for p in pos.bf if p.name in pair}
    draws = [st for st, _q in _look_moves(pos) if st.kind == "draw"]
    return min(draws, key=lambda st: (R.parse(st.cost).total, len(set(st.pay.used) & rocks) if st.pay is not None else 0), default=None)


def _draws(pos: Any) -> list[tuple[str, int]]:
    """The library's cards that could finish next turn's win, alike lands as one: (a name, how many cards it stands for)."""
    from . import resources as R
    from . import win_search as W
    lands: dict = {}
    out = []
    for n in sorted(pos.lib):
        c = pos.card(n)
        text = " ".join(str(r) for r in c.get("rules") or []).lower()
        if "Land" in (c.get("types") or []):
            fetch = R.FETCH_RE.search(text)
            lands.setdefault((bool(fetch), "enters tapped" in text, frozenset(R._produced(c.get("rules") or [])) & frozenset("GU"),
                              "{t}: add {c}{c}" in text), []).append(n)
        elif W.roles(c) & {"rock", "mana", "tutor", "maker", "outlet", "bounce", "untap_all"}:
            out.append((n, 1))
    return sorted([(v[0], len(v)) for v in lands.values()], key=lambda t: (-t[1], t[0])) + out


def _by_next(best: tuple, boards: list) -> tuple:
    """No draw wins next turn and the commander would take a source that is gone after one use: the best few boards are compared by
    what the cards we hold make of the turn after them (tr-r11e fresh-12: Lotus Petal and the only land for Kinnan now, against
    Delighted Halfling now, Kinnan from two lands next turn and the Petal kept)."""
    import heapq
    top = sorted(boards, key=lambda b: (-b[0], len(b[1])))[:NEXT_BOARDS]
    far = []
    for w, steps, nxt in top:
        ramp, find = _develops(nxt)
        heap: list = [(0.0, 0, nxt)]
        seen: set = set()
        n = pushed = 0
        v = w
        while heap and n < NEXT_NODES and not work.out():
            _f, _i, p = heapq.heappop(heap)
            k = (p.key(), getattr(p, "looked", 0.0))
            if k in seen:
                continue
            seen.add(k)
            n += 1
            u = _worth(p, next_turn(p))
            v = max(v, u)
            for _st, q in _setup_moves(p, ramp, find):
                pushed += 1
                heapq.heappush(heap, (-u, pushed, q))
        far.append((v, w, steps))
    idle = next((v for v, _w, steps in far if not steps), best[1])
    v, w, steps = max(far, key=lambda t: (t[0], t[1], -len(t[2])))
    return (v, min(idle, v), steps, None) if steps else best


def _by_draws(pos: Any, best: tuple, base: float, boards: list) -> tuple:
    """No board wins next turn with the cards known now: the best few are told apart by the share of the library that would win
    from them. Our own list and what we have seen of it, never the order (tr-r11d seen-03: two elves on turn 1 won with any land
    on turn 2, Kinnan first did not)."""
    from . import win_search as W
    if not pos.lib_size or not pos.lib:
        return best
    top = sorted(boards, key=lambda b: (-b[0], len(b[1])))[:OUT_BOARDS]
    if not any(b[1] for b in top):
        return best
    draws, left = _draws(pos), [OUT_NODES * 10 // max(10, len(pos.hand))]
    share = []
    for w, steps, nxt in top:
        got = 0
        most = left[0] // max(1, len(top) - len(share))
        for n, k in draws:
            if most <= 0 or work.out():
                break
            q = nxt.copy()
            q.hand, q.lib, q.lib_size = q.hand + (n,), q.lib - {n}, q.lib_size - 1
            note: dict = {}
            got += k * (W.prove(q, max_nodes=min(30, most), note=note) is not None)
            used = note.get("nodes", 0)
            most, left[0] = most - used, left[0] - used
        share.append((w + OUTS * got / len(pos.lib), steps))
    if all(v == w for (v, _s), (w, *_r) in zip(share, top)) and any(
            st.kind == "cast" and st.name in pos.command and any(s.sac for s, _c in st.pay.taps) for st in top[0][1]):
        return _by_next(best, boards)
    idle = next((v for v, steps in share if not steps), base)
    v, steps = max(share, key=lambda t: (t[0], -len(t[1])))
    return (v, idle, steps, None) if v > best[0] or max(idle, base) > best[0] else best


def _untapped_for(pos: Any) -> Any:
    """The spell that untaps our rocks, cast for a big permanent we hold and cannot pay for without it: two lands for Dramatic Reversal, Mox
    Opal and Grim Monolith under Kinnan for Consecrated Sphinx (F-035: tr-r20 ia-fresh-09 s3 row 67). None while an answer needs the mana."""
    from . import win_search as W
    for n in sorted(set(pos.hand)):
        if "untap_all" not in W.roles(pos.card(n)):
            continue
        big = [m for m in sorted(set(pos.hand)) if {"Creature", "Artifact", "Enchantment"} & set(pos.card(m).get("types") or [])
               and float(pos.card(m).get("mana_value") or 0) >= 5 and not W.pays(pos, W.cost_of(pos, m))]
        # paid with what it untaps again where that can be: the engine offers the big spell by the printed mana, without Kinnan's (tr-r21
        # ia-seen-09 s3 row 72: Reversal paid with both lands, and Sphinx with Grim Monolith and Mox Opal up was never offered)
        for st, q in sorted(W._untaps(pos, n), key=lambda w: -sum(p.is_land and not p.tapped for p in w[1].bf)) if big else []:
            for m in big:
                for last, end in W._cast(q, m):
                    if not pos.answer or W.still_pays(end, *pos.answer):
                        return W.Route([st, last], why=f"a set-up: {n} pays for {m}")
    return None


def _copied_for(pos: Any) -> Any:
    """The copy of a rock that stays tapped after its burst, whoever controls it: the copy comes untapped, and its mana casts a big permanent we hold this turn, with the
    land drop first where it takes one. The set-up compares the mana of the next turn, where such a copy counts half (F-361's kin, tr-r24 gf-seen-09 s2 row 40: Mirrormade
    became a Fellwar Stone, and Consecrated Sphinx stayed in hand with Mana Vault in play)."""
    from . import modules as M
    from . import win_search as W
    bursts = {p.name for side in [pos.bf, *(o.battlefield for o in pos.opps)] for p in side if stays(p.rules or (p.card or {}).get("rules") or ())}
    big = [m for m in sorted(set(pos.hand)) if {"Creature", "Artifact", "Enchantment"} & set(pos.card(m).get("types") or []) and float(pos.card(m).get("mana_value") or 0) >= 5]
    if not bursts or not big or not any(M.clone(pos.card(n).get("rules")) for n in set(pos.hand)):
        return None
    starts: list = [([], pos)]
    for st, q in W._land_moves(pos):
        starts += [([st], q)] + [([st, s2], q2) for s2, q2 in (W._land_moves(q) if st.kind == "land" else ()) if s2.kind == "crack" and s2.name == st.name]
    for steps, p in sorted(starts, key=lambda x: len(x[0])):
        wants = [m for m in big if not W.pays(p, W.cost_of(p, m))]
        for st, q in W._copies(p, {"mana", "rock"}) if wants and len(wants) == len(big) else ():
            for m in wants if st.picks and st.picks[0] in bursts else ():
                for last, end in W._cast(q, m):
                    if not pos.answer or W.still_pays(end, *pos.answer):
                        return W.Route([*steps, st, last], why=f"a set-up: {st.name} as {st.picks[0]} pays for {m}")
    return None


def _to_the_end(pos: Any) -> bool:
    """A set-up that has begun is played to its end while no answer in hand asks for the mana: what it counted on after Kinnan is paid with
    the mana he adds, the engine offers no such spell, and nobody else casts it. Mirrormade as a second Arcane Signet, a Talisman (tr-r22
    ia-fresh-17 s2 row 66, ia-seen-12 s0 row 101): each would have paid for itself at once."""
    return pos.going and not pos.answer


def _before_kinnan(pos: Any) -> bool:
    """The mana maker still waits in the command zone and no answer in hand needs this turn's mana: the lands and the mana go where they
    bring it soonest, at a full table too. Gemstone Caverns and Mana Vault went down with nothing colourless to pay for, before the land
    that casts Kinnan the turn after (F-113: tr-r17 ia-fresh-05 s2 row 14)."""
    from . import win_search as W
    return not pos.answer and any("maker" in W.roles(pos.card(n)) for n in pos.command) and not any("maker" in W.roles(p.card) for p in pos.bf)


def _engine_now(pos: Any) -> list:
    """The steps to an engine that runs from this turn on, without a win in sight. (F-253, tr-r22 ia-seen-03 s3 rows 83 to 156: Finale of
    Devastation for Trophy Mage, and Basalt Monolith from her, was there for eight mana in every turn. It counted for the turn after, each turn
    again, and the mana went to digs that took an elf.)"""
    from . import win_search as W
    note: dict = {}
    if W.prove(pos, max_nodes=SETUP_PROOF_NODES, note=note) is not None:
        return []
    ways = [[st for st in steps if st.kind != "engine"] for steps in note.get("engine_steps") or [] if sum(st.kind == "engine" for st in steps) == 1]
    return min((s for s in ways if s), key=len, default=[])


def setup_route(pos: Any) -> Any:
    """The set-up worth a committed plan (win_search.Route), or None: a win of the next turn proved, an engine closer, or, where
    no mana is held for answers, a better use of what would stay idle once the mana maker is out."""
    from . import modules as M
    from . import win_search as W
    if W.outlets(pos) and any(st.kind == "engine" for st, _q in W._live(pos)):
        return None                             # an engine and its outlet run now: the loop's executor plays on
    w, idle, steps, route = setup(pos, pos.answer)
    if route is None and not pos.goldfish and not pos.answer and ENGINE_NEXT <= w < ENGINE_UP and (now := _engine_now(pos)):
        return W.Route(now, why="a set-up: the engine our hand would bring next turn, this turn")
    if not steps:
        return _untapped_for(pos) or _copied_for(pos)
    if w < ENGINE_NEXT and not ((pos.goldfish or _before_kinnan(pos) or _to_the_end(pos)) and w > idle + 0.3) or w <= idle + 0.05:
        return _untapped_for(pos) or _copied_for(pos)
    if route is None and w < ENGINE_NEXT and any(M.clone(pos.card(st.name).get("rules")) for st in steps if st.kind in ("cast", "copy")) and (burst := _copied_for(pos)) is not None:
        return burst                            # the same card for the same mana, and a better thing to be a copy of
    first = next((i for i, st in enumerate(steps) if st.kind in ("dig", "draw")), len(steps))   # after a look, a new comparison
    why = "a set-up: " + ("the next turn wins with the cards known now, " + "; ".join(route.labels()[:5]) if route is not None else
                          "an engine is up" if w >= ENGINE_UP else "an engine nearly up" if w >= ENGINE_NEXT else "more mana and looks")
    out = W.Route(steps[:first + 1], why=why)
    out.then, out.stands = _needed(route), _stands_on(route)
    return out


SPENT = ("cast", "copy", "transmute", "cycle", "drawx", "finish")


def _needed(route: Any) -> frozenset:
    """The cards of the hand that this win of the next turn is made of."""
    return frozenset(st.name for st in route.steps if st.kind in SPENT) if route is not None else frozenset()


USED = ("engine", "loyalty")


def _stands_on(route: Any) -> frozenset:
    """The permanents that win uses and neither casts nor finds on its way: they have to be there when the turn comes."""
    if route is None:
        return frozenset()
    brought = {st.name for st in route.steps if st.kind in SPENT} | {str(n) for st in route.steps for n in getattr(st, "picks", None) or ()}
    return frozenset(st.name for st in route.steps if st.kind in USED) - brought


def best_creature(pos: Any, names: list[str]) -> str | None:
    """The creature a dig should put into play: a win this turn first, then the best set-up it leaves."""
    from . import win_search as W
    best = None
    names = list(dict.fromkeys(names))
    for i, n in enumerate(names):
        q = pos.copy()
        q.lib, q.lib_size = q.lib - {n}, max(0, q.lib_size - 1)
        if W._entered(q, n) is None:
            continue
        with work.share(len(names) - i):        # none of them is left without a look because the first took it all
            v = 2 * WIN_NEXT if W.prove(q, max_nodes=SETUP_PROOF_NODES) is not None else setup(q)[0]
        if best is None or v > best[0]:
            best = (v, n)
    return best[1] if best else None
