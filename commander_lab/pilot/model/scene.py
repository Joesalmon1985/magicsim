"""Who asks and with what: what the effect functions are given."""

from __future__ import annotations

from dataclasses import dataclass

from ..cards import vocabulary as v
from ..cards.words_more import MANA_SPENT
from .enter import spent_on
from .rules import Unreadable, amount
from .state import Item, Kind, Pick, Ref, State, Thing


@dataclass(frozen=True)
class Scene:
    """Who asks and with what: the item that resolves."""
    item: Item
    was: frozenset[str] = frozenset()
    aim: Thing | None = None                          # the permanent or card it was aimed at, as it was then

    @property
    def x(self) -> int:
        """X belongs to the object that announced it: this spell, its copy, this ability, or the spell this permanent was."""
        a = self.item.action
        if a is None or self.asks == "":
            return a.x if a is not None else 0
        return a.x_of(self.item.thing.id) if self.item.thing is not None and a.kind is Kind.CAST else 0

    @property
    def me(self) -> Thing | None:
        return self.item.thing

    @property
    def asks(self) -> str:
        """Whose answers these are: a trigger looks for its own, under its card's name."""
        i, played = self.item, self.item.action.source if self.item.action is not None else None
        own = played is None or i.is_spell and played.name == i.card.name or not i.is_spell and i.cause is None and bool(played.id) and played.id in (i.id, i.source)
        return "" if own else i.card.name

    def pick(self, what: str) -> Pick | None:
        return self.item.action.pick(what, self.asks) if self.item.action else None

    @property
    def declined(self) -> bool:
        said = self.pick("may")
        return said is not None and said.word == "no"

    @property
    def gone(self) -> Ref | None:
        """What was sacrificed for it."""
        a = self.item.action
        refs = ((p.refs if (p := self.pick("sacrifice")) else ()) or a.payment.price.sacrificed) if a else ()
        return refs[0] if refs else None


def number(state: State, n: object, scene: Scene) -> int:
    if isinstance(n, v.Value) and n.what == MANA_SPENT:
        if scene.item.action is None:
            raise Unreadable("the mana spent")
        return spent_on(scene.item.action)
    return amount(state, n, me=scene.me, x=scene.x, aim=scene.aim, it=scene.item.cause, gone=scene.gone if isinstance(n, v.Value) else None)


__all__ = ["Scene", "number"]
