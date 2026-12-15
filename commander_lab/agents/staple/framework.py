"""SCS-001 framework: the card-adviser interface, precedence bands, and the adviser registry.

A *card adviser* holds the strategic knowledge for one card (or a family of cards sharing one algorithm with
per-card parameters). At each decision the Staple Card Specialist builds a ``StapleState`` (state.py), finds the
handful of catalogued cards that are visible and relevant, and asks only those advisers. Each adviser returns
``Advice`` objects; the specialist turns them into ordinary ``Recommendation``s for the shared arbiter.

Scores use CCA-001's scale (passing ~1-2.5, a good ordinary spell 4-8, a ready winning line 40+, holding a win
piece -100). The precedence order of the brief is realised as score *bands*: an adviser states which band its
advice belongs to and the band clamps the magnitude, so card-specific intelligence (band 5) can never out-vote a
valid combination plan (band 3) or a hard reservation (band 4), and nothing in SCS can out-vote legality, which
XMage and the arbiter's validation own (band 1). Bands are configurable through ``scs_band_<name>`` params.

No LLM, network, neural network or random choice is used anywhere in this package.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, ClassVar

if TYPE_CHECKING:  # pragma: no cover
    from .state import StapleState

# ---- precedence bands -----------------------------------------------------------------------------------------
# name -> (default cap on |score|, precedence rank). Rank 1 (legality) and 7 (passing) belong to the engine and
# the generalist; SCS never emits them.
BANDS: dict[str, tuple[float, int]] = {
    "victory": (150.0, 2),       # an immediate win, or stopping an opponent's imminent win
    "combo": (40.0, 3),          # a step of a valid, active combination plan
    "reservation": (60.0, 4),    # hard reservations (-60) and protection; soft ones use -15 within this cap
    "card": (12.0, 5),           # card-specific strategic intelligence (the bulk of SCS)
    "general": (4.0, 6),         # mild general preferences
}
HARD_RESERVATION = -60.0
SOFT_RESERVATION = -15.0


def band_cap(band: str, params: Callable[[str, float], float] | None = None) -> float:
    cap, _rank = BANDS.get(band, BANDS["card"])
    if params is not None:
        cap = params(f"scs_band_{band}", cap)
    return cap


@dataclass
class Advice:
    """One adviser's opinion about one legal action (the brief's section 5 fields)."""

    action: dict[str, Any]                 # an action valid for the decision's LegalSpec, e.g. {"choice": "p12"}
    score: float
    explanation: str
    card: str                              # the card whose adviser produced this
    adviser: str                           # adviser id (category or bespoke)
    band: str = "card"
    features: dict[str, Any] = field(default_factory=dict)       # game-state features the advice relied on
    target: str | None = None              # recommended target (name or id), when the action has one
    timing: str | None = None              # now | main_phase | end_of_turn | in_response | hold | never
    requires: dict[str, Any] = field(default_factory=dict)       # resources required: {"mana": "{1}{B}", ...}
    reserves: list[str] = field(default_factory=list)            # reservation ids this advice creates or honours
    combos: list[str] = field(default_factory=list)              # combination identifiers (data/cedh/lines.toml ids)
    retain: list[str] = field(default_factory=list)              # reasons to keep the card in hand
    avoid: list[str] = field(default_factory=list)               # reasons to avoid an otherwise legal action

    def as_features(self) -> dict[str, Any]:
        d: dict[str, Any] = {"card": self.card, "adviser": self.adviser, "band": self.band}
        if self.features:
            d["state"] = self.features
        for k in ("target", "timing"):
            v = getattr(self, k)
            if v:
                d[k] = v
        for k in ("requires", "reserves", "combos", "retain", "avoid"):
            v = getattr(self, k)
            if v:
                d[k] = v
        return d


@dataclass(frozen=True)
class Threat:
    """How an opposing public card matters right now (brief section 9). Levels, increasing:
    powerful (strong card, idle now) < useful (doing work now) < imminent (enables a combination this turn cycle)
    < remove_now (must be answered at the first opportunity)."""

    card: str
    controller: str
    level: str                     # powerful | useful | imminent | remove_now
    danger: float                  # 0-10, comparable to CCA-001's danger_of
    reason: str
    restricts: tuple[str, ...] = ()     # our decision categories it restricts: search, draw, commander, cast, ...


THREAT_LEVELS = ("powerful", "useful", "imminent", "remove_now")


# ---- the adviser interface ------------------------------------------------------------------------------------

class CardAdviser:
    """Base class. Subclasses override only the hooks their card needs; every hook may return nothing.

    Hooks (called only for cards that are visible and relevant to the decision):

    * ``cast``      a priority choice that casts this card from our hand (or command zone)
    * ``activate``  a priority choice that activates an ability of this card (we control it)
    * ``modify``    this card is on the battlefield (ours or an opponent's) and changes how *another* choice
                    should be valued (Rhystic Study taxing our spells, Opposition Agent punishing our searches)
    * ``target``    a target / choice prompt whose source is this card
    * ``ask``       a yes/no or amount prompt whose source is this card (optional triggers, costs)
    * ``mulligan``  opening-hand value contribution when this card is in a hand we are judging
    * ``threat``    this card is in an opponent's public zone or on the stack under their control
    * ``reserve``   reservations this card wants created for us this decision (card, mana, protection, graveyard)
    """

    id: ClassVar[str] = "base"
    category: ClassVar[str] = "generic"
    #: card-specific knowledge in data form; set per instance by the registry
    def __init__(self, card: str, **params: Any):
        self.card = card
        self.params = dict(params)

    def p(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)

    # hooks -------------------------------------------------------------------------------------------
    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        return []

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        return []

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        return []

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        return []

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.0

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        return None

    def reserve(self, s: "StapleState") -> list[Any]:
        return []

    # helpers -----------------------------------------------------------------------------------------
    def advise(self, choice_or_action: dict[str, Any], score: float, explanation: str, *, band: str = "card",
               **kw: Any) -> Advice:
        # a legal choice (it carries "id" or "index") becomes {"choice": key}; anything else is already an action
        is_choice = "id" in choice_or_action or "index" in choice_or_action
        action = {"choice": _key(choice_or_action)} if is_choice else dict(choice_or_action)
        return Advice(action=action, score=float(score), explanation=f"{self.card}: {explanation}", card=self.card,
                      adviser=self.id, band=band, **kw)

    @property
    def hooks(self) -> frozenset[str]:
        """Which hooks this adviser actually overrides (used to skip the rest without calling them)."""
        out = set()
        for h in ("cast", "activate", "modify", "target", "ask", "mulligan", "threat", "reserve"):
            if getattr(type(self), h) is not getattr(CardAdviser, h):
                out.add(h)
        return frozenset(out)


def _key(c: dict[str, Any]) -> str:
    return str(c.get("id", c.get("index")))


# ---- registry --------------------------------------------------------------------------------------------------

@dataclass
class Registration:
    card: str
    adviser: CardAdviser
    category: str
    kind: str                      # bespoke | parameterised | generic
    summary: str                   # one line of the card's intended use (documentation, never read at runtime)


class Registry:
    """Indexed adviser lookup: one dict lookup per visible card name. Built once, immutable afterwards."""

    def __init__(self) -> None:
        self._by_name: dict[str, Registration] = {}
        self._hooks: dict[str, frozenset[str]] = {}

    def add(self, adviser: CardAdviser, *, kind: str = "parameterised", summary: str = "") -> None:
        name = adviser.card
        if name in self._by_name:
            raise ValueError(f"duplicate staple adviser for {name!r}")
        self._by_name[name] = Registration(name, adviser, adviser.category, kind, summary)
        self._hooks[name] = adviser.hooks

    def get(self, name: str | None) -> CardAdviser | None:
        r = self._by_name.get(name or "")
        return r.adviser if r else None

    def has_hook(self, name: str, hook: str) -> bool:
        return hook in self._hooks.get(name, ())

    def registration(self, name: str) -> Registration | None:
        return self._by_name.get(name)

    def names(self) -> list[str]:
        return sorted(self._by_name)

    def __contains__(self, name: object) -> bool:
        return name in self._by_name

    def __len__(self) -> int:
        return len(self._by_name)
