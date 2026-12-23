"""A committed win casts each spell for the cost its plan counted (tr-r13 ia-seen-05 row 110, here from the replay that won: Ragavan's {R} was floated for him,
the prompt for Dash was answered with {1}{R}, and the green it spent was missing for Sisay's next activation)."""

import copy
import json
from pathlib import Path

from tests.test_pay_legal_mana import _agent, _decide

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures/promised-cost-rows.json").read_text(encoding="utf-8"))
DASH, NORMAL = "0", "1"


def _row(n):
    return copy.deepcopy(ROWS[str(n)])


def test_a_step_of_the_promised_win_is_cast_for_its_normal_cost():
    a = _agent(_row(89))
    first = _decide(a, _row(89))
    assert first.params["choice"] == "p74" and "committed" in first.rationale
    assert _decide(a, _row(90)).params["choice"] == NORMAL


def test_another_spell_during_the_promised_win_keeps_its_free_cost():
    a = _agent(_row(89))
    _decide(a, _row(89))
    row = _row(90)
    row["message"] = "You may choose an alternative cost"
    row["legal"]["choices"] = [{"index": 0, "description": "Cast without paying its mana cost (source: Fierce Guardianship)"},
                               {"index": 1, "description": "Cast with no alternative cost: {2}{U}"}]
    assert _decide(a, row).params["choice"] == "0"


def test_without_a_promised_win_the_cost_is_the_advisers_call():
    d = _decide(_agent(_row(90)), _row(90))
    assert "committed win" not in d.rationale
