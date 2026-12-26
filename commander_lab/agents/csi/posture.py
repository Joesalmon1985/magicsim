"""How this seat means to play: eleven numbers, each from -1 to 1, that shift what the pilot weighs and nothing else (docs/cedh/architecture/POSTURE.md).

0 is today's pilot, exactly: every factor is then the number 1.0 and no signal is even read. The numbers come from the configuration (weights on
what the table shows), or all from outside (``Keeper.source``, where a network would stand). They are set at a planning point and held until the
play, plan or prompts that follow from it are over. They say nothing about rules, legality, payment, or the steps of a win that is found."""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from . import parts, tax_ways

DIMENSIONS = ("aggression", "proactivity", "daring", "immediacy", "expenditure", "interaction", "commitment", "disruption", "acceleration", "life",
              "taxes")
FIRST = DIMENSIONS[:10]                     # the numbers a source or record from before ``taxes`` gives: that one is 0 then
IDLE = ("commitment", "acceleration")       # kept and recorded, read by nothing yet
SIGNALS = ("always", "threat", "p_next", "answer_risk", "low_life", "hand", "turn", "mana", "commander", "taxes", "taxhand")
STRENGTH = 0.5              # f(x) = 2 ** (STRENGTH * x): a full setting multiplies by 1.41, or by 0.71
LIFE = 5                    # the life one unit of strength moves the floor
LEAST_LIFE = 3
MEM = "csi_posture"


@dataclass(frozen=True)
class Posture:
    aggression: float = 0.0         # attack / keep creatures home
    proactivity: float = 0.0        # act on a small gain / wait for a large one
    daring: float = 0.0             # go into a possible answer / protect first
    immediacy: float = 0.0          # win next turn / build
    expenditure: float = 0.0        # spend cards / keep them
    interaction: float = 0.0        # keep mana and cards for an answer / use them for our own game
    commitment: float = 0.0         # stay with a plan / change it
    disruption: float = 0.0         # answers at the others' plays / for our own
    acceleration: float = 0.0       # mana for this turn / lasting mana
    life: float = 0.0               # pay life / keep it
    taxes: float = 0.0              # wait a turn until optional taxes can be paid / push on and keep the mana (tax_ways.begins)
    why: tuple = ()                 # (dimension, signal, contribution)

    def values(self) -> tuple[float, ...]:
        return tuple(getattr(self, d) for d in DIMENSIONS)

    @property
    def neutral(self) -> bool:
        return not any(self.values())

    def record(self) -> dict[str, Any]:
        return {d: v for d, v in zip(DIMENSIONS, self.values()) if v} | {"why": [list(w) for w in self.why]}


ZERO = Posture()


def direct(numbers: Mapping[str, float] | Sequence[float], why: str = "set") -> Posture:
    """The posture given from outside: every number, by name or in the order of DIMENSIONS. Ten numbers without ``taxes`` leave
    that one at 0."""
    if isinstance(numbers, Mapping):
        if set(numbers) not in (set(DIMENSIONS), set(FIRST)):
            raise ValueError(f"a posture has exactly the numbers {', '.join(DIMENSIONS)}")
        numbers = [numbers.get(d, 0.0) for d in DIMENSIONS]
    got = [float(x) for x in numbers]
    if len(got) == len(FIRST):
        got.append(0.0)
    if len(got) != len(DIMENSIONS) or not all(math.isfinite(x) and -1.0 <= x <= 1.0 for x in got):
        raise ValueError(f"a posture is {len(DIMENSIONS)} numbers from -1 to 1, not {got}")
    got = [round(x, 2) + 0.0 for x in got]
    return Posture(*got, why=tuple((d, why, x) for d, x in zip(DIMENSIONS, got) if x))


def of(signals: Mapping[str, float], weights: Mapping[tuple[str, str], float]) -> Posture:
    """Each dimension is the sum of weight x signal, cut to -1..1. Only the signals that carry a weight are read."""
    out, why = {}, []
    for d in DIMENSIONS:
        got = [(s, round(w * signals[s], 3)) for s in SIGNALS if (w := weights.get((d, s), 0.0))]
        out[d] = round(max(-1.0, min(1.0, sum(x for _s, x in got))), 2) + 0.0
        why += [(d, s, x) for s, x in got if x]
    return Posture(**out, why=tuple(why)) if any(out.values()) else ZERO


