"""Training round 14, ia-fresh-05 (Sisay): a committed win looks again after a spell that may have been countered
(tests/fixtures/countered-piece-rows.json)."""

import copy
import json
from pathlib import Path

from tests.test_csi import _catalogue
from tests.test_pay_legal_mana import _agent, _decide, _me

PIECE = json.loads((Path(__file__).parent / "fixtures/countered-piece-rows.json").read_text(encoding="utf-8"))


def _follow(last, change=None):
    a = _agent(PIECE["f5-86"])
    for n in range(86, 94):
        _decide(a, copy.deepcopy(PIECE[f"f5-{n}"]))
    row = copy.deepcopy(PIECE[last])
    if change:
        change(row)
    return _decide(a, row)


def test_a_countered_piece_ends_the_plan_at_once():
    d = _follow("f5-96")
    assert not str(d.params.get("choice")).startswith("mana:"), d.rationale


def test_a_piece_that_arrived_lets_the_plan_go_on():
    selvala = {"name": "Selvala, Heart of the Wilds", "id": "p999", "tapped": False, "power": "2", "toughness": "3", "summoning_sick": True,
               "rules": _catalogue().get("Selvala, Heart of the Wilds")["rules"]}
    d = _follow("f5-96", lambda row: _me(row)["battlefield"].append(selvala))
    assert (d.rationale or "").startswith("[win]") and d.params["choice"] != "no"
