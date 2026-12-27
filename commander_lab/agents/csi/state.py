"""CSI-001 observable state: the model state (model.AState) built from what this seat may see (brief step 9.1).

Only public information and our own hand are read: our battlefield, graveyard, exile and hand; opponents'
battlefields; the stack. Our library is the *set* of decklist cards seen nowhere else; its order is never
assumed, except cards we ourselves put on top (Vampiric Tutor, Imperial Seal, Enlightened Tutor), which the
agent remembers until they are drawn.
"""

from __future__ import annotations

import hashlib
import re
from types import SimpleNamespace
from typing import Any

from . import borrowed, elsewhere, model, own_draws, parts, resources, searching, spelltax, turbo
from .knowledge import knowledge
from .kinnan import KINNAN, model_source
from .silenced import ALL, ban
from .stackread import still_comes
from .model import ANY, AState, NO_NONCREATURE, NO_SPELL, GUIDE_PAYS, HAND_GUIDES, SACRIFICE, Src, blue_pips, card_types, source_for_permanent

ENTER_TAPPED = re.compile(r"artifacts\b[^.]*\byour opponents control enter tapped", re.I)



# opposing permanents that stop artifacts' activated abilities (mana rocks included)
# an opposing permanent that lets us cast spells only at sorcery speed (the only such card in the pod's lists: sisay.txt)
TEFERI = "Teferi, Time Raveler"
ARTIFACT_LOCKS = frozenset({"Collector Ouphe", "Null Rod", "Stony Silence"})

def opponent_colours(view) -> str:
    cols = set()
    for o in view.opponents:
        for p in o.battlefield:
            if p.is_land:
                prod = (p.card or {}).get("produces") or []
                if "any" in prod:
                    cols |= set(ANY)
                cols |= {c for c in prod if c in ANY}
    return "".join(c for c in ANY if c in cols)


def dearer(view, cat) -> tuple:
    """What the permanents in play add to the cost of our spells (``AState.dearer``); () when nothing does."""
    tax = spelltax.read((((cat.get(p.name) if cat is not None else None) or {}).get("rules"), ours) for ours, held in
                        [(True, view.me.battlefield)] + [(False, o.battlefield) for o in view.opponents if getattr(o, "alive", True)] for p in held)
    return tax if any(tax) else ()


def _bars(view: Any, cat: Any, noncreature: int) -> dict[str, Any]:
    """What the permanents in play keep us from, as the fields of AState say it. ``noncreature``: our noncreature spells of this turn."""
    theirs = [p for o in view.opponents if getattr(o, "alive", True) for p in o.battlefield]
    every = [(o is view.me, p) for o in [view.me, *view.opponents] if getattr(o, "alive", True) for p in o.battlefield]
    # an opposing Lavinia, Azorius Renegade: our noncreature spells' mana value is capped by our land count
    lavinia = any(p.name == "Lavinia, Azorius Renegade" for p in theirs)
    cap = sum(1 for p in view.me.battlefield if p.is_land) if lavinia else 99
    if not lavinia and any("if no mana was spent to cast it, counter that spell" in str(r).lower() and (not ours or "whenever a player" in str(r).lower())
                           for ours, p in every for r in p.rules or []):
        cap = 98                        # Vexing Bauble, ours too, counters the spell no mana was spent on, whatever its mana value (F-093)
    # Deafening Silence anywhere: one noncreature spell a turn; the player counts ours (memory csi_noncreature)
    silence = any(p.name == "Deafening Silence" for o in [view.me, *view.opponents] for p in o.battlefield)
    return {"teferi": any(p.name == TEFERI for p in theirs), "artifact_lock": any(p.name in ARTIFACT_LOCKS for o in view.opponents for p in o.battlefield),
            "slow": any(ENTER_TAPPED.search(str(r)) for p in theirs for r in p.rules or ()), "noncreature_left": max(0, 1 - noncreature) if silence else 99,
            "noncreature_mv_cap": cap, "no_search": bool(searching.stopped(view)[0]), "dearer": dearer(view, cat)}


FREE = {"teferi": False, "artifact_lock": False, "slow": False, "noncreature_left": 99, "noncreature_mv_cap": 99, "no_search": False, "dearer": ()}


