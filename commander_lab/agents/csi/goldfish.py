"""Active-goldfish mode (csi_goldfish = 1): no interaction against opponents.

The brief: in an active goldfish race every strategic action meant to counter opponents' spells, disrupt their
development, remove their combo pieces, hold resources for future interaction, or delay a win for protection is
disabled. Mandatory effects and every legal winning action stay available (a win may affect opponents).

The reference advisers (frozen: generalist, competitive, staple) still recommend such casts, so this layer vetoes
them from CSI's side, at arbitration level 2 (a 'never': it overrides level-2 support too, see arbiter.py), unless a
line step supports the very same action (a step of a plan proved to win, a verified win or a loop: Chain of Vapor or Snapback on our own permanent,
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

M3 (docs/cedh/architecture/AUDIT.md): the goldfish configs now do the main work by component selection (the interaction
specialists are not loaded, the staple interaction categories are silent, no RISKY wait). This module is the last line:

  * ``SHIELDS`` (Grand Abolisher, Voice of Victory, Myrel, Dosan) are vetoed as casts unless a line step supports them
    (the frozen WinPlannerSpecialist reads no goldfish switch and casts protection first, like Silence);
  * ``goldfish_channel_vetoes``: Colossal Skyturtle's channel (it is offered as a cast the mana cannot pay as a creature)
    bounces an opposing creature or returns a card from our graveyard; only a development plan's use of the second
    (Sisay's Mount Doom recovery) is kept (round 9 g01-d9ae, g01-cfea, g01-9ab1: the bounce cost Sisay a turn);
  * ``audit`` logs every interaction cast, hold or RISKY wait that still gets through in ``csi_stats['m0']['goldfish']``
    (target: all 0; a count is a defect to fix, not a behaviour).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

from ..generalist.core import Recommendation, choice_key
from .arbiter import level_of
from .bf_board import BODY

REGISTRY_CATEGORIES = ("counterspell", "redirect", "targeted_removal", "mana_land_removal", "stax")
KNOWLEDGE_ADVISERS = ("counterspell", "redirect", "bounce", "hate_creature")
SUPPLEMENT = frozenset({
    "Gilded Drake", "Touch the Spirit Realm", "Legolas's Quick Reflexes", "Silence", "Deafening Silence", "Lavinia, Azorius Renegade",
    "Teferi, Time Raveler", "Spellskite", "Sink into Stupor", "Snap", "This Town Ain't Big Enough",
    "Redirect Lightning", "Flare of Denial", "Louisoix's Sacrifice", "Dispel",
    "Extirpate",                  # takes a card out of a graveyard: an opponent's
    "Mnemonic Betrayal",          # casts opponents' graveyards (tr-r02 gf g06-a8d6 row 116)
})
# a rec from one of these on the same action means a line step (a verified win or loop), not interaction: 'stack'
# is excluded (its counters score 40+ and would read as 'execution')
LINE_SPECIALISTS = frozenset({"win_planner", "breach_loop", "loop"})
VETO_REASON = "goldfish mode: no interaction against opponents"
ACTIONS = ("cast", "activate")
# a planner puts this feature on a step of a plan it proved to win. Lavinia, Azorius Renegade was such a step, the legend whose
# colours Sisay's search needs, and was vetoed on two turns with her mana already made (tr-r20 gf-fresh-01 rows 28 and 41)
PLAN_STEP = "plan_step"


@lru_cache(maxsize=1)
def interaction_cards() -> frozenset[str]:
    from ..staple import build_registry
    from .cardfacts import ABILITY_COUNTERS, COMBAT_ANSWERS, COUNTER_BODIES, COUNTERS, ENGINE_ANSWERS
    from .knowledge import table
    names: set[str] = set(SUPPLEMENT) | set(COUNTERS) | (set(ABILITY_COUNTERS) - set(COUNTER_BODIES)) | set(COMBAT_ANSWERS) | set(ENGINE_ANSWERS)
    reg = build_registry()
    for n in reg.names():
        r = reg.registration(n)
        if r is not None and r.category in REGISTRY_CATEGORIES:
            names.add(n)
    for n, k in table().items():
        if k.adviser in KNOWLEDGE_ADVISERS:
            names.add(n)
    return frozenset(names)


def shield_cards() -> frozenset[str]:
    from .cardfacts import PROTECT_SPELLS, SHIELDS
    return frozenset(SHIELDS) | frozenset(PROTECT_SPELLS)      # Veil of Summer was cast 'for card advantage' (tr-r09 e53f)


def forbidden_choice(c: dict[str, Any]) -> bool:
    name = str(c.get("name"))
    if c.get("action") == "cast" and name in shield_cards():
        return True                              # M3: a shield is cast only as a plan or line step
    return c.get("action") in ACTIONS and name in interaction_cards()


def goldfish_vetoes(choices: list[dict[str, Any]], recs: list[Recommendation], specialist, kind: str) -> list[Recommendation]:
    """Level-2 vetoes for every recommended cast/activation of an interaction card, plus a pass to fall back on.
    ``specialist`` is the CSI specialist (its ``rec`` builds a Recommendation)."""
    if kind != "priority":
        return []                                # target and yes/no prompts of an already cast effect are untouched
    banned = {choice_key(c): c for c in choices if forbidden_choice(c)}
    if not banned:
        return []
    supported = _supported_keys(recs)
    # cast as a creature, not as interaction (bf_board.bodies)
    supported |= {r.key for r in recs if r.score > 0 and r.specialist == "csi" and str(r.reason).startswith(BODY)}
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
    """The actions a line of ours asks for: a verified win, a loop, or a step of a plan whose win is proved (``PLAN_STEP``)."""
    out: set[str] = set()
    for r in recs:
        if r.score > 0 and r.specialist != "stack" and (level_of(r) in (1, 3) or (r.features or {}).get(PLAN_STEP) or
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


def make_staple_goldfish():
    """The SCS specialist for the goldfish configs (a subclass: the staple package is part of the frozen reference).
    ``scs_disable_interaction = 1``: the advisers of the interaction categories (counterspell, redirect,
    targeted_removal, mana_land_removal, stax, board_wipe, protection) give no advice for any hook (cast, activate,
    modify, target, answer, reservation, hand value); a land of those categories is still played as a land.
    ``scs_remora_goldfish = 1``: Mystic Remora's cumulative upkeep is paid only from mana the hand cannot use this
    turn (round 9: three decks paid it every turn with development uncast in hand, F-090).
    Necropotence's life floor is CSI's."""
    from ..staple.categories.cards import _braces, _total
    from ..staple.specialist import StapleCardSpecialist

    class GoldfishStaple(StapleCardSpecialist):
        def _call(self, s, name, hook, stats, *args):
            if s.p("scs_disable_interaction", 0):
                reg = self.registry.registration(name)
                if reg is not None and reg.category in INTERACTION_CATEGORIES and not (
                        hook == "cast" and args and isinstance(args[0], dict) and args[0].get("action") == "land"):
                    stats["interaction_off"] = stats.get("interaction_off", 0) + 1
                    return None
            res = super()._call(s, name, hook, stats, *args)
            if name == "Necropotence" and hook == "activate" and res and "life floor" in (res[0].avoid or []):
                # CSI sizes the payment (specialist._necro: the owner's floor of 10 life); the staple's floor follows every
                # creature in play, 25 with a few of them (tr-r10b seen-02: none paid for on two turns at 26 life)
                return None
            if hook == "cast" and res and res[0].score < 0:
                csi = getattr(s.ctx, "csi", None)
                if csi is not None and any(x.card == name and x.kind == "cast" for x in csi.base.win_now.acts):
                    # a step of the line CSI is weighing is not held for a later one (tr-r10c seen-06: Culling the Weak for Ad
                    # Nauseam on turn 3, 'needed by oracle_consultation'); whether to go now is CSI's to value
                    return None
            if s.p("scs_remora_goldfish", 0) and name == "Mystic Remora" and hook == "ask" and res \
                    and (res[0].features or {}).get("upkeep") and res[0].action.get("choice") == "yes":
                n = max(1, _total(_braces(args[0])))
                from .land_choice import spares
                if lost := spares(SimpleNamespace(goldfish=True), s.ctx, n):
                    return [self.registry.get(name).advise(
                        {"choice": "no"}, 8.5, f"goldfish: let Remora go, its {n} mana casts {lost}",
                        features={"upkeep": n, "lost_spending": lost}, avoid=["cumulative upkeep"])]
            return res

    return GoldfishStaple


# the registry categories that interact with opponents or hold resources for it (M3)
INTERACTION_CATEGORIES = frozenset({"counterspell", "redirect", "targeted_removal", "mana_land_removal", "stax",
                                    "board_wipe", "protection"})


def install_goldfish_staple(player) -> None:
    """Swap the player's SCS specialist for the goldfish one when the config asks for it (CsiPlayer.__init__)."""
    if not (player._param("scs_disable_interaction", 0) or player._param("scs_remora_goldfish", 0)):
        return
    from ..staple.specialist import StapleCardSpecialist
    cls = make_staple_goldfish()
    player.specialists = [cls(sp.registry, sp._player) if type(sp) is StapleCardSpecialist else sp
                          for sp in player.specialists]


