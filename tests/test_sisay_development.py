"""Sisay's development planner (commander_lab/agents/csi/sisay_dev.py), on real rows of training round 2.

Fixtures (tests/fixtures/sisay-development.json) are recorded decisions cut from runs/tr-r02-*; each row keeps its
source in ``_source``. They are replayed through the whole CSI-001-basic pilot, as tests/test_sisay_loop_convert.py
does.
"""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-development.json").read_text(encoding="utf-8"))
LOOP_ROWS = json.loads((ROOT / "tests/fixtures/sisay-loop-convert.json").read_text(encoding="utf-8"))
SISAY = "Sisay, Weatherlight Captain"

@pytest.fixture
def old_plan(monkeypatch):
    """The search planner alone, which still answers where the exact-board plan (sis_ahead, round 11) has nothing sooner."""
    from commander_lab.agents.csi import sis_ahead
    monkeypatch.setattr(sis_ahead, "recommend", lambda *_a: ([], None))


def _agent(row):
    goldfish = "-gf-" in row.get("_source", "")
    cfg = "csi-001-basic-goldfish.toml" if goldfish else "csi-001-basic.toml"
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / cfg))
    a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on these boards: test_win_loops.py
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _decide(row):
    req = _replay(row)
    req.player_name = row["player"]
    d = _agent(row).decide(req)
    plan = json.loads(d.plan) if d.plan else {}
    return d, plan.get("sisay_dev")


def _picked(row, d):
    return next((c for c in row["legal"]["choices"] if c.get("id") == d.params.get("choice")), {})


def _is_search(c):
    return c.get("name") == SISAY and any("Search your library" in a for a in c.get("playable_abilities") or [])


def _land_first(row, d):
    """Training round 4 (S2): with the land drop unused the planner plays the land first; the plan's step follows."""
    return _picked(row, d).get("action") == "land" and "land drop first" in d.rationale


def _is_cast(c):
    return c.get("name") == SISAY and any(a.startswith("Cast ") for a in c.get("playable_abilities") or [])


def _board(row):
    """The planner's board model for ``row`` (captured inside a real decide call)."""
    from commander_lab.agents.csi import sisay_dev as sd
    seen = []
    real = sd.evaluate
    sd.evaluate = lambda spec, ctx: seen.append(sd.read_board(ctx)) or []
    try:
        req = _replay(row)
        req.player_name = row["player"]
        _agent(row).decide(req)
    finally:
        sd.evaluate = real
    return seen[-1]


# ---- stage 1: the model and the fetch-plan search -------------------------------------------------------------------

def test_payment_is_an_exact_colour_matching():
    from commander_lab.agents.csi.sisay_dev import ANY, GENERIC, Unit, pay
    duals = (Unit("BG"), Unit("RW"), Unit("GW"), Unit("C"), Unit("C"), Unit("UW"))
    wubrg = [Unit(c) for c in "WUBRG"]
    # 6265 row 246's next-turn lands: no W left once B, R, G and U are paid (the planner's reason to fetch Cradle)
    assert pay(duals, wubrg, 0) is None
    assert pay(duals + (Unit("G"),), wubrg, 0) is not None
    # a Treasure pays any colour; Kinnan's extra mana only generic
    assert pay((ANY, GENERIC, GENERIC), [Unit("W")], 2) == ()
    assert pay((GENERIC, GENERIC, GENERIC), [Unit("W")], 2) is None
    # Agatha's Soul Cauldron: any mana for a creature's ability
    assert pay((Unit("G"),) * 5, wubrg, 0, any_colour=True) == ()


def test_sisay_text_and_power_come_from_the_engine():
    """The search text as the engine reports it (a67a row 269), and the power the planner reads: the engine's 6
    (Derevi G W U, Ioreth U, Loki's Scepter R, Marvin colourless: four colours among her other legends, as the
    engine's own 'Colors among other legendary permanents' line says)."""
    row = ROWS["a67a-269"]
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    sisay = next(p for p in me["battlefield"] if p["name"] == SISAY)
    assert any("mana value less than {this}'s power, put that card onto the battlefield" in r for r in sisay["rules"])
    b = _board(row)
    assert b.sisay_out and b.power(b.colours) == int(sisay["power"]) == 6
    assert set(b.colours) == {"G", "W", "U", "R"}


