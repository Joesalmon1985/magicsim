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


def _agent(budget=None, cushion=True):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on these boards: test_win_loops.py
    if budget is not None:
        a.config.params["sisay_convert_budget"] = budget
        a.config.params["kill_turn_budget"] = budget  # no verified-kill extra (csi/killbudget.py)
    if not cushion:
        a.config.params["csi_cushion"] = 0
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
    d = _agent(budget=5000, cushion=False).decide(_req(row))
    assert d.params.get("choice") == _ids(row)["Mount Doom"], d.rationale
    assert "kills every opponent: 12/12 pings" in d.rationale, d.rationale

    from commander_lab.agents.csi import sisay_convert as sc

    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *a, **k: seen.append((m, real(m, *a, **k))) or seen[-1][1]
    try:
        _agent(budget=5000, cushion=False).decide(_req(row))
    finally:
        sc.simulate = real
    m, plan = seen[-1]
    assert sorted(m.lives) == [3, 7, 12] and m.need == 12
    assert plan.win and plan.pings == 12

    # a partial kill still pings (damage stays): 20 interactions fit one ping of the twelve (30 fit two since
    # Selvala, out on this board at X = 7, pays the blink between them)
    d = _agent(budget=20).decide(_req(row))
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


# ---- training round 2 (runs/tr-r02-*, build tp-b2, per-turn cap 3000) ------------------------------------------------

R2 = json.loads((ROOT / "tests/fixtures/sisay-loop-convert-r2.json").read_text(encoding="utf-8"))


def _agent2(row, goldfish=True, budget=2990):
    cfg = "csi-001-basic-goldfish.toml" if goldfish else "csi-001-basic.toml"
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / cfg))
    a.config.params["csi_win_exec"] = 0      # the reserve path by itself; the executor on these boards: test_win_loops.py
    a.config.params["sisay_convert_budget"] = budget
    a.config.params["kill_turn_budget"] = budget  # no verified-kill extra (csi/killbudget.py)
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _req2(row):
    req = _replay(row)
    req.player_name = row["player"]
    return req


def _model(a, row):
    """The executor's board model for ``row`` (captured from its simulate call)."""
    from commander_lab.agents.csi import sisay_convert as sc
    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *x, **k: seen.append(m) or real(m, *x, **k)
    try:
        d = a.decide(_req2(row))
    finally:
        sc.simulate = real
    return d, (seen[-1] if seen else None)


def test_r2_0706_bloom_tender_makes_the_colours_of_permanents_not_their_identity():
    """g01-0706 row 314: the executor pinged with Mount Doom expecting Bloom Tender to make red, because colour
    identity counted red for Sisay ({2}{W}). The engine's Bloom Tender made W, U, B, G (its own hint on the card),
    the payment stopped at 'Pay {R}' and the bridge hid Mount Doom for the turn (server events 1988-1991). Now the
    model reads four colours and does not ping without a red source."""
    row = R2["0706-314"]
    d, m = _model(_agent2(row), row)
    bloom = next(s for s in m.sources if s.name == "Bloom Tender")
    assert set(bloom.colours) == {"W", "U", "B", "G"}, bloom
    assert d.params.get("choice") != _ids(row)["Mount Doom"], d.rationale


def test_r2_0706_hidden_mount_doom_is_an_honest_abandon_and_stops_the_blinks():
    """g01-0706 row 316: after the failed ping Mount Doom was untapped but no longer offered; the plan kept wanting a
    ping, found no Doom choice and let the reference engine blink ~120 times. Edited so the ping is payable (City
    of Brass untapped): the executor names the hidden ping as the reason and vetoes the pointless blinks."""
    row = copy.deepcopy(R2["0706-316"])
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    next(p for p in me["battlefield"] if p["name"] == "City of Brass")["tapped"] = False
    a = _agent2(row)
    d = a.decide(_req2(row))
    mem = a.memory.__dict__["sisay_convert"]
    assert "hides Mount Doom's ping" in mem["plan"], mem
    emiel = next(c for c in row["legal"]["choices"] if c.get("name") == "Emiel the Blessed")
    assert d.params.get("choice") != emiel["id"], d.rationale


