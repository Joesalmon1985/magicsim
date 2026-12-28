"""A recorded prompt read as a position: what one seat saw and what it was offered. Everything is taken from the rules text
in the record, so the laws hold for cards nobody listed. What the text does not settle is marked as uncertain, and a law that
would need it then says nothing."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from typing import Any

COLOURS = "WUBRG"
NAMES = {"WHITE": "W", "BLUE": "U", "BLACK": "B", "RED": "R", "GREEN": "G", "COLORLESS": "C"}
SYMBOL = re.compile(r"\{([^}]+)\}")
MAKES = re.compile(r"\badds?\b(.*)", re.I | re.S)
NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@dataclass(frozen=True)
class Ability:
    """One mana ability of a card in play or in hand."""
    index: int
    cost: str
    options: tuple[str, ...]                     # what it may make: "U", "CC", "BBB"
    sure: bool = True                            # the text and the board settle what it makes
    taps: bool = True
    once: bool = False                           # the card is gone afterwards
    life: int = 0
    mana: str = ""                               # mana it costs itself
    creature: bool = False                       # taps or gives up a creature as well


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    abilities: tuple[Ability, ...]
    zone: str = "battlefield"
    creature: bool = False

    @property
    def lasting(self) -> bool:
        return any(not a.once for a in self.abilities)


@dataclass
class Position:
    row: dict[str, Any]
    seat: dict[str, Any] = field(default_factory=dict)      # commanders' colours, deck list, goldfish or not

    # ---- the record ----------------------------------------------------------------------------------------------
    @property
    def observation(self) -> dict[str, Any]:
        return self.row["observation"]

    @cached_property
    def me(self) -> dict[str, Any]:
        return next(p for p in self.observation["board"] if p.get("is_you"))

    @cached_property
    def others(self) -> list[dict[str, Any]]:
        return [p for p in self.observation["board"] if not p.get("is_you")]

    @property
    def offers(self) -> list[dict[str, Any]]:
        return self.row["legal"].get("choices") or []

    @property
    def message(self) -> str:
        return re.sub(r"<[^>]*>", "", self.row["message"])

    @property
    def priority(self) -> bool:
        return self.row["decision_type"] == "GAME_SELECT" and "attack" not in self.message and "block" not in self.message

    @property
    def my_turn(self) -> bool:
        return self.row["active_player"] == self.me["name"]

    @property
    def main(self) -> bool:
        return self.my_turn and self.row["step"] in ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN") and not self.stack

    @property
    def stack(self) -> list[dict[str, Any]]:
        """Top first."""
        return [s for s in self.observation.get("stack") or [] if isinstance(s, dict)]

    @property
    def field(self) -> list[dict[str, Any]]:
        return self.me.get("battlefield") or []

    @property
    def hand(self) -> list[dict[str, Any]]:
        return self.me.get("hand") or []

    def offer(self, choice: str) -> dict[str, Any] | None:
        return next((c for c in self.offers if str(c.get("id")) == choice), None) or \
            next((c for c in self.offers if str(c.get("index")) == choice), None)

    def card(self, id: str) -> dict[str, Any] | None:
        """One of ours, wherever it lies."""
        return next((c for z in ("battlefield", "hand", "graveyard", "exile") for c in self.me.get(z) or [] if c["id"] == id), None)

    def owner(self, id: str) -> str | None:
        """On whose battlefield it stands."""
        return next((p["name"] for p in self.observation["board"] for c in p.get("battlefield") or [] if c["id"] == id), None)

    def statics(self, who: str = "") -> list[tuple[str, str]]:
        """(controller, text) of what is in play."""
        return [(p["name"], t) for p in self.observation["board"] if who != "others" or not p.get("is_you")
                for c in p.get("battlefield") or [] for t in c.get("rules") or []]

    @cached_property
    def taxed(self) -> bool:
        """Something in play changes what a spell costs."""
        return any(re.search(r"costs? .{0,40}(more|less) to cast|costs? \{\d+\} more", t) for _, t in self.statics())

    # ---- mana ----------------------------------------------------------------------------------------------------
    @cached_property
    def pool(self) -> Counter:
        return Counter({k: int(v) for k, v in (self.me.get("mana_pool") or {}).items() if k in "WUBRGC" and int(v)})

    @cached_property
    def doubling(self) -> str:
        """The text of ours that adds mana to what a permanent makes, if there is one."""
        return next((t for c in self.field for t in c.get("rules") or [] if re.match(r"(Whenever|If) you tap a (nonland )?permanent for mana", t)), "")

    @cached_property
    def creature_bonus(self) -> str:
        """What a creature of ours tapped for mana adds, if something says so."""
        found = [m[1] for c in self.field for t in c.get("rules") or [] if (m := re.search(r"Whenever you tap a creature for mana, add an additional \{(\w)\}", t))]
        return "".join(found)

    def _lands_make(self) -> str:
        found = {o for p in self.others for c in p.get("battlefield") or [] if is_land(c)
                 for t in c.get("rules") or [] if ":" in t for o in _plain(t)}
        return "".join(c for c in COLOURS if c in "".join(found)) if "*" not in found else COLOURS

    def _ability(self, i: int, text: str, card: dict[str, Any], zone: str) -> Ability | None:
        cost, colon, effect = text.partition(":")
        made = MAKES.search(effect)
        if not colon or not made or "target" in effect or "Whenever" in cost or '"' in cost:
            return None
        if zone == "hand" and "from your hand" not in cost:
            return None
        if zone == "battlefield" and "from your hand" in cost:
            return None
        words, sure = made[1], True
        if "Spend this mana only" in effect:
            sure = False
        many = next((n for w, n in NUMBER.items() if re.search(rf"\b{w} mana", words)), 1)
        if "luck counter" in effect:
            options = tuple(COLOURS) if (card.get("counters") or {}).get("luck") else ("C",)
        elif "commander's color identity" in words:
            colours = self.seat.get("identity") or ""
            options, sure = tuple(colours or COLOURS), sure and bool(colours)
        elif "an opponent controls could produce" in words:
            options = tuple(self._lands_make())
        elif "exiled card" in words or "among legendary" in words or "X mana" in words or "For each color" in effect:
            options, sure = tuple(COLOURS), False
        elif "for each creature you control" in words:
            options = ("G" * sum(is_creature(c) for c in self.field),)
        elif "any color" in words or "any one color" in words:
            options = tuple(c * many for c in COLOURS)
        else:
            fixed = "".join(s for s in SYMBOL.findall(words.split(".")[0]) if s in "WUBRGC")
            options = (fixed,) if fixed else ()
        if "three or more artifacts" in effect and sum(is_artifact(c) for c in self.field) < 3:
            return None
        if self.doubling and zone == "battlefield":
            if "nonland" not in self.doubling or not is_land(card):
                if "{T}" in cost:
                    options = tuple(o + o[-1:] for o in options)
        if self.creature_bonus and zone == "battlefield" and "{T}" in cost and is_creature(card):
            options = tuple(o + self.creature_bonus for o in options)
        options = tuple(o for o in options if o)
        if not options:
            return None
        hurt = re.search(r"deals (\d+) damage to you", effect)
        paid = re.search(r"Pay (\d+) life", cost)
        return Ability(i, cost, options, sure, "{T}" in cost, bool(re.search(r"Sacrifice \{?this|Exile \{this\}", cost)),
                       int(hurt[1]) if hurt else int(paid[1]) if paid else 0, "".join(f"{{{s}}}" for s in SYMBOL.findall(cost) if s not in ("T", "this")),
                       bool(re.search(r"[Tt]ap (an|two) untapped|Sacrifice a", cost)))

    @cached_property
    def sources(self) -> list[Source]:
        """What of ours can make mana now."""
        said = " ".join(t for _, t in self.statics())
        frozen = [fits for word, fits in (("creatures", is_creature), ("artifacts", is_artifact)) if re.search(rf"(?i)activated abilities of [^.]*{word}[^.]* can't be activated", said)]
        out = []
        for zone in ("battlefield", "hand"):
            for c in self.me.get(zone) or []:
                made = [a for i, t in enumerate(x for x in c.get("rules") or [] if ":" in x and MAKES.search(x))
                        if (a := self._ability(i, t, c, zone)) is not None]
                made = [a for a in made if not (a.taps and (c.get("tapped") or c.get("summoning_sick")))]
                if any(fits(c) for fits in frozen):
                    made = []
                if made:
                    out.append(Source(c["id"], c["name"], tuple(made), zone, is_creature(c)))
        return out

    def source(self, id: str) -> Source | None:
        return next((s for s in self.sources if s.id == id), None)

    def payable(self, cost: str, use: list[Source], floating: bool = True, unsure: bool = False, life: int = 99) -> bool:
        """Can ``cost`` be paid with these sources (each once) and what floats? ``unsure`` counts what the text does not settle."""
        need = pips(cost)
        if need is None:
            return False
        options = []
        for s in use:
            made = [o for a in s.abilities if (a.sure or unsure) and not a.mana and (unsure or not a.creature) and a.life < self.me["life"] for o in a.options]
            if made:
                options.append(tuple(sorted(set(made))))
        pool = tuple(sorted(self.pool.elements())) if floating else ()
        return _pay(need, tuple((p,) for p in pool) + tuple(sorted(options, key=len)))

    # ---- payments ------------------------------------------------------------------------------------------------
    def paid(self, plan: str) -> tuple[list[tuple[Source | None, str, str]], Counter]:
        """([(source, its id, rest of the entry)], floating mana) of a payment as it was sent."""
        used, floats = [], Counter()
        for e in filter(None, plan.split(",")):
            if e in NAMES:
                floats[NAMES[e]] += 1
                continue
            id, _, rest = re.sub(r"^convoke:", "", e).partition(":")
            used.append((self.source(id), id, rest))
        return used, floats

    def cost(self, choice: str) -> str | None:
        """What the card in hand costs that this choice casts, if the record says so."""
        c, o = next((c for c in self.hand if c["id"] == choice), None), self.offer(choice)
        if c is None or o is None or o.get("action") != "cast" or not c.get("mana_cost") or "X" in c["mana_cost"] or "*" in c["mana_cost"]:
            return None
        return c["mana_cost"]


def is_land(c: dict[str, Any]) -> bool:
    if c.get("is_land"):
        return True
    return "mana_cost" not in c and types(c["name"]).startswith("L")


def is_creature(c: dict[str, Any]) -> bool:
    return "power" in c or "C" in types(c["name"])


def is_artifact(c: dict[str, Any]) -> bool:
    return "A" in types(c["name"]) or c["name"] in ("Treasure Token", "Food Token", "Clue Token")


_TYPES: dict[str, str] = {}


def types(name: str) -> str:
    """Letters of the card's types: L A C E I S P, from cards.json. Unknown cards have none."""
    if not _TYPES:
        import json
        from pathlib import Path
        _TYPES.update({k: v["types"] for k, v in json.loads((Path(__file__).parent / "cards.json").read_text(encoding="utf-8")).items()})
    return _TYPES.get(name, "")


