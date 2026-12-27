"""Kinnan, Bonder Prodigy in the CSI action model (17 Dec 2026: Kinnan onto the CSI architecture).

The deck wins by unbounded colourless mana and an outlet (data/cedh/lines.toml, kinnan_*):

- engines: Kinnan + Basalt Monolith (tap for 3, Kinnan adds 1, untap for 3: +1 a cycle); Nyxbloom Ancient + Basalt
  Monolith (9 a tap) or + Grim Monolith (9, untap for 4);
- outlets: Thrasios, Triton Hero ({4}: scry, then a land onto the battlefield or a draw: the library, Finale of
  Devastation with it) and Finale of Devastation (X of 10 or more: our creatures get +X/+X and haste; {G}{G} from
  coloured sources, X from the engine).

The model proves the assembly: the pieces on the battlefield with the monolith untapped (or its untap paid) and an
outlet in play or castable. The loop itself is run by the reference's LoopExecutionSpecialist with an exact count
for its outlet (never an open-ended loop, never the engine's loop-draw offer); CSI steps aside while it runs.

Mana: Kinnan adds one mana whenever a nonland permanent is tapped for mana (rocks, dorks, moxen, Lotus Petal,
Treasures); Nyxbloom triples mana from every permanent tapped for mana (Kinnan's trigger is added after, untripled).
Mana creatures cast this turn are summoning sick: their source untaps next turn.
"""

from __future__ import annotations

import re
from typing import Any

KINNAN = "Kinnan, Bonder Prodigy"
BASALT = "Basalt Monolith"
GRIM = "Grim Monolith"
NYX = "Nyxbloom Ancient"
THRASIOS = "Thrasios, Triton Hero"
FINALE = "Finale of Devastation"
DRUM = "Springleaf Drum"
PIECES = (KINNAN, BASALT, GRIM, NYX, THRASIOS, FINALE)
OUTLETS = (THRASIOS, FINALE)
KINNAN_COST = "{G}{U}"
FX = ("kinnan", "thrasios", "basalt", "nyxbloom", "dork")


def amount(s, src) -> int:
    """Mana one activation of `src` makes with Kinnan and Nyxbloom Ancient in play."""
    n = src.amount
    if src.name.endswith(" (sacrifice)") or src.name in ("Elvish Spirit Guide", "Simian Spirit Guide"):
        return n
    if NYX in s.battlefield:
        n *= 3
    if KINNAN in s.battlefield and not src.land:
        n += 1
    return n


def engine(s) -> str:
    """The unbounded-mana engine on the battlefield, with its monolith untapped (or its untap affordable)."""
    from .model import pay, parse
    if getattr(s, "artifact_lock", False):
        return ""                     # the monoliths' abilities cannot be activated (pod round 1 g06: RogThras's
                                      # Collector Ouphe; the 'verified' Basalt win was refused three turns running)
    for lid, maker, rock, untap in (("kinnan_basalt", KINNAN, BASALT, "{3}"), ("nyxbloom_basalt", NYX, BASALT, "{3}"),
                                    ("nyxbloom_grim", NYX, GRIM, "{4}")):
        if maker not in s.battlefield or rock not in s.battlefield:
            continue
        if any(x.name == rock for x in s.sources):
            return lid
        if pay(s, parse(untap)) is not None:
            return lid
    return ""


ENGINE_ROCK = {"kinnan_basalt": (BASALT, "{3}"), "nyxbloom_basalt": (BASALT, "{3}"), "nyxbloom_grim": (GRIM, "{4}")}


def lacks(s) -> str:
    """What the nearest endless-mana engine still needs on the battlefield, in words (the plan's obstacle)."""
    if lid := engine(s):
        out = [o for o in OUTLETS if o in s.battlefield or o in s.hand]
        return f"{lid}: runs" + ("" if out else ", missing " + " or ".join(OUTLETS))
    makers = {"kinnan_basalt": KINNAN, "nyxbloom_basalt": NYX, "nyxbloom_grim": NYX}
    lid = min(ENGINE_ROCK, key=lambda k: sum(2 - (c in s.hand) for c in (makers[k], ENGINE_ROCK[k][0]) if c not in s.battlefield))
    away = [c for c in (makers[lid], ENGINE_ROCK[lid][0]) if c not in s.battlefield]
    return f"{lid}: " + ("missing " + ", ".join(away) if away else "mana for " + ENGINE_ROCK[lid][1])


