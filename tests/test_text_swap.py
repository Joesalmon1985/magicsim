"""An exchange of text boxes (Deadpool, Trading Card) and Kinnan's extra mana after its twin is spent: training round 13, a goldfish game
Sisay lost to Kinnan by one turn. Rows 49 and 64 are the engine's own, from the replay in which the swap was made and won on turn 5."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

from commander_lab.agents.csi import win_chain as C
from tests.test_pay_legal_mana import _agent, _decide

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/text-swap-rows.json").read_text(encoding="utf-8"))
KINNAN = "p7"


def _row(n):
    return copy.deepcopy(ROWS[str(n)])


def _foes(row, keep):
    for q in row["observation"]["board"]:
        if not q.get("is_you"):
            q["battlefield"] = [p for p in q.get("battlefield") or [] if p.get("power") is None or keep(p)]
    return row


def test_the_text_that_doubles_our_mana_is_taken():
    row = _row(48)
    a = _agent(row)
    d = _decide(a, row)
    assert d.params["choice"] == "yes" and "Kinnan" in d.rationale
    assert _decide(a, _row(49)).params["choice"] == KINNAN


def test_a_text_that_costs_its_controller_is_not_taken():
    row = _foes(_row(48), lambda p: p["id"] == KINNAN)
    p = next(p for q in row["observation"]["board"] for p in q["battlefield"] if p["id"] == KINNAN)
    p["name"], p["rules"] = "Deadpool, Trading Card", ["At the beginning of your upkeep, you lose 3 life."]
    assert _decide(_agent(row), row).params["choice"] == "no"


def test_no_creature_of_theirs_no_swap():
    row = _foes(_row(48), lambda p: False)          # Sisay is the only other creature: our own text is not given away
    assert _decide(_agent(row), row).params["choice"] == "no"


def test_the_board_after_the_swap_wins_this_turn():
    row = _row(64)
    d = _decide(_agent(row), row)
    assert "committed" in d.rationale and d.params["choice"].startswith("mana:")


def test_without_the_taken_text_the_same_board_does_not_win():
    row = _row(64)
    for q in row["observation"]["board"]:
        for p in q["battlefield"]:
            if q.get("is_you") and p["name"].startswith("Deadpool"):
                p["rules"] = [r for r in p["rules"] if "nonland permanent" not in r]
    assert "committed" not in _decide(_agent(row), row).rationale


# ---- the extra mana of a tap ------------------------------------------------------------------------------------------

def _state(pool):
    s = C.State.__new__(C.State)
    for k in C.State.__slots__:
        setattr(s, k, None)
    s.pool, s.tapped, s.life = list(pool), frozenset(), 40
    s.info = SimpleNamespace(limited=())         # the search's states always have a board: Chain starts them with one
    return s


def _pays(pool, *costs):
    p = C.Payer(_state(pool), (), None)
    return all(p.pay(tuple(C.BIT[c] for c in cost), 0, [], []) for cost in costs)


TAP = [C.ANY, C.ANY | C.ECHO]


def test_the_extra_mana_pays_the_colour_its_twin_paid():
    assert _pays(TAP, "U", "U")
    assert not _pays(TAP, "U", "R")                 # near miss: it is mana of the colour the tap made
    assert _pays(TAP * 2, "UR", "UR")
    assert not _pays(TAP * 2, "UR", "UG")


def test_in_one_cost_it_still_needs_its_twin():
    assert _pays(TAP, "UU") and not _pays(TAP, "UR")


def test_a_legend_tapped_for_relic_beside_it_adds_nothing_and_takes_nothing():
    legend = C.Src("legend", (C.ANY,))
    p = C.Payer(_state(TAP), (), None)
    assert p.pay((C.BIT["U"], C.BIT["R"]), 0, [legend], [])         # the tap's own unit pays one, the legend the other
    assert p.st.pool in ([C.BIT["U"]], [C.BIT["R"]])                # what was added is the one colour the tap paid
    p = C.Payer(_state([C.ANY | C.ECHO]), (), None)
    assert p.pay((C.BIT["R"],), 0, [legend], []) and p.st.pool == [C.ANY | C.ECHO]


def test_every_state_of_the_search_has_its_board():
    row = _row(64)
    seen, copied = [], C.State.copy

    def look(self):
        seen.append(self.info)
        return copied(self)
    C.State.copy = look
    try:
        _decide(_agent(row), row)
    finally:
        C.State.copy = copied
    assert len(seen) > 20 and all(isinstance(i, C.Info) for i in seen)
