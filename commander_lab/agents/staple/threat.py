"""Opponent card recognition and threat grading (brief section 9).

``assess`` grades every opposing PUBLIC card (battlefield, stack, graveyard, exile, command zone) that has a staple
adviser or a profile here. The grade separates:

* ``powerful``   a strong card that is not doing much right now (Rhystic Study when nobody is casting);
* ``useful``     a card actively working now, or constraining something we hold (Opposition Agent while we hold
                 tutors, Drannith Magistrate while our commander is in the command zone);
* ``imminent``   all the pieces of a combination are VISIBLE but it is not yet running (a piece on the stack or in
                 the command zone), or the card wins on its own given public facts (Thassa's Oracle on the stack);
* ``remove_now`` the combination is assembled, or the object on the stack wins if it resolves.

Rules: grades depend on public facts only (library sizes, devotion, graveyard size, untapped mana, hand sizes,
zones). A hidden partner is never assumed: a combination with a piece we cannot see is at most ``useful``.
Card advisers may supply their own ``threat`` hook; its grade wins, and the ``restricts`` vocabulary is completed
from the profile table here when the hook leaves it empty. Cards without a hook use the profile table, then the
deck-independent combination table. Game Changers are never graded up for being Game Changers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from .combos import StapleCombo, combos_with
from .framework import THREAT_LEVELS, Threat

if TYPE_CHECKING:  # pragma: no cover
    from .state import StapleState

_PUBLIC_OPP = ("opp_battlefield", "opp_stack", "opp_graveyard", "opp_exile", "opp_command")
WINNING = ("win", "infinite_mana", "infinite_draw")
MULTIPLIERS = ("Kinnan, Bonder Prodigy", "Rings of Brighthearth", "Forsaken Monument", "Power Artifact")


def _level_rank(level: str) -> int:
    return THREAT_LEVELS.index(level) if level in THREAT_LEVELS else 0


def opp_visible(s: "StapleState", controller: str) -> set[str]:
    return {x.name for x in s.seen if x.controller == controller and x.zone in _PUBLIC_OPP}


def _zone_names(s: "StapleState", controller: str, zone: str) -> set[str]:
    return {x.name for x in s.seen if x.controller == controller and x.zone == zone}


# ---- public facts ---------------------------------------------------------------------------------------------------

def storm_count(s: "StapleState") -> int:
    """Spells cast this turn if the observation exposes it, else the number of opposing objects on the stack."""
    obs = s.ctx.req.observation or {}
    for k in ("storm_count", "spells_cast_this_turn", "spells_cast"):
        if isinstance(obs.get(k), (int, float)):
            return int(obs[k])
    return len(s.view.stack or [])


def devotion(perms, letter: str) -> int:
    n = 0
    for p in perms:
        cost = str((p.card or {}).get("mana_cost") or "")
        n += cost.count("{" + letter + "}") + cost.count("{" + letter + "/")
    return n


def open_mana(s: "StapleState", controller: str) -> int:
    o = s.view.opponent(controller)
    if o is None:
        return 0
    return sum(1 for p in o.battlefield if not p.tapped and (p.is_land or "mana_production" in p.classes))


def _is_their_turn(s: "StapleState", controller: str) -> bool:
    return s.view.active_player == controller


def _we_hold(s: "StapleState", needle: str) -> bool:
    return any(needle in " ".join(h.rules).lower() for h in s.view.hand)


def _our_commander_waiting(s: "StapleState") -> bool:
    on_bf = {p.name for p in s.view.me.battlefield}
    return any(c not in on_bf for c in s.view.me.commanders)


def _our_artifact_mana(s: "StapleState") -> int:
    n = sum(1 for p in s.view.me.battlefield if not p.is_land and "mana_production" in p.classes
            and "Artifact" in ((p.card or {}).get("types") or []))
    n += sum(1 for h in s.view.hand if "Artifact" in ((h.card or {}).get("types") or [])
             and "add {" in " ".join(h.rules).lower())
    return n


# ---- combination progress (zone aware, visible pieces only) --------------------------------------------------------

def combo_state(s: "StapleState", c: StapleCombo, controller: str) -> tuple[list[str], list[str], list[str]]:
    """(ready, coming, missing) pieces. ``ready``: in the zone the combination needs. ``coming``: visible but not
    yet there (on the stack, or a commander in the command zone). ``missing``: not visible: never assumed."""
    bf = _zone_names(s, controller, "opp_battlefield")
    stack = _zone_names(s, controller, "opp_stack")
    cmd = _zone_names(s, controller, "opp_command")
    gy = _zone_names(s, controller, "opp_graveyard")
    ex = _zone_names(s, controller, "opp_exile")
    ready: list[str] = []
    coming: list[str] = []
    missing: list[str] = []
    zones = c.zones or ("any",) * len(c.pieces)
    for piece, zone in zip(c.pieces, zones):
        if zone == "battlefield":
            (ready if piece in bf else coming if piece in stack | cmd else missing).append(piece)
        elif zone == "graveyard":
            (ready if piece in gy else coming if piece in stack else missing).append(piece)
        elif zone == "hand":                       # hidden for an opponent: only a cast (stack) shows it
            (ready if piece in stack | bf else missing).append(piece)
        else:
            (ready if piece in bf | stack | gy | ex else coming if piece in cmd else missing).append(piece)
    return ready, coming, missing


def _combo_threat(s: "StapleState", name: str, controller: str, zone: str) -> Threat | None:
    best: Threat | None = None
    for c in combos_with(name):
        ready, coming, missing = combo_state(s, c, controller)
        if missing:
            if len(missing) == 1 and len(ready) + len(coming) >= 2:
                t = Threat(name, controller, "useful", 5.0, f"{c.id}: {missing[0]} not visible (not assumed)")
            else:
                continue
        elif coming:
            t = Threat(name, controller, "imminent", 7.5, f"{c.id}: all pieces visible, {', '.join(coming)} not yet in play")
        elif c.outcome in WINNING:
            t = Threat(name, controller, "remove_now", 9.5, f"{c.id} assembled ({', '.join(c.pieces)})")
        else:
            t = Threat(name, controller, "imminent", 7.0, f"{c.id} engine assembled ({c.outcome})")
        if best is None or _level_rank(t.level) > _level_rank(best.level):
            best = t
    if best is not None:
        return best
    if zone == "opp_battlefield" and combos_with(name):
        return Threat(name, controller, "powerful", 4.0, "combination piece; partners not visible")
    return None


# ---- profiles: restrictions and context-aware grades ------------------------------------------------------------------

@dataclass(frozen=True)
class Profile:
    restricts: tuple[str, ...] = ()
    danger: float = 4.0
    why: str = ""
    # (state, controller, zone) -> (level, danger, reason) or None
    grade: Callable[["StapleState", str, str], tuple[str, float, str] | None] | None = None
    zones: tuple[str, ...] = ("opp_battlefield",)   # zones in which the card counts


def _g_oracle(s, ctrl, zone):
    o = s.view.opponent(ctrl)
    if o is None:
        return None
    if zone == "opp_stack":
        dev = devotion(o.battlefield, "U") + 2
        if o.library_size <= dev:
            return "remove_now", 10.0, f"wins on resolution: library {o.library_size} <= devotion {dev}"
        partners = {"Demonic Consultation", "Tainted Pact"} & opp_visible(s, ctrl)
        if partners:
            return "remove_now", 10.0, f"{sorted(partners)[0]} visible beside Oracle: library empties"
        return "imminent", 7.0, f"library {o.library_size} > devotion {dev}; wins only with a partner we cannot see"
    return "powerful", 3.0, "win piece outside a line"


def _g_breach(s, ctrl, zone):
    o = s.view.opponent(ctrl)
    if o is None:
        return None
    gy = len(o.graveyard)
    vis = opp_visible(s, ctrl)
    mana = open_mana(s, ctrl)
    if "Lion's Eye Diamond" in vis and zone == "opp_battlefield":
        return "imminent", 8.0, "Underworld Breach with Lion's Eye Diamond visible: engine ready"
    if gy >= 8 and mana >= 3 or storm_count(s) >= 3:
        return "imminent", 7.0, f"Breach with {gy} cards in graveyard and {mana} open mana (storm {storm_count(s)})"
    return "powerful", 5.0, f"combination engine; graveyard {gy}, open mana {mana}"


def _g_agent(s, ctrl, zone):
    if _we_hold(s, "search your library"):
        return "useful", 6.0, "we hold a tutor and they would control the search"
    return "powerful", 4.5, "controls our searches"


def _g_bowmasters(s, ctrl, zone):
    if _we_hold(s, "draw") and s.life <= 15:
        return "useful", 5.5, "pings and grows on each extra draw we hold"
    return "powerful", 4.5, "punishes extra draws"


def _g_drannith(s, ctrl, zone):
    if _our_commander_waiting(s):
        return "useful", 6.0, "our commander is in the command zone and cannot be cast"
    return "powerful", 3.5, "blocks commander casts"


def _g_abolisher(s, ctrl, zone):
    o = s.view.opponent(ctrl)
    if o is None:
        return None
    vis = opp_visible(s, ctrl)
    near = False
    for pc in vis:
        for c in combos_with(pc):
            ready, coming, missing = combo_state(s, c, ctrl)
            if len(ready) + len(coming) >= 2 and len(missing) <= 1 and c.outcome in WINNING:
                near = True
    their_turn = _is_their_turn(s, ctrl)
    mana = open_mana(s, ctrl)
    if their_turn and (near or (o.hand_size >= 4 and mana >= 5)):
        return "imminent", 7.5, f"protected go-off window: {'near-complete combo visible' if near else f'{o.hand_size} cards and {mana} open mana'}"
    if their_turn:
        return "useful", 5.0, "we cannot respond on their turn"
    return "powerful", 4.0, "protects its controller's turn"


def _g_basalt(s, ctrl, zone):
    vis = opp_visible(s, ctrl)
    mult = [m for m in MULTIPLIERS if m in vis]
    if mult:
        ready = _zone_names(s, ctrl, "opp_battlefield")
        if mult[0] in ready:
            return "remove_now", 9.5, f"Basalt Monolith with {mult[0]} in play: infinite colourless mana"
        return "imminent", 7.5, f"Basalt Monolith and {mult[0]} both visible, {mult[0]} not yet in play"
    return "powerful", 3.5, "no visible mana multiplier"


def _g_ouphe(s, ctrl, zone):
    n = _our_artifact_mana(s)
    if n:
        return "useful", 6.0, f"blanks our {n} artifact mana source(s)"
    return "powerful", 4.5, "blanks artifact abilities"


def _g_tax(s, ctrl, zone):
    o = s.view.opponent(ctrl)
    casting = sum(1 for x in s.view.opponents if x.hand_size >= 3)
    if casting >= 2 or (o is not None and o.hand_size >= 5):
        return "useful", 5.0, "cards in hand: taxing real casts"
    return "powerful", 4.5, "recurring draw/tax; little casting now"


def _g_hate(s, ctrl, zone):
    if len(s.view.me.graveyard) >= 5 or any("escape" in " ".join(h.rules).lower() for h in s.view.hand):
        return "useful", 5.5, "graveyard hate against our graveyard"
    return "powerful", 4.0, "graveyard hate"


_ALL = ("opp_battlefield",)
PROFILES: dict[str, Profile] = {
    "Thassa's Oracle": Profile((), 8.0, "win piece", _g_oracle, ("opp_battlefield", "opp_stack")),
    "Underworld Breach": Profile((), 5.0, "engine", _g_breach, ("opp_battlefield", "opp_stack")),
    "Opposition Agent": Profile(("search", "tutor_reveal"), 4.5, "controls our searches", _g_agent),
    "Aven Mindcensor": Profile(("search",), 3.5, "searches see four cards", _g_agent),
    "Archivist of Oghma": Profile(("search", "tutor_reveal"), 3.5, "rewards our searches"),
    "Orcish Bowmasters": Profile(("extra_draw",), 4.5, "punishes extra draws", _g_bowmasters,
                                 ("opp_battlefield", "opp_stack")),
    "Narset, Parter of Veils": Profile(("extra_draw",), 4.5, "we draw at most one extra card per turn"),
    "Leovold, Emissary of Trest": Profile(("extra_draw",), 4.5, "we draw at most one card per turn"),
    "Notion Thief": Profile(("extra_draw",), 5.0, "steals our extra draws", None, ("opp_battlefield", "opp_stack")),
    "Spirit of the Labyrinth": Profile(("extra_draw",), 3.5, "we draw only the first card each turn"),
    "Drannith Magistrate": Profile(("commander",), 4.5, "no spells from the command zone", _g_drannith),
    "Grand Abolisher": Profile(("counter_our_spells", "activated"), 5.0, "protects its controller's turn", _g_abolisher),
    "Basalt Monolith": Profile((), 4.0, "mana engine", _g_basalt),
    "Collector Ouphe": Profile(("artifact_mana", "activated"), 4.5, "blanks artifact abilities", _g_ouphe),
    "Null Rod": Profile(("artifact_mana", "activated"), 4.5, "blanks artifact abilities", _g_ouphe),
    "Stony Silence": Profile(("artifact_mana", "activated"), 4.5, "blanks artifact abilities", _g_ouphe),
    "Rhystic Study": Profile(("cast",), 5.0, "draws unless we pay {1}", _g_tax),
    "Mystic Remora": Profile(("cast", "noncreature"), 5.0, "draws on noncreature spells", _g_tax),
    "Esper Sentinel": Profile(("cast", "noncreature"), 4.5, "taxes our first noncreature spell", _g_tax),
    "Grand Arbiter Augustin IV": Profile(("cast",), 4.5, "taxes our spells", _g_tax),
    "Thalia, Guardian of Thraben": Profile(("cast", "noncreature"), 4.0, "noncreature spells cost {1} more"),
    "Sphere of Resistance": Profile(("cast",), 4.0, "spells cost {1} more"),
    "Lotho, Corrupt Shirriff": Profile(("second_spell",), 3.5, "pays them when we cast a second spell"),
    "Archon of Emeria": Profile(("second_spell",), 4.5, "one spell each turn"),
    "Rule of Law": Profile(("second_spell",), 4.5, "one spell each turn"),
    "Deafening Silence": Profile(("second_spell", "noncreature"), 4.5, "one noncreature spell each turn"),
    "Cursed Totem": Profile(("activated",), 4.0, "creature abilities cannot be activated"),
    "Pithing Needle": Profile(("activated",), 3.5, "a named card's abilities are off"),
    "Torpor Orb": Profile(("etb",), 4.0, "creatures' enter triggers are off"),
    "Hushbringer": Profile(("etb",), 4.0, "enter triggers are off"),
    "Rest in Peace": Profile(("graveyard",), 4.5, "graveyard exiled", _g_hate),
    "Leyline of the Void": Profile(("graveyard",), 4.5, "graveyard exiled", _g_hate),
    "Dauthi Voidwalker": Profile(("graveyard",), 4.5, "cards go to exile instead", _g_hate),
    "Ghostly Prison": Profile(("attack",), 3.5, "attacking costs {2} each"),
    "Propaganda": Profile(("attack",), 3.5, "attacking costs {2} each"),
    "Sulfuric Vortex": Profile(("lifegain",), 3.5, "no life gain"),
}


def _from_profile(s: "StapleState", name: str, controller: str, zone: str) -> Threat | None:
    p = PROFILES.get(name)
    if p is None or zone not in p.zones:
        return None
    g = p.grade(s, controller, zone) if p.grade else None
    if g is None:
        return Threat(name, controller, "powerful", p.danger, p.why or "restrictive card", restricts=p.restricts)
    level, danger, reason = g
    return Threat(name, controller, level, danger, reason, restricts=p.restricts)


def _merge(hooked: Threat, name: str) -> Threat:
    p = PROFILES.get(name)
    if p and p.restricts and not hooked.restricts:
        return Threat(hooked.card, hooked.controller, hooked.level, hooked.danger, hooked.reason, restricts=p.restricts)
    return hooked


def _best(*ts: Threat | None) -> Threat | None:
    out = None
    for t in ts:
        if t is not None and (out is None or (_level_rank(t.level), t.danger) > (_level_rank(out.level), out.danger)):
            out = t
    return out


def assess(s: "StapleState") -> list[Threat]:
    reg = s.registry
    out: dict[tuple[str, str], Threat] = {}
    for seen in s.seen:
        if seen.zone not in _PUBLIC_OPP:
            continue
        name = seen.name
        if name not in reg and name not in PROFILES and not combos_with(name):
            continue
        hooked = None
        if name in reg and reg.has_hook(name, "threat"):
            try:
                hooked = reg.get(name).threat(s, seen.controller, seen.zone)
            except Exception:  # noqa: BLE001 - a broken threat hook must not break the decision
                s.notes.append(f"threat_error:{name}")
        if hooked is not None:
            t = _merge(hooked, name)
            alt = _combo_threat(s, name, seen.controller, seen.zone)   # an assembled combination still outranks it
            if alt is not None and _level_rank(alt.level) > _level_rank(t.level):
                t = Threat(t.card, t.controller, alt.level, max(t.danger, alt.danger), alt.reason, restricts=t.restricts)
        else:
            prof = _from_profile(s, name, seen.controller, seen.zone)
            combo = _combo_threat(s, name, seen.controller, seen.zone)
            t = _best(prof, combo)
            if t is not None and prof is not None and t is combo:
                t = Threat(t.card, t.controller, t.level, t.danger, t.reason, restricts=prof.restricts)
        if t is None:
            continue
        key = (t.card, t.controller)
        if key not in out or (_level_rank(t.level), t.danger) > (_level_rank(out[key].level), out[key].danger):
            out[key] = t
    return sorted(out.values(), key=lambda t: (-_level_rank(t.level), -t.danger, t.card, t.controller))


def threat_for(s: "StapleState", name: str, controller: str | None = None) -> Threat | None:
    for t in s.threats:
        if t.card == name and (controller is None or t.controller == controller):
            return t
    return None


def worst(s: "StapleState") -> Threat | None:
    return s.threats[0] if s.threats else None


def opponent_win_imminent(s: "StapleState") -> Threat | None:
    """A visible opposing object that wins (or makes infinite) if it resolves or stays: overrides reservations."""
    for t in s.threats:
        if t.level == "remove_now":
            return t
    return None


def priority_targets(s: "StapleState", min_level: str = "powerful") -> list[Threat]:
    """Opposing threats in the order a removal or counter spell should consider them: level, then danger.

    ``min_level`` filters; control.py and interaction.py should pass ``"useful"`` (or ``"imminent"``) so a merely
    powerful card (Rhystic Study with nobody casting) is not answered by reflex. Never answer on Game Changer
    status alone."""
    floor = _level_rank(min_level)
    return [t for t in s.threats if _level_rank(t.level) >= floor]


def answer_worthy(t: Threat, *, spare_removal: bool = False) -> bool:
    """remove_now and imminent always; useful when we have spare interaction; powerful never."""
    if t.level in ("remove_now", "imminent"):
        return True
    return t.level == "useful" and spare_removal