def finale_castable(s) -> bool:
    """Finale of Devastation's kill (X >= 10, mana value 12 or more) is castable this turn under the opposing locks:
    Deafening Silence's one noncreature spell not spent, Lavinia's land count at least 12."""
    return getattr(s, "noncreature_left", 99) >= 1 and getattr(s, "noncreature_mv_cap", 99) >= 12


def check_win(s, catalogue: Any):
    """A win once an engine is live and an outlet is in play or castable with mana besides the engine's colourless.
    Thrasios draws until Finale while Finale is in the library; Finale in hand needs {G}{G} and one hasty attacker per
    opponent: the creatures that can attack (an untapped one; Finale gives haste), Finale's own creature, and bodies
    the engine's colourless casts from hand. With Finale in hand and no green, Thrasios digs for a green rock the
    engine casts (tr-r01 g05-0fa8: the executor could pay Finale only from lands, counted a tapped Kinnan as an
    attacker, and nobody acted on the 'verified' win)."""
    from .model import pay, parse, replace
    if s.won:
        return s
    lid = engine(s)
    if not lid:
        return s
    # Finale of Devastation is a noncreature spell whose kill needs X >= 10 (mana value 12 or more): an opposing
    # Deafening Silence with our one noncreature spell of the turn spent, or Lavinia, Azorius Renegade with fewer than
    # 12 lands, makes it uncastable this turn, so no route ending in Finale is a win (tr-r08 ia-fresh-single g03-ae54
    # rows 221-692: Basalt Monolith was cast as the turn's one noncreature spell under Sisay's Silence and Lavinia, the
    # plan still read 'verified win (kinnan_basalt_finale)' and the loop ran 470 decisions for a Finale the engine never
    # offered)
    nc_left = getattr(s, "noncreature_left", 99)
    if not finale_castable(s):
        return s
    # a tapped monolith's first untap comes from the same sources as Finale's {G}{G} (tr-r05 g04-892b row 163:
    # Basalt tapped, pool empty, three lands: the untap took both green lands and Finale was never castable)
    rock, untap = ENGINE_ROCK[lid]
    first = "" if any(x.name == rock for x in s.sources) else untap
    rest = replace(s, sources=tuple(x for x in s.sources if x.name != rock))
    # a green rock cast from hand or the library is a second noncreature spell (Packbeast is a creature)
    rock_ok = (lambda n: nc_left >= 2 or n in GENERIC_BODIES)
    green = pay(rest, parse(first + "{G}{G}")) is not None or (
        (any(green_rock(s, h) and rock_ok(h) for h in s.hand) or PACKBEAST in s.battlefield)
        and (not first or pay(rest, parse(first)) is not None))
    dig = THRASIOS in s.battlefield and any(green_rock(s, n) and rock_ok(n) for n in s.library)
    if THRASIOS in s.battlefield and FINALE in s.library and (green or dig):
        # Thrasios draws until Finale (the deck's one modelled finisher: bench k3 kb-l2 spent Finale at X=8 on
        # Thrasios, and a Thrasios with no Finale left to draw only decks us)
        return replace(s, won=f"{lid}_thrasios")
    if FINALE in s.hand and s.sorcery and green and finale_reaches(s):
        # X from the engine: Finale fetches Thrasios (the outlet), or with X of 40 three hasty attackers kill the
        # three opponents; with neither, one hasty attacker per creature we have
        sure = THRASIOS in s.library or attackers(s) >= 3
        return replace(s, won=f"{lid}_finale", risk=0.0 if sure else 0.5)
    if FINALE in s.hand and s.sorcery and dig:          # the draws also find the tramplers a blocked table needs
        # no green besides the engine: Thrasios draws until a green rock, the engine casts it, then Finale
        return replace(s, won=f"{lid}_thrasios")
    return s


