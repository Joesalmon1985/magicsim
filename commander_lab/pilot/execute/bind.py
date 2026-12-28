"""An Action made for a foreseen position, given the ids of the real one: found cards and new tokens have their own by now."""

from __future__ import annotations

from ..model.state import Action, Convoke, Payment, Pick, Ref, State, Tap, UNKNOWN, replace

FORESEEN = ("lib:", "token:")


def bind(a: Action, state: State) -> Action:
    used: set[str] = set()

    def real(r: Ref) -> Ref:
        if r == UNKNOWN or not r.id.startswith(FORESEEN):
            return r
        for zone in (state.hand, state.me.battlefield, state.me.graveyard, state.me.command, state.me.exile):
            for t in zone:
                if t.card.name == r.name and t.id not in used and not (t.token and t.tapped):
                    used.add(t.id)
                    return t.ref
        return r                                                    # still in the library: it will be looked for by name

    def refs(rs: tuple[Ref, ...]) -> tuple[Ref, ...]:
        return tuple(map(real, rs))

    def step(s: object) -> object:
        if isinstance(s, Tap):
            return replace(s, source=_same(s.source), feeds=tuple(map(step, s.feeds)))
        return replace(s, source=_same(s.source)) if isinstance(s, Convoke) else s

    seen: dict[Ref, Ref] = {}

    def _same(r: Ref) -> Ref:
        """One token may be named twice in a payment: as tapped and as sacrificed."""
        if r not in seen:
            seen[r] = real(r)
        return seen[r]

    p = a.payment
    steps = tuple(map(step, p.steps))
    payment = Payment(steps, p.life, tuple(map(_same, p.sacrificed)), refs(p.discarded), refs(p.exiled), refs(p.returned),           # type: ignore[arg-type]
                      tuple(map(_same, p.tapped)), p.phyrexian)
    return replace(a, source=_same(a.source) if a.source else None, targets=refs(a.targets), payment=payment,
                   picks=tuple(Pick(k.what, k.refs if k.what == "search" else refs(k.refs), k.word) for k in a.picks))


__all__ = ["bind"]
