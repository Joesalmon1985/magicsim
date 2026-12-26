"""Kinnan draws the deck, and opposing taxes are paid while a loop runs (Joe, 19 Dec 2026).

Joe: "Once it's got the Basalt monolith combo online with Thrasios out, there is no reason not to just draw the whole
deck ... play all the creatures they can saving 2 green for finale, and then cast finale for 100." And on the same
game: the opponents' Smothering Tithe Treasures "would have allowed sisay to win themselves".

Rows from c145 (play-20261219-141219/20261219-141328-g01-c145, Kinnan seat, csi-001-goldfish on tp-b8 f6232f2),
tests/fixtures/c145-kinnan.json. What happened: Kinnan had Basalt Monolith and Thrasios; from row 117 every Thrasios
draw put two opposing Smothering Tithe triggers on the stack, CSI's Kinnan step stood aside whenever the stack was not
all ours, and the reference executor dug on, answering all 30 'Pay {2}?' prompts 'no' (about 30 Treasures). It drew
Finale (row 376) and stopped; at row 435 the card model saw no engine (Basalt untapped is no model source and the
pool held under 3), so nothing ran, and the advisers cast Simic Signet, Seedborn Muse and Rhystic Study (rows 435-438)
and Kinnan attacked for 2.
"""

from __future__ import annotations

import pytest
import copy
import inspect
import json
from pathlib import Path

from commander_lab.agents.csi import cushion
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import DecisionRequest, LegalSpec

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/c145-kinnan.json").read_text(encoding="utf-8"))


def _agent(cfg="csi-001-goldfish"):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml"))
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=2, name="Kinnan", commander=ROWS["_commander"],
                             decklist=ROWS["_decklist"]))
    return a


def _req(row, seq=5):
    names = set(inspect.signature(LegalSpec).parameters)
    legal = LegalSpec(**{k: v for k, v in row["legal"].items() if k in names})
    return DecisionRequest(game_id="replay", seat=2, player_name="Kinnan", seq=seq, action_type=row["decision_type"],
                           message=row["message"], context=row["context"], turn=row["turn"], step=row["step"],
                           active_player=row["active_player"], observation=row["observation"], legal=legal)


def _pick(row, d):
    cid = d.params.get("choice")
    return next((c.get("name") for c in row["legal"]["choices"] if c.get("id") == cid), cid)


def _me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


@pytest.mark.fallback_loop
def test_c145_114_a_thrasios_draw_keeps_its_two_tithe_taxes_in_the_pool():
    """Row 114: pool 7, Basalt tapped (its untap 3 kept): the recorded draw spent 4 and left nothing for the two {2}
    Tithe taxes the draw triggers. Now the loop first grows the pool to 4 + 4 + 3."""
    row = ROWS["114"]
    d = _agent().decide(_req(row))
    assert _pick(row, d) == "Basalt Monolith" and "opposing tax" in d.rationale and "goal 8" in d.rationale, \
        d.rationale


def test_c145_117_tithe_triggers_on_the_stack_do_not_hand_the_dig_to_the_reference():
    """Row 117: two opposing Tithe triggers on the stack, pool 3, Basalt tapped. CSI's step returned nothing (the
    stack was not all ours) and the reference executor ran the dig from here on. Now CSI builds the pool to cover
    both taxes and the untap before they resolve."""
    row = ROWS["117"]
    d = _agent().decide(_req(row))
    assert "[csi] Kinnan loop" in d.rationale and "for the opposing taxes (4)" in d.rationale, d.rationale
    # with the taxes covered it lets them resolve
    r2 = copy.deepcopy(row)
    _me(r2)["mana_pool"] = {"C": 10}
    d = _agent().decide(_req(r2))
    assert d.params.get("choice") == "no" and "pays the opposing taxes" in d.rationale, d.rationale