# ---- check_win per state (round 9: 1.6M calls a round) -----------------------------------------------------------
import threading as _threading

_WIN_CACHE = _threading.local()
WIN_CACHE_MAX = 20000


def _win_key(s) -> tuple:
    """Everything check_win reads: the battlefield, sources and pool (model.pay), life, the opponents' colours (Fellwar
    Stone), the locks, hand, library, sorcery timing and the attackers. Not the trail, storm or other bookkeeping, so
    states the search reaches by different orders share one answer."""
    return (s.deck, s.battlefield, s.sources, s.pool, s.life, s.opp_colours, s.noncreature_left, s.noncreature_mv_cap,
            s.artifact_lock, tuple(sorted(s.hand)), s.library, s.sorcery, s.creatures, s.tapped_bodies,
            s.walls, NYX in s.graveyard)


def check_win_cached(s, catalogue: Any = None):
    """``check_win`` once per distinct state (its inputs, ``_win_key``), per thread (each seat decides on its own
    thread); the answer is the same function of those inputs, so the cached result is rebuilt on ``s`` (its won line and
    risk). States without an engine maker and its monolith on the battlefield return at once without a lookup. The M0
    counter ``kinnan.check_win`` counts the evaluations; ``kinnan.check_win.cached`` the answers served from the cache."""
    if s.won or getattr(s, "artifact_lock", False):
        return s if s.won else check_win(s, catalogue)
    bf = s.battlefield
    if not ((KINNAN in bf and BASALT in bf) or (NYX in bf and (BASALT in bf or GRIM in bf))):
        return s
    cache = getattr(_WIN_CACHE, "d", None)
    if cache is None or len(cache) > WIN_CACHE_MAX:
        cache = _WIN_CACHE.d = {}
    key = _win_key(s)
    hit = cache.get(key)
    if hit is None:
        out = check_win(s, catalogue)
        cache[key] = (out.won, out.risk) if out.won else ("", None)
        return out
    try:
        from .metrics import bump
        bump("kinnan.check_win.cached")
    except Exception:  # noqa: BLE001 - counters are optional
        pass
    won, risk = hit
    if not won:
        return s
    from .model import replace
    return replace(s, won=won, risk=risk)


# rocks the engine's colourless casts that tap for green at once (with Kinnan: two green, Finale's {G}{G}); Arcane
# Signet makes the commander's colours, Mox Amber needs a legendary creature (Kinnan, Thrasios)
GREEN_ROCKS = {"Arcane Signet": 2, "Talisman of Curiosity": 2, "Fellwar Stone": 2, "Mox Amber": 0, "Lotus Petal": 0,
               # colour converters of the list (decks/benchmark/cedh-pod-v1/kinnan.txt) the engine's colourless casts:
               # Stonework Packbeast ('{2}: Add one mana of any color', no tap: any number of green), Simic Signet
               # ('{1}, {T}: Add {G}{U}'), Springleaf Drum ('{T}, Tap an untapped creature you control: any color').
               # Enduring Vitality needs {G}{G} itself; Birds of Paradise and Delighted Halfling need {G}
               "Stonework Packbeast": 2, "Simic Signet": 2, "Springleaf Drum": 1}
# creatures the engine's colourless casts: one more hasty attacker for Finale
GENERIC_BODIES = {"Spellskite": 2, "Stonework Packbeast": 2}


def green_rock(s, name: str) -> bool:
    if name not in GREEN_ROCKS:
        return False
    if name == "Fellwar Stone":
        return "G" in (s.opp_colours or "")
    if name == "Mox Amber":
        return KINNAN in s.battlefield or THRASIOS in s.battlefield
    if name == "Springleaf Drum":
        return s.creatures - getattr(s, "tapped_bodies", 0) >= 1
    return True


