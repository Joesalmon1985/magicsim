"""What a plan of ours still needs, and whether an action takes it away: one question for all six decks.

    takes(player, ctx, choice, plan=None) -> None | Taken(need, step, why)

``choice`` is the key of an offered choice (or the action that names it) at a priority prompt, ``plan`` the payment to be sent with it. Without a plan the answer is a refusal
only where no payment leaves the need. The rules themselves stay where they were written; this page asks them:

* the debt that loses the game: ``pact`` (mana and permanents our next upkeep pays it with),
* the next untap of a running engine: ``coordinator.reserve_vetoes`` (floating mana),
* a card of a win of ours that is near: ``own_pieces`` (cards for a cost without mana; none in a goldfish game).

It never raises and says None where nothing is held. Whether a better reason outweighs the need is the asker's to say: a verified win, a loss
that is stopped.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from ..generalist.core import choice_key


class Taken(NamedTuple):
    need: str           # "debt", "mana", "card"
    step: str           # the step that would lack it
    why: str


def _offered(ctx: Any, choice: Any) -> dict | None:
    key = str(choice.get("choice", "") if isinstance(choice, dict) else choice)
    return next((c for c in ctx.choices if str(choice_key(c)) == key), None)


def _debt(player: Any, ctx: Any, c: dict, plan: str | None) -> Taken | None:
    from . import pact
    h = pact.hold(ctx)
    if h is None:
        return None
    why = pact._why(ctx, h, c)
    if why is None and plan:
        # what this payment taps is gone; a permanent kept for the debt itself may not be among it
        ids = {e.partition(":")[0] for e in plan.split(",") if e}
        if ids & h.out or h.keep and not pact._free(ctx, str(c.get("name") or "")) and not h.payment("", gone=ids):
            why = "with this payment"
    return Taken("debt", "the debt of our next upkeep", f"{c.get('name')} waits ({why}): the debt that loses the game is paid first") if why else None


def _engine(player: Any, ctx: Any, c: dict, plan: str | None) -> Taken | None:
    key = {"choice": choice_key(c)}
    r = next((r for r in player.csi._loop_reserve(ctx) if r.action == key), None)
    return Taken("mana", "the next untap of the engine that runs", r.reason) if r is not None else None


def _piece(player: Any, ctx: Any, c: dict, plan: str | None) -> Taken | None:
    from . import own_pieces
    why = None if player.goldfish else own_pieces.waits(ctx, c)
    return Taken("card", "a win of ours that is near", why) if why else None


ASKED = (_debt, _engine, _piece)


def takes(player: Any, ctx: Any, choice: Any, plan: str | None = None) -> Taken | None:
    """The need of a later step that this action takes away, or None."""
    if ctx.kind != "priority" or (c := _offered(ctx, choice)) is None:
        return None
    for ask in ASKED:
        try:
            got = ask(player, ctx, c, plan)
        except Exception as e:  # noqa: BLE001 - a question never costs the decision
            ctx.memory.unsupported[f"reserve_error:{ask.__name__}:{type(e).__name__}"] += 1
            continue
        if got is not None:
            return got
    return None


def ability_payment(ctx: Any, choice: str, s: Any, a: Any) -> list:
    """[(source, colour)]: how the card model pays the mana of an ability that a line of ours begins with. What the line does next was found
    on the mana this payment leaves, whatever card it is spent on, one still to be searched for included (tr-r17 gf-fresh-05 row 37:
    Wishclaw Talisman for Culling the Weak, and the engine paid the {1} with Blood Crypt, the only black source, beside an untapped Sol
    Ring). [] where the ability costs no mana or the model left something else."""
    from . import payment
    from .model import apply, parse, pay
    c = _offered(ctx, choice)
    texts = [str(t) for t in (c or {}).get("playable_abilities") or [] if ":" in str(t)]
    cost = payment.symbols(texts[0]) if len(texts) == 1 else ""
    k = payment.parse_cost(cost)
    if not k.total or k.x or k.phyrexian:
        return []
    trace: list = []
    paid, after = pay(s, parse(cost), trace=trace), apply(s, a, ctx.catalogue)
    if paid is None or after is None or sorted(x.name for x in paid.sources) != sorted(x.name for x in after.sources):
        return []
    return trace


__all__ = ["Taken", "ability_payment", "takes"]
