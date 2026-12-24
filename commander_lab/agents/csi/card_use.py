"""Card-use guards (training rounds tr-r01 and tr-r02): four defects found by the reviewers, kept in one CSI-layer module
so both pilot configs (csi-001, csi-001-basic) get them and no frozen reference file is touched.

  B1  Rain of Filth ("until end of turn, lands you control gain 'Sacrifice this land: Add {B}'" - the only card in the
      four pod decklists that turns lands into one-shot mana by sacrifice, checked in decks/benchmark/cedh-pod-v1):
      cast only as a step of a verified win. A cast that is not part of one never pays by sacrificing a land. The
      reference ramp adviser cast it 'early' and the lands were then sacrificed for a spell that did not win
      (tr-r02 gf g03-18cf BlueFarm rows 32-35: Tundra and Underground Sea for Tymna the Weaver).
  B3  A channel land (Otawara, Boseiju) in hand, shown to the pilot as action "activate" since tp-b2: not channelled
      while it is the only land in hand and our land drop is still to make, or while we control fewer than three
      lands, unless the threat is real (a win to stop, a staple 'remove_now' or 'imminent' target) or a verified win
      needs it. tr-r02 ia g01-ca4a Sisay rows 58-63: Otawara, the only land in hand, bounced an opposing Voice of
      Victory in Sisay's own upkeep with two lands out, and Sisay was never cast.
  B4  Pact of Negation cast when its next-upkeep cost {3}{U}{U} cannot be paid and no win of ours follows. The
      stop-a-win and protect-our-win recommendations return before pact_guard is reached, so the guard
      never saw the cast (tr-r02 ia g06-a67a Kinnan row 140). This is a level-2 veto on the recommendations
      themselves.
  B2b Endurance and Subtlety evoked (two cards for a 2/1 or a 3/3 whose enter trigger has no target worth it)
      in the interactive configs, without a named reason (goldfish mode has its own, stricter rule in goldfish.py).

``card_use_vetoes`` is called once from CsiPlayer.decide with the recommendations so far, outside a turn plan (a plan
is the only owner of the decision while it runs). A veto at level 4 stands unless a line step (level 2 or 3) supports
the same action; the level-2 vetoes (channel, Pact) override level-2 support too (arbiter.py).
"""

from __future__ import annotations

from typing import Any

from ..generalist.core import Recommendation, choice_key
from . import upkeep_tutor
from .arbiter import level_of
from .model import SACRIFICE, card_cost, card_types, parse, pay

RAIN = "Rain of Filth"
PACT = "Pact of Negation"
NECRO = "Necropotence"
PITCH_CREATURES = ("Endurance", "Subtlety")
CHANNEL_LANDS = ("Otawara, Soaring City", "Boseiju, Who Endures")
UPKEEP_COST = "{3}{U}{U}"
LINE_SPECIALISTS = frozenset({"win_planner", "breach_loop", "loop"})
REAL_THREAT_WORDS = ("stop a win", "remove_now", "imminent", "verified win")


def _name(c: dict[str, Any]) -> str:
    return str(c.get("name") or "")


def _line_supported(recs: list[Recommendation]) -> set[str]:
    """Keys a line step supports: a verified win (level 3), the win planner, the loops."""
    out: set[str] = set()
    for r in recs:
        if r.score > 0 and r.specialist != "stack" and (level_of(r) in (1, 3) or
                                                         (level_of(r) == 2 and r.specialist in LINE_SPECIALISTS)):
            out.add(r.key)
    return out


def _cast_choices(choices: list[dict[str, Any]]):
    """Choices that cast a spell: 'cast', 'commander', and the commander's 'activate: Cast X'."""
    for c in choices:
        a = c.get("action")
        if a in ("cast", "commander") or (a == "activate" and any(
                str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or [])):
            yield c


def _reasons(recs: list[Recommendation], key: str) -> str:
    return " | ".join(r.reason.lower() for r in recs if r.key == key and r.score > 0)


# ---- B1: Rain of Filth ----------------------------------------------------------------------------------------
def _rain_for_necropotence(player, ctx) -> bool:
    """Rain of Filth into Necropotence: Necropotence is in hand and cannot be paid without Rain's mana."""
    if NECRO not in [h.name for h in ctx.view.hand] or sum(1 for p in ctx.view.me.battlefield if p.is_land) < 3:
        return False
    try:
        return pay(player._plan_state(ctx), card_cost(NECRO, ctx.catalogue)) is None
    except Exception:  # noqa: BLE001
        return False


