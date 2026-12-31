"""Decision requests, structured decisions and legality checks.

A DecisionRequest is built only from what one seat's bridge returned, so it holds
seat-visible information by construction. The engine stays authoritative: these
checks catch malformed answers early (so an LLM gets a corrective retry), and the
engine still rejects anything illegal they miss.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

# Response types the bridge reports (see mage-bench mcp-tools.json5).
SELECT = "select"
BOOLEAN = "boolean"
INDEX = "index"
AMOUNT = "amount"
PILE = "pile"
MULTI_AMOUNT = "multi_amount"

PASS = {"choice": "no"}



@dataclass
class LegalSpec:
    """What the engine will accept for the pending decision."""

    response_type: str
    choices: list[dict[str, Any]] = field(default_factory=list)
    min: int | None = None
    max: int | None = None
    total_min: int | None = None
    total_max: int | None = None
    items: list[dict[str, Any]] = field(default_factory=list)
    required: bool | None = None
    can_cancel: bool | None = None
    combat_phase: str | None = None
    respond_with: str | None = None
    pile1: list[dict[str, Any]] = field(default_factory=list)
    pile2: list[dict[str, Any]] = field(default_factory=list)

    @property
    def choice_keys(self) -> set[str]:
        keys: set[str] = set()
        for c in self.choices:
            if c.get("id") is not None:
                keys.add(str(c["id"]))
            if c.get("index") is not None:
                keys.add(str(c["index"]))
        return keys

    @property
    def can_pass(self) -> bool:
        """Whether declining ("no") is an acceptable answer."""
        if self.response_type == BOOLEAN:
            return True
        if self.response_type in (SELECT, INDEX):
            # Priority selections and combat declarations can always be declined;
            # targets and other index choices only when the engine says they are optional.
            if self.response_type == INDEX and self.required is None and self.can_cancel is None:
                return False  # no information: treat as forced, the safe reading
            if self.required is True and not self.can_cancel:
                return False
            return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in (None, [], {})}


@dataclass
class DecisionRequest:
    game_id: str
    seat: int
    player_name: str
    seq: int  # per-seat decision counter
    action_type: str
    message: str
    context: str
    turn: int | None
    step: str | None
    active_player: str | None
    observation: dict[str, Any]
    legal: LegalSpec
    game_seq: int | None = None
    prompt: int | None = None                                   # the bridge's number of this prompt (patch 0029)
    receipts: list[dict[str, Any]] = field(default_factory=list)  # what became of this seat's own plays since the last prompt (0030)
    link: dict[str, Any] = field(default_factory=dict)          # what the bridge did or said with our last answer (LINK_KEYS)

    @property
    def is_mulligan(self) -> bool:
        return "mulligan" in self.message.lower()


@dataclass
class Decision:
    """A structured answer, mirroring the bridge's choose_action parameters."""

    params: dict[str, Any]
    source: str  # deterministic | random | heuristic | llm:<model> | fallback | nn:<id>
    rationale: str | None = None
    model: str | None = None
    latency_ms: float | None = None
    usage: dict[str, Any] | None = None
    invalid_attempts: list[dict[str, Any]] = field(default_factory=list)
    plan: str | None = None

    @property
    def is_pass(self) -> bool:
        return self.params == PASS

    @property
    def restricted(self) -> bool:
        """Claude-made decisions may not be used for training without authorisation."""
        return "llm:claude" in self.source or (
            self.source == "fallback" and bool(self.model and "claude" in self.model)
        )


def parse_context(context: str) -> tuple[int | None, str | None, str | None]:
    """'T3 Precombat Main/Precombat Main (Alice) YOUR_MAIN' -> (3, 'PRECOMBAT_MAIN', 'Alice')."""
    m = re.match(r"^T(\d+)\s*(.*)$", (context or "").strip())
    if not m:
        return None, None, None
    rest = m.group(2)
    active = None
    paren = re.search(r"\(([^)]*)\)", rest)
    if paren:
        active = paren.group(1).strip() or None
        rest = rest[:paren.start()]
    else:
        rest = rest.split()[0] if rest.split() else ""
    step = rest.split("/")[-1].strip()
    step = re.sub(r"[^A-Za-z]+", "_", step).strip("_").upper() or None
    return int(m.group(1)), step, active


_OBS_KEYS = (
    "board",
    "your_hand",
    "stack",
    "combat",
    "incoming_attackers",
    "already_attacking",
    "untapped_lands",
    "land_drops_used",
    "has_playable_cards",
    "stop_reason",
    "recent_chat",
    "note",
    "cancelled",        # patch 0016: the spell or ability our last action started that the bridge undid, and why
    "looked_at",        # patch 0022: the cards we are looking at while a yes/no question about them waits; absent otherwise
)


# How our last answer was taken: kept beside the observation, which the older pilots read and the recordings compare.
LINK_KEYS = ("action_taken", "warning", "error_code", "cancelled")