def test_c145_378_the_tithe_is_paid_from_the_pool_while_the_loop_runs():
    """Row 378: 'Pay {2} to prevent this effect?' (Smothering Tithe, Sisay's), pool 3. Recorded: 'no' (a Treasure for
    Sisay, 30 times this turn). With the loop running (row 377 first) it is paid from the pool beyond the loop's own
    requirement.

    M2 (round 9 fresh-09 row 206, fresh-11 rows 492-551): Basalt Monolith is tapped here, so the pool's 3 are its untap.
    Paying {2} from them left the loop dead ('Basalt Monolith is tapped and the pool (0) cannot pay its untap'): the
    tax is now declined with 3 floating, and paid once the pool holds the untap and the tax."""
    a = _agent()
    a.decide(_req(ROWS["377"], seq=5))
    d = a.decide(_req(ROWS["378"], seq=6))
    assert d.params == {"choice": "no"} and "Basalt Monolith's untap" in d.rationale, d.rationale
    a = _agent()
    a.decide(_req(ROWS["377"], seq=5))
    r5 = copy.deepcopy(ROWS["378"])
    _me(r5)["mana_pool"] = {"C": 5}
    d = a.decide(_req(r5, seq=6))
    assert d.params == {"choice": "yes"} and "Smothering Tithe" in d.rationale and "untap" in d.rationale, d.rationale
    # no loop running this turn: the tax is left to the general advisers (declined, as before)
    d = _agent().decide(_req(ROWS["378"], seq=6))
    assert d.params == {"choice": "no"}, d.rationale


def test_tax_amount_reads_only_opposing_pay_prompts():
    from types import SimpleNamespace as NS
    row = ROWS["378"]
    stack = row["observation"]["stack"]
    ctx = NS(kind="ask", req=NS(message=row["message"]), view=NS(stack=stack, me=NS(name="Kinnan")))
    assert cushion.tax_amount(ctx) == 2
    ours = [dict(stack[0], owner="Kinnan")]
    assert cushion.tax_amount(NS(kind="ask", req=NS(message=row["message"]), view=NS(stack=ours, me=NS(name="Kinnan")))) is None
    assert cushion.tax_amount(NS(kind="ask", req=NS(message="Sacrifice a creature?"), view=NS(stack=stack, me=NS(name="Kinnan")))) is None


@pytest.mark.fallback_loop
def test_c145_435_the_engine_on_the_battlefield_runs_the_dig_not_the_advisers():
    """Row 435: Basalt untapped, pool 0, Finale in hand, 67 cards in the library. Recorded: Simic Signet by the ramp
    adviser (the card model saw no engine). Now CSI taps Basalt toward the next Thrasios draw (the deck is drawn
    first: the kill is this turn)."""
    row = ROWS["435"]
    d = _agent().decide(_req(row))
    assert _pick(row, d) == "Basalt Monolith" and "[csi] Kinnan loop" in d.rationale and "Thrasios draw" in \
        d.rationale, d.rationale


def _drawn(pool=120, signet=False):
    row = copy.deepcopy(ROWS["433"])
    me = _me(row)
    me["library_size"] = 0
    me["mana_pool"] = {"C": pool}
    # tr-r07acc gate fix: Finale needs the lethal split to kill every opponent past untapped blockers; this test's
    # subject is not the attack, so the opposing creatures are tapped (no blockers)
    for _pl in row["observation"]["board"]:
        if not _pl.get("is_you"):
            for _c in _pl["battlefield"]:
                _c["tapped"] = True
    for c in me["battlefield"]:
        if c["name"] == "Basalt Monolith":
            c["tapped"] = False
    if signet:
        me["battlefield"].append({"tapped": False, "name": "Simic Signet", "id": "p239",
                                  "rules": ["{1}, {T}: Add {G}{U}."]})
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Simic Signet"]
    return row


@pytest.mark.fallback_loop
def test_c145_433_with_the_deck_drawn_green_first_then_finale_at_x_100():
    """Row 433's board with the library drawn and 120 floating: Mana Confluence is the one untapped green source, so
    the engine's colourless casts Simic Signet for Finale's {G}{G}; with the Signet out, Finale at X = 100 (not the
    250 cushion), and the dig's stop is recorded."""
    row = _drawn()
    d = _agent().decide(_req(row))
    assert _pick(row, d) == "Simic Signet" and "for Finale of Devastation" in d.rationale, d.rationale
    dig = json.loads(d.plan)["kinnan_dig"]
    assert dig["stop"] == "library empty" and dig["tax_per_draw"] == 4, dig
    row = _drawn(signet=True)
    a = _agent()
    d = a.decide(_req(row))
    assert _pick(row, d) == "Finale of Devastation", d.rationale
    assert a.memory.__dict__["csi_kinnan"]["x"] == 100
    assert json.loads(d.plan)["cushion"]["target"] == {"C": 100}


