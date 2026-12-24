"""An answer is kept from a plan that wins after the opponent does, and a counter is not spent where it changes nothing
(csi/interact/keep.py, answers.py)."""

import json

from tests.test_answer_mode import ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/two-clocks.json").read_text(encoding="utf-8"))


def test_a_step_to_a_win_next_turn_waits_for_the_answer():
    """tr-r18 ia-seen-01 BlueFarm row 476: Tymna took the mana of Force of Negation while Kinnan had endless mana; Kinnan won first."""
    assert ask(pilot(), ROWS["force"]) == "pass"