def settings(params: Mapping[str, Any], deck: str = "") -> tuple[dict[tuple[str, str], float], dict[str, float], list[float] | None]:
    """(weights, strengths, numbers set directly or None) of a configuration: ps_<dimension>_<signal> with ps_<deck>_<dimension>_<signal> over it,
    ps_k_<dimension>, ps_set_<dimension>. A name that says none of these is an error: a misspelt weight would play as 0."""
    general: dict[tuple[str, str], float] = {}
    own: dict[tuple[str, str], float] = {}
    strengths, fixed = dict.fromkeys(DIMENSIONS, STRENGTH), {}
    for key in sorted(k for k in params if k.startswith("ps_")):
        x, words = float(params[key]), key.split("_", 1)[1]
        first, _, rest = words.partition("_")
        if first == "k" and rest in DIMENSIONS:
            strengths[rest] = x
        elif first == "set" and rest in DIMENSIONS:
            fixed[rest] = x
        elif first in DIMENSIONS and rest in SIGNALS:
            general[(first, rest)] = x
        elif rest.partition("_")[0] in DIMENSIONS and rest.partition("_")[2] in SIGNALS:
            if first == deck:
                own[(rest.partition("_")[0], rest.partition("_")[2])] = x
        else:
            raise ValueError(f"{key}: no such setting of the posture (POSTURE.md)")
    return general | own, strengths, [fixed.get(d, 0.0) for d in DIMENSIONS] if fixed else None


class Signals(Mapping):
    """What the table shows, each from 0 to 1, read when it is asked for."""

    def __init__(self, player: Any, ctx: Any):
        self.player, self.ctx, self._got = player, ctx, {}

    def __iter__(self):
        return iter(SIGNALS)

    def __len__(self) -> int:
        return len(SIGNALS)

    def __getitem__(self, name: str) -> float:
        if name not in SIGNALS:
            raise KeyError(name)
        if name not in self._got:
            self._got[name] = round(max(0.0, min(1.0, float(getattr(self, "_" + name)()))), 3)
        return self._got[name]

    def _always(self) -> float:
        return 1.0

    def _threat(self) -> float:             # the nearest opposing win: 1 when it comes on their next turn
        return self.player.csi.interact.nearest_win(self.ctx)

    def _p_next(self) -> float:             # the card model's chance to win by our next turn; 0 for a deck without one
        if not self.player.model_enabled:
            return 0.0
        csi = self.player._csi_context(self.ctx)
        return csi.base.p_next if csi is not None else 0.0

    def _answer_risk(self) -> float:
        return self.player.csi.interact.answer_risk(self.ctx) or 0.0

    def _low_life(self) -> float:           # 1 at the floor or under it, 0 at 40
        from . import life
        floor = life.today(self.ctx)
        return 1.0 - (self.ctx.view.me.life - floor) / max(1, 40 - floor)

    def _hand(self) -> float:               # our share of the cards in our hand and an opponent's: 0.5 is even
        ours, theirs = len(self.ctx.view.hand), [o.hand_size for o in self.ctx.view.opponents if o.alive]
        mean = sum(theirs) / len(theirs) if theirs else 0.0
        return ours / (ours + mean) if ours + mean else 0.5

    def _turn(self) -> float:
        return (self.ctx.view.turn or 0) / 10.0

    def _mana(self) -> float:               # sources in play, of eight
        return sum(1 for p in self.ctx.view.me.battlefield if p.is_land or any(": Add " in str(r) for r in p.rules or ())) / 8.0

    def _taxes(self) -> float:              # the price of the optional taxes opponents have in play, of eight
        return sum(t.price for t in tax_ways.in_play(self.ctx.view, getattr(self.ctx, "catalogue", None))) / 8.0

    def _taxhand(self) -> float:            # the largest hand among those who would get something for them, of seven
        return max((t.hand for t in tax_ways.in_play(self.ctx.view, getattr(self.ctx, "catalogue", None))), default=0) / 7.0

    def _commander(self) -> float:
        own = set(self.player.commander_names)
        return float(any(p.name in own for p in self.ctx.view.me.battlefield))


@dataclass(frozen=True)
class Held:
    posture: Posture
    strengths: Mapping[str, float]

    def factor(self, dimension: str, sign: int) -> float:
        x = getattr(self.posture, dimension)
        return 2.0 ** (sign * self.strengths[dimension] * x) if x else 1.0


def held(memory: Any) -> Held | None:
    return getattr(memory, "__dict__", {}).get(MEM)


def f(ctx: Any, dimension: str, sign: int = 1) -> float:
    """What a weighed number is multiplied by: 1.0 at neutral, more with a higher setting (less with ``sign`` -1)."""
    h = held(getattr(ctx, "memory", None))
    return h.factor(dimension, sign) if h is not None else 1.0


