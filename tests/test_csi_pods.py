"""Replay tests from the four-deck pod rounds (brief strategy-planner-pods-v1): positions only a pod produces
(opposing stax, a long Kinnan loop under opposing interaction)."""

import json
from pathlib import Path

from tests.test_csi import _catalogue, _pick

ROOT = Path(__file__).resolve().parents[1]


def kinnan_agent(seat=0):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    a = CsiPlayer(catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=seat, name="Kinnan", commander=" + ".join(cmd), decklist=decklist))
    return a


def _row(key):
    from tests.test_competitive import _replay
    r = json.loads((ROOT / "tests/fixtures/pod-r1-kinnan.json").read_text(encoding="utf-8"))[key]
    req = _replay(r)
    req.player_name = "Kinnan"
    return r, req


def test_kinnan_loop_measures_the_pool_afresh_once_finale_is_found():
    # pod round 1 g02-230e row 487: sixteen Thrasios draws held the pool at 6-7; once Finale of Devastation was drawn
    # the build-up for X=34 from 3, 4, 5 read as 'three untaps without growth', the loop stopped and the staple spent
    # the pool on Grim Monolith
    r, req = _row("g02-487")
    a = kinnan_agent()
    a.memory.__dict__["csi_kinnan"] = {"turn": r["turn"], "pools": [7, 7, 7, 3, 4], "draws": 16, "steps": 120,
                                       "goal": (4, "for a Thrasios draw"), "tap": True}
    d = a.decide(req)
    assert _pick(r, d) == "Basalt Monolith" and "untap Basalt Monolith from the pool" in d.rationale, d.rationale


def test_collector_ouphe_switches_off_the_basalt_win():
    # pod round 1 g06-4d88 row 112: RogThras's Collector Ouphe stops artifacts' activated abilities; the 'verified'
    # kinnan_basalt_finale win cast Basalt Monolith with Grim Monolith's mana and the engine refused it three turns
    r, req = _row("g06-112")
    d = kinnan_agent().decide(req)
    assert "kinnan_basalt" not in d.rationale, d.rationale


def test_deafening_silence_allows_one_noncreature_spell_a_turn():
    # pod round 1 g05-274e row 390: Sisay's Deafening Silence; Transmute Artifact had been cast, and the plan's
    # Nature's Rhythm was never offered by the engine
    r, req = _row("g05-390")
    a = kinnan_agent(seat=1)
    a.memory.__dict__["csi_noncreature"] = (r["turn"], 1)
    d = a.decide(req)
    assert "Nature's Rhythm" not in d.rationale, d.rationale
    c = a.csi_last
    assert c is None or c.state.noncreature_left == 0


def test_consultation_is_never_cast_under_an_opposing_spell():
    # pod round 1 g02-230e row 177: Thassa's Oracle on the stack under two opposing Pacts of Negation; Demonic
    # Consultation cast in response exiled the library, the Oracle was countered and Blue Farm decked
    from tests.test_competitive import _replay
    from tests.test_csi import csi_agent
    r = json.loads((ROOT / "tests/fixtures/pod-r1-bluefarm.json").read_text(encoding="utf-8"))["bf-g02-177"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(r, d) == "Force of Will" and "protect our win" in d.rationale, d.rationale


def test_an_opponents_tax_trigger_does_not_drop_a_verified_win():
    # pod round 2 g06/g12/g13: Kinnan's verified wins were dropped as 'opponent interaction' for an opposing Mystic
    # Remora, Rhystic Study or The Queen of Dale trigger (the observation does not mark abilities: an item named
    # after a permanent on its owner's battlefield is that permanent's trigger). A spell still stops the plan
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=("Basalt Monolith",), sources=(), my_turn=True, sorcery=False)
    plan = TurnPlan(turn=4, objective="verified win", kind="victory",
                    steps=[Step(Act("cast", "Basalt Monolith"), s, s)])
    remora = [{"owner": "Sisay", "name": "Mystic Remora"}]
    mv = next_action(plan, s, [], remora, "Kinnan", None, lambda c, a, s: [], frozenset({"Mystic Remora"}))
    assert mv.kind == "pass" and "Mystic Remora" in mv.reason, mv
    fow = [{"owner": "Sisay", "name": "Force of Will"}]
    assert next_action(plan, s, [], fow, "Kinnan", None, lambda c, a, s: [], frozenset({"Mystic Remora"})).kind == "abandon"
    skite = [{"owner": "Sisay", "name": "Spellskite"}]
    assert next_action(plan, s, [], skite, "Kinnan", None, lambda c, a, s: [], frozenset({"Spellskite"})).kind == "abandon"


def test_an_opponents_intuition_gets_the_least_dangerous_card():
    # Joe's human pod game 2 (17 Dec 21:30, read-only play run): Sisay chose Voice of Victory for Joe's Intuition out
    # of Diabolic Intent, Into the Flood Maw and Voice of Victory (its tutor-target logic picked the best card for
    # itself); Voice then shielded Joe's Oracle win. The seat's own decision record, nothing privileged
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/human-g2-sisay.json").read_text(encoding="utf-8"))["sisay-353"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "Sisay"
    d = a.decide(req)
    names = {c["id"]: c["name"] for c in r["legal"]["choices"]}
    assert names[d.params["choice"]] == "Into the Flood Maw", d.rationale
