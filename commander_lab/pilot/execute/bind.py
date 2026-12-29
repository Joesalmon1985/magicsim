"""An Action made for a foreseen position, given the ids of the real one: found cards and new tokens have their own by now."""

from __future__ import annotations

from ..model.move import worth_in_grave
from ..model.state import Action, Convoke, Ref, State, Tap, UNKNOWN, replace

FORESEEN = ("lib:", "token:", "command:")          # a commander the engine does not list yet has no id


def bind(a: Action, state: State, keep: frozenset[str] = frozenset()) -> Action:
    """``keep``: names the plan still needs, not to be exiled where it left open which cards go."""
    used: set[str] = {r.id for r in (*a.payment.exiled, *((a.source,) if a.source else ()))}
    free = sorted((t for t in state.me.graveyard), key=lambda t: (t.card.name in keep, worth_in_grave(t.card), t.id))

    def real(r: Ref) -> Ref:
        if not r.id.startswith(FORESEEN):
            return r
        for zone in (state.hand, state.me.battlefield, state.me.graveyard, state.me.command, state.me.exile):
            for t in zone:
                if t.card.name == r.name and t.id not in used and not (t.token and t.tapped):
                    used.add(t.id)
                    return t.ref
        return r                                                    # still in the library: it will be looked for by name

    seen: dict[Ref, Ref] = {}

    def _same(r: Ref) -> Ref:
        """One thing may be named twice in a play: tapped and sacrificed, or discarded and what the trigger speaks of."""
        if r not in seen:
            seen[r] = real(r)
        return seen[r]

    def refs(rs: tuple[Ref, ...]) -> tuple[Ref, ...]:
        """Named twice in one list it is two of a name."""
        out: list[Ref] = []
        for r in rs:
            out.append(real(r) if _same(r) in out else _same(r))
        return tuple(out)

    def exiled(r: Ref) -> Ref:
        """A card the plan could not name, or one that was given up earlier: the least worth of what lies there."""
        r = real(r) if _same(r) in gone else _same(r)
        gone.add(r)
        if state.zone_of(r.id) in ("graveyard", "hand"):
            return r
        t = next((t for t in free if t.id not in used), None)
        if t is None:
            return r
        used.add(t.id)
        return t.ref

    gone: set[Ref] = set()

    def step(s: object) -> object:
        if isinstance(s, Tap):
            return replace(s, source=_same(s.source), feeds=tuple(map(step, s.feeds)), partner=_same(s.partner) if s.partner else None)
        return replace(s, source=_same(s.source)) if isinstance(s, Convoke) else s

    p = a.payment
    steps = tuple(map(step, p.steps))
    payment = replace(p, steps=steps, sacrificed=tuple(map(_same, p.sacrificed)), discarded=refs(p.discarded), exiled=tuple(map(exiled, p.exiled)),
                      returned=refs(p.returned), tapped=tuple(map(_same, p.tapped)))
    return replace(a, source=_same(a.source) if a.source else None, targets=refs(a.targets), payment=payment,
                   picks=tuple(replace(k, refs=k.refs if k.what == "search" else refs(k.refs)) for k in a.picks))


__all__ = ["bind"]