def floor(ctx: Any, today: int) -> int:
    """The life our payments leave us: lower with a higher setting of ``life``."""
    h = held(getattr(ctx, "memory", None))
    move = round(LIFE * h.strengths["life"] * h.posture.life) if h is not None else 0
    return max(min(today, LEAST_LIFE), today - move) if move else today


def profile(memory: Any, own: Any, config: Any) -> Any:
    """The profile the attack planner reads, the price of an open board changed with ``aggression``."""
    h = held(memory)
    if h is None or not h.posture.aggression:
        return own
    was = float(own.params.get("crackback_weight", config.params.get("crackback_weight", 1.0)))
    return replace(own, params={**own.params, "crackback_weight": was * h.factor("aggression", -1)})


def valuing(memory: Any) -> str:
    """The part of the posture that the values of positions rest on: a valuer, and what it remembers, belongs to one of these. "" at neutral."""
    h = held(memory)
    if h is None or not (h.posture.immediacy or h.posture.life):
        return ""
    return f"|posture {h.posture.immediacy} {h.posture.life}"


def params(memory: Any, own: Any) -> Any:
    """The planner's parameters with a win on the next turn worth more or less."""
    h = held(memory)
    return replace(own, win_next=own.win_next * h.factor("immediacy", 1)) if h is not None and h.posture.immediacy else own


class Keeper:
    """The posture of one seat over one game. ``source``: called at a planning point with (signals, the request) and gives the numbers, or None for
    the configuration's; it sees what the seat sees and no more (plan_point.state makes a record of the request)."""

    def __init__(self, player: Any):
        self.player = player
        self.source: Callable[[Mapping[str, float], Any], Any] | None = None
        self.start()

    def start(self) -> None:
        self.weights, self.strengths, self.fixed = settings(self.player.config.params, getattr(self.player, "deck", ""))
        self.key: tuple | None = None

    @property
    def now(self) -> Posture:
        h = held(self.player.memory)
        return h.posture if h is not None else ZERO

    def held_by(self, ctx: Any) -> str:
        """Why the posture stands: what was begun is not over."""
        from . import intent
        mem, plan = self.player.memory.__dict__, self.player.turn_plan
        lead = mem.get("csi_loop_lead")
        if ctx.kind != "priority":
            return "a prompt"
        if plan is not None:
            return "a plan"
        if lead and lead[0] == ctx.view.turn:
            return "a loop"
        return "a play of ours" if mem.get(intent.OPEN) else ""

    def _key(self, ctx: Any) -> tuple:
        v = ctx.view
        return (v.turn, v.active_player, len(v.stack or ()), v.me.life, tuple(sorted(h.name for h in v.hand)),
                tuple(tuple(sorted(p.name for p in pl.battlefield)) for pl in (v.me, *v.opponents)),
                tuple((c["seat"], round(4 * min(99.0, c["turns"])) / 4) for c in self.player.csi.interact.read_clock(ctx)))

    @property
    def acts(self) -> bool:
        return parts.on("posture") and (self.source is not None or self.fixed is not None or bool(self.weights) and not self.player.goldfish)

    def before_a_win(self, ctx: Any) -> bool:
        """The same look before a win or set-up may begin, where a setting acts and an opponent has an optional tax in play."""
        from . import coordinator
        plan = coordinator.win_plan(self.player.memory)
        return self.acts and (plan is None or plan.turn != ctx.view.turn) and bool(tax_ways.in_play(ctx.view, ctx.catalogue)) and self.look(ctx)

    def look(self, ctx: Any, recording: bool = False) -> bool:
        """Sets the posture where this is a planning point; says whether it is one."""
        acts = self.acts
        if not acts and not recording or self.held_by(ctx):
            return False
        key = self._key(ctx)
        if key == self.key:
            return False
        self.key = key
        if acts:
            self._set(ctx)
        return True

    def _set(self, ctx: Any) -> None:
        mem, signals = self.player.memory.__dict__, Signals(self.player, ctx)
        mem.pop(MEM, None)                          # the signals are read as the neutral pilot reads them, whatever was held before
        numbers = self.source(signals, ctx.req) if self.source is not None else None
        if numbers is None and self.fixed is not None:
            numbers = self.fixed
        p = direct(numbers) if numbers is not None else ZERO if self.player.goldfish else of(signals, self.weights)
        if not p.neutral:
            mem[MEM] = Held(p, self.strengths)


__all__ = ["DIMENSIONS", "IDLE", "Held", "Keeper", "MEM", "Posture", "SIGNALS", "Signals", "ZERO", "direct", "f", "floor", "held", "of", "params", "profile",
           "settings", "valuing"]