_MAIN_STEPS = {"PRECOMBAT_MAIN", "POSTCOMBAT_MAIN"}
_HAND_ABILITY_RE = re.compile(r"^\s*(channel|cycling|[a-z ]*landcycling)\b", re.I)


def _land_drop_open(obs: dict[str, Any], step: str | None, active: str | None, player_name: str,
                    hand_ids: set[str], me: dict[str, Any] | None) -> bool:
    """Could the engine let this seat play a land from hand right now? Mirrors the rules: our own main phase, an
    empty stack, and a land drop left (an effect that grants additional land drops makes us assume yes)."""
    if active is not None and active != player_name:
        return False
    if step is not None and step not in _MAIN_STEPS:
        return False
    if obs.get("stack"):
        return False
    if int(obs.get("land_drops_used") or 0) < 1:
        return True
    for p in (me or {}).get("battlefield") or []:
        if any("additional land" in str(r).lower() for r in p.get("rules") or []):
            return True
    return False


def relabel_hand_land_abilities(choices: list[dict[str, Any]], obs: dict[str, Any], *, step: str | None,
                                active: str | None, player_name: str) -> list[dict[str, Any]]:
    """The bridge labels every playable card in hand "land" if it is a land card, even when the only thing the engine
    will do with it is a hand ability (a channel land at instant speed or after the land drop: Boseiju, Otawara,
    Sokenzan, Takenuma, Eiganjo; also cycling lands). Choosing it then ran the Channel ability and discarded the
    card (tr-r01 RogThras bb27, turn 1). When no land can be played, such a choice is presented as what it is: an
    "activate" with the hand ability's text in playable_abilities. The bridge's own label stays in "bridge_action".
    """
    board = obs.get("board") or []
    me = next((b for b in board if isinstance(b, dict) and b.get("is_you")), None)
    hand = {str(h.get("id")): h for h in (me or {}).get("hand") or [] if isinstance(h, dict)}
    if not any(c.get("action") == "land" for c in choices):
        return choices
    open_drop = _land_drop_open(obs, step, active, player_name, set(hand), me)
    if open_drop:
        return choices
    out = []
    for c in choices:
        card = hand.get(str(c.get("id")))
        if c.get("action") == "land" and card is not None:
            texts = [str(r) for r in card.get("rules") or [] if _HAND_ABILITY_RE.match(str(r))]
            if texts:
                c = {**c, "action": "activate", "playable_abilities": texts, "bridge_action": "land"}
        out.append(c)
    return out


def build_request(
    raw: dict[str, Any], *, game_id: str, seat: int, player_name: str, seq: int, last_board: Any
) -> DecisionRequest:
    """Turn a bridge pass_priority/choose_action result into a DecisionRequest.

    When the bridge omits an unchanged board (board_unchanged=true), the last seen
    board for this same seat is reused so every request carries a full observation.
    """
    obs = {k: raw[k] for k in _OBS_KEYS if k in raw}
    if "board" not in obs and last_board is not None:
        obs["board"] = last_board
    context = raw.get("context", "") or ""
    turn, step, active = parse_context(context)
    choices = list(raw.get("choices") or [])
    if raw.get("response_type") == SELECT:
        choices = relabel_hand_land_abilities(choices, obs, step=step, active=active, player_name=player_name)
    legal = LegalSpec(
        response_type=raw.get("response_type", "unknown"),
        choices=choices,
        min=raw.get("min"),
        max=raw.get("max"),
        total_min=raw.get("total_min"),
        total_max=raw.get("total_max"),
        items=list(raw.get("items") or []),
        required=raw.get("required"),
        can_cancel=raw.get("can_cancel"),
        combat_phase=raw.get("combat_phase"),
        respond_with=raw.get("respond_with"),
        pile1=list(raw.get("pile1") or []),
        pile2=list(raw.get("pile2") or []),
    )
    return DecisionRequest(
        game_id=game_id,
        seat=seat,
        player_name=player_name,
        seq=seq,
        action_type=raw.get("action_type", "UNKNOWN"),
        message=raw.get("message", "") or "",
        context=context,
        turn=turn,
        step=step,
        active_player=active,
        observation=obs,
        legal=legal,
        game_seq=raw.get("game_seq"),
        prompt=raw.get("prompt"),
        link={k: raw[k] for k in LINK_KEYS if raw.get(k) is not None},
    )


# The engine offers X up to 2^31-1. An X in the hundreds of millions makes XMage hang while it
# tries to pay, so a conservative sanity bound applies (no real Commander play needs more).
PLAUSIBLE_AMOUNT_MAX = 1000

ALLOWED_PARAMS = {"choice", "amount", "amounts", "pile", "text", "mana_plan", "auto_tap", "attackers", "blockers"}