def test_r2_0706_fresh_bloom_tender_under_shang_chi_is_usable():
    """g01-0706 row 305: Bloom Tender entered this turn (summoning sick) but Shang-Chi lets creatures' abilities be
    activated as though they had haste, and the engine let it tap (rows 295-316). The model counted the tapped,
    sick Bloom Tender as unusable, so the executor stayed silent and the reference engine blinked.
    (Round 7, mana cushion branch: this board has no red besides tapped City of Brass, Tarnished Citadel and a
    Treasure; Mox Amber, once read as any colour, makes only the legends' colours, so the one 'payable' ping the old
    model found here was the bf9e phantom (tests/test_mana_cushion.py) and no conversion is claimed.)"""
    row = R2["0706-305"]
    d, m = _model(_agent2(row), row)
    assert next(s for s in m.sources if s.name == "Bloom Tender").usable
    assert "R" not in next(s for s in m.sources if s.name == "Mox Amber").colours
    assert "sisay convert: blink Derevi" not in d.rationale or "does not kill" in d.rationale, d.rationale


def test_r2_a8f1_search_payment_answers_the_colour_prompts_from_the_plan():
    """g01-a8f1 rows 327-329: Sisay's search for Mount Doom with plan 'WHITE,GREEN,p148:1,p24,p92'; Birds of Paradise
    and Forbidden Orchard were to make black and red, the generic payer answered white then blue, the search was
    unpaid and hidden for the turn."""
    a = _agent2(R2["a8f1-327"])
    d = a.decide(_req2(R2["a8f1-327"]))
    assert "Sisay finds Mount Doom" in d.rationale, d.rationale
    assert a.decide(_req2(R2["a8f1-328"])).params == {"choice": "2"}    # Black
    assert a.decide(_req2(R2["a8f1-329"])).params == {"choice": "3"}    # Red


def test_r2_a8d6_sisay_finds_gaeas_cradle_when_no_source_nets_mana():
    """g06-a8d6 row 208: Derevi and Emiel out, five creatures, no repeatable source, Sisay's search payable and Gaea's
    Cradle in the library; the pilot tutored for Selvala and the executor abandoned ('none'). Now the first step
    is Sisay finding Gaea's Cradle."""
    row = R2["a8d6-208"]
    d = _agent2(row).decide(_req2(row))
    sisay = next(c for c in row["legal"]["choices"] if c.get("name") == "Sisay, Weatherlight Captain")
    assert d.params.get("choice") == sisay["id"] and d.params.get("mana_plan"), d.rationale
    assert "Sisay finds Gaea's Cradle" in d.rationale, d.rationale


def test_r2_7d53_derevi_untaps_our_permanent_by_id_and_a_stalled_loop_is_abandoned():
    """g03-7d53 rows 361-365: the plan untapped Enduring Vitality, and the name-matched step intent picked the
    opponent's copy (p46); every cycle gained nothing and 'kills every opponent' repeated for 75 cycles. Now the
    target is ours by id; and the same position seen again and again (no progress) is abandoned, blinks vetoed."""
    a = _agent2(R2["7d53-361"], goldfish=False, budget=2700)
    outs = [a.decide(_req2(R2[f"7d53-{i}"])) for i in range(361, 366)]
    assert "untap Enduring Vitality" in outs[0].rationale
    assert outs[4].params == {"choice": "p400"}, outs[4].rationale      # ours (the record chose p46, Kinnan's)

    a = _agent2(R2["7d53-370"], goldfish=False, budget=2700)
    row = R2["7d53-370"]
    for _ in range(18):
        d = a.decide(_req2(row))
    mem = a.memory.__dict__["sisay_convert"]
    assert mem.get("stalled") and "no progress" in mem["plan"], mem
    assert d.params.get("choice") != row["decision"]["choice"] or "sisay convert" not in d.rationale