_POOL_FILTER = re.compile(r"^\s*\{(\d+)\}\s*(,\s*\{t\}\s*)?:\s*add (one mana of any colou?r|\{g\})", re.I)


def pool_filter_cost(rules) -> int:
    """The pool mana one green from this permanent's filter ability costs (0: none): '{2}: Add one mana of any color'
    (Stonework Packbeast, no tap: repeatable) or '{1}, {T}: Add {G}{U}' (Simic Signet, once while untapped)."""
    for r in rules or []:
        m = _POOL_FILTER.match(str(r))
        if m:
            return int(m.group(1))
    return 0


def pool_filter_repeats(rules) -> bool:
    return any(_POOL_FILTER.match(str(r)) and not _POOL_FILTER.match(str(r)).group(2) for r in rules or [])


PACKBEAST = "Stonework Packbeast"


def model_source(rules) -> bool:
    """False for a permanent whose only mana ability is a no-tap filter ('{2}: Add one mana of any color'): it turns
    two mana into one and is no source of its own. The model took Stonework Packbeast for a free any-colour source
    (tr-r05 gf g06-7d1f row 64: Ancient Tomb, Fellwar Stone and Packbeast 'paid' Kinnan's {2}{G}{U} with three mana;
    the cast rolled back). With the engine the filter's colour is the executor's (specialist._finale_plan) and
    check_win counts it as Finale's green."""
    adds = [str(r) for r in rules or [] if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()]
    return not (adds and all(_POOL_FILTER.match(r) and not _POOL_FILTER.match(r).group(2) for r in adds))


def creatures_enter_tapped(view) -> str | None:
    """The opponent whose permanent makes our creatures enter tapped (Spider-Woman, Stunning Savior: 'artifacts and
    creatures your opponents control enter tapped'), or None. A creature cast or put onto the battlefield this turn,
    Finale's own included, is then no attacker: Finale gives haste, not an untap (tr-r07acc replay gf-seen-single
    g01: Fyndhorn Elves, Spellskite, Stonework Packbeast and Colossal Skyturtle all entered tapped)."""
    for o in view.opponents:
        for p in o.battlefield:
            for r in (p.rules or []):
                low = str(r).lower()
                if "enter tapped" in low and "creature" in low and "opponents control" in low:
                    return o.name
    return None


def finale_attackers(view, x: int, paid_by: list[str] | tuple = ()) -> tuple[int, str]:
    """Finale of Devastation at ``x`` from the seat's view: (hasty attackers, '' when they kill every living opponent
    after blocks, else why not). Attackers are our untapped creatures that are not defenders, less those the {G}{G}
    payment taps (``paid_by``: their ids, '' for a Springleaf Drum tap, which takes the weakest creature left), each
    at +X/+X with haste, plus Finale's own creature at power X; the opponents' untapped blockers stop them by
    combat.py's per-opponent assignment, the one the attack declares (tr-r07acc gf-seen-single g01 row 676: Finale
    cast for 'four hasty attackers for three opponents' into five untapped blockers; the split killed two of three)."""
    from dataclasses import replace as dc_replace
    from . import combat
    mine = [p for p in view.me.battlefield if p.is_creature and not p.tapped and not p.has("defender")]
    tapped = {pid for pid in paid_by if pid}
    mine = [p for p in mine if str(p.id) not in tapped]
    for _ in range(sum(1 for pid in paid_by if not pid)):
        if mine:
            mine.remove(min(mine, key=lambda p: (p.has("flying") or p.has("can't be blocked"), int(p.power or 0))))
    pool = [dc_replace(p, power=int(p.power or 0) + int(x), keywords=set(p.keywords) | {"haste"}) for p in mine]
    if creatures_enter_tapped(view):
        pass                                    # Finale's creature enters tapped: no attacker
    elif mine:
        pool.append(dc_replace(mine[0], id="finale-creature", name="Finale's creature", power=int(x),
                               toughness=int(x), keywords={"haste"}))
    else:
        from ..generalist.view import Perm
        pool.append(Perm(id="finale-creature", name="Finale's creature", controller=view.me.name, power=int(x),
                         toughness=int(x), is_creature=True, keywords={"haste"}))
    opps = sorted((o for o in view.opponents if o.alive and o.life > 0), key=lambda o: o.life)
    if not opps:
        return len(pool), ""
    if not pool:
        return 0, f"no untapped attacker at X={x} (our new creatures enter tapped: {creatures_enter_tapped(view)})"
    pool.sort(key=combat._dmg, reverse=True)
    blockers = sum(len(combat.blockers_of(o)) for o in opps)
    if len(opps) <= combat.MAX_OPPONENTS and combat._allocate(pool, tuple(opps)) is not None:
        return len(pool), ""
    return len(pool), (f"{len(pool)} hasty attacker(s) at X={x} do not kill all {len(opps)} opponents past their "
                       f"{blockers} untapped blocker(s)")