def test_c145_438_no_rhystic_study_on_the_kill_turn():
    """Rows 437-438: Seedborn Muse and Rhystic Study were cast with Finale in hand. With the deck drawn, noncreature
    permanents other than Finale and its green rocks are vetoed."""
    row = copy.deepcopy(ROWS["438"])
    _me(row)["library_size"] = 0
    a = _agent()
    a.decide(_req(_drawn(), seq=4))                   # the dig's stop this turn
    d = a.decide(_req(row, seq=5))
    assert _pick(row, d) != "Rhystic Study", d.rationale


@pytest.mark.fallback_loop
def test_the_dig_and_the_x_100_build_stop_on_wall_time_before_the_stall_watchdog(monkeypatch):
    """Bench drawall-k3: 70 Thrasios draws took 618 s and the runner's stall watchdog (5 minutes in the goldfish and
    pod configs) cut the game off before the kill. The dig stops at kinnan_dig_seconds and, past
    kinnan_turn_seconds, Finale goes at the X the pool holds instead of building to 100."""
    monkeypatch.delenv("COMMANDER_LAB_DETERMINISTIC", raising=False)      # the wall clock is what it tests
    row = ROWS["435"]
    a = _agent()
    a.decide(_req(row, seq=4))                        # starts this turn's clock
    a.memory.__dict__["csi_kinnan"]["t0"] -= 1000     # the turn has run 1000 s
    d = a.decide(_req(row, seq=5))
    dig = json.loads(d.plan)["kinnan_dig"]
    assert dig["stop"].startswith("wall time") and dig["draws"] == 0, dig
    row = _drawn(pool=60, signet=True)               # lethal X (40) payable, short of 100
    a = _agent()
    a.decide(_req(row, seq=4))
    a.memory.__dict__["csi_kinnan"]["t0"] -= 1000
    d = a.decide(_req(row, seq=5))
    assert _pick(row, d) == "Finale of Devastation", d.rationale
    assert 10 <= a.memory.__dict__["csi_kinnan"]["x"] < 100, a.memory.__dict__["csi_kinnan"]


@pytest.mark.fallback_loop
def test_exact_replay_mode_counts_interactions_not_seconds(monkeypatch):
    """tr-r07live0013 g01: the dig stopped on wall time ("100 s of this turn spent") one decision apart in two runs of
    the same seed, and the games diverged. With COMMANDER_LAB_DETERMINISTIC=1 seconds no longer stop the dig or the
    X = 100 build; this turn's interactions do (kinnan_dig_interactions, kinnan_turn_interactions)."""
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    row = ROWS["435"]
    a = _agent()
    a.decide(_req(row, seq=4))
    a.memory.__dict__["csi_kinnan"]["t0"] -= 1000     # 1000 s of wall time: ignored
    d = a.decide(_req(row, seq=5))
    assert "wall time" not in json.dumps(json.loads(d.plan).get("kinnan_dig") or {}), d.plan
    a = _agent()
    a.decide(_req(row, seq=4))
    d = a.decide(_req(row, seq=400))                  # about 400 interactions into the turn
    from commander_lab.agents.csi import parts
    if parts.on("sources"):
        # Basalt Monolith and the Spirit Guide are mana there: the kill is proved but for the tramplers Thrasios finds, so the dig has its own
        # bound (kinnan_dig_find_interactions, 900), and stops there
        assert "kinnan_dig" not in json.loads(d.plan)
        d = a.decide(_req(row, seq=950))
    dig = json.loads(d.plan)["kinnan_dig"]
    assert dig["stop"].startswith("turn length") and dig["interactions"] > (900 if parts.on("sources") else 300), dig
    row = _drawn(pool=60, signet=True)               # lethal X (40) payable, short of 100
    a = _agent()
    # the X = 100 build itself (since tr-r07acc it stops at a lethal X with enough attackers unless this is 0)
    a.config.params["kinnan_cushion_stop_at_lethal"] = 0
    a.decide(_req(row, seq=4))
    a.memory.__dict__["csi_kinnan"]["t0"] -= 1000     # wall time ignored: the X = 100 build goes on
    d = a.decide(_req(row, seq=5))
    assert _pick(row, d) != "Finale of Devastation", d.rationale
    a = _agent()
    a.config.params["kinnan_cushion_stop_at_lethal"] = 0
    a.decide(_req(row, seq=4))
    d = a.decide(_req(row, seq=700))                  # past kinnan_turn_interactions (540)
    assert _pick(row, d) == "Finale of Devastation", d.rationale
    assert 10 <= a.memory.__dict__["csi_kinnan"]["x"] < 100, a.memory.__dict__["csi_kinnan"]
