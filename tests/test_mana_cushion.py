"""The mana cushion and Finale of Devastation at large X (Joe, 19 Dec 2026; commander_lab/agents/csi/cushion.py), and
the round-7 payment faults of the same family (tests/fixtures/mana-cushion.json, rows cut from the seat's own
decision records, each with its `source`):

- tr-r07 ia bf9e Sisay1 rows 366-368: Sisay's executor called 'Mount Doom ping 1/28' payable, counting Mox Amber
  ('any color among legendary creatures and planeswalkers you control') as a red source; the engine's colour prompt
  offered blue, green and white, the ping's payment failed and the bridge hid Mount Doom for the turn.
- tr-r07 ia d0d9 RogThras2 rows 375-385: 'Finale of Devastation X=20 ... 9 attackers for 5 needed' was paid by
  tapping Rograkh, Shang-Chi, Eternal Witness, Enduring Vitality and others through Cryptolith Rite; after Finale
  fetched Samut, Sol Ring's payment tapped Samut; only Collector Ouphe attacked.
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.competitive.combo import INTENT, intent
from commander_lab.agents.csi import cushion
from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi import sisay_convert as sc
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/mana-cushion.json").read_text(encoding="utf-8"))
SISAY = json.loads((ROOT / "tests/fixtures/sisay-loop-convert.json").read_text(encoding="utf-8"))


def _agent(row, deck, config="csi-001-basic.toml", budget=2990):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / config))
    a.config.params["sisay_convert_budget"] = budget
    a.config.params["kill_turn_budget"] = budget  # no verified-kill extra (csi/killbudget.py)
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    if deck == "sisay":
        a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on this board: test_win_loops.py
    return a


def _req(row, seq=1):
    req = _replay(row)
    req.player_name = row["player"]
    req.seq = seq
    return req


def _names(row):
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    return {p["id"]: p["name"] for p in me["battlefield"]}


def _choice_name(row, d):
    return {c.get("id"): c.get("name") for c in row["legal"]["choices"]}.get(d.params.get("choice"))


# ---- the shared rule -------------------------------------------------------------------------------------------------

def test_cushion_target_budget_and_finale_x():
    assert cushion.target("G") == {"G": 50}
    assert cushion.target("BRG") == {"B": 50, "R": 50, "G": 50}
    assert cushion.target("C") == {"C": 250} and cushion.target("") == {"C": 250}
    assert cushion.short({"C": 100, "G": 20}, {"C": 250}) == {"C": 130}
    assert cushion.keep_building({"G": 10}, {"G": 50}, 1000, 10, 50) == (True, "")
    assert cushion.keep_building({"G": 50}, {"G": 50}, 1000, 10, 50) == (False, "cushion reached")
    go, why = cushion.keep_building({"G": 10}, {"G": 50}, 95, 10, 50)
    assert not go and why.startswith("interaction budget")
    assert cushion.finale_x(800, [40, 33]) == 500
    assert cushion.finale_x(293, [40]) == 293
    assert cushion.finale_x(9, [5]) == 0 and cushion.finale_x(30, [31]) == 0


# ---- Sisay ----------------------------------------------------------------------------------------------------------

def test_bf9e_366_mox_amber_is_no_red_source_so_no_phantom_ping():
    """Row 366: pool U1 G3, Bayou ({B}) and Mox Amber untapped, the legends are Derevi, Emiel, Kinnan, Sisay and The
    Queen of Dale (white, blue, green). The recorded executor pinged ({"auto_tap": true}) with Mox Amber as the red;
    the prompt at row 368 offered Blue, Green, White. Now Mox Amber makes only the legends' colours and no ping is
    planned that the board cannot pay."""
    row = ROWS["bf9e-366"]
    assert row["decision"] == {"choice": "p334", "auto_tap": True}            # the recorded ping
    assert [c["description"] for c in ROWS["bf9e-368"]["legal"]["choices"]] == ["Blue", "Green", "White"]
    a = _agent(row, "sisay")
    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *x, **k: seen.append((m, real(m, *x, **k))) or seen[-1][1]
    try:
        d = a.decide(_req(row))
    finally:
        sc.simulate = real
    m, plan = seen[0]
    amber = next(s for s in m.sources if s.name == "Mox Amber")
    assert "R" not in amber.colours and "B" not in amber.colours, amber.colours
    assert {"W", "U", "G"} <= set(amber.colours)
    assert _choice_name(row, d) != "Mount Doom", d.rationale
    assert not plan.win and plan.pings == 0, plan.summary()


def test_ping_colour_prompt_is_answered_with_the_pips_it_pays():
    """The ping's automatic payment taps an any-colour source and asks 'Pick a mana color': the executor answers the
    pip it is for (black or red), not the general [mana] handler's first colour (row 368 answered choice 0)."""
    row = copy.deepcopy(ROWS["bf9e-368"])
    row["legal"]["choices"] = [{"index": 0, "description": "Blue"}, {"index": 1, "description": "Red"},
                               {"index": 2, "description": "White"}]
    a = _agent(row, "sisay")
    mem = a.memory.__dict__
    mem[sc.MEM] = {"key": [row["turn"], row["active_player"]], "seq0": 0, "n": 0, "active": True, "reason": "",
                   "steps": 3, "colours": [], "ping_colours": ["B", "R"], "split": None, "untap_pid": ""}
    mem[INTENT] = dict(intent(sc.DOOM, "damage to each opponent"), by=sc.MEM, step=3, turn=row["turn"])
    d = a.decide(_req(row))
    assert d.params == {"choice": "1"}, d.rationale
    assert "ping's payment" in d.rationale