def _locks(view: Any, cat: Any, noncreature: int, bars: dict[str, Any]) -> tuple:
    """AState.locks: each opposing permanent that bars us from something and that a spell of our hand takes away, by the one description of that
    step (unlock.ways: what protects it, what brings it back), with what holds once it is gone. Our artifacts' mana that a lock held back is not
    counted again: the line stands without it."""
    if cat is None or not view.my_turn or all(bars[k] == v or not bars[k] and not v for k, v in FREE.items()):
        return ()
    from . import unlock
    out = []
    for w in unlock.ways([h.name for h in view.hand], lambda n: cat.get(n) or {}, view.me.battlefield, [o for o in view.opponents if getattr(o, "alive", True)]):
        if w.how != "cast":
            continue
        opps = unlock.without(view.opponents, w.lock)
        then = _bars(SimpleNamespace(me=view.me, my_turn=view.my_turn, hushed=getattr(view, "hushed", None), opponents=list(opps)), cat, noncreature)
        owner = next(o for o in view.opponents if any(p is w.lock for p in o.battlefield))
        if (changed := tuple((k, v) for k, v in then.items() if v != bars[k])) and not any(x[:2] == (w.card, w.lock.name) for x in out):
            out.append((w.card, w.lock.name, w.copied and any(p.is_land for p in owner.battlefield), changed))
    return tuple(out)


def _named_type(me: Any) -> str:
    """The creature type our Cavern of Souls named (the observed rules end "Chosen type: X"); "" without one."""
    return next((m[1].strip() for p in me.battlefield if p.name == model.CAVERN for r in getattr(p, "rules", None) or []
                 if (m := re.match(r"\s*Chosen type:\s*(\w[\w' -]*)", str(r)))), "")


GRANTED = re.compile(r"^\{t\}: add (?:one mana of any colou?r|\{([wubrg])\})\.?$")


TO_ALL = re.compile(r'^creatures you control have "\{t\}: add ')


def granted_mana(p: Any, ours: Any = ()) -> str:
    """The colours of a mana ability a creature of ours was given and does not print. (F-039, tr-r22 ia-fresh-02 row 105: Rograkh wears Paradise
    Mantle and paid for Silas Renn; the model saw four mana of five, and Ad Nauseam at 36 life was never weighed.) What a permanent gives them all
    (Cryptolith Rite, Enduring Vitality) is counted there, as that permanent's own mana."""
    if any(TO_ALL.match(str(r).lower().strip()) for q in ours for r in q.rules or ()):
        return ""
    printed = {str(r).lower().strip() for r in (p.card or {}).get("rules") or ()}
    got = [m for r in p.rules or () if (t := str(r).lower().strip()) not in printed and (m := GRANTED.match(t))]
    return "" if not got else "WUBRG" if any(m.group(1) is None for m in got) else "".join(sorted({m.group(1).upper() for m in got}))


def own_sources(ctx: Any, opp: str = "") -> tuple[list[Src], list[Src]]:
    """Part ``sources``: our untapped sources and those that untap with our next turn, each as the shared reading (resources.py) has it: colours by
    our commanders' identity, by the imprint, by the opponents' lands, mana given to creatures, nothing where an ability cannot be used. A creature that
    came this turn is in neither list, as before: what untaps permanents would count it."""
    view = ctx.view
    resources.settle(ctx)
    mine = view.me.battlefield
    off = resources.ouphe_out(view) or any(p.name in ARTIFACT_LOCKS for o in view.opponents for p in o.battlefield)
    n, cubs = sum(1 for p in mine if p.is_creature), resources.cubs(view)
    rows = [(p, resources.perm_sources(ctx, p, creatures=n, kinnan=False, ouphe=off, check_tap=not p.tapped, cubs=cubs, later=p.tapped)) for p in mine]
    rows = [(p, got) for p, got in rows if got]
    # a Springleaf Drum taps a creature besides: one that makes no mana itself, else the poorest that does is not counted
    drums = sum(1 for p, got in rows if not p.tapped and any(s.crew is not None for s in got))
    if drums:
        up = {str(p.id) for p, _g in rows if p.is_creature and not p.tapped}
        short = drums - sum(1 for p in mine if p.is_creature and not p.tapped and str(p.id) not in up)
        spare = sorted((p for p, _g in rows if str(p.id) in up), key=lambda p: max(len(s.colours) for _p, g in rows if _p is p for s in g))
        gone = {str(p.id) for p in spare[:max(0, short)]}
        rows = [(p, got) for p, got in rows if str(p.id) not in gone]

    def fed(me: Any) -> Any:
        """Whether something else of ours pays what this one's ability costs."""
        rest = [s for q, got in rows for s in got if q is not me and q.tapped == me.tapped and not s.cost.total]
        return lambda cost: resources.pay(cost, rest, resources.floating(ctx) if not me.tapped else None, ability=True) is not None
    up, down = [], []
    for p, got in rows:
        once = resources.stays_tapped(p)
        src = None if once and p.tapped else model.as_src(p.name, got, once, fed(p))
        if src is not None:
            (down if p.tapped else up).append(model.as_played(src, source_for_permanent(p.name, p.card, opp, ctx.catalogue), opp))
    up += [model.as_src(s.name, [s]) for s in resources.relic_sources(ctx, ouphe=off)]
    return up, down


