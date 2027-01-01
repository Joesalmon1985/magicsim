"""The engine's questions as types. This is the only code that reads engine text; everybody else asks ``Topic``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any


class Ask(Enum):
    """The form of the answer."""
    PRIORITY = "priority"
    ATTACKERS = "attackers"
    BLOCKERS = "blockers"
    ONE_OF = "one of"                          # pick an option by id or index
    YES_NO = "yes or no"
    AMOUNT = "amount"
    AMOUNTS = "amounts"
    PILE = "pile"


class Topic(Enum):
    """What the question is about, as far as its text tells."""
    DRAWN_GAME = "drawn game"                                      # the engine sees the same thing resolve for ever
    MULLIGAN = "mulligan"
    STARTING_PLAYER = "starting player"
    X = "x"
    MODE = "mode"
    ABILITY = "ability"
    OTHER_COST = "other cost"
    COLOUR = "colour"
    MANA_TYPE = "mana type"
    CARD_NAME = "card name"
    CREATURE_TYPE = "creature type"
    CARD_TYPE = "card type"
    SACRIFICE = "sacrifice"
    DISCARD = "discard"
    HAND_LIMIT = "hand limit"                  # down to seven at the end of the turn
    EXILE_COST = "exile cost"
    TAP_COST = "tap cost"
    TARGET = "target"
    FIND = "find"                              # a card from the library
    TO_BOTTOM = "to bottom"
    COMMAND_ZONE = "command zone"
    BACK_TO_HAND = "back to hand"              # our commander returns to our hand: there it costs no more than printed
    PAY_TO_ENTER = "pay to enter"
    COUNTER_OR_HASTE = "counter or haste"
    ENTER_CHOICE = "enter choice"              # imprint, discard a land
    PHYREXIAN = "phyrexian"
    PAY_TAX = "pay tax"
    KEEP_FOR_LIFE = "keep for life"            # a card we drew stays in our hand for life, or goes back on top
    PAY_UPKEEP = "pay upkeep"
    TRIGGER_ORDER = "trigger order"
    EFFECT_ORDER = "effect order"
    CONFIRM_TARGET = "confirm target"
    CAST_IT = "cast it"
    ADDED_COST = "added cost"                  # one we may pay on top: bargain, kicker, a gift
    WHICH_TO_UNTAP = "which to untap"          # Turnabout: artifacts, creatures or lands
    TAP_OR_UNTAP = "tap or untap"
    LOOK_AGAIN = "look again"                  # life for other cards from the top of the library
    TO_TOP = "to top"                          # the order of cards put back on top, the topmost last
    AGAIN = "again"                            # one card more, for its mana value in life
    TAKE_IT = "take it"                        # a named card on the way through the library
    OPENING = "opening"                        # a card that may begin on the battlefield
    MAY = "may"
    OTHER = "other"


@dataclass(frozen=True)
class Option:
    key: str                                   # what is sent to choose it
    name: str
    text: str = ""
    action: str = ""                           # at priority: cast, activate, land
    whose: str = ""                            # the controller shown for permanents ("" ours)
    you: bool = False
    is_player: bool = False
    abilities: tuple[str, ...] = ()            # at priority: the rules text of each that can be used, of a card in hand too

    def ability(self, cost: str, said: str = "") -> str:
        """The words that tell the ability with this cost ("{3}", "+1") from the others, as the engine prints them. ``said``: all its
        words, for two abilities with one cost; the engine cuts those it lists short."""
        found = [a for a in self.abilities if _symbols(re.split(r":|\(", a)[0]) == _symbols(cost)]      # "Transmute {1}{U}{U} ({1}{U}{U}, ..."
        alike = [a for a in found if said and said.split(":")[-1].strip().startswith(a.split(":")[-1].strip().removesuffix("..."))]
        if said and not alike and found:                                          # never another one that costs as much mana
            alike = [a for a in found if a.split(":")[0].strip() == said.split(":")[0].strip()] or [said]
        pieces = _HOLE.split((alike or found or [""])[0])                          # its own name stands in the words, and the engine may write it another way
        return next((x for x in pieces if x.strip() and sum(x in a for a in self.abilities) == 1), pieces[0])


@dataclass(frozen=True)
class Prompt:
    ask: Ask
    topic: Topic
    options: tuple[Option, ...] = ()
    may_decline: bool = False
    low: int = 0
    high: int = 0
    items: int = 0
    total_low: int = 0
    names: frozenset[str] = frozenset()        # card names the question mentions
    cost: str = ""                             # "{3}{U}{U}": what a tax or upkeep asks for
    life: int = 0                              # what "yes" costs us in life
    price: bool = False                        # "yes" costs something: life, mana, a card or a permanent
    seen: tuple[str, ...] = ()                 # cards we look at while we are asked
    chosen: int = 0                            # of a repeated choice, how many are made already
    text: str = ""                             # for people

    def option(self, *keys: str) -> Option | None:
        return next((o for o in self.options if o.key in keys), None)

    def named(self, name: str) -> Option | None:
        return next((o for o in self.options if o.name == name), None)


_HOLE = re.compile(r"\{this\}|\{source\}|\.\.\.$")


def _symbols(cost: str) -> list[str]:
    """The mana and loyalty part of an ability's cost."""
    return sorted(re.findall(r"\{(?!(?:[TQ]|this|source)\})[^}]+\}|^[+\-\u2212][0-9X]+|^0$", cost.strip().replace("\u2212", "-")))


