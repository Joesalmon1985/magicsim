"""The four pilot mistakes from the 16 Dec four-pilot games (brief LEL-001), replayed from the recorded decisions
(tests/fixtures/pod-20261216-bluefarm.json, from runs/sim-20261216-225057 g01 and runs/sim-20261216-225529 g01)."""

from tests.test_csi import _row, csi_agent

FX = "pod-20261216-bluefarm.json"


def test_chain_of_vapor_copy_never_costs_a_needed_land():
    # game 1, own turn 3: three lands, none in hand; it sacrificed Badlands to copy Chain of Vapor and stayed on two
    r, req = _row(FX, "chain")
    d = csi_agent().decide(req)
    assert d.params == {"choice": "no"}, d.rationale


def test_a_commander_exiled_until_the_end_step_stays_in_exile():
    # game 1, own turn 5: Touch the Spirit Realm's channel exiled Tymna until the next end step; "yes" sent her to
    # the command zone, so she never came back for free
    r, req = _row(FX, "tymna")
    d = csi_agent().decide(req)
    assert d.params == {"choice": "no"}, d.rationale


def test_the_loop_draw_is_refused():
    # game 2: every pilot accepted XMage's "Draw game because of infinite looping?" during Kinnan's winning loop
    r, req = _row(FX, "loop")
    d = csi_agent().decide(req)
    assert d.params == {"choice": "no"}, d.rationale


def test_a_visible_combo_on_the_stack_is_countered_even_by_pitching_a_lone_oracle():
    # game 2, Kinnan's turn 6: Basalt Monolith on the stack with Kinnan in play; Force of Negation was reserved
    r, req = _row(FX, "fon")
    d = csi_agent().decide(req)
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    assert names[str(d.params.get("choice"))] == "Force of Negation", d.rationale


def test_commander_zone_rules():
    import re
    from commander_lab.agents.csi.specialist import COMMAND_ZONE
    assert COMMAND_ZONE.match("Move Kinnan, Bonder Prodigy to command zone instead of your hand?").group(3) == "hand"
    assert COMMAND_ZONE.match("Move Tymna the Weaver to the command zone or leave it in current zone (GRAVEYARD)?")\
        .group(2) == "GRAVEYARD"