def test_plan_on_6265_either_order_reaches_the_loop_board_in_one_turn():
    """g06-6265 row 246 (ia; Sisay power 6, Derevi out, Emiel and Gaea's Cradle in the library, six creatures). This
    test once required Cradle first: next turn's sources (Bayou B/G, Plateau R/W, Savannah G/W, Sol Ring, Tundra W/U)
    were read as paying no {W}{U}{B}{R}{G} after Emiel. That reading left out Chrome Mox, imprinted with Colossal
    Skyturtle ({G}{U}); with the Mox (tr-r08 e91e fix: sisay_convert.imprint_colours) next turn pays WUBRG either way,
    so both orders reach the loop board in one turn and the record's Emiel is the plan's pick."""
    from commander_lab.agents.csi import sisay_dev as sd
    b = _board(ROWS["6265-246"])
    assert frozenset("GU") in b.nxt                                    # Chrome Mox (Colossal Skyturtle)
    for first in ("Gaea's Cradle", "Emiel the Blessed"):
        plan = sd.search(b, first_fetch=b.library[first])
        assert plan.goal and plan.turns == 1, (first, plan.summary())
    want, plan = sd.best_fetch(b)
    assert want == "Emiel the Blessed" and plan.goal and plan.turns == 1


def test_plan_on_d27d_casts_sisay_then_fetches_the_loop():
    """g04-d27d row 86 (ia; Sisay in the command zone, Kinnan and Lotho out: power 6 on arrival). The record spent
    seven mana on Kinnan's dig. The plan: Sisay now, then Derevi and Emiel with a source that makes the pings'
    colours, one fetch a turn.

    M2 (round 9 g01-9ab1): the Gaea's Cradle board this test used to expect (Derevi, Emiel, Cradle with six creatures,
    the {B}{R} from Birds of Paradise, City of Brass and a fetched any-colour source) does not convert in
    sisay_convert's own simulation: Cradle makes green only, so each of the 39 pings needs Derevi blinks for Mount
    Doom, a black and a red source besides Cradle's refills (about 82 interactions a ping, over the 2990 budget). The
    planner now agrees with the executor and plans Selvala (her split makes {B}{R}) instead."""
    from commander_lab.agents.csi import sisay_dev as sd
    b = _board(ROWS["d27d-86"])
    plan = sd.search(b)
    assert plan.goal and plan.turns == 3
    assert plan.steps[0] == (0, "cast", SISAY)
    assert [s[2] for s in plan.steps[1:]] == ["Derevi, Empyrial Tactician", "Selvala, Heart of the Wilds",
                                              "Emiel the Blessed"]
    b.conv_model = None             # without the executor's model, the old colour rule: the Cradle board
    plan = sd.search(b)
    assert [s[2] for s in plan.steps[1:]] == ["Derevi, Empyrial Tactician", "Emiel the Blessed", "Gaea's Cradle"]


def test_plan_raises_power_before_the_loop_pieces_when_sisay_is_small():
    """g03-18cf row 84 (gf; no legends out: Sisay arrives at power 2). Derevi needs power 4 and Emiel 5, so the
    plan's first fetches are legends that add colours (Ragavan R: power 3; Lotho W B: power 5), found by the search;
    Gaea's Cradle comes from the hand as a land."""
    from commander_lab.agents.csi import sisay_dev as sd
    plan = sd.search(_board(ROWS["18cf-84"]))
    fetched = [n for _, k, n in plan.steps if k == "fetch"]
    assert plan.steps[0] == (0, "cast", SISAY)
    assert fetched == ["Ragavan, Nimble Pilferer", "Lotho, Corrupt Shirriff", "Derevi, Empyrial Tactician",
                       "Emiel the Blessed"], plan.summary()


# ---- stage 2: fetch targets and search activation -------------------------------------------------------------------

@pytest.mark.parametrize("key,recorded,planned", [
    ("7d53-1072", "Ioreth of the Healing House", "Mount Doom"),   # Derevi in hand, Emiel and Cradle out
    # Derevi, Emiel and Selvala (X = 6) out, opponents at 26: with Selvala as the loop's source (sisay_convert's
    # simulation kills) Mount Doom completes the board now; before Selvala was modelled the pick was Gaea's Cradle
    ("9d37-493", "Tyvar, Jubilant Brawler", "Mount Doom"),
    ("6265-246", "Emiel the Blessed", "Emiel the Blessed"),      # Chrome Mox's {G}{U} counted (see above)
])
def test_search_prompt_takes_the_plans_piece(key, recorded, planned):
    row = ROWS[key]
    assert row["message"].startswith("Select a legendary permanent card with mana value less than")
    assert _picked(row, type("D", (), {"params": row["decision"]})()).get("name") == recorded
    d, plan = _decide(row)
    assert _picked(row, d).get("name") == planned, d.rationale
    assert plan and plan["target"] == planned and plan["next"].startswith("fetch "), plan