CHANNEL_CREATURES = ("Colossal Skyturtle",)
DEV_PREFIXES = ("sisay dev:", BODY)      # a development plan's own reason (sisay_dev: Skyturtle returns Mount Doom)


def goldfish_channel_vetoes(player, ctx, recs: list[Recommendation], kind: str) -> list[Recommendation]:
    """Goldfish: a channel creature offered while its creature cost cannot be paid is a channel, and a channel is
    interaction (bounce an opposing creature) unless a development step wants its graveyard mode (level 2 'never',
    kept by a line step or by sisay_dev's own recommendation on the same action)."""
    if kind != "priority":
        return []
    from .model import card_cost, pay
    sp = player.csi
    supported = _supported_keys(recs)
    for r in recs:
        if r.score > 0 and r.specialist == "csi" and str(r.reason).startswith(DEV_PREFIXES):
            supported.add(r.key)
    s = None
    castable = ctx.view.my_turn and ctx.view.is_main_phase and not ctx.view.stack      # else its offer is the channel
    out: list[Recommendation] = []
    for c in ctx.choices:
        if c.get("action") != "cast" or str(c.get("name")) not in CHANNEL_CREATURES:
            continue
        if json.dumps({"choice": choice_key(c)}, sort_keys=True) in supported:
            continue
        if s is None:
            s = player._plan_state(ctx)
        try:
            payable = castable and pay(s, card_cost(str(c.get("name")), ctx.catalogue)) is not None
        except Exception:  # noqa: BLE001
            continue
        if not payable:
            out.append(sp.rec({"choice": choice_key(c)}, -1000.0, f"goldfish mode: {c.get('name')} can only be "
                              "channelled, and nothing in the plan needs it", csi_level=2))
    if out:
        out.append(sp.rec({"choice": "no"}, 0.001, "goldfish mode: the vetoed channel is not used", csi_level=6))
    return out


