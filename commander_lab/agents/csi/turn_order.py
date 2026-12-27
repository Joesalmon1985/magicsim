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

* a mana rock that untaps by itself goes before one that does not and which it pays for (ia-fresh-06 s2 row 6).

A step of a win, of a line or of the interaction part (levels 1 to 4 of arbiter.py) is never asked.
"""
from __future__ import annotations

import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from typing import Any, Iterable, Iterator

from ..generalist.core import choice_key
from ..generalist.view import build_perm
from . import spend

GENERAL, PROGRESS, EXECUTION = 6, 5, 3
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


@contextmanager
def _played(ctx: Any, land: str, kind: str = "") -> Iterator[None]:
    """The board with ``land`` in play untapped; ``kind``: the creature type named for it (Cavern of Souls)."""
    view, was = ctx.view, ctx.view.me.battlefield
    rules = [str(r) for r in _card(ctx, land).get("rules") or []] + ([f"Chosen type: {kind}"] if kind else [])
    view.me.battlefield = [*was, build_perm({"id": "~land", "name": land, "tapped": False, "types": ["Land"], "rules": rules}, view.me.name, ctx.catalogue, [])]
    try:
        yield
    finally:
        view.me.battlefield = was


def with_land(ctx: Any, land: str) -> list:
    """Our mana sources with ``land`` in play untapped; a fetch land counts as what it finds (F-080, tr-r22 ia-fresh-09 s0 row 86: Otawara went
    down with Flooded Strand beside it, which paid for nothing by our count)."""
    from . import resources
    with _played(ctx, land):
        found = None if ctx.p("csi_goldfish", 0) else resources.fetch_source(ctx, ctx.view.me.battlefield[-1])
        return resources.read(ctx, hand=True, relic=True) + ([found] if found is not None else [])


ANSWER_LAND = re.compile(r"discard (?:\{this\}|this card)[^:]*:\s*(?:destroy|return|exile) target", re.I)


ROCK = re.compile(r"^\{T\}(?![^:]*sacrifice)[^:]*: add\b", re.I)


def _through_rocks(ctx: Any, land: str) -> tuple[set[str], set[str]]:
    """(what is payable this turn with ``land`` in play, each alone, once our free creatures and the mana rocks it pays for are down; the colours that
    what stays in play makes then): Emergence Zone pays for Springleaf Drum, and the Drum makes the blue."""
    from . import payment, resources
    from .specialist import _commander_cost
    view, was, pool, used = ctx.view, ctx.view.me.battlefield, payment.spell_pool(ctx), set()
    mine, here = view.me.commanders or [], {p.name for p in was}
    price = {n: _commander_cost(ctx, n) if n in mine else str(_card(ctx, n).get("mana_cost") or "")
             for n in [h.name for h in view.hand if not h.is_land] + [c for c in mine if c not in here]}

    def perm(n: str) -> Any:
        body = {"power": _card(ctx, n).get("power") or 0, "toughness": _card(ctx, n).get("toughness") or 1, "summoning_sick": True} if "Creature" in _types(ctx, n) else {}
        return build_perm({"id": f"~{n}", "name": n, "tapped": False, "types": sorted(_types(ctx, n)), "rules": [str(r) for r in _card(ctx, n).get("rules") or []], **body},
                          view.me.name, ctx.catalogue, [])
    down = [n for n, c in price.items() if "Creature" in _types(ctx, n) and not resources.parse(c).total]
    found = resources.fetch_source(ctx, perm(land))
    view.me.battlefield = [*was, perm(land), *map(perm, down)]
    try:
        have = resources.read(ctx, hand=True, relic=True) + ([found] if found is not None else [])
        for n in sorted((n for n, c in price.items() if _types(ctx, n) == {"Artifact"} and any(ROCK.search(r) for r in _rules(ctx, n)) and resources.parse(c).total),
                        key=lambda n: (resources.parse(price[n]).total, n)):
            got = resources.pay(price[n], payment.legal_sources(ctx, _card(ctx, n), have), pool)
            if got is None:
                continue
            down.append(n)
            used, pool, view.me.battlefield = used | got.used, got.left, [*view.me.battlefield, perm(n)]
            have = [s for s in resources.read(ctx, hand=True, relic=True) + ([found] if found is not None else []) if s.key not in used]
        paid = {n for n, c in price.items() if n in down or resources.pay(c, payment.legal_sources(ctx, _card(ctx, n), have), pool) is not None}
        return paid, {c for s in [*(s for s in resources.read(ctx, tapped=True) if not s.sac), *([found] if found is not None else [])] for u in s.units for c in u}
    finally:
        view.me.battlefield = was


def answer_kept(player: Any, ctx: Any, name: str) -> dict | None:
    """The land that goes down in place of ``name``, whose channel answers a permanent from the hand: one that enters untapped and pays for all
    that ``name`` pays for this turn (F-080, tr-r21: Boseiju with Tundra in hand, Otawara with Vault of Champions and with Taiga), by way of a mana
    rock as well (tr-r22 ia-seen-10 s2 row 6), where the colour of the channel is made without ``name`` (not so ia-fresh-06 s3 row 3: the only blue)."""
    from . import payment
    from .model import land_cost_rank
    if player.goldfish or not any(ANSWER_LAND.search(r) for r in _rules(ctx, name)):
        return None
    mine, colours = set(uses(ctx, name)), set(re.findall(r"\{([WUBRG])\}", payment.answer_cost(ctx, name)))

    def does(n: str) -> bool:
        own = set(uses(ctx, n))
        if mine <= own:
            return True
        paid, made = _through_rocks(ctx, n)
        return colours <= made and mine <= paid | own
    others = [x for x in lands(ctx) if (n := str(x.get("name"))) != name and not any(ANSWER_LAND.search(r) for r in _rules(ctx, n))
              and not enters_tapped(ctx, n) and not _idle(ctx, n) and _makes_mana(ctx, n) and does(n)]
    return min(others, key=lambda x: (land_cost_rank(str(x.get("name")), ctx.catalogue), str(x.get("name"))), default=None)


def untapped_twin(player: Any, ctx: Any, name: str) -> dict | None:
    """The land that goes down in place of ``name``, which enters tapped or costs life: one that makes the same colours and asks for nothing (F-234,
    tr-r21 ia-seen-16 s2 row 175: Steam Vents tapped at 3 life with Volcanic Island in hand, and Chain of Vapor had no mana)."""
    def made(n: str) -> set[str]:
        return {x for r in _rules(ctx, n) for m in re.finditer(r"\{T\}: Add ([^.]*)", r, re.I) for x in re.findall(r"\{([WUBRG])\}", m[1])}

    def asks(n: str) -> bool:
        return enters_tapped(ctx, n) or any(re.search(r"enters tapped unless|pay \d+ life|loses? \d+ life|deals? \d+ damage to you|you may pay", r, re.I) for r in _rules(ctx, n))
    if player.goldfish or not made(name) or not any("enters" in r.lower() and "tapped" in r.lower() for r in _rules(ctx, name)):
        return None
    others = [x for x in lands(ctx) if (n := str(x.get("name"))) != name and made(name) <= made(n) and not asks(n)]
    return min(others, key=lambda x: str(x.get("name")), default=None)


def _makes_mana(ctx: Any, name: str) -> bool:
    """A land that makes mana by itself, or a fetch land."""
    return makes(ctx, name) > 0 or any("search your library" in r.lower() and "land" in r.lower() for r in _rules(ctx, name))


def engine_kept(ctx: Any, name: str) -> str:
    """The permanent in hand that draws cards, paid for this turn with the land in hand, that casting ``name`` first leaves unpaid, or ''."""
    return engine_waits(ctx, name)[0]


def engine_waits(ctx: Any, name: str, one: bool = False) -> tuple[str, str]:
    """(the engine of ``engine_kept``, the land that must go down for it or ''). ``one``: ``name`` takes the only spell this turn allows, whatever is paid."""
    from . import payment, resources
    hand = [h.name for h in getattr(ctx.view, "hand", None) or []]
    if not hand:
        return "", ""
    drops = [n for n in sorted({h.name for h in ctx.view.hand if h.is_land}) if not enters_tapped(ctx, n)] if not one or lands(ctx) else []
    ways = [resources.read(ctx, hand=True, relic=True)] + [with_land(ctx, n) for n in drops]
    pool = payment.spell_pool(ctx)
    price = str(_card(ctx, name).get("mana_cost") or "")
    for n in sorted(set(hand) - {name}):
        cost = str(_card(ctx, n).get("mana_cost") or "")
        if not cost or {"Instant", "Sorcery", "Land"} & _types(ctx, n) or not any(DRAWS.search(r) and re.match(r"at the beginning|[^:]*pay \d+ life[^:]*:", r, re.I)
                                                                                              or one and ENGINE.match(r) and re.match(r"[^:]*pay \d+ life", r, re.I) for r in _rules(ctx, n)):
            continue
        ways_n = [payment.legal_sources(ctx, _card(ctx, n), w) for w in ways]
        paid = next((land for land, w in zip(["", *drops], ways_n) if resources.pay(cost, w, pool) is not None), None)
        if paid is not None and (one or not any(resources.pay(cost + price, w, pool) is not None for w in ways_n)):
            return n, paid
    return "", ""


def search_paid(ctx: Any) -> tuple[str, str] | None:
    """(a sorcery or instant of our hand that searches the library, the land that must go down for it or '') that this turn's mana casts now, or None."""
    from . import payment, resources
    drops = [n for n in sorted({str(x.get("name")) for x in lands(ctx)}) if not enters_tapped(ctx, n)]
    ways = [resources.read(ctx)] + [with_land(ctx, n) for n in drops]
    for h in sorted(ctx.view.hand, key=lambda h: h.name):
        cost = str(_card(ctx, h.name).get("mana_cost") or "")
        if not {"Instant", "Sorcery"} & _types(ctx, h.name) or not resources.parse(cost).total or "{X}" in cost or not any(re.search(r"search your library for", r, re.I) for r in _rules(ctx, h.name)):
            continue
        paid = next((n for n, w in zip(["", *drops], ways) if resources.pay(cost, payment.legal_sources(ctx, _card(ctx, h.name), w), payment.spell_pool(ctx)) is not None), None)
        if paid is not None:
            return h.name, paid
    return None


