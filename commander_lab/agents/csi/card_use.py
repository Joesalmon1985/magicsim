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
      stop-a-win and protect-our-win recommendations return before specialist._pact_guard is reached, so the guard
      never saw the cast (tr-r02 ia g06-a67a Kinnan row 140). This is a level-2 veto on the recommendations
      themselves.
  B2b Endurance and Subtlety evoked (two cards for a 2/1 or a 3/3 whose enter trigger has no target worth it)
      in the interactive configs, without a named reason (goldfish mode has its own, stricter rule in goldfish.py).

``card_use_vetoes`` is called once from CsiPlayer.decide with the recommendations so far, outside a turn plan (a plan
is the only owner of the decision while it runs). A veto at level 4 stands unless a line step (level 2 or 3) supports
the same action; the level-2 vetoes (channel, Pact) override level-2 support too (arbiter.py).
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Recommendation, choice_key
from . import strategy as strat
from .arbiter import level_of
from .model import SACRIFICE, card_cost, card_types, parse, pay, replace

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
        out.append(player.csi.rec(key, -1000.0, f"keep {_name(c)}: {why} and no threat that needs a channel", csi_level=2))
    return out


def json_key(action: dict[str, Any]) -> str:
    import json
    return json.dumps(action, sort_keys=True)


# ---- B4: Pact of Negation --------------------------------------------------------------------------------------
def _upkeep_payable(player, ctx) -> bool | None:
    """Whether {3}{U}{U} can be paid at our next upkeep, with every permanent untapped again. None: unknown."""
    cost = parse(UPKEEP_COST)
    try:
        s = player._plan_state(ctx)
    except Exception:  # noqa: BLE001
        s = None
    if s is not None and (s.sources or s.tapped):
        # the model's sources, all untapped; Rain's sacrifice mana ends with the turn, a spent one-shot does not return
        srcs = tuple(x for x in s.sources if not x.name.endswith(SACRIFICE)) + \
            tuple(x for x in s.tapped if not x.one_shot and not x.name.endswith(SACRIFICE))
        up = replace(s, sources=srcs, tapped=(), pool=())
        try:
            return pay(up, cost) is not None
        except Exception:  # noqa: BLE001
            pass
    return None


def pact_vetoes(player, ctx, recs: list[Recommendation]) -> list[Recommendation]:
    pacts = [c for c in ctx.choices if c.get("action") == "cast" and _name(c) == PACT]
    if not pacts:
        return []
    csi = getattr(ctx, "csi", None)
    if csi is not None and csi.base.win_now.won:
        return []                                  # our win completes this turn: there is no next upkeep
    ok = _upkeep_payable(player, ctx)
    if ok is None or ok:
        return []
    out = []
    for c in pacts:
        key = {"choice": choice_key(c)}
        if "protect our win" in _reasons(recs, json_key(key)):
            continue                               # our own Oracle / line resolves over a counter: the win ends it
        out.append(player.csi.rec(key, -1000.0, "Pact of Negation: its next-upkeep cost {3}{U}{U} cannot be paid "
                                  "from our sources, and no win of ours follows", csi_level=2))
    return out


# ---- B2b: Endurance and Subtlety evoked in the interactive configs ---------------------------------------------
def _alt_cost_prompt(ctx) -> bool:
    return ctx.kind == "choose_choice" and "alternative cost" in (ctx.req.message or "").lower()


def _evoke_choice(c: dict[str, Any]) -> str | None:
    d = str(c.get("description") or "")
    if "evoke" not in d.lower():
        return None
    m = re.search(r"\(source: ([^)]+)\)", d)
    src = m.group(1) if m else ""
    return src if src in PITCH_CREATURES else None


def evoke_reason(ctx, name: str) -> str | None:
    """A reason, from public information, to pay two cards for Endurance's or Subtlety's enter trigger."""
    view = ctx.view
    if name == "Endurance":
        for o in view.opponents:
            if not getattr(o, "alive", True):
                continue
            gy = {str(g.get("name")) for g in o.graveyard or []}
            bf = {p.name for p in o.battlefield}
            if strat.ORACLE in gy or ("Underworld Breach" in bf and gy):
                return f"{o.name}'s graveyard feeds a win"
        return None
    # Subtlety: an opposing creature or planeswalker spell that matters, on the stack now
    me = view.me.name
    cat = ctx.catalogue
    spells = [it for it in view.stack or [] if str(it.get("controller") or it.get("owner") or "") not in ("", me)
              and not it.get("ability_text")
              and card_types(str(it.get("name")), cat) & {"Creature", "Planeswalker"}]
    if spells and any(t.on_stack for t in strat.stack_threats(view)):
        return f"{spells[0].get('name')} completes an opposing line"
    return None


def evoke_vetoes(player, ctx, recs: list[Recommendation]) -> list[Recommendation]:
    sp = player.csi
    out: list[Recommendation] = []
    if _alt_cost_prompt(ctx):
        normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
        vetoed = False
        for c in ctx.choices:
            src = _evoke_choice(c)
            if src is None or evoke_reason(ctx, src):
                continue
            vetoed = True
            out.append(sp.rec({"choice": choice_key(c)}, -1000.0, f"{src} evoked for nothing: no target worth two "
                              "cards", csi_level=2))
        if vetoed and normal is not None:
            out.append(sp.rec({"choice": choice_key(normal)}, 5.0, "pay the normal cost", csi_level=6))
        return out
    if ctx.kind != "priority":
        return []
    s = player._plan_state(ctx)
    for c in ctx.choices:
        if c.get("action") == "cast" and _name(c) in PITCH_CREATURES and not evoke_reason(ctx, _name(c)):
            try:
                payable = pay(s, card_cost(_name(c), ctx.catalogue)) is not None
            except Exception:  # noqa: BLE001
                continue
            if not payable:
                out.append(sp.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} could only be evoked, and nothing "
                                  "needs it", csi_level=4))
    return out


def card_use_vetoes(player, ctx, recs: list[Recommendation], kind: str) -> list[Recommendation]:
    """All four guards; each is a list of vetoes (and, for a prompt, the normal-cost answer to fall back on)."""
    out: list[Recommendation] = []
    if kind == "priority":
        out += rain_vetoes(player, ctx, recs)
        out += channel_vetoes(player, ctx, recs)
        out += pact_vetoes(player, ctx, recs)
    if not player.goldfish:
        out += evoke_vetoes(player, ctx, recs)
    return out
