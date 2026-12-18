"""Active-goldfish mode (csi_goldfish = 1): no interaction against opponents.

The brief: in an active goldfish race every strategic action meant to counter opponents' spells, disrupt their
development, remove their combo pieces, hold resources for future interaction, or delay a win for protection is
disabled. Mandatory effects and every legal winning action stay available (a win may affect opponents).

The reference advisers (frozen: generalist, competitive, staple) still recommend such casts, so this layer vetoes
them from CSI's side, at arbitration level 2 (a 'never': it overrides level-2 support too, see arbiter.py), unless a
line step supports the very same action (a verified win or a loop: Chain of Vapor or Snapback on our own permanent,
Legolas's Quick Reflexes untapping our own creature inside a Kinnan line). A vetoed action leaves the pass available
so the veto never leaves the pilot without a legal recommendation.

Classification (``interaction_cards``): built from the role data that already exists, not typed afresh:
  * the staple registry's categories counterspell, redirect, targeted_removal, mana_land_removal and stax
    (commander_lab/agents/staple: Swan Song, Force of Will, Cyclonic Rift, Chain of Vapor, Into the Flood Maw,
    Otawara, Boseiju, Collector Ouphe, Opposition Agent, Drannith Magistrate ...);
  * CSI's own tables: interaction.COUNTERS, strategy.ENGINE_ANSWERS and COMBAT_ANSWERS (Snapback, Pongify, Dismember,
    Abrupt Decay ...), and the knowledge advisers counterspell, redirect, bounce and hate_creature;
  * SUPPLEMENT: cards of the four pod decklists with no role data in those tables (found by reading the oracle text
    of every card in decks/benchmark/cedh-pod-v1/*.txt): Gilded Drake (exchanges an opponent's creature), Legolas's
    Quick Reflexes (split-second untap/protection; the removal specialist aims it at opponents), Silence and
    Deafening Silence, Touch the Spirit Realm, Lavinia, Teferi Time Raveler (stax), Spellskite, Sink into Stupor, Snap, This Town Ain't Big
    Enough, Redirect Lightning, Flare of Denial, Louisoix's Sacrifice, Dispel; Mnemonic Betrayal (it plays from
    opponents' graveyards).

Pitch creatures (``goldfish_pitch_vetoes``): Kinnan evoked Endurance and Subtlety (exile a green or blue card from the
hand for a creature whose enter trigger bottoms or tops an opponent's graveyard or spell: tr-r01g 8 of 12 leftover
interaction casts, tr-r02 gf g03-613d seat 3 rows 163-168). Hard-casting them as creatures stays; the evoke choice is
vetoed, the cast is not made when evoking is the only way, and their enter trigger takes no target (the prompt is
'up to one', cancellable). A line step on the same action keeps it.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from ..generalist.core import Recommendation, choice_key
from .arbiter import level_of

REGISTRY_CATEGORIES = ("counterspell", "redirect", "targeted_removal", "mana_land_removal", "stax")
KNOWLEDGE_ADVISERS = ("counterspell", "redirect", "bounce", "hate_creature")
SUPPLEMENT = frozenset({
    "Gilded Drake", "Touch the Spirit Realm", "Legolas's Quick Reflexes", "Silence", "Deafening Silence", "Lavinia, Azorius Renegade",
    "Teferi, Time Raveler", "Spellskite", "Sink into Stupor", "Snap", "This Town Ain't Big Enough",
    "Redirect Lightning", "Flare of Denial", "Louisoix's Sacrifice", "Dispel",
    "Mnemonic Betrayal",          # casts opponents' graveyards (tr-r02 gf g06-a8d6 row 116)
})
# a rec from one of these on the same action means a line step (a verified win or loop), not interaction: 'stack'
# is excluded (its counters score 40+ and would read as 'execution')
LINE_SPECIALISTS = frozenset({"win_planner", "breach_loop", "loop"})
VETO_REASON = "goldfish mode: no interaction against opponents"
ACTIONS = ("cast", "activate")


@lru_cache(maxsize=1)
def interaction_cards() -> frozenset[str]:
    from ..staple import build_registry
    from .interaction import COUNTERS
    from .knowledge import table
    from .strategy import COMBAT_ANSWERS, ENGINE_ANSWERS
    names: set[str] = set(SUPPLEMENT) | set(COUNTERS) | set(COMBAT_ANSWERS) | set(ENGINE_ANSWERS)
    reg = build_registry()
    for n in reg.names():
        r = reg.registration(n)
        if r is not None and r.category in REGISTRY_CATEGORIES:
            names.add(n)
    for n, k in table().items():
        if k.adviser in KNOWLEDGE_ADVISERS:
            names.add(n)
    return frozenset(names)


def forbidden_choice(c: dict[str, Any]) -> bool:
    return c.get("action") in ACTIONS and str(c.get("name")) in interaction_cards()


def goldfish_vetoes(choices: list[dict[str, Any]], recs: list[Recommendation], specialist, kind: str) -> list[Recommendation]:
    """Level-2 vetoes for every recommended cast/activation of an interaction card, plus a pass to fall back on.
    ``specialist`` is the CSI specialist (its ``rec`` builds a Recommendation)."""
    if kind != "priority":
        return []                                # target and yes/no prompts of an already cast effect are untouched
    banned = {choice_key(c): c for c in choices if forbidden_choice(c)}
    if not banned:
        return []
    supported: set[str] = set()
    for r in recs:
        if r.score > 0 and r.specialist != "stack" and (level_of(r) in (1, 3) or
                                                         (level_of(r) == 2 and r.specialist in LINE_SPECIALISTS)):
            supported.add(r.key)
    out: list[Recommendation] = []
    seen: set[str] = set()
    for r in recs:
        ch = r.action.get("choice") if isinstance(r.action, dict) else None
        if ch is None or str(ch) not in banned or r.key in supported or r.key in seen:
            continue
        seen.add(r.key)
        out.append(specialist.rec(dict(r.action), -1000.0, f"{VETO_REASON} ({banned[str(ch)].get('name')})", csi_level=2))
    if out:
        out.append(specialist.rec({"choice": "no"}, 0.001, "goldfish mode: the vetoed interaction is not cast", csi_level=6))
    return out


PITCH_CREATURES = ("Endurance", "Subtlety")


def _supported_keys(recs: list[Recommendation]) -> set[str]:
    out: set[str] = set()
    for r in recs:
        if r.score > 0 and r.specialist != "stack" and (level_of(r) in (1, 3) or
                                                        (level_of(r) == 2 and r.specialist in LINE_SPECIALISTS)):
            out.add(r.key)
    return out


def goldfish_pitch_vetoes(player, ctx, recs: list[Recommendation], kind: str) -> list[Recommendation]:
    """Goldfish: never evoke Endurance or Subtlety, and give their enter trigger no target (level 2 'nevers', unless a
    line step supports the same action)."""
    import re
    from .model import card_cost, pay
    sp = player.csi
    supported = _supported_keys(recs)
    out: list[Recommendation] = []
    if kind == "choose_choice" and "alternative cost" in (ctx.req.message or "").lower():
        evoked = []
        for c in ctx.choices:
            d = str(c.get("description") or "")
            m = re.search(r"\(source: ([^)]+)\)", d)
            if "evoke" in d.lower() and m and m.group(1) in PITCH_CREATURES and \
                    json.dumps({"choice": choice_key(c)}, sort_keys=True) not in supported:
                evoked.append(c)
        normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
        for c in evoked:
            out.append(sp.rec({"choice": choice_key(c)}, -1000.0, "goldfish mode: no evoke (two cards for no target)",
                              csi_level=2))
        if evoked and normal is not None:
            out.append(sp.rec({"choice": choice_key(normal)}, 5.0, "goldfish mode: pay the normal cost", csi_level=6))
        return out
    if kind == "priority":
        s = player._plan_state(ctx)
        for c in ctx.choices:
            if c.get("action") != "cast" or str(c.get("name")) not in PITCH_CREATURES:
                continue
            if json.dumps({"choice": choice_key(c)}, sort_keys=True) in supported:
                continue
            try:
                payable = pay(s, card_cost(str(c.get("name")), ctx.catalogue)) is not None
            except Exception:  # noqa: BLE001
                continue
            if not payable:                      # only the evoke cost could pay it
                out.append(sp.rec({"choice": choice_key(c)}, -1000.0, f"goldfish mode: {c.get('name')} could only be "
                                  "evoked", csi_level=2))
        return out
    if kind == "target" and (ctx.req.message or "").lower().startswith("select up to one") \
            and not getattr(ctx.req.legal, "required", True) and getattr(ctx.req.legal, "can_cancel", False):
        me = ctx.view.me.name
        trig = any(str(it.get("name")) in PITCH_CREATURES and str(it.get("controller") or it.get("owner") or "") == me
                   for it in ctx.view.stack or [])
        if trig and not any(r.score > 0 and level_of(r) <= 3 and r.specialist != "stack" for r in recs):
            out.append(sp.rec({"choice": "no"}, 100.0, "goldfish mode: the enter trigger takes no target",
                              csi_level=2))
    return out