def uses(ctx: Any, land: str) -> list[str]:
    """What the mana of ``land`` is for this turn: nothing where all we can cast with it in play is paid without it."""
    from . import payment, resources
    from .specialist import _commander_cost
    view = ctx.view
    here = {p.name for p in view.me.battlefield}
    pool = resources.floating(ctx)

    without = resources.read(ctx, hand=True, relic=True)
    with_it = without if _idle(ctx, land) else with_land(ctx, land)
    wanted = []
    for n in [h.name for h in view.hand if not h.is_land] + [c for c in view.me.commanders or [] if c not in here]:
        cost = _commander_cost(ctx, n) if n in (view.me.commanders or []) else str(_card(ctx, n).get("mana_cost") or "")
        if resources.parse(cost).total and not (_types(ctx, n) == {"Instant"} and not _useful(ctx, n)) and \
                resources.pay(cost, payment.legal_sources(ctx, _card(ctx, n), with_it), payment.spell_pool(ctx, _card(ctx, n))) is not None:
            wanted.append((n, cost))
    for p in view.me.battlefield:
        wanted += [(p.name, m[1]) for r in _rules(ctx, p.name) if (m := SINK.match(r)) and resources.parse(m[1]).total
                   and resources.pay(m[1], with_it, pool) is not None]
    if not wanted or resources.pay("".join(c for _n, c in wanted), without, pool) is not None:
        return []
    return [n for n, _c in wanted]


