"""Why a position came out otherwise than foreseen, as far as the two positions tell. For the record; nobody acts on it."""

from __future__ import annotations

from ..model.chance import GIVEN_UP
from ..model.state import Side, State


def cause_of(before: State, foreseen: State, real: State, differ: tuple[str, ...]) -> str:
    if foreseen.stopped:
        return foreseen.stopped
    if foreseen.luck or foreseen.lots:
        return ", ".join(foreseen.luck) or GIVEN_UP
    if not differ:
        return ""
    if (before.round, before.active) != (real.round, real.active):
        return "the turn ended"
    if any(not i.mine for i in (*before.stack, *real.stack)) or len(real.other_casts) != len(before.other_casts) \
            or [_shape(o) for o in before.others] != [_shape(o) for o in real.others]:
        return "an opponent acted"
    if before.step != real.step:
        return "the step ended"
    return "the model: " + ", ".join(dict.fromkeys(d.split(":")[0] for d in differ))


def _shape(o: Side) -> tuple[int, int, int]:
    return o.hand_size, len(o.battlefield), len(o.graveyard)


__all__ = ["cause_of"]