def attackers(s) -> int:
    """Hasty attackers Finale of Devastation gives us: creatures not tapped (summoning sickness does not matter),
    Finale's own creature, and bodies the engine casts from hand."""
    return max(0, s.creatures - getattr(s, "tapped_bodies", 0)) + 1 + sum(1 for h in s.hand if h in GENERIC_BODIES)


def finale_reaches(s) -> bool:
    """Finale's attack kills every opponent past its blockers. Without blockers one attacker each does. With them an
    opponent needs a trampler (Nyxbloom Ancient, in play or fetched by Finale) or one attacker more than it has
    blockers; hgold3 game 2 turn 5 read 'verified' with three attackers into sixteen blockers. A coarse count for the
    model's search; the committed win allocates the real attack (win_search.finish)."""
    walls = tuple(getattr(s, "walls", ()) or ())
    if not any(walls):
        return True
    n = attackers(s)
    if n < len(walls):
        return False
    tramplers = (1 if NYX in s.battlefield else 0) + (1 if NYX in s.library or NYX in s.graveyard else 0)
    rest = sorted(walls, reverse=True)[tramplers:]
    return n - min(tramplers, len(walls)) >= sum(w + 1 for w in rest)


def resolve(s, a, k, catalogue: Any):
    """A Kinnan-deck permanent that has resolved (model._resolve_cast moved it and counted its types): Basalt
    Monolith is a source; a mana creature is one from next turn (summoning sick)."""
    from .model import Src, replace
    if k.fx == "basalt":
        s = replace(s, sources=s.sources + (Src(BASALT, "C", 3),))
    elif k.fx == "dork":
        s = replace(s, tapped=s.tapped + (Src(a.card, str(k.params.get("colours", "G"))),))
    return check_win_cached(s, catalogue)


def put_onto_battlefield(s, card: str, catalogue: Any, trail):
    """A tutor's card put onto the battlefield (Finale, Green Sun's Zenith, Reshape, Tezzeret): it resolves as if
    cast, unpaid."""
    from .model import Act, _resolve_cast, replace
    s = replace(s, hand=s.hand + (card,))
    return _resolve_cast(s, Act("cast", card), catalogue, trail)


def sacrifice_artifact(s, keep: tuple[str, ...] = (BASALT, GRIM)):
    """Reshape's and Transmute Artifact's additional cost: the least useful artifact (a spent one-shot first, then
    the smallest rock), never a monolith. None when there is none."""
    from .model import replace
    cands = [n for n in s.battlefield if n in SACRIFICEABLE and n not in keep]      # the sort below is total
    if not cands:
        return None, None
    tapped = {x.name for x in s.tapped}
    cands.sort(key=lambda n: (n not in tapped, n not in tapped or n not in STAYS_TAPPED, SACRIFICEABLE.index(n)))      # a rock that has made its mana for good, then one that untaps
    victim = cands[0]
    return victim, replace(s, battlefield=s.battlefield - {victim}, graveyard=s.graveyard | {victim},
                           sources=tuple(x for x in s.sources if x.name != victim),
                           tapped=tuple(x for x in s.tapped if x.name != victim), artifacts=max(0, s.artifacts - 1))


