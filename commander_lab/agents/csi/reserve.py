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


LIFE_FLOOR = 10            # below this no life is paid to keep an answer payable


def held_answers(ctx: Any) -> list[tuple[str, str]]:
    """(name, mana cost) of the answers in our hand, the cheapest first; none in a goldfish game."""
    from . import payment
    from .goldfish import interaction_cards
    if ctx.p("csi_goldfish", 0):
        return []
    known = interaction_cards()
    return [(str(card.get("name")), k) for card, k in payment.wanted(ctx, "")
            if card.get("name") in known and any(h.name == card.get("name") for h in ctx.view.hand) and not payment.parse_cost(k).x]


def spared(ctx: Any, cost: str, sources: list, pool: Any, **how: Any) -> frozenset[str]:
    """The permanents that keep the answers we hold payable, the cheapest answer first, while ``cost`` is still paid without them. A source
    that costs life pays the cost in their place only while enough life is left. A legend tapped for Relic of Legends keeps no answer: she
    attacks, and the opponent's turn finds her tapped (tr-r18 ia-fresh-03, after row 134)."""
    from . import resources
    out: frozenset[str] = frozenset()
    room = {"life": int(ctx.view.me.life), "floor": LIFE_FLOOR}
    for _n, k in held_answers(ctx):
        mine = [s for s in sources if s.id and s.key not in out]
        for ban in (None, *dict.fromkeys(s.key for s in mine)):         # another source for the answer, where the first is needed
            q = resources.pay(k, [s for s in mine if s.key != ban], None)
            gone = out | {s.key for s, _c in q.taps} if q is not None else None
            if gone and resources.pay(cost, [s for s in sources if s.key not in gone], pool, **room, **how) is not None:
                out = gone
                break
    return out


def pay_beside(ctx: Any, cost: str, sources: list, pool: Any, **how: Any) -> Any:
    """``resources.pay`` of a play that leaves the answers we hold payable where it can (tr-r18 ia-seen-06 row 106: Forbidden Orchard paid
    Sisay's search beside an untapped Mount Doom, and Silence could not be cast)."""
    from . import resources
    gone = spared(ctx, cost, sources, pool, **how)
    return resources.pay(cost, [s for s in sources if s.key not in gone], pool, **how)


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


__all__ = ["Taken", "ability_payment", "held_answers", "pay_beside", "spared", "takes"]
