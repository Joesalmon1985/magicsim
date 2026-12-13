"""A structured, seat-visible view of one decision request.

Everything here is derived from DecisionRequest.observation (what this seat's bridge
returned) plus static public card text from the catalogue. No privileged log, no
opponent hand, no other seat's data is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ...catalogue import Catalogue, KEYWORDS, mana_value_of
from ...decisions import DecisionRequest

_CMDR_DMG = re.compile(r"Commander did (\d+) combat damage to player (.+?)\.?$")


def _int(v: Any, default: int = 0) -> int:
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return default


@dataclass
class Perm:
    id: str
    name: str
    controller: str
    tapped: bool = False
    power: int = 0
    toughness: int = 0
    is_creature: bool = False
    is_land: bool = False
    summoning_sick: bool = False
    counters: dict[str, int] = field(default_factory=dict)
    rules: list[str] = field(default_factory=list)
    keywords: set[str] = field(default_factory=set)
    is_token: bool = False
    is_commander: bool = False
    card: dict[str, Any] | None = None
    subtypes: set[str] = field(default_factory=set)
    commander_damage: dict[str, int] = field(default_factory=dict)  # player -> damage this commander dealt

    def has(self, kw: str) -> bool:
        return kw in self.keywords

    @property
    def indestructible_now(self) -> bool:
        """Printed, granted (a rules line) or from an indestructible counter."""
        return "indestructible" in self.keywords or self.counters.get("indestructible", 0) > 0

    @property
    def classes(self) -> set[str]:
        return set((self.card or {}).get("classes", []))

    @property
    def mana_value(self) -> int:
        if self.card:
            return int(self.card.get("mana_value") or 0)
        return 0


@dataclass
class HandCard:
    id: str | None
    name: str
    mana_cost: str | None
    is_land: bool
    power: int | None
    toughness: int | None
    rules: list[str]
    card: dict[str, Any] | None

    @property
    def classes(self) -> set[str]:
        return set((self.card or {}).get("classes", []))

    @property
    def mana_value(self) -> int:
        if self.card:
            return int(self.card.get("mana_value") or 0)
        return mana_value_of(self.mana_cost)


@dataclass
class PlayerView:
    name: str
    life: int
    is_you: bool
    is_active: bool
    hand_size: int
    library_size: int
    commanders: list[str]
    battlefield: list[Perm]
    graveyard: list[dict[str, Any]]
    alive: bool = True

    @property
    def creatures(self) -> list[Perm]:
        return [p for p in self.battlefield if p.is_creature]

    @property
    def lands(self) -> list[Perm]:
        return [p for p in self.battlefield if p.is_land]


@dataclass
class GameView:
    me: PlayerView
    opponents: list[PlayerView]
    hand: list[HandCard]
    untapped_lands: int
    land_drops_used: int
    stack: list[dict[str, Any]]
    combat: list[dict[str, Any]]
    incoming: list[dict[str, Any]]
    turn: int
    step: str
    active_player: str | None
    perms_by_id: dict[str, Perm]

    @property
    def my_turn(self) -> bool:
        return bool(self.me.is_active) or (self.active_player == self.me.name)

    @property
    def is_main_phase(self) -> bool:
        return "MAIN" in (self.step or "")

    @property
    def precombat(self) -> bool:
        return "PRECOMBAT" in (self.step or "") or self.step in ("UPKEEP", "DRAW", "UNTAP", "BEGIN_COMBAT")

    def opponent(self, name: str) -> PlayerView | None:
        for o in self.opponents:
            if o.name == name:
                return o
        return None

    def available_mana(self) -> int:
        """Untapped lands plus untapped non-land mana sources (rocks and untapped, non-sick dorks)."""
        extra = 0
        for p in self.me.battlefield:
            if p.is_land or p.tapped:
                continue
            if "mana_production" in p.classes:
                if p.is_creature and p.summoning_sick:
                    continue
                extra += 2 if p.name == "Sol Ring" else 1
        return self.untapped_lands + extra

    def my_tribes(self) -> list[str]:
        return []


def _keywords(rules: list[str], card: dict[str, Any] | None) -> set[str]:
    kws: set[str] = set()
    for line in rules or []:
        low = line.lower().strip()
        for k in KEYWORDS:
            if low == k or low.startswith(k + " ") or low.startswith(k + " (") or low.startswith(k + ",") \
                    or (", " + k) in low and len(low) < 60:
                kws.add(k)
        if "can't be blocked" in low and not low.startswith("target") and "except" not in low:
            kws.add("can't be blocked")
        if low.startswith("{this} can't block") or low == "can't block":
            kws.add("can't block")
        if "protection from" in low:
            kws.add("protection")
    if card:
        for k in card.get("keywords", []):
            if k in ("flying", "reach", "trample", "first strike", "double strike", "deathtouch", "lifelink",
                     "vigilance", "menace", "haste", "defender", "indestructible", "hexproof", "decayed"):
                # printed keywords; observed rules lines already include granted ones
                if any(k in (r or "").lower() for r in rules) or not rules:
                    kws.add(k)
    return kws


def _subtypes(name: str, card: dict[str, Any] | None) -> set[str]:
    if card:
        return set(card.get("subtypes", []))
    m = re.match(r"^(.*?)\s+Token$", name or "")
    if m:  # "Zombie Token", "Elf Warrior Token", "Dinosaur Token"
        return set(m.group(1).split())
    return set()


def build_perm(raw: dict[str, Any], controller: str, catalogue: Catalogue, commanders: list[str]) -> Perm:
    name = raw.get("name", "?")
    card = catalogue.get(name)
    rules = [r for r in (raw.get("rules") or []) if isinstance(r, str)]
    is_land = bool(raw.get("is_land")) or (card is not None and "Land" in card.get("types", []) and raw.get("power") is None)
    has_pt = raw.get("power") is not None and raw.get("toughness") is not None
    is_creature = has_pt and not is_land or (card is not None and "Creature" in card.get("types", []) and has_pt)
    p = Perm(
        id=str(raw.get("id")),
        name=name,
        controller=controller,
        tapped=bool(raw.get("tapped")),
        power=_int(raw.get("power")),
        toughness=_int(raw.get("toughness")),
        is_creature=bool(is_creature),
        is_land=bool(is_land and not is_creature),
        summoning_sick=bool(raw.get("summoning_sick")),
        counters={str(k): _int(v) for k, v in (raw.get("counters") or {}).items()},
        rules=rules,
        is_token=name.endswith(" Token") or card is None and "Token" in name,
        is_commander=name in commanders or any(r.startswith("Commander ") and "time played" in r for r in rules),
        card=card,
        subtypes=_subtypes(name, card),
    )
    p.keywords = _keywords(rules, card)
    for r in rules:
        m = _CMDR_DMG.search(r)
        if m:
            p.commander_damage[m.group(2)] = _int(m.group(1))
    return p


def build_view(req: DecisionRequest, catalogue: Catalogue) -> GameView:
    obs = req.observation or {}
    me = None
    opponents: list[PlayerView] = []
    perms: dict[str, Perm] = {}
    hand: list[HandCard] = []
    for pl in obs.get("board") or []:
        if not isinstance(pl, dict):
            continue
        name = pl.get("name", "?")
        commanders = list(pl.get("commanders") or [])
        bf = [build_perm(r, name, catalogue, commanders) for r in (pl.get("battlefield") or []) if isinstance(r, dict)]
        for p in bf:
            perms[p.id] = p
        life = _int(pl.get("life"), 40)
        pv = PlayerView(name=name, life=life, is_you=bool(pl.get("is_you")), is_active=bool(pl.get("is_active")),
                        hand_size=_int(pl.get("hand_size")), library_size=_int(pl.get("library_size")),
                        commanders=commanders, battlefield=bf, graveyard=list(pl.get("graveyard") or []),
                        alive=life > 0 and not pl.get("has_lost") and not pl.get("lost"))
        if pv.is_you:
            me = pv
            for c in pl.get("hand") or []:
                if isinstance(c, dict):
                    hand.append(HandCard(id=c.get("id"), name=c.get("name", "?"), mana_cost=c.get("mana_cost"),
                                         is_land=bool(c.get("is_land")), power=_maybe(c.get("power")),
                                         toughness=_maybe(c.get("toughness")), rules=list(c.get("rules") or []),
                                         card=catalogue.get(c.get("name"))))
        else:
            opponents.append(pv)
    if me is None:
        me = PlayerView(name=req.player_name, life=40, is_you=True, is_active=False, hand_size=0, library_size=0,
                        commanders=[], battlefield=[], graveyard=[])
    if not hand:
        for c in obs.get("your_hand") or []:
            if isinstance(c, dict):
                hand.append(HandCard(id=c.get("id"), name=c.get("name", "?"), mana_cost=c.get("mana_cost"),
                                     is_land=bool(c.get("is_land")), power=_maybe(c.get("power")),
                                     toughness=_maybe(c.get("toughness")), rules=list(c.get("rules") or []),
                                     card=catalogue.get(c.get("name"))))
    return GameView(
        me=me,
        opponents=[o for o in opponents if o.alive],
        hand=hand,
        untapped_lands=_int(obs.get("untapped_lands")),
        land_drops_used=_int(obs.get("land_drops_used")),
        stack=list(obs.get("stack") or []),
        combat=list(obs.get("combat") or []),
        incoming=list(obs.get("incoming_attackers") or []),
        turn=req.turn or 0,
        step=req.step or "",
        active_player=req.active_player,
        perms_by_id=perms,
    )


def _maybe(v: Any) -> int | None:
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return None