def pips(cost: str) -> tuple[int, ...] | None:
    """(W, U, B, R, G, C, generic); None for what cannot be said so simply (hybrid, X, phyrexian)."""
    out = dict.fromkeys("WUBRGC", 0)
    generic = 0
    for s in SYMBOL.findall(cost):
        if s.isdigit():
            generic += int(s)
        elif s in out:
            out[s] += 1
        else:
            return None
    return (*out.values(), generic)


def _plain(text: str) -> list[str]:
    made = MAKES.search(text.partition(":")[2])
    if not made:
        return []
    return ["*"] if "any color" in made[1] else [s for s in SYMBOL.findall(made[1]) if s in COLOURS]


@lru_cache(maxsize=200_000)
def _pay(need: tuple[int, ...], sources: tuple[tuple[str, ...], ...]) -> bool:
    if not any(need):
        return True
    if sum(need) > sum(max(map(len, s)) for s in sources):
        return False
    first, rest = sources[0], sources[1:]
    tried = set()
    for made in first:
        left = list(need)
        for sign, n in Counter(made).items():
            k = "WUBRGC".index(sign)
            take = min(left[k], n)
            left[k] -= take
            left[6] -= min(left[6], n - take)
        tried.add(tuple(left))
    return any(_pay(x, rest) for x in sorted(tried)) or _pay(need, rest)
