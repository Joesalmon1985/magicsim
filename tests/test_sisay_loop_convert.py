"""Sisay's Derevi + Emiel loop converted to a Mount Doom kill (commander_lab/agents/csi/sisay_convert.py).

Rows are real decisions from training round 1 (runs/tr-r01-gf-seen-single): game 29ce seat 0 (turn 23: 501 decisions,
44 blinks, 114 green floated, no Mount Doom; the bridge's 500-interaction cap ended the turn) and game c617 seat 2
(turn 9: 39 blinks, 10 pings, the last blink untapped Mount Doom at the cap and the ping never came).
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-loop-convert.json").read_text(encoding="utf-8"))


def _agent(budget=None):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    if budget is not None:
        a.config.params["sisay_convert_budget"] = budget
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="Sisay", commander=" + ".join(cmd), decklist=decklist))
    return a


def _req(row):
    req = _replay(row)
    req.player_name = "Sisay"
    return req


def _ids(row):
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    return {p["name"]: p["id"] for p in me["battlefield"]}


def test_29ce_running_loop_fetches_mount_doom_and_keeps_answering_the_untap():
    """(i) 29ce row 254: pool G6, Sisay's search payable, Mount Doom still in the library. The reference engine
    blinked again (and six rows later a mid-stack Sisay search failed its payment, hiding the ability for the turn);
    the executor fetches Mount Doom now with an explicit mana plan, and the loop's own Derevi prompt is answered
    'yes' however often it repeats, instead of falling to the repeated-question decline."""
    a = _agent()
    row = ROWS["29ce-254"]
    d = a.decide(_req(row))
    sisay = next(c for c in row["legal"]["choices"] if c.get("name") == "Sisay, Weatherlight Captain")
    assert d.params.get("choice") == sisay["id"], d.rationale
    assert d.params.get("mana_plan"), d.rationale
    assert "sisay convert: Sisay finds Mount Doom" in d.rationale
    ask = ROWS["29ce-313"]
    for n in range(12):
        d = a.decide(_req(ask))
        assert d.params == {"choice": "yes"}, (n, d.rationale)


def _opponents(row, lives):
    row = copy.deepcopy(row)
    opps = [s for s in row["observation"]["board"] if not s.get("is_you")]
    for s, life in zip(opps, lives):
        s["life"] = life
    return row


def test_kill_count_pings_until_every_opponent_is_dead_or_abandons_with_a_reason():
    """(ii) c617 row 456 (Mount Doom ready, Bloom Tender untapped) with three opponents at 3, 7 and 12 life: the
    plan pings twelve times, until the last opponent is dead, not until the first or the highest-but-one; with
    the turn's interactions nearly spent the same position is abandoned with the arithmetic in the reason."""
    row = _opponents(ROWS["c617-456"], [3, 7, 12])
    d = _agent(budget=5000).decide(_req(row))
    assert d.params.get("choice") == _ids(row)["Mount Doom"], d.rationale
    assert "kills every opponent: 12/12 pings" in d.rationale, d.rationale

    from commander_lab.agents.csi import sisay_convert as sc

    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *a, **k: seen.append((m, real(m, *a, **k))) or seen[-1][1]
    try:
        _agent(budget=5000).decide(_req(row))
    finally:
        sc.simulate = real
    m, plan = seen[-1]
    assert sorted(m.lives) == [3, 7, 12] and m.need == 12
    assert plan.win and plan.pings == 12

    # a partial kill still pings (damage stays): 30 interactions fit one ping of the twelve
    d = _agent(budget=30).decide(_req(row))
    assert d.params.get("choice") == _ids(row)["Mount Doom"], d.rationale
    assert "does not kill: 1/12 pings" in d.rationale and "interaction budget" in d.rationale, d.rationale
    # not even one ping fits: abandoned, with the reason recorded
    a = _agent(budget=4)
    d = a.decide(_req(row))
    mem = a.memory.__dict__["sisay_convert"]
    assert not mem["active"] and mem["reason"].startswith("interaction budget: 0 of 12"), mem
    assert d.params.get("choice") != _ids(row)["Mount Doom"] or "sisay convert" not in d.rationale


def test_c617_last_cycle_untaps_mount_doom_instead_of_a_land():
    """(iii) c617 row 943 with one blink and one ping of interactions left (17 with this decision): the recorded engine tapped Bloom
    Tender and untapped Bayou, then spent its next (and last) blink untapping Mount Doom at the cap: one cycle
    short. The executor pays the blink from the pool (keeping red), untaps Mount Doom, and the ping can be paid by
    Bloom Tender."""
    row = ROWS["c617-943"]
    assert "untap Bayou" in row["rationale"]
    d = _agent(budget=17).decide(_req(row))
    emiel = next(c for c in row["legal"]["choices"] if c.get("name") == "Emiel the Blessed")
    assert d.params.get("choice") == emiel["id"], d.rationale
    assert "untap Mount Doom" in d.rationale and "1/10 pings" in d.rationale, d.rationale
    assert "RED" not in d.params.get("mana_plan", ""), d.params
