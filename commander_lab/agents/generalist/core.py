"""Shared types for the Generalist Combat Agent: recommendations, context, memory, config, profiles."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

from ...catalogue import Catalogue, fold
from ...decisions import AMOUNT, BOOLEAN, INDEX, MULTI_AMOUNT, PILE, SELECT, DecisionRequest
from .valuation import Valuer
from .view import GameView

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs" / "agents" / "generalist-v1.toml"

SPECIALISTS = ("mulligan", "land", "mana", "ramp", "creature", "card_advantage", "attack", "block", "threat",
               "targeting", "removal", "protection", "board_wipe", "commander", "activated", "sacrifice",
               "priority", "sequencing", "tribal")


@dataclass
class Recommendation:
    """One specialist's opinion about one legal action."""

    action: dict[str, Any]
    score: float
    reason: str
    specialist: str
    features: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return json.dumps(self.action, sort_keys=True)


@dataclass
class AgentConfig:
    name: str = "generalist-v1"
    weights: dict[str, float] = field(default_factory=lambda: {s: 1.0 for s in SPECIALISTS})
    params: dict[str, float] = field(default_factory=dict)
    catalogue_path: Path | None = None
    profiles_dir: Path | None = None

    @classmethod
    def load(cls, path: str | Path | None = None) -> "AgentConfig":
        p = Path(path) if path else DEFAULT_CONFIG
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        weights = {s: 1.0 for s in SPECIALISTS}
        weights.update({k: float(v) for k, v in (data.get("weights") or {}).items()})
        return cls(name=data.get("name", p.stem), weights=weights,
                   params={k: float(v) for k, v in (data.get("params") or {}).items()},
                   catalogue_path=(ROOT / data["catalogue"]) if data.get("catalogue") else None,
                   profiles_dir=(ROOT / data["profiles_dir"]) if data.get("profiles_dir") else None)

    def genome(self) -> dict[str, float]:
        """Flat numeric view of every tunable value, for optimisers."""
        g = {f"w.{k}": v for k, v in self.weights.items()}
        g.update({f"p.{k}": v for k, v in self.params.items()})
        return g

    def with_genome(self, genome: dict[str, float]) -> "AgentConfig":
        w = dict(self.weights)
        p = dict(self.params)
        for k, v in genome.items():
            if k.startswith("w."):
                w[k[2:]] = float(v)
            elif k.startswith("p."):
                p[k[2:]] = float(v)
        return AgentConfig(self.name, w, p, self.catalogue_path, self.profiles_dir)


@dataclass
class Profile:
    """Deck-specific preferences and synergy data (machine-readable; no natural language at runtime)."""

    commander: str = ""
    deck: str = ""
    tribes: list[str] = field(default_factory=list)
    colors: str = ""
    mulligan: dict[str, Any] = field(default_factory=dict)
    commander_plan: dict[str, Any] = field(default_factory=dict)
    cast_bonus: dict[str, float] = field(default_factory=dict)   # folded card name -> bonus
    key_cards: list[str] = field(default_factory=list)
    combat: dict[str, float] = field(default_factory=dict)
    params: dict[str, float] = field(default_factory=dict)       # per-deck parameter overrides
    weights: dict[str, float] = field(default_factory=dict)      # per-deck weight multipliers
    strategy: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_toml(cls, path: Path) -> "Profile":
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        return cls(commander=d.get("commander", ""), deck=d.get("deck", ""), tribes=list(d.get("tribes", [])),
                   colors=d.get("colors", ""), mulligan=dict(d.get("mulligan", {})),
                   commander_plan=dict(d.get("commander_plan", {})),
                   cast_bonus={fold(k): float(v) for k, v in (d.get("cast_bonus") or {}).items()},
                   key_cards=list(d.get("key_cards", [])), combat=dict(d.get("combat", {})),
                   params={k: float(v) for k, v in (d.get("params") or {}).items()},
                   weights={k: float(v) for k, v in (d.get("weights") or {}).items()},
                   strategy=dict(d.get("strategy", {})))

    @classmethod
    def derive(cls, commander: str, decklist: list[str], catalogue: Catalogue) -> "Profile":
        """A default profile for an unknown deck: tribe = most common creature type (8+ members)."""
        types: Counter[str] = Counter()
        colors: set[str] = set()
        for line in decklist:
            m = re.match(r"^\s*(\d+)\s+(.+)$", line)
            n, name = (int(m.group(1)), m.group(2)) if m else (1, line)
            e = catalogue.get(name)
            if not e:
                continue
            colors.update(e.get("color_identity", []))
            if "Creature" in e.get("types", []):
                for st in e.get("subtypes", []):
                    types[st] += n
        tribes = [t for t, c in types.most_common(2) if c >= 8]
        return cls(commander=commander, tribes=tribes[:1], colors="".join(sorted(colors)))