HOLD_SPECIALISTS = frozenset({"stack", "removal", "protection", "threat", "board_wipe"})
HOLD_RE = re.compile(r"\b(hold|held|keep|kept|reserve[ds]?|save[ds]?|wait(?:ing)?)\b[^;]{0,60}\b(protection|counter(?:spell)?|"
                     r"answer|interaction|removal|silence|abolisher|force of|swan song|fierce guardianship)", re.I)


def audit(player, ctx, recs: list[Recommendation], verdict, plan_rec) -> list[tuple[str, str]]:
    """The last-line assertion (M3). Returns the breaches of this decision as (counter, detail):
    ``interaction_casts`` (the verdict casts or activates an interaction card, a shield or a channel with no line step
    behind it), ``holds`` (the verdict passes or holds back for protection, a counter or an answer),
    ``risky_waits`` (a recommendation that waits for a risky win window) and ``interaction_recs`` (a recommendation of
    a specialist or staple adviser that the goldfish configs switch off). Counted in ``m0.stats['goldfish']``."""
    out: list[tuple[str, str]] = []
    if plan_rec is not None:
        return out
    if ctx.kind == "priority":
        ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
        if ch is not None and ch.get("action") in ACTIONS and (forbidden_choice(ch) or
                                                                 str(ch.get("name")) in CHANNEL_CREATURES):
            from .arbiter import decided_level
            if decided_level(verdict) not in (1, 3) and verdict.lead not in LINE_SPECIALISTS \
                    and not str(verdict.reason).startswith(DEV_PREFIXES) \
                    and not any(str(c.get("reason", "")).startswith(DEV_PREFIXES) for c in verdict.contributions[:3]):
                out.append(("interaction_casts", f"{ch.get('name')}: {str(verdict.reason)[:100]}"))
        texts = [str(verdict.reason)] + [str(c.get("reason", "")) for c in verdict.contributions[:3]]
        hit = next((x for x in texts if HOLD_RE.search(x)), None)
        if hit is not None:
            out.append(("holds", hit[:120]))
    reg = None
    for r in recs:
        if r.score == 0:
            continue
        txt = str(r.reason).lower()
        if "win window risky" in txt:
            out.append(("risky_waits", f"{r.specialist}: {str(r.reason)[:100]}"))
        elif r.specialist in HOLD_SPECIALISTS:
            out.append(("interaction_recs", f"{r.specialist}: {str(r.reason)[:100]}"))
        elif r.specialist == "staple":
            card = str((r.features or {}).get("card") or "")
            if reg is None:
                from ..staple import build_registry
                reg = build_registry()
            registration = reg.registration(card) if card else None
            if registration is not None and registration.category in INTERACTION_CATEGORIES and \
                    str((r.features or {}).get("adviser")) != "land":
                is_land = any(c.get("name") == card and c.get("action") == "land" for c in ctx.choices)
                if not is_land:
                    out.append(("interaction_recs", f"staple {card}: {str(r.reason)[:100]}"))
    return out