SEEKS = re.compile(r"search your library for|\bdraws? (?:a|two|three|four|five|seven|x|that many) cards?\b", re.I)
YIELDS = re.compile(r"^(?:whenever|at the beginning of)\b(?!.*combat damage).*\b(?:create\b[^.]*\btreasure|add )", re.I | re.S)
LEAVES = re.compile(r"when you play another land, sacrifice \{this\}", re.I)


def develops(ctx: Any, land: str) -> tuple[int, int, str]:
    """What ``land``, or the land a fetch land finds, lets us cast this turn and nothing of ours pays for without it: (the best of it, how many,
    its name). 3: a permanent that draws or makes mana again and again. 2: another permanent, a search, a draw. An answer, a ritual and a piece of
    a line are no reason for a land, and no creature is sacrificed for the mana (Phyrexian Tower)."""
    from . import payment, resources
    from .card_use import search_taken
    from .specialist import _commander_cost, draws_on
    view, fetch = ctx.view, any("search your library" in r.lower() for r in _rules(ctx, land))
    if enters_tapped(ctx, land) or _idle(ctx, land) or fetch and search_taken(view):
        return 0, 0, ""
    here, pool = {p.name for p in view.me.battlefield}, payment.spell_pool(ctx)
    typed = any("choose a creature type" in r.lower() for r in _rules(ctx, land))

    def pays(cost: str, card: dict) -> bool:
        have = [s for s in resources.read(ctx, hand=True, relic=True, fetch=fetch) if not (s.sac and s.land and s.id)]
        return resources.pay(cost, payment.legal_sources(ctx, card, have), pool) is not None
    found = []
    for n in sorted({h.name for h in view.hand if not h.is_land} | {c for c in view.me.commanders or [] if c not in here}):
        spell, card = bool({"Instant", "Sorcery"} & _types(ctx, n)), _card(ctx, n)
        if spell and not SEEKS.search(" ".join(_rules(ctx, n))):
            continue
        cost = _commander_cost(ctx, n) if n in (view.me.commanders or []) else str(card.get("mana_cost") or "")
        if not resources.parse(cost).total or pays(cost, card):
            continue
        with _played(ctx, land, str(next(iter(card.get("subtypes") or []), "")) if typed else ""):
            if pays(cost, card):
                found.append((3 if not spell and (draws_on(ctx.catalogue, n) or makes(ctx, n) or any(YIELDS.search(r) for r in _rules(ctx, n))) else 2, n))
    return (max(found)[0], len(found), max(found)[1]) if found else (0, 0, "")


# a permanent that keeps opponents from casting in our own turn, or draws from what they cast, does its work from the moment it is there: combat
# and what it draws come after it (Grand Abolisher; Rhystic Study, for the answers they cast in our combat)
QUIET = re.compile(r"^(?:during your turn, )?your opponents can't cast spells\b(?!.*this turn)|^whenever an opponent casts\b.*\bdraw", re.I)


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
        have, pool = resources.read(ctx, hand=True, relic=True), payment.spell_pool(ctx)
        if paid(str(x.get("name"))) and resources.pay(cost(x) + cost(c), have, pool) is None:
            return x
    return None


def makes(ctx: Any, name: str) -> int:
    """The mana a permanent's best {T} ability adds, a choice of colours counted as one."""
    return max((len(re.findall(r"\{[WUBRGC]\}", m[1])) if " or " not in m[1] else 1 for r in _rules(ctx, name)
                for m in re.finditer(r"\{T\}[^:]*: add ([^.]*)", r, re.I) if (m[1] or "")), default=0) or \
        int(any(re.search(r"\{T\}[^:]*: add ", r, re.I) for r in _rules(ctx, name)))


def _untaps(ctx: Any, name: str) -> bool:
    return not any(re.search(r"doesn't untap during your untap step", r, re.I) for r in _rules(ctx, name))


def _rock_first(ctx: Any, c: dict, liked: set[str]) -> dict | None:
    """The mana rock that untaps by itself and pays for ``c``, one that does not, when it is cast first (tr-r20 ia-fresh-06 s2 row 6: Mana
    Vault paid for Sol Ring and stayed tapped; Sol Ring pays for Mana Vault, and all of its mana is there next turn). It need not pay for all of
    ``c``: one that gives back its own price leaves the rest of our mana for it (tr-v9 ia-seen-06 s3 rows 9-11: Sol Ring's two were for Grim Monolith,
    and Springleaf Drum was then paid by the Monolith; the Drum first, and both are cast with the Monolith untapped)."""
    from . import resources
    name = str(c.get("name"))
    if _untaps(ctx, name) or not makes(ctx, name):
        return None
    for x in ctx.choices or []:
        n = str(x.get("name"))
        if any(re.search(r"\bamong\b|activate (?:this ability )?only if", r, re.I) for r in _rules(ctx, n)):
            continue                                 # Mox Amber, Mox Opal: what they make asks for more than being there (tr-r16: two rows)
        if x.get("action") == "cast" and str(choice_key(x)) in liked and _untaps(ctx, n) and "Artifact" in _types(ctx, n) and \
                (makes(ctx, n) >= resources.parse(str(_card(ctx, name).get("mana_cost") or "")).total or _both(ctx, n, name)) and "sacrifice" not in " ".join(_rules(ctx, n)).lower():
            return x
    return None