def build_state(ctx, deck_cards: list[str], commanders: list[str], top: tuple[str, ...] = (),
                pool: dict[str, int] | None = None) -> AState:
    view = ctx.view
    me = view.me
    shared = parts.on("sources")
    opp = "".join(c for c in ANY if c in resources.opposing_land_colours(view)) if shared else opponent_colours(view)
    hand = tuple(h.name for h in view.hand)
    sources: list[Src] = []
    tapped: list[Src] = []
    if shared:
        sources, tapped = own_sources(ctx, opp)
    bf: set[str] = set()
    creatures = artifacts = tapped_bodies = 0
    devotion = 0
    # our spells cast this turn are storm already (a floor: the others' are not counted). bench bp03: read as 0, the Petal
    # loop looked too small once Demonic Tutor and Breach had resolved, and the verified line was dropped
    ca = (ctx.memory.__dict__.get("csi_casts") or (None, 0)) if getattr(ctx, "memory", None) is not None else (None, 0)
    storm = ca[1] if ca[0] == view.turn else 0
    nc = (ctx.memory.__dict__.get("csi_noncreature") or (None, 0)) if getattr(ctx, "memory", None) is not None else (None, 0)
    cast = nc[1] if nc[0] == view.turn else 0
    bars = _bars(view, ctx.catalogue, cast)
    lock, price = bars["artifact_lock"], bars["dearer"]
    hush = ban(view) if view.my_turn else None      # Orim's Chant on us: AState.noncreature_left below 0, for this turn alone
    if hush is not None and hush.what:
        bars["noncreature_left"] = NO_SPELL if hush.what == ALL else NO_NONCREATURE
    fetches: list[str] = []
    for p in me.battlefield:
        bf.add(p.name)
        k = knowledge(p.name)
        if k is not None and k.fx == "fetch" and not p.tapped:
            fetches.append(p.name)
        types = set((p.card or {}).get("types") or [])
        if p.is_creature:
            creatures += 1
            tapped_bodies += 1 if p.tapped else 0
        if "Artifact" in types or p.name in ARTIFACT_TOKENS:
            artifacts += 1
        if not p.is_land:
            devotion += blue_pips(p.name, ctx.catalogue)
        if shared:
            continue
        card = dict(p.card or {})
        # the observed rules carry what the printed card does not ('[Imprinted card - X]' on Chrome Mox); csi-dev40a
        # g36: the catalogue's rules hid a white imprint and Chrome Mox made nothing in the model
        card["rules"] = list(p.rules or []) + list(card.get("rules") or [])
        src = source_for_permanent(p.name, card, opp, ctx.catalogue)
        if src is None and p.is_creature and not ctx.p("csi_goldfish", 0) and (made := granted_mana(p, me.battlefield)):
            src = Src(p.name, made)
        if src is None or not model_source(p.rules):   # a no-tap filter is no source (tr-r05 g06-7d1f, kinnan.py)
            continue
        if k is not None and k.params.get("luck") and any("luck" in str(c).lower() and n
                                                          for c, n in (getattr(p, "counters", None) or {}).items()):
            # Gemstone Caverns put in from the opening hand keeps its luck counter: any colour (tr-r05 g02-0d8e: the
            # model read it as {C}, saw no ritual it could pay, and the staple's rituals went unchecked)
            src = Src(src.name, k.params["luck"], src.amount, src.one_shot, src.pain, src.land)
        if any("add {g} for each creature you control" in str(r).lower() for r in card["rules"]):
            n = sum(1 for q in me.battlefield if q.is_creature)
            if not n:
                continue                      # Gaea's Cradle with no creature makes nothing (it was read as one mana)
            src = Src(src.name, src.colours, n, src.one_shot, src.pain, src.land)
        src = model.one_c(src, price)
        if lock and "Artifact" in types:
            continue                          # an opponent's Collector Ouphe / Null Rod / Stony Silence
        if p.is_creature and p.summoning_sick:
            continue
        if p.name == "Mana Vault" and p.tapped:
            continue                          # it does not untap
        (tapped if p.tapped else sources).append(src)
    for p in me.battlefield:
        if p.is_land and any(str(r).lower().startswith("sacrifice this land: add {b}") for r in (p.rules or [])):
            # Rain of Filth resolved this turn: each land, tapped or not, also sacrifices for {B}. The mana plan names
            # the sacrifice ability (player._trace_plan), after the land's own tap (b544ec2 counted this with no way
            # to pay it and was reverted in 7185b5a)
            sources.append(Src(f"{p.name}{SACRIFICE}", "B", 1, one_shot=True, land=False))
    if GUIDE_PAYS:
        for h in hand:
            if h in HAND_GUIDES and (shared or h == "Simian Spirit Guide"):
                sources.append(Src(h, resources.HAND_GUIDES[h], 1, one_shot=True))
    if artifacts < 3:
        # Mox Opal makes mana only with metalcraft (three artifacts, itself included)
        sources = [x for x in sources if x.name != "Mox Opal"]
        tapped = [x for x in tapped if x.name != "Mox Opal"]
    gy = frozenset(str(c.get("name")) for c in me.graveyard if isinstance(c, dict))
    exile = frozenset(str(c.get("name")) for c in (getattr(view, "my_exile", None) or []) if isinstance(c, dict))
    from .win_search import command_zone
    command = command_zone(ctx, commanders)
    # our spells on the stack are not in the library (csi-dev40a g09: with Underworld Breach on the stack CSI
    # tutored for Underworld Breach twice); they are not in play either until they resolve (model.resolve_stack:
    # csi-dev40c g04 bargained an Arcane Signet still under the Beseech, and planned with its mana)
    on_stack = {str(it.get("name")) for it in (view.stack or []) if _ours(ctx, it) and not it.get("ability_text")}
    seen = set(hand) | bf | gy | exile | on_stack | elsewhere.away(ctx)
    library = frozenset(n for n in deck_cards if n not in seen and n not in commanders)
    stack = list(view.stack or [])
    # the bridge's stack item for a triggered ability carries its ability_text, not a type (csi-dev40a g09: the
    # trigger went unseen and CSI valued Tainted Pact in response at -500)
    # an Oracle that is being countered brings no trigger (tr-r15 ia-fresh-01 row 253: with Mindbreak Trap on it, Brain Freeze
    # emptied our own library for a win by Tainted Pact in response, and the next draw lost the game)
    oracle_trigger = still_comes("Thassa's Oracle", stack, ctx.view.me.name)
    sorcery = view.my_turn and view.is_main_phase and not stack
    flash = 1 if "Valley Floodcaller" in bf else 0     # noncreature spells only
    pool_t = tuple(sorted((k, int(v)) for k, v in (pool or {}).items() if k in ANY + "C" and v))
    known_top = tuple(t for t in top if t in library)
    deck = "kinnan" if KINNAN in commanders else ""
    zone: tuple = ()
    if deck:
        # the commander in the command zone is a card the search may cast (Kinnan: often the engine's last piece);
        # its cost carries the tax the specialist counts (specialist._commander_cost)
        tax = ctx.memory.__dict__.get("csi_cmd_tax", {}) if getattr(ctx, "memory", None) is not None else {}
        for c in sorted(command):
            base = ((ctx.catalogue.get(c) if ctx.catalogue else None) or {}).get("mana_cost") or ""
            zone += ((c, ("{%d}" % (2 * tax[c]) if tax.get(c) else "") + base),)
    out = AState(**borrowed.read(ctx, hand, on_stack, bf), deck=deck, command=zone, hand=hand, sources=tuple(sources), tapped=tuple(tapped), pool=pool_t, graveyard=gy, exile=exile,
                  library=library, library_size=int(me.library_size), battlefield=frozenset(bf),
                  storm=storm, cavern=_named_type(me), **bars,
                  locks=_locks(view, ctx.catalogue, cast, bars) if not deck and (hush is None or not hush.what) else (),
                  creatures=creatures, tapped_bodies=tapped_bodies, artifacts=artifacts,
                  walls=tuple(sorted((sum(1 for p in o.battlefield if p.is_creature and not p.tapped) for o in view.opponents
                                      if getattr(o, "alive", True)), reverse=True)), land_drop=view.land_drops_used == 0 and view.my_turn,
                  life=int(me.life), sorcery=sorcery, my_turn=view.my_turn,
                  own_turn=int(getattr(view, "turn", 0) or 0), main=view.my_turn and view.is_main_phase, breach="Underworld Breach" in bf,
                  flash=flash, oracle_trigger=oracle_trigger, library_gone=int(me.library_size) == 0,
                  devotion=devotion, top=known_top, opp_colours=opp, fetches=tuple(fetches),
                  forced=len(own_draws.forced(ctx)), tithe_rate=_tithe(ctx, bf))
    return turbo.fill(out, ctx, commanders) if turbo.kit_of(commanders) else out