_PRICE = re.compile(r"(?<!, then )\b(pay|lose \S+ life|sacrifice|discard|exile .+ from your)\b", re.I)
_TAGS = re.compile(r"<[^>]+>|\s*\[[0-9a-f]{3}\]")
# the first pattern that matches gives the topic; the order matters where one text holds two
_TOPICS: tuple[tuple[str, Topic], ...] = (
    (r"mulligan", Topic.MULLIGAN),
    (r"infinite looping", Topic.DRAWN_GAME),
    (r"starting player", Topic.STARTING_PLAYER),
    (r"value for \{?X", Topic.X),
    (r"^Choose mode", Topic.MODE),
    (r"spell or ability to play|^Choose ability|^Choose which mana to produce", Topic.ABILITY),
    (r"alternative cost", Topic.OTHER_COST),
    (r"color of mana|mana color|^Select a color|^Choose (a )?color", Topic.COLOUR),
    (r"type of mana", Topic.MANA_TYPE),
    (r"^Choose a card name", Topic.CARD_NAME),
    (r"^Choose a creature type", Topic.CREATURE_TYPE),
    (r"^Choose a card type", Topic.CARD_TYPE),
    (r"^Choose card type to tap or untap", Topic.WHICH_TO_UNTAP),
    (r"^Tap or untap\?", Topic.TAP_OR_UNTAP),
    (r"^bargain|^Pay (\d+ times? )?(multi)?kicker|^Promise an opponent", Topic.ADDED_COST),
    (r"command zone instead of your hand", Topic.BACK_TO_HAND),
    (r"command zone", Topic.COMMAND_ZONE),
    (r"on the bottom of your library", Topic.TO_BOTTOM),
    (r"ORDER to put on the top of your library", Topic.TO_TOP),
    (r"^Pay \d+ life and look at the next", Topic.LOOK_AGAIN),
    (r"\(to sacrifice\)|to sacrifice", Topic.SACRIFICE),
    (r"^Pay \d+ life for .+\(otherwise .* on top of your library", Topic.KEEP_FOR_LIFE),
    (r"pay \d+ life\? \(otherwise|(?:goes to|is put into) graveyard\)", Topic.PAY_TO_ENTER),   # "Discard land? (Otherwise Mox Diamond goes ...", "Sacrifice a Swamp? (otherwise ..."
    (r"to discard|^Discard ", Topic.DISCARD),
    (r"to exile", Topic.EXILE_COST),
    (r"triggered ability \(goes to the stack", Topic.TRIGGER_ORDER),
    (r"replacement effect", Topic.EFFECT_ORDER),
    (r"1 of 1 target|this \d+ of \d+ target|^This target was already selected", Topic.CONFIRM_TARGET),
    (r"^Pay \d+ life instead of ", Topic.PHYREXIAN),
    (r"\+1/\+1 counter on it or with haste\?$", Topic.COUNTER_OR_HASTE),
    (r"enters, you may|onto the battlefield with a luck counter", Topic.ENTER_CHOICE),
    (r"^Pay (\{[^}]+\})+ to untap|to untap ", Topic.PAY_UPKEEP),
    (r"^Pay (\{[^}]+\})+", Topic.PAY_TAX),
    (r"^Reveal the top card of your library and put that card into your hand\?", Topic.AGAIN),
    (r"^Put .+ into your hand\?$", Topic.TAKE_IT),
    (r"^Put Gemstone Caverns onto the battlefield\?", Topic.OPENING),
    (r"without paying its mana cost|^Cast ", Topic.CAST_IT),
    (r"untapped creature|^Select (an? )?untapped .+ you control", Topic.TAP_COST),
)