def rain_vetoes(player, ctx, recs: list[Recommendation]) -> list[Recommendation]:
    out: list[Recommendation] = []
    sp = player.csi
    for c in ctx.choices:
        if c.get("action") == "cast" and _name(c) == RAIN and not _rain_for_necropotence(player, ctx):
            out.append(sp.rec({"choice": choice_key(c)}, -150.0, "Rain of Filth only as a step of a verified win: its "
                              "mana sacrifices our lands", csi_level=4))
    try:
        s = player._plan_state(ctx)
    except Exception:  # noqa: BLE001
        return out
    if not any(x.name.endswith(SACRIFICE) for x in s.sources):
        return out
    from .specialist import _commander_cost
    cat = ctx.catalogue
    for c in _cast_choices(ctx.choices):
        name = _name(c)
        if name == NECRO:
            continue                      # the established Rain of Filth into Necropotence line
        try:
            cost = parse(_commander_cost(ctx, name)) if c.get("action") == "activate" else card_cost(name, cat)
            trace: list = []
            if pay(s, cost, trace=trace) is None:
                continue
        except Exception:  # noqa: BLE001
            continue
        if any(n.endswith(SACRIFICE) for n, _c in trace):
            out.append(sp.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {name} would sacrifice lands "
                              "to Rain of Filth and is no step of a verified win", csi_level=4))
    return out


def development_plan_sacrifices(plan) -> bool:
    """A development turn plan (not a verified win) that casts Rain of Filth or pays by sacrifice."""
    try:
        return plan.kind != "victory" and any(st.act.card == RAIN for st in plan.steps)
    except Exception:  # noqa: BLE001
        return False


# ---- B3: channel lands -----------------------------------------------------------------------------------------
def _is_channel(c: dict[str, Any]) -> bool:
    if c.get("action") != "activate":
        return False
    texts = " ".join(str(t) for t in c.get("playable_abilities") or []).lower()
    return "channel" in texts and (c.get("bridge_action") == "land" or _name(c) in CHANNEL_LANDS)


def channel_vetoes(player, ctx, recs: list[Recommendation]) -> list[Recommendation]:
    chans = [c for c in ctx.choices if _is_channel(c)]
    if not chans:
        return []
    view = ctx.view
    cat = ctx.catalogue
    lands_out = sum(1 for p in view.me.battlefield if p.is_land)
    lands_in_hand = sum(1 for h in view.hand if "Land" in card_types(h.name, cat))
    drop_to_make = bool(view.my_turn) and int(view.land_drops_used or 0) == 0
    supported = _line_supported(recs)
    csi = getattr(ctx, "csi", None)
    win = bool(csi is not None and csi.base.win_now.won)
    out: list[Recommendation] = []
    for c in chans:
        why = None
        if lands_out < 3:
            why = f"only {lands_out} land(s) in play"
        elif drop_to_make and lands_in_hand <= 1:
            why = "it is the only land in hand and the land drop is still to make"
        if why is None:
            continue
        key = {"choice": choice_key(c)}
        k = json_key(key)
        real = k in supported or win or any(w in _reasons(recs, k) for w in REAL_THREAT_WORDS)
        if real:
            continue
        out.append(player.csi.rec(key, -1000.0, f"keep {_name(c)}: {why} and no threat that needs a channel",
                                  csi_level=2 if player.goldfish else 4))
    return out


def json_key(action: dict[str, Any]) -> str:
    import json
    return json.dumps(action, sort_keys=True)


# ---- B4: Pact of Negation --------------------------------------------------------------------------------------
# ---- B2b: Endurance and Subtlety evoked in the interactive configs ---------------------------------------------
def card_use_vetoes(player, ctx, recs: list[Recommendation], kind: str) -> list[Recommendation]:
    """Rain of Filth, the channel lands and a tutor to the top in our upkeep. Pact of Negation and evoke are the interaction part's (interact/hold.py), asked right after."""
    out: list[Recommendation] = []
    if kind == "priority":
        out += rain_vetoes(player, ctx, recs)
        out += channel_vetoes(player, ctx, recs)
        out += upkeep_tutor.advise(player, ctx)
        out += upkeep_tutor.waits(player, ctx)
    return out