def test_search_prompt_keeps_emiel_when_it_is_the_plans_piece():
    """a67a row 272: the recorded priority rationale named Tyvar (row 269) but the prompt took Emiel, which is also
    the plan's piece (reviewer's F-062 claim not borne out at the prompt).

    M2 (round 9 g01-9ab1, the planned-board check ``sisay_dev.planned_converts``): Derevi, Mount Doom, Gaea's Cradle
    with five creatures and one-shot black and red sources (Loki's Scepter, Underground Sea) do not convert in
    sisay_convert's own simulation ('1/29 pings ... no progress in 40 simulated steps'): Cradle makes green only. The
    plan's piece is now Selvala (her split makes {B}{R}), then Emiel; the prompt picks the plan's piece."""
    d, plan = _decide(ROWS["a67a-272"])
    assert _picked(ROWS["a67a-272"], d).get("name") == plan["target"] == "Selvala, Heart of the Wilds"


def test_payable_search_is_activated_for_the_plans_piece(old_plan):
    """1fb4 row 143 (gf; the first turn the engine offers the search): the record played a land and the search went
    unused all turn; now Sisay fetches Derevi with an intent naming it, and the plan is in the record."""
    row = ROWS["1fb4-143"]
    assert not _is_search(_picked(row, type("D", (), {"params": row["decision"]})()))
    d, plan = _decide(row)
    assert _is_search(_picked(row, d)) or _land_first(row, d), d.rationale
    assert "Sisay fetches Derevi, Empyrial Tactician" in d.rationale or _land_first(row, d)
    assert plan["next"] == "fetch Derevi, Empyrial Tactician" and plan["turns_to_loop"] == 1, plan


def test_a67a_search_names_emiel_one_fetch_from_the_loop(old_plan):
    """a67a row 269: Derevi and Mount Doom out, Emiel the missing piece. M2: with Gaea's Cradle the only repeatable
    source the executor's simulation does not convert (see the test above), so the plan fetches Selvala first and Emiel
    a turn later."""
    d, plan = _decide(ROWS["a67a-269"])
    assert _is_search(_picked(ROWS["a67a-269"], d))
    assert plan["steps"] == ["+0 fetch Selvala, Heart of the Wilds", "+1 fetch Emiel the Blessed"], plan


def test_no_activation_when_the_search_is_not_offered(old_plan):
    """1fb4 row 95 (gf): Sisay out, four mana, the engine offers no search. No activation, and with no loop board
    in sight the planner leaves the hand's bodies to the reference pilot (it chose Rhystic Study)."""
    row = ROWS["1fb4-95"]
    d, plan = _decide(row)
    assert not _is_search(_picked(row, d))
    assert d.params == row["decision"], d.rationale
    assert plan is not None and plan["goal"] is False


def test_loop_board_is_handed_to_sisay_convert_unchanged():
    """29ce row 254 (training round 1): Derevi and Emiel out, the executor fetches Mount Doom. The planner adds
    nothing."""
    from commander_lab.agents.csi import sisay_dev as sd
    row = dict(LOOP_ROWS["29ce-254"], _source="tr-r01-gf-seen-single")
    real = sd.evaluate
    calls = []

    def spy(spec, ctx):
        out = real(spec, ctx)
        calls.append(out)
        return out
    sd.evaluate = spy
    try:
        d, plan = _decide(row)
    finally:
        sd.evaluate = real
    assert "sisay convert: Sisay finds Mount Doom" in d.rationale
    assert plan is None and all(c == [] for c in calls)


def test_nothing_on_an_opponents_turn():
    d, plan = _decide(ROWS["a67a-266"])
    assert plan is None and d.params == {"choice": "no"}


# ---- stage 3: casting Sisay, upkeep tutors, hate pieces -------------------------------------------------------------