def _pays_for_both(player: Any, ctx: Any, c: dict, liked: set[str]) -> dict | None:
    """The rock offered beside ``c`` whose own mana makes up for its price: with it down first both are cast this turn, after ``c`` it is not (F-074, the owner's
    game 222001, Kinnan row 62: Thrasios from three mana, one of them wasted, with Talisman of Curiosity in hand, which gives back its two beside
    Kinnan). Not where a second spell is forbidden or costs more, nor where ``c`` alone leaves an answer of our hand payable and the two together do not."""
    from . import ledger, payment, unpayable
    from .goldfish import interaction_cards
    from .win_search import read_hate
    name, hate = str(c.get("name")), read_hate(ctx.view)
    price = _price(ctx, name)
    if ctx.catalogue is None or not price or "{X}" in price.upper() or makes(ctx, name) or min(hate.spells_left, hate.noncreature_left) < 2 or hate.per_spell:
        return None

    def cost(n: str) -> str:
        more = unpayable.tax(ctx, _card(ctx, n))
        return _price(ctx, n) + f"{{{more}}}" * bool(more)
    state = ledger.mana_of(ctx)
    alone = state.after(cost(name), name)
    if alone is None or any(re.search(r"artifacts\b[^.]*\byour opponents control enter tapped", str(r), re.I) for o in ctx.view.opponents for p in o.battlefield for r in p.rules or []):
        return None
    answers = [] if player.goldfish else [(n, k) for n in sorted({h.name for h in ctx.view.hand} & interaction_cards()) if n != name
                                          and "Instant" in _types(ctx, n) and (k := payment.answer_cost(ctx, n)) and "{X}" not in k.upper()]
    kept = [(n, k) for n, k in answers if ledger.can_pay(alone.without_floating(), k, n)]
    for x in ctx.choices or []:
        n = str(x.get("name"))
        if x is c or x.get("action") != "cast" or str(choice_key(x)) not in liked or not payment.its_own_mana(ctx, n) or not _untaps(ctx, n) \
                or "{X}" in _price(ctx, n).upper() or "sacrifice" in " ".join(_rules(ctx, n)).lower() or ledger.can_pay(alone, cost(n), n):
            continue
        for m in ledger.brought(state, cost(n), n):
            both = m.after(cost(name), name)
            if both is not None and (not kept or any(ledger.can_pay(both, k, a) for a, k in kept)):
                return x
    return None


PER_HAND = re.compile(r"\badd \{([WUBRG])\} for each card in target opponent's hand", re.I)


def _burst_first(player: Any, ctx: Any, c: dict, liked: set[str]) -> dict | None:
    """The spell offered beside ``c`` that makes more mana than it costs, by the cards in an opponent's hand, and pays for ``c`` as well; after ``c`` our mana no
    longer casts it (tr-r23 gf-fresh-01 s0 row 59: The One Ring took Ancient Tomb and City of Traitors, and Jeska's Will for seven stayed in hand). Only
    where nobody answers: countered, it would take ``c`` with it, and which of the two to risk first is a judgement."""
    from . import land_before, ledger, resources
    from .win_search import read_hate
    name, hate = str(c.get("name")), read_hate(ctx.view)
    price = _price(ctx, name)
    if not player.goldfish or ctx.catalogue is None or not price or "{X}" in price.upper() or min(hate.spells_left, hate.noncreature_left) < 2 or hate.per_spell:
        return None
    state = ledger.mana_of(ctx)
    alone = state.after(price, name)
    n = max((int(o.hand_size or 0) for o in ctx.view.opponents if getattr(o, "alive", True)), default=0)
    for x in ctx.choices or [] if alone is not None else ():
        own, m = str(x.get("name")), PER_HAND.search(" ".join(_rules(ctx, str(x.get("name")))))
        cost = _price(ctx, own)
        if x is c or x.get("action") != "cast" or str(choice_key(x)) not in liked or m is None or n <= resources.parse(cost).total or ledger.can_pay(alone, cost, own):
            continue
        # what it brings does not pay for itself: its own price comes from what is there now (F-373, tr-r24 gf-fresh-03 s3 row 71: seven red "paid" Jeska's
        # Will, and City of Brass, our one blue source, looked free for Rhystic Study)
        for gone, floats in land_before._ways(ctx, cost, _card(ctx, own), list(state.sources), Counter(dict(state.pool))):
            left = replace(state, sources=tuple(s for s in state.sources if s.key not in gone), pool=tuple(sorted((+floats + Counter({m[1].upper(): n})).items())))
            if ledger.can_pay(left, price, name):
                return x
    return None


CREW = re.compile(r"\{T\}, tap an untapped creature you control: add", re.I)


