"""The order of our turn's plays, asked of the action that is about to be sent (validate.settle).

The advisers rate one play at a time, and each play here was right and came at the wrong moment:

* a draw that costs no mana comes before the mana is spent (The One Ring and Gitaxian Probe after Silas Renn: tr-r20 gf-fresh-03 s3 row 66);
* what combat draws decides what the mana and the land are for: with Tymna about to connect they wait until after it (gf-fresh-03 s0
  rows 53 and 57: Ad Nauseam drawn with all but Fellwar Stone tapped; ia-fresh-02 s2 row 67: Ancient Tomb with nothing to cast, and
  Underground Sea was the land the drawn Oracle asked for);
* the land goes down before a spell nobody asked for by name, and what draws every turn before what takes its mana (ia-seen-07 s2 row 79:
  Birgi took the mana that The One Ring needed);
* a land that enters tapped goes down on the turn that has no use for its mana (ia-fresh-07 s2 row 5: Shifting Woodland was left for the
  turn of the first two-mana play), and before a land that makes nothing yet (ia-fresh-08 s0 row 64: Gaea's Cradle with no creature).

A step of a win, of a line or of the interaction part (levels 1 to 4 of arbiter.py) is never asked.
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from ..generalist.view import build_perm

GENERAL, PROGRESS = 6, 5
DRAWS = re.compile(r"\bdraws? (?:a|an|one|two|three|four|five|x|that many|cards)\b", re.I)
AFTER_COMBAT = re.compile(r"at the beginning of (?:your|each of your) postcombat main phase[^.]*\.?[^.]*\bdraw|"
                          r"deals combat damage to a player, (?:you may )?draw", re.I)
ENGINE = re.compile(r"^(?=[^:]*(?:\{T\}|pay \d+ life))(?![^:]*(?:sacrifice|discard|exile))[^:]*:.*(?:\bdraws? (?:a|an|one|two|three) |put that card into your hand)", re.I)
MANA = re.compile(r"\{(?!0\}|T\}|Q\}|[^}]*/P\})[^}]+\}")
SINK = re.compile(r"^((?:\{[^}]+\})+)[^:]*:\s*(?!add\b)", re.I)
TAPPED = re.compile(r"\{this\} enters (?:the battlefield )?tapped", re.I)
UNLESS = re.compile(r"unless you control an? (\w+)", re.I)
THEIRS = re.compile(r"target (?:creature|artifact|enchantment|permanent|nonland permanent|planeswalker)", re.I)
HAND_LAND = re.compile(r"discard a land card|exile a[^.]* card from your hand", re.I)
FINDS = re.compile(r"search your library|look at the top|reveal the top", re.I)


def _card(ctx: Any, name: str) -> dict:
    return (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}


def _rules(ctx: Any, name: str) -> list[str]:
    return [re.sub(r"<[^>]+>", "", str(r)).strip() for r in _card(ctx, name).get("rules") or []]


def _types(ctx: Any, name: str) -> set[str]:
    return set(_card(ctx, name).get("types") or [])


def _costs(ctx: Any, c: dict) -> bool:
    """A spell that takes mana from us, a commander from the command zone among them."""
    casts = c.get("action") in ("cast", "commander") or any(str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or ())
    return casts and bool(MANA.search(str(c.get("mana_cost") or _card(ctx, str(c.get("name"))).get("mana_cost") or "")))


def lands(ctx: Any) -> list[dict]:
    return [c for c in ctx.choices or [] if c.get("action") == "land"]


def enters_tapped(ctx: Any, name: str) -> bool:
    """It enters tapped as things stand; one that asks for life is our choice, and no such land."""
    for r in _rules(ctx, name):
        if not TAPPED.search(r) or "pay" in r.lower():
            continue
        m = UNLESS.search(r)
        if m is None:
            return "unless" not in r.lower()                # a condition we cannot read: untapped, as before
        kind = m[1].capitalize()
        return not any(kind in (_card(ctx, p.name).get("subtypes") or []) or kind == p.name for p in ctx.view.me.battlefield)
    return False


def _idle(ctx: Any, name: str) -> bool:
    """A land that makes mana for each creature we control, and there is none."""
    return any(re.search(r"add \{\w\} for each creature you control", r, re.I) for r in _rules(ctx, name)) and \
        not any(p.is_creature for p in ctx.view.me.battlefield)


def _useful(ctx: Any, name: str) -> bool:
    """This instant could do something before our next turn; a bounce or removal spell only at a permanent that is there."""
    text = " ".join(_rules(ctx, name))
    return not THEIRS.search(text) or any(not p.is_land for o in ctx.view.opponents for p in o.battlefield)


def uses(ctx: Any, land: str) -> list[str]:
    """What the mana of ``land`` is for this turn: nothing where all we can cast with it in play is paid without it."""
    from . import payment, resources
    from .specialist import _commander_cost
    view = ctx.view
    here = {p.name for p in view.me.battlefield}
    pool = resources.floating(ctx)

    def sources() -> list:
        return resources.read(ctx, hand=True, relic=True)
    without = sources()
    was = view.me.battlefield
    if not _idle(ctx, land):
        view.me.battlefield = [*was, build_perm({"id": "~land", "name": land, "tapped": False, "types": ["Land"], "rules": [str(r) for r in _card(ctx, land).get("rules") or []]},
                                                view.me.name, ctx.catalogue, [])]
    try:
        with_it = sources()
    finally:
        view.me.battlefield = was
    wanted = []
    for n in [h.name for h in view.hand if not h.is_land] + [c for c in view.me.commanders or [] if c not in here]:
        cost = _commander_cost(ctx, n) if n in (view.me.commanders or []) else str(_card(ctx, n).get("mana_cost") or "")
        if resources.parse(cost).total and not (_types(ctx, n) == {"Instant"} and not _useful(ctx, n)) and \
                resources.pay(cost, payment.legal_sources(ctx, _card(ctx, n), with_it), pool) is not None:
            wanted.append((n, cost))
    for p in view.me.battlefield:
        wanted += [(p.name, m[1]) for r in _rules(ctx, p.name) if (m := SINK.match(r)) and resources.parse(m[1]).total
                   and resources.pay(m[1], with_it, pool) is not None]
    if not wanted or resources.pay("".join(c for _n, c in wanted), without, pool) is not None:
        return []
    return [n for n, _c in wanted]


def combat_draws(ctx: Any) -> str:
    """The permanent of ours that draws once a creature of ours connects, with one that can attack this turn, or ''. Whether it connects is
    not asked: a main phase comes after combat in any case, and there the mana and the land are worth no less."""
    v = ctx.view
    if not v.my_turn or not v.is_main_phase or not v.precombat:
        return ""
    who = next((p.name for p in v.me.battlefield if any(AFTER_COMBAT.search(r) for r in _rules(ctx, p.name))), "")
    return who if any(p.is_creature and not p.tapped and (not p.summoning_sick or p.has("haste")) and int(p.power or 0) > 0 and not p.has("defender")
                      for p in v.me.battlefield) else ""


def _free_draw(ctx: Any, liked: set[str]) -> dict | None:
    """A draw that costs no mana and that one of the advisers wants."""
    for c in ctx.choices or []:
        if str(choice_key(c)) not in liked:
            continue
        name = str(c.get("name"))
        if c.get("action") == "cast":
            if not _costs(ctx, c) and {"Instant", "Sorcery"} & _types(ctx, name) and any(DRAWS.search(r) for r in _rules(ctx, name)):
                return c
        elif c.get("action") == "activate":
            offers = [str(a) for a in c.get("playable_abilities") or []]
            if offers and all(":" in a and not MANA.search(a.split(":", 1)[0]) and "sacrifice" not in a.split(":", 1)[0].lower()
                              and DRAWS.search(a.split(":", 1)[1]) for a in offers):
                return c
    return None


def _engine(player: Any, ctx: Any, c: dict, liked: set[str]) -> dict | None:
    """A permanent offered beside ``c`` whose ability draws for no mana, where our mana pays for one of the two."""
    from . import payment, resources
    from .model import card_cost, pay

    def paid(name: str) -> bool:                # the model gives up a creature for Phyrexian Tower, the payer does not
        if resources.pay(cost(x), payment.legal_sources(ctx, _card(ctx, name), have), pool) is not None:
            return True
        return player.model_enabled and pay(player._plan_state(ctx), card_cost(name, ctx.catalogue)) is not None

    def draws(name: str) -> bool:
        return not {"Instant", "Sorcery"} & _types(ctx, name) and any(ENGINE.match(r) and not MANA.search(r.split(":", 1)[0]) for r in _rules(ctx, name))

    def cost(x: dict) -> str:
        return str(x.get("mana_cost") or _card(ctx, str(x.get("name"))).get("mana_cost") or "").split("{*}")[0]       # one face of a card with two
    if draws(str(c.get("name"))):
        return None
    for x in ctx.choices or []:
        if x is c or x.get("action") != "cast" or str(choice_key(x)) not in liked or not draws(str(x.get("name"))):
            continue
        have, pool = resources.read(ctx, hand=True, relic=True), resources.floating(ctx)
        if paid(str(x.get("name"))) and resources.pay(cost(x) + cost(c), have, pool) is None:
            return x
    return None


def better(player: Any, ctx: Any, c: dict, level: int, recs: list) -> tuple[list[dict], list[dict], str]:
    """(what waits, what goes first, why): nothing where the action chosen comes at its time."""
    v = ctx.view
    if level < PROGRESS or not v.my_turn or not v.is_main_phase or v.stack:
        return [], [], ""
    name = str(c.get("name"))
    if c.get("action") == "land":
        who = combat_draws(ctx)
        drops = lands(ctx)
        if who and len({str(x.get("name")) for x in drops}) > 1 and not any(uses(ctx, str(x.get("name"))) for x in drops):
            return drops, [], f"the land waits for what {who} draws: nothing to cast with it before combat"
        if level == GENERAL or _idle(ctx, name):
            late = [x for x in drops if enters_tapped(ctx, str(x.get("name")))]
            if late and not enters_tapped(ctx, name) and not uses(ctx, name):
                return [], late[:1], f"{late[0].get('name')} enters tapped: it goes down on the turn that has no use for the mana of {name}"
        return [], [], ""
    if not _costs(ctx, c):
        return [], [], ""
    liked = {str(r.action.get("choice")) for r in recs if r.score > 0}
    free = _free_draw(ctx, liked)
    if free is not None and free is not c:
        return [], [free], f"{free.get('name')} draws for no mana: before the mana is spent"
    who = combat_draws(ctx)
    text = " ".join(_rules(ctx, name))
    makes = max((len(re.findall(r"\{[WUBRGC]\}", m[1])) or 1 for m in re.finditer(r"\{T\}[^:]*: add ([^.]*)", text, re.I)), default=0)
    if who and makes < float(_card(ctx, name).get("mana_value") or 0) + (not makes) and not ("Creature" in _types(ctx, name) and re.search(r"\bhaste\b", text, re.I)):
        return [c], [], f"the mana waits for what {who} draws after combat"
    if makes:
        return [], [], ""                       # what makes mana takes little from the plays after it
    drops = lands(ctx)
    if level == GENERAL and (engine := _engine(player, ctx, c, liked)) is not None:
        return [], [engine], f"{engine.get('name')} draws from this turn on: before {name}, which takes its mana"
    if level == GENERAL and drops and not HAND_LAND.search(text) and not DRAWS.search(text) and not FINDS.search(text):
        rated = {k: max((r.score for r in recs if str(r.action.get("choice")) == k), default=0) for k in (str(choice_key(x)) for x in drops)}
        first = max(drops, key=lambda x: rated[str(choice_key(x))])
        if rated[str(choice_key(first))] > 0:
            return [], [first], f"the land goes down before {name}"
    return [], [], ""


__all__ = ["better", "combat_draws", "enters_tapped", "uses"]