def load_profile(commander: str, decklist: list[str], catalogue: Catalogue, profiles_dir: Path | None) -> Profile:
    if profiles_dir and profiles_dir.exists():
        for f in sorted(profiles_dir.glob("*.toml")):
            try:
                prof = Profile.from_toml(f)
            except Exception:  # noqa: BLE001 - a broken profile file must not break play
                continue
            if fold(prof.commander) == fold(commander):
                return prof
    return Profile.derive(commander, decklist, catalogue)


@dataclass
class Memory:
    """Per-game state the agent keeps about its own past choices (never about hidden information)."""

    activations: Counter = field(default_factory=Counter)        # (turn, source, ability) -> count
    attack_plan: dict[str, Any] = field(default_factory=dict)    # {turn, order, defender_by_attacker, primary}
    attack_targets_answered: int = 0
    my_turns: set[int] = field(default_factory=set)
    attack_turns: set[int] = field(default_factory=set)
    commander_casts: int = 0
    last_choice_name: str | None = None
    last_choice_intent: str | None = None
    unsupported: Counter = field(default_factory=Counter)
    specialist_counts: Counter = field(default_factory=Counter)
    cast_attempts: Counter = field(default_factory=Counter)      # (turn, choice id, name) -> times chosen
    bad_blockers: dict[int, set] = field(default_factory=dict)   # turn -> blocker ids the engine refused
    block_prompts: Counter = field(default_factory=Counter)      # (turn, active player, attackers) -> times asked

    def turns_without_attack(self) -> int:
        if not self.my_turns:
            return 0
        last_attack = max(self.attack_turns) if self.attack_turns else 0
        return sum(1 for t in self.my_turns if t > last_attack)


# Decision kinds the specialists understand.
KINDS = ("mulligan", "priority", "attackers", "attack_target", "blockers", "target", "choose_ability",
         "choose_choice", "ask", "amount", "multi_amount", "pile", "unknown")


def classify_request(req: DecisionRequest) -> str:
    legal = req.legal
    msg = (req.message or "").lower()
    rt = legal.response_type
    if req.is_mulligan and rt == BOOLEAN:
        return "mulligan"
    if legal.combat_phase == "declare_attackers":
        return "attackers"
    if legal.combat_phase == "declare_blockers":
        return "blockers"
    if req.action_type == "GAME_TARGET" and "to attack" in msg:
        return "attack_target"
    if req.action_type == "GAME_SELECT":
        return "priority"
    if rt == AMOUNT:
        return "amount"
    if rt == MULTI_AMOUNT:
        return "multi_amount"
    if rt == PILE:
        return "pile"
    if req.action_type == "GAME_CHOOSE_ABILITY":
        return "choose_ability"
    if req.action_type == "GAME_CHOOSE_CHOICE":
        return "choose_choice"
    if req.action_type == "GAME_TARGET" or (rt == INDEX and legal.choices):
        return "target"
    if rt == BOOLEAN:
        return "ask"
    if rt == SELECT and legal.choices:
        return "priority"
    return "unknown"


@dataclass
class Context:
    req: DecisionRequest
    view: GameView
    kind: str
    catalogue: Catalogue
    valuer: Valuer
    profile: Profile
    config: AgentConfig
    memory: Memory
    seat_name: str

    def p(self, key: str, default: float = 0.0) -> float:
        if key in self.profile.params:
            return self.profile.params[key]
        return float(self.config.params.get(key, default))

    @property
    def choices(self) -> list[dict[str, Any]]:
        return self.req.legal.choices


def choice_key(c: dict[str, Any]) -> str:
    return str(c.get("id", c.get("index")))