def _both(ctx: Any, first: str, then: str) -> bool:
    """Our mana casts the rock ``first``, and what it leaves with what the rock makes casts ``then``."""
    from . import resources
    made = makes(ctx, first)
    if any(CREW.search(r) for r in _rules(ctx, first)) and not any(p.is_creature and not p.tapped for p in ctx.view.me.battlefield) \
            or any("Artifact" in _types(ctx, first) and re.search(r"artifacts\b[^.]*\byour opponents control enter tapped", str(r), re.I)
                   for o in ctx.view.opponents for p in o.battlefield for r in p.rules or []):
        return False
    a, b = (str(_card(ctx, n).get("mana_cost") or "") for n in (first, then))
    c = resources.parse(b)
    if c.pips or resources.parse(a).total > made:
        return False
    return resources.pay(f"{a}{{{max(0, c.generic - made)}}}", resources.read(ctx, hand=True, relic=True), resources.floating(ctx)) is not None


UNTAP = re.compile(r"^((?:\{[^}]+\})+): untap \{this\}", re.I)


def _spends_a_burst(ctx: Any, name: str) -> str:
    """The rock that does not untap and would alone pay for ``name``, a rock that makes less, or ''. Next turn it pays for the same rock and has mana left;
    tapped now it stays tapped. One that its own mana untaps again (Basalt Monolith) is no burst."""
    from . import resources
    have, cost = resources.read(ctx, hand=True, relic=True), str(_card(ctx, name).get("mana_cost") or "")
    if not resources.parse(cost).total or resources.floating(ctx) or "Artifact" not in _types(ctx, name):
        return ""
    once = {p.name for p in ctx.view.me.battlefield if not p.tapped and not _untaps(ctx, p.name) and makes(ctx, p.name) > makes(ctx, name) and not any(
        (m := UNTAP.match(r)) and resources.parse(m[1]).total <= makes(ctx, p.name) for r in _rules(ctx, p.name))}
    return min(once) if once and resources.pay(cost, [s for s in have if s.name not in once], None) is None else ""


RITUAL = re.compile(r"^add ((?:\{[WUBRGC]\})+)\.", re.I)


def _ritual_for_engine(player: Any, ctx: Any, c: dict, liked: set[str]) -> tuple[dict, str] | None:
    """The ritual offered beside ``c`` whose mana casts the card engine in hand that our lands alone do not (F-035, tr-r21 ia-fresh-16 s1 row
    32: Faerie Mastermind took both lands, with Cabal Ritual and Necropotence in hand), with the engine's name."""
    from . import payment, resources
    from .specialist import draws_on
    engines = sorted({h.name for h in ctx.view.hand if h.name != c.get("name") and draws_on(ctx.catalogue, h.name)})
    if player.goldfish or not engines:
        return None
    have, pool = resources.read(ctx, hand=True, relic=True), payment.spell_pool(ctx)
    for x in ctx.choices or []:
        n = str(x.get("name"))
        made = next((m[1] for r in _rules(ctx, n) if (m := RITUAL.match(r))), "")
        if x.get("action") != "cast" or str(choice_key(x)) not in liked or not made or "additional cost" in " ".join(_rules(ctx, n)).lower():
            continue
        for e in engines:
            left, price = re.findall(r"\{([WUBRGC])\}", made), re.findall(r"\{([^}]+)\}", str(_card(ctx, e).get("mana_cost") or ""))
            for k in [k for k in price if k in left]:
                left.remove(k)
                price.remove(k)
            price = [str(max(0, int(k) - len(left))) if k.isdigit() else k for k in price]
            cost = _price(ctx, n) + "".join("{%s}" % k for k in price if k != "0")
            if resources.pay(cost, have, pool) is not None:
                return x, e
    return None


def _price(ctx: Any, name: str) -> str:
    from .specialist import _commander_cost
    return _commander_cost(ctx, name) if name in (ctx.view.me.commanders or []) else str(_card(ctx, name).get("mana_cost") or "")


def takes_held(ctx: Any, name: str, held: str, cost: str = "") -> bool:
    """Our mana does not pay for ``name`` (for its ability at ``cost``) and for the better play that waits until after combat."""
    from . import payment, resources
    if not held or held == name:
        return False
    return resources.pay(_price(ctx, held) + (cost or _price(ctx, name)), resources.read(ctx, hand=True, relic=True), resources.floating(ctx) if cost else payment.spell_pool(ctx)) is None


TREASURE = re.compile(r"^create (?:a|two|three|x) treasure", re.I)


def pays_back(ctx: Any, name: str, held: str) -> bool:
    """What ``name`` leaves us makes the colour of ``held`` this turn and later: a Treasure, a rock (a creature must wait to tap)."""
    from . import fetch_colours
    if any(TREASURE.search(r) for r in _rules(ctx, name)):
        return True
    return "Creature" not in _types(ctx, name) and all(p & fetch_colours.makes(ctx, name) for p in fetch_colours.pips(ctx, held)) and not enters_tapped(ctx, name)


