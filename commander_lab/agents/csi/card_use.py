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

import re
from typing import Any

from ..generalist.core import Recommendation, choice_key
from . import parts, resources, searching, upkeep_tutor
from .arbiter import level_of
from .model import SACRIFICE, card_cost, card_types, parse, pay

RAIN = "Rain of Filth"
PACT = "Pact of Negation"
NECRO = "Necropotence"
PITCH_CREATURES = ("Endurance", "Subtlety")
CHANNEL_LANDS = ("Otawara, Soaring City", "Boseiju, Who Endures")
UPKEEP_COST = "{3}{U}{U}"
LINE_SPECIALISTS = frozenset({"win_planner", "breach_loop", "loop"})
PHYREXIAN = re.compile(r"Pay \d+ life instead of (\{\w\}) \(phyrexian cost\)\?")
SEARCH = re.compile(r"\bsearch your library for\b")
COMES_SEARCHING = re.compile(r"^when (?:\{this\} enters|you cast this spell)\b.*?\bsearch your library for\b", re.I | re.S)
OPTIONAL = re.compile(r"\byou may (?:search|discard|sacrifice|pay)\b", re.I)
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


_CYCLING = re.compile(r"^cycling ((?:\{[0-9wubrgc]+\})+)", re.I)


def cycled(player, ctx) -> list[Recommendation]:
    """Part ``sources``: a card in hand that our mana cannot cast (Cloud of Faeries without blue) and can cycle is exchanged for another, in our own
    main phase and with mana that nothing else wants: said just above passing. A spirit guide and a permanent given up do not pay for it."""
    v = ctx.view
    if not parts.on("sources") or not v.my_turn or not v.is_main_phase or v.stack or int(v.me.library_size or 0) < 2 or ctx.catalogue is None:
        return []
    out, srcs = [], None
    for c in ctx.choices:
        e = (ctx.catalogue.get(_name(c)) or {}) if c.get("action") == "cast" else {}
        price = next((m[1] for r in e.get("rules") or () for m in [_CYCLING.match(str(r))] if m), None)
        if price is None:
            continue
        if srcs is None:
            srcs, pool = resources.read(ctx), resources.floating(ctx)
        if resources.pay(str(e.get("mana_cost") or ""), srcs, pool) is None and \
                resources.pay(price, [x for x in srcs if not x.sac], pool, ability=True) is not None:
            out.append(player.csi.rec({"choice": choice_key(c)}, 1.5, f"cycle {_name(c)}: no mana of ours casts it, and {price} is left over", csi_level=6))
    return out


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
def _text(ctx, name: str) -> str:
    return " | ".join(str(r) for r in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or ()).lower()


def search_taken(view) -> str:
    """The permanent that keeps our searches from finding what we want (Opposition Agent, Aven Mindcensor, Ashiok: searching.py), or ''."""
    return searching.stopped(view)[0]


def _only_searches(ctx, c: dict[str, Any]) -> bool:
    """Every ability offered here searches our library; the bridge cuts a long text short."""
    rules = [re.sub(r"<[^>]+>", "", str(r)).strip().lower() for r in (ctx.catalogue.get(_name(c)) or {}).get("rules") or ()]
    offers = [str(a).lower().replace(_name(c).lower(), "{this}").removesuffix("...").strip() for a in c.get("playable_abilities") or ()]
    return bool(offers) and all(SEARCH.search(a) or any(r.startswith(a) and SEARCH.search(r) for r in rules) for a in offers)


def search_vetoes(player, ctx) -> list[Recommendation]:
    """What an opponent's Opposition Agent takes is not searched for: the fetch land and the tutor go, and their card is that player's to play
    (F-159, tr-r19 ia-seen-03 Hashaton row 113: Bloodstained Mire for the only black source). So do the abilities that search, and the permanents
    whose arrival does (tr-r22 ia-seen-04 RogThras row 201: Vibrance, evoked for the land it finds). A win of this turn goes first (level 1), and a
    step of a line before a body whose search we may decline."""
    lock = search_taken(ctx.view)
    if not lock:
        return []
    out = []
    for c in ctx.choices:
        name = _name(c)
        card = ctx.catalogue.get(name) or {}
        rules = [re.sub(r"<[^>]+>", "", str(r)).strip() for r in card.get("rules") or ()]
        cast = c.get("action") == "cast"
        comes = [r for r in rules if COMES_SEARCHING.search(r)] if cast and not {"Instant", "Sorcery"} & set(card.get("types") or []) else []
        tutor = cast and {"Instant", "Sorcery"} & set(card.get("types") or []) and SEARCH.search(_text(ctx, name))
        if tutor or comes or c.get("action") == "activate" and _only_searches(ctx, c):
            out.append(player.csi.rec({"choice": choice_key(c)}, -1000.0, f"{name}: under {lock} the search does not find us its card",
                                      csi_level=4 if comes and all(OPTIONAL.search(r) for r in comes) else 2, purpose="cannot do anything"))
    return out


