"""The pilot as a player of the lab: found by its config, and always with an answer the engine takes."""

import json
from pathlib import Path

import pytest
from desk import FIXTURES

from commander_lab.config import SeatConfig
from commander_lab.decisions import DecisionRequest, LegalSpec, validate
from commander_lab.factory import make_player
from commander_lab.pilot.player import PilotPlayer
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).parents[2]
CARDS = [{"id": "p1", "index": 0, "name": "Island", "target_type": "card"}, {"id": "p2", "index": 1, "name": "Sol Ring", "target_type": "card"}]
QUESTIONS = [
    ("GAME_ASK", "Something nobody has ever asked?", LegalSpec("boolean")),
    ("GAME_ASK", "Mulligan down to 6 cards?", LegalSpec("boolean")),
    ("GAME_ASK", "Pay {1}?", LegalSpec("boolean")),
    ("GAME_TARGET", "Select a strange thing", LegalSpec("index", CARDS, required=True, can_cancel=False)),
    ("GAME_TARGET", "Select a card to discard", LegalSpec("index", CARDS, required=True, can_cancel=False)),
    ("GAME_TARGET", "Select a card (1 more) to put on the bottom of your library", LegalSpec("index", CARDS, required=True, can_cancel=False)),
    ("GAME_CHOOSE_ABILITY", "Choose mode (selected 0 of 1, min 1): Unknown", LegalSpec("index", [{"index": 0, "description": "1. Draw"}])),
    ("GAME_CHOOSE_CHOICE", "Choose a card name", LegalSpec("index", [], respond_with="text=Name")),
    ("GAME_GET_AMOUNT", "How much?", LegalSpec("amount", min=2, max=5)),
    ("GAME_GET_MULTI_AMOUNT", "Divide", LegalSpec("multi_amount", items=[{}, {}], total_min=3, total_max=3)),
    ("GAME_CHOOSE_PILE", "Which pile?", LegalSpec("pile")),
    ("GAME_SELECT", "Select attackers", LegalSpec("select", CARDS, combat_phase="declare_attackers")),
    ("GAME_SELECT", "Select blockers", LegalSpec("select", CARDS, combat_phase="declare_blockers")),
    ("GAME_SELECT", "Play instants and activated abilities", LegalSpec("boolean")),
]


@pytest.mark.parametrize("commander", ["Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept", "Somebody Unknown"])
@pytest.mark.parametrize("kind, message, legal", QUESTIONS, ids=[q[1] for q in QUESTIONS])
def test_every_question_has_an_answer(kind: str, message: str, legal: LegalSpec, commander: str) -> None:
    d = json.loads((FIXTURES / "rogsi_turn3.json").read_text(encoding="utf-8"))
    seat = SeatConfig(name=d["player"], type="competitive", deck=ROOT, agent_config=ROOT / "configs" / "agents" / "pilot-v11.toml")
    player = make_player(None, seat, 3, ROOT, None)
    assert isinstance(player, PilotPlayer)
    player.on_game_start(SeatInfo("t", 3, d["player"], commander, [f"1 {n}" for n in d["deck"]]))
    req = DecisionRequest("t", 3, d["player"], 1, kind, message, "", d["turn"], d["step"], d["active_player"], d["observation"], legal)
    decision = player.decide(req)
    assert validate(decision.params, legal) is None and decision.rationale
    player.on_rejected(req, decision, "no")
    assert validate(player.decide(req).params, legal) is None
