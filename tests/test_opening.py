"""The switch that gives a seat the opening hand of a recorded game."""

import json

import pytest

from commander_lab.agents.opening import RecordedOpening
from commander_lab.decisions import Decision, DecisionRequest, LegalSpec
from commander_lab.players.base import Player

CARDS = LegalSpec("index", [{"id": "p1", "name": "Sol Ring"}, {"id": "p2", "name": "Island"}])


class Always(Player):
    kind, strict_link = "competitive", True
    asked = 0

    def decide(self, req):
        self.asked += 1
        return Decision(params={"choice": "no"}, source="pilot")


def ask(message, legal):
    return DecisionRequest("t", 0, "me", 1, "GAME_ASK", message, "", 0, "", "me", {}, legal)


@pytest.fixture
def seat(tmp_path):
    rows = [("Mulligan for free, draw another 7 cards?", "yes", []), ("Mulligan down to 6 cards?", "yes", []),
            ("Select a card (1 more) to put on the bottom of your library", "p7", [{"id": "p7", "name": "Island"}]), ("Mulligan down to 5 cards?", "no", [])]
    path = tmp_path / "seat0.jsonl"
    path.write_text("\n".join(json.dumps({"turn": 0, "message": m, "decision": {"choice": c}, "legal": {"choices": o}}) for m, c, o in rows), encoding="utf-8")
    return RecordedOpening(Always(), path)


def test_the_recorded_hand_and_the_pilots_own_game(seat) -> None:
    yes_no = LegalSpec("boolean")
    assert seat.strict_link
    assert [seat.decide(ask(f"Mulligan {m}?", yes_no)).params["choice"] for m in ("for free, draw another 7 cards", "down to 6 cards")] == ["yes", "yes"]
    assert seat.decide(ask("Select a card (1 more) to put on the bottom of your library", CARDS)).params == {"choice": "p2"}        # by name
    assert seat.decide(ask("Mulligan down to 5 cards?", yes_no)).source == "opening"
    assert seat.decide(ask("Use effect of Sol Ring?", yes_no)).source == "pilot"
    assert seat.inner.asked == 5


def test_another_game_is_an_error(seat) -> None:
    with pytest.raises(ValueError):
        seat.decide(ask("Mulligan down to 6 cards?", LegalSpec("boolean")))