def _shield_open(player: Any, ctx: Any, c: dict, recs: list) -> tuple[dict, str] | None:
    """(the land that goes down before the spell ``c``, the counterspell of our hand it leaves payable): with the land the mana is there for both, without
    it not (F-144, tr-v9 ia-seen-02 s2 rows 104-108: Intuition from all three lands, Otawara after it, and Swan Song had no blue when theirs came).
    Not before a draw, nor a search that takes a land: that one may be the better land; nor in the middle of a plan, which knows its own lands."""
    from . import payment, resources
    from .cardfacts import PROTECT_SPELLS, stops_spells
    name = str(c.get("name"))
    if player.goldfish or getattr(ctx, "csi_reserved", None) or getattr(player, "turn_plan", None) is not None or name in PROTECT_SPELLS or not lands(ctx) or not ctx.catalogue:
        return None
    text = " ".join(_rules(ctx, name))
    aims = [n for r in recs if str(r.action.get("choice")) == str(choice_key(c)) and r.score > 0 and (a := (r.features or {}).get("aim")) is not None for n in a.names]
    if {"Instant", "Sorcery"} & _types(ctx, name) and (HAND_LAND.search(text) or DRAWS.search(text) or FINDS.search(text) and (not aims or any("Land" in _types(ctx, n) for n in aims))):
        return None
    shields = sorted({h.name for h in ctx.view.hand if h.name != name and stops_spells(h.name) and resources.parse(str(_card(ctx, h.name).get("mana_cost") or "")).total})
    if not shields:
        return None
    price, pool = _price(ctx, name), resources.floating(ctx)

    def both(shield: str, have: list) -> bool:
        return resources.pay(price + str(_card(ctx, shield).get("mana_cost") or ""), have, pool) is not None
    now = resources.read(ctx, hand=True, relic=True)
    if any(both(n, now) for n in shields):
        return None
    rated = {k: max((r.score for r in recs if str(r.action.get("choice")) == k), default=0) for k in (str(choice_key(x)) for x in lands(ctx))}
    refused = {str(r.action.get("choice")) for r in recs if r.score < 0}
    for x in sorted(lands(ctx), key=lambda x: (-rated[str(choice_key(x))], str(x.get("name")))):
        n = str(x.get("name"))
        if rated[str(choice_key(x))] <= 0 or str(choice_key(x)) in refused or enters_tapped(ctx, n) or _idle(ctx, n):
            continue
        have = with_land(ctx, n)
        if shield := next((s for s in shields if both(s, have)), None):
            return x, shield
    return None


def land_for_once(ctx: Any, c: dict, recs: list) -> tuple[dict, str] | None:
    """The land that pays for this cast in place of a source that is gone when it pays (a Treasure, Lotus Petal, a spirit guide in the hand), where none of our
    others does: the drop is still to be made, so it is made first (F-225, tr-r23 ia-seen-09 s1 row 20: Demonic Tutor with Simian Spirit Guide, and Steam
    Vents went down after it; gf-seen-11 s1 row 30: a Treasure for Borne Upon a Wind with two fetch lands in hand)."""
    from . import payment, resources
    name = str(c.get("name"))
    drops = [x for x in lands(ctx) if not enters_tapped(ctx, str(x.get("name"))) and not _idle(ctx, str(x.get("name")))]
    text = " ".join(_rules(ctx, name))
    if not drops or c.get("action") != "cast" and name not in (ctx.view.me.commanders or []) or HAND_LAND.search(text) or (k := resources.parse(cost := _price(ctx, name))).total == 0 or "{X}" in cost.upper():
        return None
    card, pool = _card(ctx, name), payment.spell_pool(ctx, _card(ctx, name))

    def lasting(have: list) -> bool:
        """Paid with nothing that is gone afterwards."""
        return resources.pay(k, [s for s in payment.legal_sources(ctx, card, have) if not s.sac and s.name != name], pool) is not None

    def here() -> list:
        """Our sources; a fetch land counts as the land it finds."""
        found = [f for p in ctx.view.me.battlefield if p.is_land and not p.tapped and (f := resources.fetch_source(ctx, p)) is not None]
        return resources.read(ctx) + [replace(f, sac=False) for f in found]
    if resources.pay(k, [s for s in payment.legal_sources(ctx, card, resources.read(ctx, hand=True)) if s.name != name], pool) is None or lasting(here()):
        return None
    rated = {str(choice_key(x)): max((r.score for r in recs if str(r.action.get("choice")) == str(choice_key(x))), default=0) for x in drops}
    fits = []
    for x in drops:
        n = str(x.get("name"))
        with _played(ctx, n):
            have = here()
        if lasting(have) and rated[str(choice_key(x))] >= 0:
            fits.append(x)
    from .model import land_cost_rank

    def rank(x: dict) -> tuple:
        """An answer stays in the hand; then as the planners rate them, then the land that is missed least."""
        n = str(x.get("name"))
        return not any(ANSWER_LAND.search(r) for r in _rules(ctx, n)), rated[str(choice_key(x))], -land_cost_rank(n, ctx.catalogue), n
    best = max(fits, key=rank, default=None)
    return (best, f"{best.get('name')} goes down before {name}: it pays in place of what is gone when it pays") if best is not None else None


def land_is_open(recs: list, c: dict, level: int) -> Any:
    """The planner that chose this land has no win in sight for it and leaves the choice open (feature ``land_open``): the two turns laid out decide."""
    key = str(choice_key(c))
    return next((r.features["land_open"] for r in recs if (r.features or {}).get("land_open") and str(r.action.get("choice")) == key and r.score > 0
                 and int(r.features.get("csi_level") or 0) == level), "")