STAYS_TAPPED = ("Mana Vault",)
# artifacts Reshape and Transmute Artifact may sacrifice, least useful first (mana value in brackets for Transmute)
SACRIFICEABLE = ("Lotus Petal", "Mox Amber", "Mox Opal", "Chrome Mox", "Mox Diamond", "Springleaf Drum",
                 "Moonsilver Key", "Fellwar Stone", "Arcane Signet", "Simic Signet", "Talisman of Curiosity",
                 "Mana Vault", "Sol Ring", "Mirage Mirror", "Stonework Packbeast", "Imposter Mech")


def may_win(s, catalogue: Any) -> bool:
    """A cheap necessary condition for an assembly this turn: each missing role (engine maker, monolith, outlet)
    held or reachable with one tutor each, and some mana."""
    from .model import max_mana
    if s.won:
        return True
    have = set(s.hand) | s.battlefield | {n for n, _c in s.command}
    if KINNAN not in have and NYX not in have and not any(t in s.hand for t in CREATURE_TUTORS):
        return False
    tutors = [h for h in s.hand if h in CREATURE_TUTORS or h in ARTIFACT_TUTORS]
    missing = 0
    missing += not (KINNAN in have or NYX in have)
    missing += not (BASALT in have or (NYX in have and GRIM in have))
    missing += not (THRASIOS in have or FINALE in have)
    if missing > len(tutors):
        return False
    return max_mana(s, catalogue) + (3 if KINNAN in have else 0) >= 3 + 2 * missing


def progress(s, catalogue: Any) -> float:
    """The early-turn term for Kinnan (planner.Valuer.progress): the engine's roles in place or held, tutors that
    find a missing role, and mana (Kinnan's bonus counted: he is the deck's mana engine before he is a combo piece)."""
    from .model import card_types
    hand = set(s.hand)
    zone = {n for n, _c in s.command}

    def role(on_bf: tuple[str, ...], held: tuple[str, ...]) -> float:
        if any(x in s.battlefield for x in on_bf):
            return 1.0
        if any(x in hand or x in zone for x in held):
            return 0.65
        return 0.0
    maker = role((KINNAN, NYX), (KINNAN, NYX))
    rock = role((BASALT,) + ((GRIM,) if NYX in s.battlefield | hand else ()), (BASALT, GRIM))
    outlet = role((THRASIOS,), (THRASIOS, FINALE))
    roles = (maker, rock, outlet)
    tutors = sum(1 for h in hand if h in CREATURE_TUTORS or h in ARTIFACT_TUTORS)
    missing = sum(1 for r in roles if r < 0.65)
    mana = sum(amount(s, x) for x in s.sources + s.tapped if not x.one_shot)
    mana += min(1, sum(1 for h in hand if "Land" in card_types(h, catalogue)))
    score = 3.0 * sum(roles) / 3 + 1.2 * min(tutors, missing, 2) + 0.4 * min(tutors, 3) + 0.5 * min(mana, 8)
    score += 0.05 * len(hand) + (1.0 if KINNAN in s.battlefield else 0.0)
    return score


CREATURE_TUTORS = ("Finale of Devastation", "Green Sun's Zenith", "Chord of Calling", "Nature's Rhythm",
                   "Invasion of Ikoria")
ARTIFACT_TUTORS = ("Fabricate", "Trophy Mage", "Reshape", "Transmute Artifact", "Tezzeret the Seeker")

__all__ = ["KINNAN", "BASALT", "GRIM", "NYX", "THRASIOS", "FINALE", "PIECES", "OUTLETS", "FX", "amount", "engine",
           "GREEN_ROCKS", "GENERIC_BODIES", "green_rock", "attackers", "check_win", "check_win_cached", "resolve", "progress", "put_onto_battlefield", "sacrifice_artifact", "may_win"]