def ability_vetoes(player, ctx) -> list[Recommendation]:
    """A permanent with other abilities is used for one of those, not for the search that an opponent's Opposition Agent takes: the veto on the activation
    speaks only where every ability searches (F-159, tr-r24 ia-fresh-23 Hashaton row 133: Tezzeret, Cruel Captain found Lion's Eye Diamond for Blue Farm)."""
    if not str(ctx.req.message or "").lower().startswith("choose spell or ability to play") or not (lock := search_taken(ctx.view)):
        return []
    finds = [c for c in ctx.choices if SEARCH.search(str(c.get("description") or c.get("name") or "").lower())]
    other = next((c for c in ctx.choices if c not in finds), None)
    if not finds or other is None:
        return []
    out = [player.csi.rec({"choice": choice_key(c)}, -2000.0, f"under {lock} this search does not find us its card", csi_level=1, purpose="cannot do anything") for c in finds]
    if len(ctx.choices) == len(finds) + 1:              # whoever asked for the search named it as a rule of the game: the other ability in its place
        out.append(player.csi.rec({"choice": choice_key(other)}, 1100.0, f"not the search: under {lock} it does not find us its card", csi_level=1))
    return out


def declined(player, ctx) -> list[Recommendation]:
    """The search we may do without is declined while an opponent takes what it finds."""
    lock = search_taken(ctx.view) if "search your library" in str(ctx.req.message or "").lower() else ""
    return [player.csi.rec({"choice": "no"}, 900.0, f"no search: under {lock} it does not find us its card", csi_level=1)] if lock else []


def coloured(cost: str) -> str:
    """The mana of a cost that is Phyrexian alone ({U/P}: {U}), '' for any other: with life for it, nothing is spent on the spell."""
    pips = re.findall(r"\{([^}]*)\}", cost)
    return cost.replace("/P", "") if pips and all(x.endswith("/P") for x in pips) else ""


def pays_mana(player, ctx) -> list[Recommendation]:
    """A Phyrexian symbol is paid with mana where a spell that no mana was spent on is countered (F-092, tr-r18 ia-fresh-01 RogSi rows 220 and
    221: Gitaxian Probe for two life into Lavinia, Azorius Renegade, with two blue sources untapped)."""
    from .win_search import read_hate
    m = PHYREXIAN.match(str(ctx.req.message or ""))
    top = next(iter(reversed(ctx.view.stack or [])), None)
    if m is None or top is None or not read_hate(ctx.view).free_off:
        return []
    price = coloured(str((ctx.catalogue.get(str(top.get("name"))) or {}).get("mana_cost") or ""))
    if not price or pay(player._plan_state(ctx), parse(price)) is None:
        return []
    return [player.csi.rec({"choice": "no"}, 900.0, f"{m.group(1)} for {top.get('name')}: a spell that no mana was spent on is countered", csi_level=1)]


def copy_vetoes(player, ctx) -> list[Recommendation]:
    """A copy has the printed size and none of the counters: a copy of an Orc Army of seven counters is a 0/0 and dies at once
    (tr-r20 ia-fresh-06 Sisay row 126)."""
    top = next(iter(reversed(ctx.view.stack or [])), None)
    if top is None or top.get("ability_text") or " as a copy of " not in _text(ctx, str(top.get("name"))):
        return []
    field = {str(p.id): p for pl in [ctx.view.me, *ctx.view.opponents] for p in pl.battlefield}

    def dies(c: dict[str, Any]) -> bool:
        p = field.get(str(choice_key(c)))
        n = sum(int(v or 0) * (1 if k.startswith("+") else -1) for k, v in (p.counters or {}).items() if k in ("+1/+1", "-1/-1")) if p is not None else 0
        return p is not None and p.is_creature and n > 0 and int(p.toughness or 0) - n <= 0
    small = [c for c in ctx.choices if dies(c)]
    if len(small) == len(ctx.choices) and not ctx.req.legal.can_pass:
        return []
    return [player.csi.rec({"choice": choice_key(c)}, -1000.0, f"a copy of {_name(c)} has none of its counters and dies at once", csi_level=2, purpose="cannot do anything") for c in small]


def card_use_vetoes(player, ctx, recs: list[Recommendation], kind: str) -> list[Recommendation]:
    """Rain of Filth, the channel lands and a tutor to the top in our upkeep. Pact of Negation and evoke are the interaction part's (interact/hold.py), asked right after."""
    out: list[Recommendation] = []
    out += ability_vetoes(player, ctx)
    if kind == "ask":
        out += pays_mana(player, ctx) + declined(player, ctx)
    if kind == "target":
        out += copy_vetoes(player, ctx)
    if kind == "priority":
        out += search_vetoes(player, ctx)
        out += rain_vetoes(player, ctx, recs)
        out += channel_vetoes(player, ctx, recs) + cycled(player, ctx)
        out += upkeep_tutor.advise(player, ctx)
        out += upkeep_tutor.waits(player, ctx) + upkeep_tutor.promised(player, ctx)
    return out