def better(player: Any, ctx: Any, c: dict, level: int, recs: list, held: str = "") -> tuple[list[dict], list[dict], str]:
    """(what waits, what goes first, why): nothing where the action chosen comes at its time. ``held``: the best play of this moment that
    waits until after combat already."""
    v = ctx.view
    if c.get("action") == "land" and level >= EXECUTION and (twin := untapped_twin(player, ctx, str(c.get("name")))) is not None \
            and (not enters_tapped(ctx, str(c.get("name"))) or uses(ctx, str(twin.get("name")))):      # a tapped one goes down when no mana has a use (F-112)
        return [c], [twin], f"{twin.get('name')} makes the same colours and is untapped at no cost"
    name = str(c.get("name"))
    if level >= EXECUTION and v.my_turn and v.is_main_phase and not v.stack and _costs(ctx, c) and (found := _shield_open(player, ctx, c, recs)) is not None:
        return [c], [found[0]], f"the land goes down before {name}: {found[1]} can then be paid as well"
    if level < PROGRESS or not v.my_turn or not v.is_main_phase or v.stack:
        return [], [], ""
    if c.get("action") == "land":
        if (other := answer_kept(player, ctx, name)) is not None:
            return [c], [other], f"{name} stays in hand as an answer: {other.get('name')} pays for the same"
        who = combat_draws(ctx)
        drops = lands(ctx)
        if who and len({str(x.get("name")) for x in drops}) > 1 and not any(uses(ctx, str(x.get("name"))) for x in drops):
            return drops, [], f"the land waits for what {who} draws: nothing to cast with it before combat"
        if level == GENERAL or land_is_open(recs, c, level):
            from . import land_choice
            best, why = land_choice.drop(player, ctx, name, [str(x.get("name")) for x in drops])
            return ([], [next(x for x in drops if x.get("name") == best)], why) if best else ([], [], "")
        if _idle(ctx, name):
            late = [x for x in drops if enters_tapped(ctx, str(x.get("name")))]
            if late and not enters_tapped(ctx, name) and not uses(ctx, name):
                return [], late[:1], f"{late[0].get('name')} enters tapped: it goes down on the turn that has no use for the mana of {name}"
        return [], [], ""
    if not _costs(ctx, c):
        return [], [], ""
    if (early := land_for_once(ctx, c, recs)) is not None:
        return [], [early[0]], early[1]
    if (kept := spend.before_the_wheel(ctx, c, recs)) is not None:
        return [], [kept], f"{kept.get('name')} first: {name} takes the hand away"
    liked = {str(r.action.get("choice")) for r in recs if r.score > 0}
    free = _free_draw(ctx, liked - {str(r.action.get("choice")) for r in recs if r.score < 0 and r.specialist in ("csi", "staple", "card_adviser")})
    if free is not None and free is not c:
        return [], [free], f"{free.get('name')} draws for no mana: before the mana is spent"
    who = combat_draws(ctx)
    text = " ".join(_rules(ctx, name))
    adds = makes(ctx, name)
    quiet = bool({"Creature", "Artifact", "Enchantment", "Planeswalker"} & _types(ctx, name)) and any(QUIET.search(r) for r in _rules(ctx, name))
    # in goldfish a search the plan counts is made at once, as it always was (tr-r09 3416: Intuition); against opponents it is chosen better
    # with the cards of the attack in hand, and its mana answers in combat (tr-r20 ia-fresh-06 s3 row 144: Demonic Tutor)
    seeks = player.goldfish and level <= PROGRESS and bool({"Instant", "Sorcery"} & _types(ctx, name)) and re.search(r"search your library", text, re.I) is not None
    from . import resources
    if who and not seeks and not resources.floating(ctx) and adds < float(_card(ctx, name).get("mana_value") or 0) + (not adds) and \
            (takes_held(ctx, name, held) or not quiet and not ("Creature" in _types(ctx, name) and re.search(r"\bhaste\b", text, re.I))):
        # (a creature with haste, or one that draws from their spells, is for this combat, but not with the mana a better play waits with: tr-r21 ia-seen-01 s2 row 122, Dark Ritual
        # and Ad Nauseam held for Tymna's cards, and Kraum took every source)
        return [c], [], f"the mana waits for what {who} draws after combat"         # (mana that floats already would be gone by then)
    # a rock that would pay for it is a spell as well: where one noncreature spell a turn is allowed (Deafening Silence) nothing follows it (tr-r23
    # ia-fresh-05 s1 row 227: Chrome Mox took Culling the Weak and the turn's one spell for a Grim Monolith that could not be cast)
    left = getattr(getattr(getattr(ctx, "csi", None), "state", None), "noncreature_left", 99)
    two = left >= 2 or "Creature" in _types(ctx, name)
    rock = _rock_first(ctx, c, liked) if two else None
    if rock is not None:
        return [], [rock], f"{rock.get('name')} first: it pays for {name}, which would stay tapped"
    refused = {str(r.action.get("choice")) for r in recs if r.score < 0}
    rock = _pays_for_both(player, ctx, c, liked - refused) if two else None
    if rock is not None:
        return [], [rock], f"{rock.get('name')} first: its own mana pays for it, and {name} is cast as well"
    burst = _burst_first(player, ctx, c, liked - refused) if two else None
    if burst is not None:
        return [], [burst], f"{burst.get('name')} first: it makes more than it costs, and {name} is cast as well"
    if adds and not player.goldfish and (burst := _spends_a_burst(ctx, name)) and not any(
            x is not c and x.get("action") in ("cast", "commander") and str(choice_key(x)) in liked for x in ctx.choices or []):
        return [c], [], f"{burst} would pay for {name} alone and stay tapped: next turn it pays for more"
    if adds:
        return [], [], ""                       # what makes mana takes little from the plays after it
    drops = lands(ctx)
    if level == GENERAL and (found := _ritual_for_engine(player, ctx, c, liked)) is not None:
        return [], [found[0]], f"{found[0].get('name')} pays for {found[1]}, which draws again and again: before {name}, which takes its mana"
    if level == GENERAL and (engine := _engine(player, ctx, c, liked)) is not None:
        return [], [engine], f"{engine.get('name')} draws from this turn on: before {name}, which takes its mana"
    if {"Instant", "Sorcery"} & _types(ctx, name) and re.search(r"\b(?:destroy|exile|return) target\b", text, re.I):
        return [], [], ""                       # an answer has its own moment: this is the order of our development
    if level == GENERAL and drops and not HAND_LAND.search(text) and not DRAWS.search(text) and not FINDS.search(text):
        rated = {k: max((r.score for r in recs if str(r.action.get("choice")) == k), default=0) for k in (str(choice_key(x)) for x in drops)}
        first = max(drops, key=lambda x: rated[str(choice_key(x))])
        if rated[str(choice_key(first))] > 0:
            from . import land_choice                   # which land is a question of its own (tr-r24 gf-seen-01 s0 row 60: Otawara, with Ancient Tomb in hand)
            best = land_choice.drop(player, ctx, str(first.get("name")), [str(x.get("name")) for x in drops])[0]
            return [], [next((x for x in drops if x.get("name") == best), first)], f"the land goes down before {name}"
    return [], [], ""