# the predefined artifact tokens by the names the engine shows: no printed card gives their types (tr-r14 gf-fresh-04 row 49:
# with two Treasures and Sol Ring the Mox Opal was off in the model)
ARTIFACT_TOKENS = frozenset(n + x for n in ("Treasure", "Clue", "Food", "Blood", "Gold", "Map", "Powerstone", "Junk") for x in ("", " Token"))

TITHE_PRIOR = 0.5           # Treasures per opponent draw before three draws are seen with Smothering Tithe out


def _tithe(ctx, bf: set[str]) -> float:
    """Smothering Tithe's observed rate: Treasures gained per opponent draw since it entered (seat-visible: our
    Treasure count and the opponents' library sizes). Inert goldfish seats never pay; real opponents often do."""
    if "Smothering Tithe" not in bf:
        return 0.0
    view = ctx.view
    mem = ctx.memory.__dict__.setdefault("csi_tithe", {})
    treasures = sum(1 for p in view.me.battlefield if p.name in ("Treasure", "Treasure Token"))
    lib = sum(int(getattr(o, "library_size", 0) or 0) for o in view.opponents)
    if "lib0" not in mem:
        mem.update(lib0=lib, gained=0, prev=treasures)
    mem["gained"] += max(0, treasures - mem["prev"])
    mem["prev"] = treasures
    draws = mem["lib0"] - lib
    if draws < 3:
        return TITHE_PRIOR
    return max(0.0, min(1.0, mem["gained"] / draws))