def _sisay_req(key, lives):
    row = copy.deepcopy(SISAY[key])
    for s, life in zip([s for s in row["observation"]["board"] if not s.get("is_you")], lives):
        s["life"] = life
    req = _replay(row)
    req.player_name = "Sisay"
    return row, req


def _sisay_agent(budget):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    a.config.params["sisay_convert_budget"] = budget
    a.config.params["kill_turn_budget"] = budget  # no verified-kill extra (csi/killbudget.py)
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="Sisay", commander=" + ".join(cmd), decklist=decklist))
    a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on these boards: test_win_loops.py
    return a


def test_sisay_builds_the_cushion_before_the_first_ping_then_kills():
    """c617 row 456 (Mount Doom ready, Selvala at X=7 and Bloom Tender untapped), opponents at 3, 7 and 12: with the
    cushion the first step is a Derevi blink untapping Selvala, not the ping; the plan pings only after black and
    red hold 50 each (green and white, which this loop does not grow, are recorded as short), and still kills every
    opponent within the interactions."""
    row, req = _sisay_req("c617-456", [3, 7, 12])
    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *x, **k: seen.append((m, real(m, *x, **k))) or seen[-1][1]
    try:
        d = _sisay_agent(2990).decide(req)
    finally:
        sc.simulate = real
    assert "blink Derevi, untap Selvala" in d.rationale, d.rationale
    m, plan = next(x for x in seen if x[0].cushion)
    assert plan.win and plan.pings == 12, plan.summary()
    first_ping = next(i for i, st in enumerate(plan.steps) if st[0] == "ping")
    assert first_ping > 20 and all(st[0] == "blink" for st in plan.steps[:first_ping])
    assert plan.cushion["reached"]["B"] >= 50 and plan.cushion["reached"]["R"] >= 50, plan.cushion
    assert plan.cushion["stop"].startswith("the loop makes no more"), plan.cushion
    rec = json.loads(d.plan)["cushion"]
    assert rec["deck"] == "sisay" and rec["target"]["B"] == 50, rec


def test_sisay_cushion_colours_the_loop_cannot_make_are_not_chased_again():
    """Bench cush-s1 (XMage, 19 Dec 2026) rows 35-1068: black and red passed 50 but every new plan spent six more
    blinks on green (Selvala's {G} eats it) before its first ping, so every live step was a blink and Mount Doom
    never fired. The first plan of the turn records the colours the loop does not make; later plans that turn
    leave them out, and with black and red at 60 the next step is the ping."""
    row, req = _sisay_req("c617-456", [3, 7, 12])
    a = _sisay_agent(2990)
    a.decide(req)
    dead = a.memory.__dict__["sisay_cushion_dead"]
    assert "G" in dead["colours"] and "B" not in dead["colours"] and "R" not in dead["colours"], dead
    row2 = copy.deepcopy(row)
    me = next(p for p in row2["observation"]["board"] if p.get("is_you"))
    me["mana_pool"] = {"B": 60, "R": 60}
    req2 = _replay(row2)
    req2.player_name = "Sisay"
    d = a.decide(req2)
    assert "sisay convert: Mount Doom ping 1/" in d.rationale, d.rationale