def _finds_some(spec: Any, ctx: Any, name: str, types: bool = True) -> bool:
    """Not where it looks for one kind of creature that our deck does not hold (Demonic Counsel for a Demon), unless four card types in our
    graveyard let it take any card (F-075, tr-r22 ia-seen-05 RogSi row 99: ninety prompts, nothing found); without ``types`` those are not asked."""
    text = " ".join(_rules(ctx, name))
    m = re.search(r"[Ss]earch your library for an? ([A-Z][a-z]+) card\b", text)
    if m is None:
        return True
    yard = {t for g in ctx.view.me.graveyard or [] if isinstance(g, dict) for t in _types(ctx, str(g.get("name")))}
    if types and re.search(r"delirium", text, re.I) and len(yard) >= 4:
        return True
    gone = {h.name for h in ctx.view.hand} | {p.name for p in ctx.view.me.battlefield} | {str(g.get("name")) for g in ctx.view.me.graveyard or [] if isinstance(g, dict)}
    return any(m.group(1) in [*(_card(ctx, n).get("subtypes") or []), *_types(ctx, n)] for n in set(spec.deck_cards)
               if n not in gone or "Basic" in (_card(ctx, n).get("supertypes") or []))


def over_hand(spec: Any, ctx: Any) -> list:
    """A cheap tutor rather than nothing when more than seven cards are held and one would be discarded this turn (F-224, tr-r21 ia-seen-11 s3 rows
    49-52: Enlightened Tutor discarded with its {W} unused). No better than any other play: it only beats the pass."""
    v = ctx.view
    if spec.p("csi_goldfish", 0) or not v.my_turn or not v.is_main_phase or v.stack or len(v.hand) <= 7 or lands(ctx):
        return []
    # (the last word on what waits for a better moment stays with the vetoes)
    out = [c for c in ctx.choices or [] if c.get("action") == "cast" and {"Instant", "Sorcery"} & _types(ctx, n := str(c.get("name")))
           and float(_card(ctx, n).get("mana_value") or 0) <= 2 and not any(re.search(r"additional cost|lose \d+ life|sacrifice|discard", r, re.I) for r in _rules(ctx, n))
           and any(re.search(r"search your library for (?:a|an) [\w ,]*\bcard\b", r, re.I) for r in _rules(ctx, n)) and _finds_some(spec, ctx, n)]
    return [spec.rec({"choice": choice_key(c)}, 12.0, f"{c.get('name')} is cast rather than discarded: {len(v.hand)} cards in hand", csi_level=GENERAL) for c in out[:1]]


FEW_LANDS = 3


def end_step_draw(spec: Any, ctx: Any, recs: Iterable = ()) -> list:
    """An instant that draws, with the mana that is idle at the end of the turn before ours, while our lands are few and none is in hand (F-208,
    tr-r21 ia-fresh-08 s0: Borne Upon a Wind stayed in hand from round 3 on with two unused lands, and the hand was discarded to seven).
    An opponent's optional tax on it is no reason to hold it (tax_ways.py); a better use of the mana now, among ``recs``, is."""
    from .skips import _last_turn_before_ours
    v = ctx.view
    if spec.p("csi_goldfish", 0) or v.my_turn or v.stack or str(v.step or "").upper() not in ("END_TURN", "END") or not _last_turn_before_ours(ctx.memory, ctx.req):
        return []
    if any(h.is_land for h in v.hand) or sum(p.is_land for p in v.me.battlefield) > FEW_LANDS:
        return []
    out = [c for c in ctx.choices or [] if c.get("action") == "cast" and _types(ctx, str(c.get("name"))) == {"Instant"}
           and any(re.search(r"(?:^|\. |<br>)draw (?:a card|two cards)", r, re.I) for r in _rules(ctx, str(c.get("name"))))
           and not any(re.search(r"\btarget\b|additional cost|discard|lose \d", r, re.I) for r in _rules(ctx, str(c.get("name"))))]
    casts = {str(choice_key(c)) for c in ctx.choices or [] if c.get("action") in ("cast", "commander")}
    if any(r.score > 0 and (r.features or {}).get("csi_level", GENERAL) < PROGRESS and str((r.action or {}).get("choice")) in casts for r in recs):
        return []                                                   # tr-r21 ia-fresh-02 row 390: Intuition's pile wins with what is in hand
    # level 2: mana held for an answer until here is untapped again before the next opponent's turn
    return [spec.rec({"choice": choice_key(c)}, 20.0, f"{c.get('name')} with the idle mana before our turn: few lands, none in hand", csi_level=2) for c in out[:1]]


__all__ = ["better", "combat_draws", "end_step_draw", "engine_kept", "enters_tapped", "makes", "over_hand", "uses", "with_land"]