def _ours(ctx, item: dict[str, Any]) -> bool:
    who = item.get("controller") or item.get("owner")
    return who in (None, ctx.view.me.name)


def fingerprint(ctx, extra: str = "") -> str:
    """A state fingerprint for caching evaluations: everything an evaluation reads (brief section 13)."""
    v = ctx.view
    me = v.me
    parts = [str(v.turn), str(v.step), str(v.my_turn), str(v.land_drops_used), str(me.life), str(me.library_size),
             ",".join(sorted(h.name for h in v.hand)),
             ",".join(sorted(f"{p.name}:{int(p.tapped)}" for p in me.battlefield)),
             ",".join(sorted(str(c.get("name")) for c in me.graveyard if isinstance(c, dict))),
             ",".join(sorted(str(c.get("name")) for c in (getattr(v, "my_exile", None) or []) if isinstance(c, dict))),
             ",".join(str(it.get("name")) for it in (v.stack or [])),
             ",".join(sorted(f"{o.name}:{p.name}" for o in v.opponents for p in o.battlefield)), extra]
    if lent := borrowed.read(ctx, [h.name for h in v.hand], [str(it.get("name")) for it in (v.stack or []) if _ours(ctx, it)], {p.name for p in me.battlefield}):
        parts.append(";".join(f"{k}={','.join(sorted(n))}" for k, n in sorted(lent.items())))
    return hashlib.blake2s("|".join(parts).encode("utf-8"), digest_size=8).hexdigest()


def in_deck(name: str) -> bool:
    k = knowledge(name)
    return bool(k and k.in_deck)