def parse(req: Any) -> Prompt:
    """A DecisionRequest as a Prompt."""
    legal, text = req.legal, _TAGS.sub("", req.message or "").strip()
    ask = _ask(req)
    options = tuple(_option(c) for c in legal.choices)
    topic = Topic.OTHER
    if ask not in (Ask.PRIORITY, Ask.ATTACKERS, Ask.BLOCKERS):
        topic = next((t for pattern, t in _TOPICS if re.search(pattern, text, re.I)), Topic.OTHER)
        if topic is Topic.OTHER and ask is Ask.ONE_OF and legal.choices:
            topic = Topic.FIND if _all_cards(legal.choices) and re.search(r"\bcard\b", text) else Topic.TARGET
        elif topic is Topic.OTHER and ask is Ask.YES_NO:
            topic = Topic.MAY
        elif topic is Topic.DISCARD and req.step == "CLEANUP" and not req.observation.get("stack"):
            topic = Topic.HAND_LIMIT
    taken = re.findall(r"^Put (.+) into your hand\?$", text)
    played = re.findall(r"^Choose spell or ability to play: (.+)$", text)
    names = frozenset(taken) | frozenset(played) | frozenset(re.findall(r"(?:source|Discarded card): ([^()]+)\)", text)) | frozenset(m.strip() for m in re.findall(r"^Choose mode[^:]*: (.+)$|^Pay \d+ life for ([^?]+)\?", text) for m in m if m.strip())
    chosen = re.search(r"selected (\d+)", text)
    cost = re.search(r"^Pay ((?:\{[^}]+\})+)", text)
    life = re.search(r"\b(?:pay|lose) (\d+) life\b", text, re.I)
    return Prompt(ask, topic, options, may_decline=legal.can_pass, low=int(legal.min or 0), high=int(legal.max or 0),
                  items=len(legal.items), total_low=int(legal.total_min or 0), names=names,
                  life=int(life.group(1)) if life else 0, price=ask is Ask.YES_NO and bool(_PRICE.search(text)),
                  seen=tuple(str(c.get("name")) for c in req.observation.get("looked_at") or []),
                  cost=cost.group(1) if cost else "", chosen=int(chosen.group(1)) if chosen else 0, text=text)


def _all_cards(choices: list[dict]) -> bool:
    return all(c.get("target_type") == "card" for c in choices)


def _ask(req: Any) -> Ask:
    legal = req.legal
    if legal.combat_phase == "declare_attackers" or "Select attackers" in req.message:
        return Ask.ATTACKERS
    if legal.combat_phase == "declare_blockers" or "Select blockers" in req.message:
        return Ask.BLOCKERS
    if req.action_type == "GAME_SELECT":
        return Ask.PRIORITY
    return {"boolean": Ask.YES_NO, "amount": Ask.AMOUNT, "multi_amount": Ask.AMOUNTS, "pile": Ask.PILE}.get(
        legal.response_type, Ask.ONE_OF)


def _option(c: dict) -> Option:
    key = c.get("id") if c.get("id") is not None else c.get("index")
    text = str(c.get("description") or c.get("ability_text") or " | ".join(c.get("playable_abilities") or ()))
    action = "cast" if text.startswith(("Cast ", "Flashback ")) else str(c.get("action") or "")      # a commander, an escape: listed as "activate"
    named = c.get("source_card") if c.get("name") == "Ability" else None                # a trigger to be ordered: whose it is
    return Option(str(key), str(named or c.get("name") or c.get("description") or ""), _TAGS.sub("", text), action,
                  str(c.get("controller") or ""), bool(c.get("is_you")), c.get("target_type") == "player",
                  tuple(map(str, c.get("playable_abilities") or ())))