@pytest.mark.parametrize("key", ["5df3-36", "5df3-254", "5df3-514", "18cf-58", "d27d-86"])
def test_sisay_is_cast_when_the_engine_offers_her(key):
    """F-067 rows: the engine offered 'Cast Sisay' and the record cast something else (5df3: never cast in seven
    turns; 18cf: never cast in six; d27d: a seven-mana Kinnan dig)."""
    row = ROWS[key]
    assert any(_is_cast(c) for c in row["legal"]["choices"])
    assert not _is_cast(_picked(row, type("D", (), {"params": row["decision"]})()))
    d, plan = _decide(row)
    assert _is_cast(_picked(row, d)) or _land_first(row, d), d.rationale
    assert plan["next"] == f"cast {SISAY}", plan


def test_sisay_rule_prefers_a_mana_source_only_when_it_brings_the_first_fetch_sooner():
    """5df3 row 36: Relic of Legends ({3}) first gives no earlier fetch than Sisay now, so Sisay is cast. A
    hypothetical free any-colour rock (a stub, not a deck card) would: the next turn's {W}{U}{B}{R}{G} lacks only
    black, which it makes. Sol Ring adds two colourless and changes nothing. The comparison is the search's
    first-fetch turn."""
    from commander_lab.agents.csi import sisay_dev as sd
    b = _board(ROWS["5df3-36"])
    base = sd.search(b)
    relic = sd.Card("Relic of Legends", "{3}", 3, frozenset(), ("Artifact",), True)
    alt = sd.search(b, extra_now=(sd.ANY,), extra_next=(sd.ANY,), first_cast=relic)
    assert sd.first_fetch_turn(b, alt) >= sd.first_fetch_turn(b, base)
    ring = sd.Card("Sol Ring", "{1}", 1, frozenset(), ("Artifact",), False)
    c2 = (sd.COLOURLESS, sd.COLOURLESS)
    alt2 = sd.search(b, extra_now=c2, extra_next=c2, first_cast=ring)
    assert sd.first_fetch_turn(b, alt2) == sd.first_fetch_turn(b, base) == 2, (alt2.summary(), base.summary())
    stub = sd.Card("Any-colour rock (stub)", "{0}", 0, frozenset(), ("Artifact",), False)
    alt3 = sd.search(b, extra_now=(sd.ANY,), extra_next=(sd.ANY,), first_cast=stub)
    assert sd.first_fetch_turn(b, alt3) == 1, alt3.summary()


def test_draw_step_tutor_that_taps_sisays_mana_is_vetoed():
    """0db7 rows 66-67 (ia, turn 3 draw step): Vampiric Tutor ({B}) leaves {2}{W} for Sisay and stands; Enlightened
    Tutor ({W}) in response would leave two mana and no white, and Sisay waited until turn 6: now vetoed."""
    d66, _ = _decide(ROWS["0db7-66"])
    assert _picked(ROWS["0db7-66"], d66).get("name") == "Vampiric Tutor"
    d67, plan = _decide(ROWS["0db7-67"])
    assert _picked(ROWS["0db7-67"], d67).get("name") != "Enlightened Tutor", d67.rationale
    assert plan["held"] == "upkeep tutor"


def test_opposition_agent_blocks_searches_but_not_the_cast():
    """58eb row 150 and 5df3 row 514 (ia): BlueFarm's Opposition Agent on the battlefield. Every search of ours
    would hand BlueFarm the card: no activation; Sisay herself is still cast."""
    row = ROWS["58eb-150"]
    assert any(_is_search(c) for c in row["legal"]["choices"])
    d, plan = _decide(row)
    assert not _is_search(_picked(row, d))
    assert "Opposition Agent" in plan["reason"]
    d, plan = _decide(ROWS["5df3-514"])
    assert (_is_cast(_picked(ROWS["5df3-514"], d)) or _land_first(ROWS["5df3-514"], d)) \
        and "Opposition Agent" in plan["reason"]


def test_collector_ouphe_removes_artifact_mana():
    from commander_lab.agents.csi import sisay_dev as sd
    row = copy.deepcopy(ROWS["6265-246"])
    b = _board(row)
    opp = next(s for s in row["observation"]["board"] if not s.get("is_you"))
    opp["battlefield"].append({"name": "Collector Ouphe", "id": "p9999", "rules": ["Activated abilities of artifacts can't be activated."], "power": "2", "toughness": "2"})
    b2 = _board(row)
    assert sd.COLOURLESS in b.nxt and sd.COLOURLESS not in b2.nxt      # Sol Ring
