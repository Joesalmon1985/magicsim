"""A mana tap the engine takes and that changes nothing is not sent for ever: one win plan after another began with it (an engine position of
26 Dec 2026: Mox Diamond shown on the battlefield, and truly in the graveyard; the same tap 350 times until the bench was stopped)."""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402
from scenario_rows import _player  # noqa: E402


def test_a_tap_that_changes_nothing_is_given_up():
    doc = json.loads((ROOT / "tests" / "fixtures" / "sisay-dead-tap.json").read_text(encoding="utf-8"))
    pilot, row, said = _player(doc, "ia"), doc["rows"][0], []
    for i in range(14):
        req = request_from_row(row | {"game_seq": row["game_seq"] + i, "decision_id": f"tap:{i}"})
        pilot.on_prompt(req)
        said.append(str(pilot.decide(req).params["choice"]))
    dead = "mana:p20"
    assert said[0] == dead                                  # the win it counts on, tried in good faith
    assert Counter(said)[dead] <= 5 and dead not in said[7:], said
