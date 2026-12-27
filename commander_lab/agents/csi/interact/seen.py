"""What an opponent has shown: the spells this seat saw on the stack, kept for the length of one game.

A search of the caster's choice leaves a card in the hand that is worth more than an unknown one, until a card it could have found
is cast; a commander cast before costs more the next time. A spell that needed the mana which keeps it from being countered (Delighted
Halfling, Cavern of Souls) stays known as one. Only what the seat itself was shown counts.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .lines import clean
from .open_hand import OpenHand, is_pile
from .resolve import ANY, Search, read_spell

FIRM_MANA = re.compile(r"spend this mana only to cast an? (\w+) spell[^.]*, and that spell can't be countered")
FIRM_BOARD = re.compile(r"(?:^|\| )(?:(\w+) )?spells you control can't be countered\.?(?: \||$)")
ANY_COLOUR = re.compile(r"any (?:one )?(?:color|type)|color identity|could produce|combination of")
MORE_MANA = re.compile(r"\btap(?:ped)?\b[^.|]*\bfor mana, (?:add|its controller adds)")
MANY = 9                         # a source of an unknown amount
PILE_FRESH = 3                   # rounds for the card of a pile, which was chosen to fit what lies in the graveyard
EACH = "each of them searches their library for a card"      # Scheming Symmetry: whoever it names draws that card on their next turn
ON_TOP = re.compile(r"search(?:es)? (?:your|their) library for .*puts? (?:it|that card) on top")
FRESH = 1                        # rounds: later on the card is taken for one that did not fit


def _text(p: Any, catalogue: Any) -> str:
    printed = ((catalogue.get(p.name) if catalogue is not None else None) or {}).get("rules") or ()
    return " | ".join(clean([*printed, *(r for r in getattr(p, "rules", None) or () if r not in printed)])).replace("\u2019", "'")


def _is(name: str, kind: str | None, catalogue: Any) -> bool:
    """The spell is of that kind: a word of its type line; None: any spell."""
    c = (catalogue.get(name) if catalogue is not None else None) or {}
    return kind is None or kind.capitalize() in [*(c.get("types") or []), *(c.get("supertypes") or [])]


def item_key(it: dict[str, Any], turn: Any) -> str:
    return str(it.get("id") or f"{it.get('controller') or it.get('owner')}:{it['name']}:{turn}")


def _makes(p: Any, catalogue: Any, more: bool) -> tuple[frozenset[str], int]:
    """(colours, how much mana) a tapped permanent may have given: more rather than less."""
    out, n = set(), 0
    for add in re.findall(r"\badd ([^|]*)", _text(p, catalogue)):
        signs = re.findall(r"\{([wubrg])\}", add)
        out |= set("wubrg") if ANY_COLOUR.search(add) else set(signs)
        n = max(n, MANY if re.search(r"for each|equal to|amount|\bx\b", add) else 2 if "two" in add else 3 if "three" in add else len(signs) or 1)
    if not n:                               # tapped for something else's ability (Springleaf Drum, Cryptolith Rite)
        return frozenset("wubrg"), 1
    return frozenset(out), n * (2 if more else 1)


def short_of_colour(cost: str, sources: list[tuple[frozenset[str], int]]) -> bool:
    """The coloured part of the cost cannot all come from these sources."""
    pips = [set(s.lower()) & set("wubrg") for s in re.findall(r"\{([^}]+)\}", cost) if set(s.lower()) & set("wubrg") and "/P" not in s]
    units = [c for c, n in sources for _ in range(min(n, len(pips)))]
    owner: dict[int, int] = {}

    def give(i: int, tried: set[int]) -> bool:
        for j, c in enumerate(units):
            if j not in tried and pips[i] & c:
                tried.add(j)
                if j not in owner or give(owner[j], tried):
                    owner[j] = i
                    return True
        return False
    return not all(give(i, set()) for i in range(len(pips)))


@dataclass(frozen=True)
class Shown:
    held: tuple[Search, ...] = ()                                # searches whose card is still in the hand
    casts: dict[str, int] = field(default_factory=dict)          # how often each spell was cast
    known: frozenset[str] = frozenset()                          # cards that everybody saw go to the hand


@dataclass
class Cast:
    turn: int
    owner: str
    name: str
    answered: bool = False
    during: str = ""             # whose turn it was: the engine's number is the same for all four players' turns
    named: tuple[str, ...] = ()  # the players it names
    sizes: dict[str, int] = field(default_factory=dict)      # the cards in each opponent's library as it was cast


class Ledger:
    """The opposing spells of this game in the order they were seen."""

    def __init__(self) -> None:
        self.casts: dict[str, Cast] = {}
        self.stack: frozenset[str] = frozenset()
        self.board: dict[str, tuple[str, bool]] = {}         # every opposing permanent at the last look: whose, and whether tapped
        self.firm: set[str] = set()                          # spells no counter stops, for the mana that paid for them
        self.active = ""
        self.laid: dict[str, int] = {}                       # whose library has a card on top that a search put there, and how many cards it had then
        self.open = OpenHand()                               # the cards that went to a hand in the open
        self.after: dict[str, str] = {}                      # whose turn came after whose, as the game has gone so far
        self.tally: tuple[tuple[int, str], int, Counter] = ((0, ""), 0, Counter())       # (turn, whose turn), opposing casts on it, the stack at the last prompt

    def note(self, view: Any, answered: Any, catalogue: Any = None) -> None:
        """``answered(i, stack)``: whether an answer stands against the spell."""
        stack, here = list(view.stack or []), set()
        self._lay(view, catalogue)
        now = str(getattr(view, "active_player", "") or "")
        if now and now != self.active:
            self.after[self.active], self.active = now, now
        self._paid_firm(view, stack, catalogue)
        for i, it in enumerate(stack):
            who = it.get("controller") or it.get("owner")
            if it.get("ability_text") or not it.get("name") or who in (None, view.me.name):
                continue
            key = item_key(it, view.turn)
            here.add(key)
            c = self.casts.setdefault(key, Cast(int(view.turn or 0), str(who), str(it["name"]), during=str(getattr(view, "active_player", "")),
                                                    named=tuple(str(t.get("name")) for t in it.get("targets") or [] if isinstance(t, dict)),
                                                    sizes={o.name: int(getattr(o, "library_size", None) or 0) for o in getattr(view, "opponents", None) or []}))
            c.answered = bool(answered(i, stack))
        self.stack = frozenset(here)

    def _lay(self, view: Any, catalogue: Any) -> None:
        """A search that has left the stack unanswered has put its card on top of a library, where it stays until that library's size changes."""
        size = {o.name: int(getattr(o, "library_size", None) or 0) for o in getattr(view, "opponents", None) or []}
        self.laid = {who: n for who, n in self.laid.items() if size.get(who) == n}
        now = {item_key(it, view.turn) for it in view.stack or [] if it.get("name") and not it.get("ability_text")}
        for key in self.stack - now:
            c = self.casts.get(key)
            text = " ".join(clean(tuple(str(r) for r in ((catalogue.get(c.name) if catalogue is not None else None) or {}).get("rules") or ()))) if c is not None else ""
            if c is None or c.answered or not ON_TOP.search(text):
                continue
            for who in ([n for n in c.named if not n.endswith(" (you)")] if EACH in text else [c.owner]):
                if who in size and size[who] == c.sizes.get(who, size[who]):
                    self.laid[who] = size[who]

    def count(self, turn: Any, active: Any, stack: list[dict[str, Any]], me: str) -> None:
        """Every prompt, those the pilot is not asked at included: what has come onto the stack since the last one was cast."""
        at, n, last = self.tally
        if at != (now := (int(turn or 0), str(active))):
            at, n, last = now, 0, Counter()
        here = Counter((str(it.get("controller") or it.get("owner")), str(it["name"])) for it in stack if it.get("name") and not it.get("ability_text"))
        # copies are not cast: they come several at once beside the first
        n += sum(1 for (who, name), k in here.items() if who != me and (not last[who, name] or k == last[who, name] + 1))
        self.tally = (at, n, here)

    def _paid_firm(self, view: Any, stack: list[dict[str, Any]], catalogue: Any) -> None:
        """A spell whose colours could not be paid without a source that keeps it from being countered. Read only when it is the caster's one
        new spell since the last look: with two, the source may have paid for the other."""
        for o in getattr(view, "opponents", None) or []:
            new = [it for it in stack if it.get("name") and not it.get("ability_text") and (it.get("controller") or it.get("owner")) == o.name
                   and item_key(it, view.turn) not in self.casts]
            tapped = [p for p in o.battlefield if p.tapped and not self.board.get(str(p.id), ("", False))[1]]
            if len(new) != 1 or not self.board:
                continue
            name, cost = str(new[0]["name"]), str(((catalogue.get(new[0]["name"]) if catalogue is not None else None) or {}).get("mana_cost") or "")
            firm = [p for p in tapped if str(p.id) in self.board and (m := FIRM_MANA.search(_text(p, catalogue))) and _is(name, m.group(1), catalogue)]
            if not firm:
                continue
            here = {str(p.id) for p in o.battlefield}
            more = any(MORE_MANA.search(_text(p, catalogue)) for p in o.battlefield)
            others = [_makes(p, catalogue, more) for p in tapped if p not in firm] + [(frozenset("wubrg"), 3) for i, (who, _t) in self.board.items() if who == o.name and i not in here]
            if short_of_colour(cost, others):
                self.firm.add(item_key(new[0], view.turn))
        self.board = {str(p.id): (o.name, bool(p.tapped)) for o in getattr(view, "opponents", None) or [] for p in o.battlefield}

    def stands(self, view: Any, it: dict[str, Any], catalogue: Any) -> bool:
        """No counter stops the opposing spell, for what paid for it or for what its caster has in play (Hexing Squelcher)."""
        who = it.get("controller") or it.get("owner")
        return item_key(it, view.turn) in self.firm or any((m := FIRM_BOARD.search(_text(p, catalogue))) and _is(it["name"], m.group(1), catalogue)
                                                           for o in view.opponents if o.name == who for p in o.battlefield)

    def cast_now(self, view: Any) -> int:
        """The opposing spells of the turn under way that this seat saw: at least so many were cast. A card that comes back and is cast again
        counts each time (F-135, tr-r22 ia-fresh-08 Blue Farm row 159: Eternal Witness and Snap in a loop, nine copies of Flusterstorm to come)."""
        at, n, _last = self.tally
        return max(n if at == (int(view.turn or 0), str(view.active_player)) else 0, sum(1 for c in self.casts.values() if c.turn == int(view.turn or 0) and c.during == str(view.active_player)))

    def key(self) -> tuple:
        return len(self.casts), self.stack, sum(c.answered for c in self.casts.values()), tuple(sorted((w, *sorted(h.values())) for w, h in self.open.held.items() if h)), tuple(sorted(self.open.told.items()))

    def shown(self, turn: int, catalogue: Any, commanders: dict[str, tuple[str, ...]] | None = None) -> dict[str, Shown]:
        """``commanders``: cast from the command zone, so none of them is the card a search left in the hand. The card of a pile fits with those
        that went to the graveyard, so it is waited for longer."""
        out: dict[str, Shown] = {}
        done = [c for k, c in self.casts.items() if k not in self.stack]
        for who in {c.owner for c in done}:
            mine, held, casts = [c for c in done if c.owner == who], [], {}
            for i, c in enumerate(mine):
                casts[c.name] = casts.get(c.name, 0) + 1
                card = (catalogue.get(c.name) if catalogue is not None else None) or {}
                pile = is_pile(c.name, catalogue)
                if c.answered or turn - c.turn > (PILE_FRESH if pile else FRESH) or pile and self.open.of(who) or not {"Instant", "Sorcery"} & set(card.get("types") or []):
                    continue
                if self.open.told.get(who) and "reveal" in " ".join(clean(tuple(str(r) for r in card.get("rules") or ()))):
                    continue                                # the table saw the card itself
                later = [cast for x in mine[i + 1:] if x.name not in (commanders or {}).get(who, ()) and (cast := catalogue.get(x.name))]
                held += [w for w, free in read_spell(tuple(str(r) for r in card.get("rules") or ()), False).found
                         if not free and not any(w.finds(x) for x in later)]
            out[who] = Shown(tuple(held), casts, self.open.of(who))
        for c in done:                                  # F-351, tr-r23 ia-fresh-16 Sisay row 95: Hashaton's half of it was read as a card still to find
            if c.answered or turn - c.turn > FRESH or EACH not in " ".join(clean(tuple(str(r) for r in ((catalogue.get(c.name) if catalogue is not None else None) or {}).get("rules") or ()))):
                continue
            later = {x.owner for x in done[done.index(c) + 1:] if x.name not in (commanders or {}).get(x.owner, ())}
            for who in (n for n in c.named if n not in later and not n.endswith(" (you)")):
                was = out.get(who) or Shown(known=self.open.of(who))
                out[who] = Shown((*was.held, Search(ANY)), was.casts, was.known)
        return out | {who: Shown(known=self.open.of(who)) for who in dict.fromkeys([*self.open.held, *self.open.told]) if who not in out and self.open.of(who)}
