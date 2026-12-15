"""Scenario builders for the Card Intelligence Laboratory (SCS-001 tests). Mocked, seat-visible requests.

Every scenario here is a hand-built DecisionRequest (MOCKED). Engine-verified scenarios live in
tests/test_staple_engine.py and are marked ``engine``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from commander_lab.agents.competitive import CompetitivePlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.catalogue import Catalogue
from commander_lab.decisions import DecisionRequest, LegalSpec, validate
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "data/catalogue/staple-v1.json"
if not CAT.exists():
    CAT = ROOT / "data/catalogue/lab-decks-v1.json"

_ids = iter(range(70000, 900000))
_CATALOGUE: Catalogue | None = None

BASIC_RULES = {"Island": ["{T}: Add {U}."], "Swamp": ["{T}: Add {B}."], "Forest": ["{T}: Add {G}."],
               "Mountain": ["{T}: Add {R}."], "Plains": ["{T}: Add {W}."],
               "Underground Sea": ["{T}: Add {U}.", "{T}: Add {B}."], "Volcanic Island": ["{T}: Add {U}.", "{T}: Add {R}."],
               "Tropical Island": ["{T}: Add {G}.", "{T}: Add {U}."], "Bayou": ["{T}: Add {B}.", "{T}: Add {G}."],
               "Command Tower": ["{T}: Add one mana of any color in your commander's color identity."]}


def catalogue() -> Catalogue:
    global _CATALOGUE
    if _CATALOGUE is None:
        _CATALOGUE = Catalogue.load(CAT)
    return _CATALOGUE


def card(name: str, **kw: Any) -> dict[str, Any]:
    d = {"name": name, "id": kw.pop("id", f"p{next(_ids)}")}
    e = catalogue().get(name) or {}
    if "rules" not in kw and e.get("rules"):
        d["rules"] = list(e["rules"])
    if "mana_cost" not in kw and e.get("mana_cost"):
        d["mana_cost"] = e["mana_cost"]
    d.update(kw)
    return d


def land(name: str, tapped: bool = False, **kw: Any) -> dict[str, Any]:
    return card(name, tapped=tapped, rules=kw.pop("rules", BASIC_RULES.get(name, ["{T}: Add {C}."])), is_land=True, **kw)


def creature(name: str, power: int = 1, toughness: int = 1, tapped: bool = False, sick: bool = False,
             **kw: Any) -> dict[str, Any]:
    return card(name, tapped=tapped, summoning_sick=sick, power=str(power), toughness=str(toughness), **kw)


def player(name: str, *, life: int = 40, me: bool = False, battlefield=(), hand=(), commanders=(), active: bool = False,
           graveyard=(), hand_size: int | None = None, library: int = 60, exile=()) -> dict[str, Any]:
    d = {"name": name, "life": life, "is_you": me, "is_active": active,
         "hand_size": len(hand) if hand_size is None else hand_size, "library_size": library,
         "commanders": list(commanders), "battlefield": list(battlefield), "graveyard": list(graveyard)}
    if exile:
        d["exile"] = list(exile)
    if me:
        d["hand"] = list(hand)
    return d


def opps(hand_size: int = 0, **kw: Any) -> list[dict[str, Any]]:
    return [player("Opp1", hand_size=hand_size, **kw), player("Opp2", hand_size=hand_size),
            player("Opp3", hand_size=hand_size)]


def request(*, me: dict[str, Any], opps: list[dict[str, Any]], choices=(), response_type: str = "select",
            action_type: str = "GAME_SELECT", message: str = "Play spells and abilities", turn: int = 9,
            step: str = "PRECOMBAT_MAIN", active: str | None = None, stack=None, mana_pool=None,
            **legal_kw: Any) -> DecisionRequest:
    if mana_pool:
        me = dict(me, mana_pool=mana_pool)
    obs = {"board": [me] + list(opps),
           "untapped_lands": sum(1 for p in me["battlefield"] if p.get("is_land") and not p.get("tapped"))}
    if stack:
        obs["stack"] = list(reversed(stack))   # tests list the stack bottom to top; the engine sends it top first
    legal = LegalSpec(response_type=response_type, choices=list(choices), **legal_kw)
    return DecisionRequest(game_id="t", seat=0, player_name=me["name"], seq=1, action_type=action_type,
                           message=message, context=f"T{turn}", turn=turn, step=step,
                           active_player=active or me["name"], observation=obs, legal=legal)


def cast(name: str, cid: str, action: str = "cast") -> dict[str, Any]:
    e = catalogue().get(name) or {}
    d = {"name": name, "id": cid, "action": action, "index": 0}
    if e.get("mana_cost"):
        d["mana_cost"] = e["mana_cost"]
    return d


def activate(name: str, cid: str, abilities: list[str]) -> dict[str, Any]:
    return {"name": name, "id": cid, "action": "activate", "index": 0, "playable_abilities": abilities}


def target_choice(name: str, cid: str) -> dict[str, Any]:
    return {"name": name, "id": cid, "index": 0}


DECKS = {"bluefarm": ["Kraum, Ludevic's Opus", "Tymna the Weaver"], "kinnan": ["Kinnan, Bonder Prodigy"],
         "sisay": ["Sisay, Weatherlight Captain"], "rogthras": ["Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"]}


def decklist(deck: str) -> tuple[list[str], list[str]]:
    cmd = DECKS[deck]
    text = (ROOT / f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8")
    cards = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line in ("Commander", "Deck"):
            continue
        q, _, n = line.partition(" ")
        if n not in cmd:
            cards.append(f"{q} {n}")
    return cmd, [f"1 {c} (commander)" for c in cmd] + cards


def agent(deck: str = "bluefarm", *, scs: bool = True, name: str = "Me", extra_cards: list[str] | None = None,
          params: dict[str, float] | None = None) -> CompetitivePlayer:
    cfg = AgentConfig.load(ROOT / "configs/agents/cca-001.toml")
    cfg.params["scs_enabled"] = 1.0 if scs else 0.0
    cfg.params.update(params or {})
    a = CompetitivePlayer(config=cfg, catalogue=catalogue())
    cmd, dl = decklist(deck)
    dl = dl + [f"1 {c}" for c in (extra_cards or [])]
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cmd), decklist=dl))
    return a


def decide(a: CompetitivePlayer, req: DecisionRequest):
    d = a.decide(req)
    assert validate(d.params, req.legal) is None, d.params
    return d


def staple_recs(a: CompetitivePlayer, req: DecisionRequest) -> list[Any]:
    """The staple specialist's own recommendations for a request (to test SCS in isolation)."""
    from commander_lab.agents.generalist.core import Context, classify_request
    from commander_lab.agents.generalist.view import build_view
    view = build_view(req, a.catalogue)
    view.stack = list(reversed(view.stack or []))   # as CompetitivePlayer.decide does (the engine sends the top first)
    ctx = Context(req=req, view=view, kind=classify_request(req), catalogue=a.catalogue, valuer=a.valuer,
                  profile=a.profile, config=a.config, memory=a.memory, seat_name=req.player_name)
    try:
        ctx.cedh = a._cedh_state(view)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        ctx.cedh = None  # type: ignore[attr-defined]
    sp = next(s for s in a.specialists if s.id == "staple")
    return sp.recommend(ctx)


def score_for(recs: list[Any], choice_id: str) -> float:
    return sum(r.score for r in recs if r.action.get("choice") == choice_id)


def me_player(hand, lands=("Underground Sea", "Island", "Swamp"), extra=(), graveyard=(), deck="bluefarm",
              life: int = 40, library: int = 60, exile=()) -> dict[str, Any]:
    return player("Me", me=True, hand=hand, battlefield=[land(n) for n in lands] + list(extra),
                  commanders=DECKS[deck], graveyard=graveyard, life=life, library=library, active=True, exile=exile)