def validate(params: dict[str, Any], legal: LegalSpec) -> str | None:
    """Return None if params look acceptable for this legal spec, else a reason."""
    if not isinstance(params, dict) or not params:
        return "empty decision"
    unknown = set(params) - ALLOWED_PARAMS
    if unknown:
        return f"unknown parameters: {sorted(unknown)}"
    rt = legal.response_type
    choice = params.get("choice")
    if choice is not None:
        choice = str(choice).strip()
    if rt == BOOLEAN:
        if (choice or "").startswith("mana:"):
            return None                 # priority with nothing listed: a permanent's mana may still be floated (bridge patch 0017)
        if choice not in ("yes", "no"):
            return "boolean decision needs choice 'yes' or 'no'"
        return None
    if rt == AMOUNT:
        amt = params.get("amount")
        if not isinstance(amt, int):
            return "amount decision needs an integer 'amount'"
        if legal.min is not None and amt < legal.min:
            return f"amount below min {legal.min}"
        if legal.max is not None and amt > legal.max:
            return f"amount above max {legal.max}"
        if amt > PLAUSIBLE_AMOUNT_MAX:
            return (f"amount {amt} is implausibly large (over {PLAUSIBLE_AMOUNT_MAX}); for X costs choose what "
                    "your available mana can pay")
        return None
    if rt == MULTI_AMOUNT:
        amts = params.get("amounts")
        if not isinstance(amts, list) or not all(isinstance(a, int) for a in amts):
            return "multi_amount decision needs integer list 'amounts'"
        if legal.items and len(amts) != len(legal.items):
            return f"expected {len(legal.items)} amounts"
        total = sum(amts)
        if legal.total_min is not None and total < legal.total_min:
            return f"total below {legal.total_min}"
        if legal.total_max is not None and total > legal.total_max:
            return f"total above {legal.total_max}"
        for i, (a, it) in enumerate(zip(amts, legal.items)):
            if (it.get("min") is not None and a < it["min"]) or (it.get("max") is not None and a > it["max"]):
                return f"amounts[{i}]={a} is outside item range {it.get('min')}-{it.get('max')}"
        return None
    if rt == PILE:
        if params.get("pile") not in (1, 2):
            return "pile decision needs pile 1 or 2"
        return None
    if rt in (SELECT, INDEX):
        if "attackers" in params or "blockers" in params:
            if legal.combat_phase is None:
                return "attackers/blockers given outside combat declaration"
            keys = legal.choice_keys
            if "attackers" in params:
                parts = [x.strip() for x in str(params["attackers"]).split(",") if x.strip()]
                if not parts:
                    return "attackers is empty; use choice=no to not attack"
                if "all" in parts:
                    return None if parts == ["all"] else "use attackers='all' on its own, not mixed with ids"
                bad = [x for x in parts if keys and x not in keys]
                if bad:
                    return f"attackers {bad} are not listed as possible attackers"
            if "blockers" in params:
                for pair in [x.strip() for x in str(params["blockers"]).split(",") if x.strip()]:
                    if ":" not in pair:
                        return f"blocker entry {pair!r} must be blockerId:attackerId"
                    if keys and pair.split(":", 1)[0] not in keys:
                        return f"blocker {pair.split(':', 1)[0]!r} is not listed as a possible blocker"
            return None  # attacker targets and blocking legality are checked by the engine
        if choice is None and "text" in params:
            return None
        if choice is None:
            return "select decision needs 'choice'"
        if choice == "no":
            return None if legal.can_pass else "this decision cannot be declined"
        if choice == "yes":
            return None if legal.response_type == SELECT and not legal.choices else "'yes' is not a listed choice"
        keys = legal.choice_keys
        if choice.startswith("mana:") and rt == SELECT and legal.can_pass:
            return None                 # a permanent's mana floated at priority: never listed, the bridge checks it
        if keys and choice not in keys:
            return f"choice {choice!r} is not one of the listed choices"
        return None
    # Unknown response type: let the engine judge.
    return None


def split_amounts(items: list[dict[str, Any]], total: int) -> list[int]:
    """`total` over the items, as much as possible on the first, with every item inside the range the engine gives it (counters
    put on two targets need at least one each: 4 and 0 is refused for ever)."""
    amts = [int(it.get("min") or 0) for it in items]
    left = total - sum(amts)
    for i, it in enumerate(items):
        if left <= 0:
            break
        more = left if it.get("max") is None else min(left, int(it["max"]) - amts[i])
        amts[i] += max(0, more)
        left -= max(0, more)
    return amts


def fallback_decision(legal: LegalSpec) -> dict[str, Any]:
    """The most conservative legal answer, used after invalid attempts."""
    if legal.can_pass:
        return dict(PASS)
    if legal.response_type == AMOUNT:
        return {"amount": legal.min if legal.min is not None else 0}
    if legal.response_type == MULTI_AMOUNT:
        return {"amounts": split_amounts(legal.items, legal.total_min or 0)}
    if legal.response_type == PILE:
        return {"pile": 1}
    if legal.choices:
        first = legal.choices[0]
        return {"choice": str(first.get("id", first.get("index", 0)))}
    return dict(PASS)