def test_sisay_cushion_never_spends_the_kills_interactions():
    """The same board with 450 interactions left: the kill alone needs 368 (its own simulation without the cushion),
    so the cushion stops after a blink or so ('interaction budget') and the plan still kills every opponent."""
    row, req = _sisay_req("c617-456", [3, 7, 12])
    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *x, **k: seen.append((m, real(m, *x, **k))) or seen[-1][1]
    try:
        _sisay_agent(450).decide(req)
    finally:
        sc.simulate = real
    m, plan = next(x for x in seen if x[0].cushion)
    assert plan.win and plan.pings == 12, plan.summary()
    assert plan.cushion["stop"].startswith("interaction budget"), plan.cushion


# ---- RogThras -------------------------------------------------------------------------------------------------------

def _finale_375():
    """Row 375: the recorded Finale (X=20) was paid through Cryptolith Rite by eight creatures. Without the attackers
    the lands make 15: X=13 on nine attackers (eight and Finale's creature) kills 19, 19 and 20 past three blockers
    by combat.py's assignment. The payment taps lands only."""
    row = ROWS["d0d9-375"]
    names = _names(row)
    rec = row["decision"]["mana_plan"].split(",")
    assert sum(1 for e in rec if names.get(e.split(":")[0]) in ("Rograkh, Son of Rohgahh", "Eternal Witness",
                                                                 "Enduring Vitality", "Shang-Chi, Master of Kung Fu")) == 4
    a = _agent(row, "rogthras")
    d = a.decide(_req(row))
    assert _choice_name(row, d) == "Finale of Devastation", d.rationale
    assert "X=13" in d.rationale, d.rationale
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    creatures = {p["id"] for p in me["battlefield"] if p.get("power") is not None and p.get("toughness") is not None
                 and p["name"] not in ("Gaea's Cradle",)}
    used = {e.split(":")[0] for e in d.params["mana_plan"].split(",") if e.startswith("p")}
    assert not used & creatures, [names[u] for u in used & creatures]
    return a


def test_d0d9_375_finale_never_taps_the_attackers_it_needs():
    _finale_375()


def test_d0d9_382_nothing_is_cast_after_finale_before_combat():
    """Row 382 (Finale resolved, Samut fetched): the recorded pilot cast Sol Ring, its payment tapping Samut. Once our
    Finale has resolved this turn nothing is cast or activated before combat."""
    a = _finale_375()
    row = ROWS["d0d9-382"]
    assert {c.get("id"): c.get("name") for c in row["legal"]["choices"]}[row["decision"]["choice"]] == "Sol Ring"
    d = a.decide(_req(row, seq=8))
    assert d.params.get("choice") == "no", d.rationale
    assert "Finale of Devastation has resolved" in d.rationale


def test_rog_finale_x_from_a_large_pool_and_the_cushion_with_a_running_loop():
    """Finale with a big floating pool: X = min(500, what the pool pays after {G}{G}), lands untouched. A Witness loop
    that runs keeps going until 50 green float, as long as the turn's interactions allow."""
    row = copy.deepcopy(ROWS["d0d9-375"])
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    me["mana_pool"] = {"G": 700}
    a = _agent(row, "rogthras")
    d = a.decide(_req(row))
    assert _choice_name(row, d) == "Finale of Devastation", d.rationale
    assert "X=500" in d.rationale, d.rationale
    plan = d.params["mana_plan"].split(",")
    assert plan == ["GREEN"] * 502, plan[:5]


def test_rog_cushion_decision_on_a_witness_board():
    """finale_cushion on the Witness loop: building while green is short and the budget fits an iteration; stopped
    when the turn's interactions are needed for the kill."""
    from types import SimpleNamespace
    from collections import Counter
    b = SimpleNamespace(cushion={}, pool=Counter({"G": 12}), budget=900, lives=[30, 30, 30])
    real = rog.engines
    rog.engines = lambda bb: [rog.Engine("witness_snap_cradle", True, 3)]
    try:
        go, why = rog.finale_cushion(b, "witness_snap_cradle")
        assert go, why
        b.pool, b.budget = Counter({"G": 12}), 60
        go, why = rog.finale_cushion(b, "witness_snap_cradle")
        assert not go and why.startswith("interaction budget"), why
        b.pool, b.budget = Counter({"G": 55}), 900
        assert rog.finale_cushion(b, "witness_snap_cradle") == (False, "cushion reached")
        assert rog.finale_cushion(b, "squirrel_vitality_shangchi")[0] is False
    finally:
        rog.engines = real
