"""Selvala, Heart of the Wilds as Sisay's third repeatable source (sisay_convert.py kind "selvala", sisay_dev.py goal).

Rows: training round 1 gf g01-9c02 Sisay2 row 438 (Derevi, Emiel, Selvala at X = 7, Mount Doom tapped, only a {G}
floating: the record passed), training round 5 gf g01-6476 Sisay2 row 1269 (Selvala at X = 6, no Cradle or Bloom
Tender: the record had Sisay find Gaea's Cradle), and the line bench's scenario selvala-l1 run through XMage on this
branch (rows 6, 7, 8, 22, 24: the blink paid by Selvala's tap, the colour-split prompt, and the engine's pool after it).
"""
import copy
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from commander_lab.agents.csi import sisay_convert as sc
from commander_lab.agents.csi import sisay_dev as sd
from tests.test_sisay_loop_convert import _agent2, _req2

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-selvala.json").read_text(encoding="utf-8"))


def _row(key):
    return copy.deepcopy(ROWS[key])


def _seen(row, budget=2990):
    """The agent's decision and the executor's first (model, plan) for ``row``."""
    a = _agent2(row, budget=budget)
    seen = []
    real = sc.simulate
    sc.simulate = lambda m, *x, **k: seen.append((m, real(m, *x, **k))) or seen[-1][1]
    try:
        d = a.decide(_req2(row))
    finally:
        sc.simulate = real
    return a, d, seen


def _me(row):
    return next(s for s in row["observation"]["board"] if s.get("is_you"))


# ---- the colour split ---------------------------------------------------------------------------------------------

def test_split_puts_the_needed_colours_first_and_three_black_for_the_blink():
    # X = 8, the next steps need G (her next {G}) then U B R (Sisay's search lacks them): the engine pays the
    # blink's {3} from the new mana in its order (colourless, black, ...), so three extra black are eaten first
    amounts = sc.selvala_amounts(8, ["G", "U", "B", "R", "G"], 3)
    assert amounts == Counter({"B": 4, "G": 2, "U": 1, "R": 1}) and sum(amounts.values()) == 8
    left = sc.selvala_amounts(8, ["G", "U", "B", "R", "G"], 3, eaten=True)
    assert left == Counter({"G": 2, "U": 1, "B": 1, "R": 1})
    # nothing needed: the rest is spread over B, R, G
    assert sc.selvala_amounts(8, [], 3, eaten=True) == Counter({"B": 2, "R": 2, "G": 1})
    # less than the blink: everything is black (eaten)
    assert sc.selvala_amounts(2, ["G"], 3) == Counter({"B": 2})


def test_split_prompt_is_answered_from_the_plan_and_the_engine_pool_matches():
    """Scenario run, rows 6-8: the executor blinks Derevi paying with Selvala's tap (mana plan: her entry, then a
    land for her {G}), the engine asks 'Distribute mana among colors' (W U B R G, total 8) and the answer is the
    plan's split; row 9's pool (R1 B1 U1 G2) is exactly the split less the blink's three black."""
    a = _agent2(_row("bench-6"))
    d = a.decide(_req2(_row("bench-6")))
    emiel = next(c["id"] for c in ROWS["bench-6"]["legal"]["choices"] if c.get("name") == "Emiel the Blessed")
    selvala = next(p["id"] for p in _me(ROWS["bench-6"])["battlefield"] if p["name"] == sc.SELVALA)
    assert d.params["choice"] == emiel, d.rationale
    assert d.params["mana_plan"].split(",")[0] == selvala, d.params
    assert "untap Selvala" in d.rationale, d.rationale
    a.decide(_req2(_row("bench-7")))                     # Emiel's target: Derevi
    prompt = _row("bench-8")
    assert prompt["decision_type"] == "GAME_GET_MULTI_AMOUNT" and prompt["message"] == "Distribute mana among colors"
    assert [it["description"] for it in prompt["legal"]["items"]] == list("WUBRG")
    d = a.decide(_req2(prompt))
    assert d.params == {"amounts": [0, 1, 4, 1, 2]}, d.rationale
    assert d.params == prompt["decision"]                 # what the engine accepted in the scenario run
    assert "Selvala's 8" in d.rationale


def test_split_prompt_is_left_alone_without_our_blink():
    """The same prompt with no Selvala blink of ours pending (a fresh agent): not answered by the executor."""
    a = _agent2(_row("bench-8"))
    d = a.decide(_req2(_row("bench-8")))
    assert "sisay convert" not in d.rationale, d.rationale


# ---- the model and the simulation ---------------------------------------------------------------------------------

def test_9c02_selvala_is_a_repeatable_source_and_the_loop_kills():
    """9c02 row 438: Selvala (the engine's 'Greatest power among creatures you control: 7'), a {G} floating, Mount
    Doom tapped, opponents at 23 and 36. Before: 'no net-positive source'. Now the simulation kills, every step
    one engine action, the first a blink paid by her tap with the pool's GREEN for her {G}."""
    row = _row("9c02-438")
    _, d, seen = _seen(row)
    m, plan = seen[0]
    sel = next(s for s in m.sources if s.kind == "selvala")
    assert (sel.amount, sel.cost, sel.colours) == (7, "G", frozenset("WUBRG"))
    assert sc._yield(sel) == 6
    assert plan.win and plan.pings == m.need == 36, plan.summary()
    first = plan.first
    assert first[0] == "blink" and first[2] == [sel.entry, "GREEN"], first
    assert first[5] and first[5][0] == "G"               # her next {G} first: nothing else makes green
    blinks = sum(1 for s in plan.steps if s[0] == "blink")
    pings = sum(1 for s in plan.steps if s[0] == "ping")
    spent = blinks * sc.COST["blink"] + pings * sc.COST["ping"]
    assert pings == 36 and spent <= m.budget, (blinks, pings, spent)
    # the engine does not offer Emiel on this row (no '{3}' activation listed): the executor takes no step
    assert not any(c.get("name") == "Emiel the Blessed" for c in row["legal"]["choices"])
    assert "sisay convert:" not in d.rationale or "abandoned" in d.rationale


def test_9c02_without_her_green_the_loop_does_not_start():
    """The same board with the floating {G} gone: her {G} cannot be paid, so she is no source."""
    row = _row("9c02-438")
    _me(row)["mana_pool"] = {}
    _, _, seen = _seen(row)
    m, plan = seen[0]
    assert not plan.win and plan.pings == 0, plan.summary()


def test_interaction_budget_bounds_the_selvala_loop():
    row = _row("9c02-438")
    _, _, seen = _seen(row, budget=200)
    m, plan = seen[0]
    assert not plan.win and "interaction budget" in plan.reason, plan.summary()
    spent = sum(sc.COST[s[0]] for s in plan.steps)
    assert spent <= m.budget


def test_6476_sisay_finds_mount_doom_with_selvala_as_the_source():
    """6476 row 1269: Selvala at X = 6 and no other net-positive source; the record had Sisay find Gaea's Cradle.
    Now the simulation fetches Mount Doom and kills with Selvala (nets 2 a blink)."""
    row = _row("6476-1269")
    _, d, seen = _seen(row)
    m, plan = seen[0]
    assert plan.win, plan.summary()
    assert d.params.get("choice") == next(c["id"] for c in row["legal"]["choices"]
                                         if c.get("name") == "Sisay, Weatherlight Captain"), d.rationale
    assert "Sisay finds Mount Doom" in d.rationale, d.rationale


def test_ping_payment_never_taps_selvala_and_keeps_her_green():
    """A ping's {1}{B}{R} is paid from the pool (Selvala is tapped only inside a blink, where her split is
    answered), and its generic {1} spends green last."""
    m = sc.Model(pool=Counter({"B": 1, "R": 1, "G": 1, "W": 1}), doom="ready", can_fetch=False, lives=[5],
                 budget=500, life=40,
                 sources=[sc.Source("p1", sc.SELVALA, "selvala", 7, frozenset("WUBRG"), {}, "p1", False, True,
                                    cost="G")])
    st = sc.Sim(Counter(m.pool), set(), "ready", life=40)
    p, probe = sc._ping_pay(m, st)
    assert p is not None and "p1" not in probe.tapped
    assert probe.pool == Counter({"G": 1}), probe.pool


def test_cauldron_granted_ability_is_read_when_it_is_the_only_mana_ability():
    """Agatha's Soul Cauldron with Selvala exiled: a creature with a +1/+1 counter has her ability. It counts when
    it is that creature's one mana ability (its tap entry needs no ability index)."""
    ctx = SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=[])))
    p = SimpleNamespace(id="p9", name="Esper Sentinel", tapped=False, power=1, is_creature=True, rules=[
        "Whenever an opponent casts their first noncreature spell each turn, draw a card unless that player pays {X}.",
        "{G}, {T}: Add X mana in any combination of colors, where X is the greatest power among creatures you control.",
        "Greatest power among creatures you control: 8"])
    s = sc._repeatable(ctx, p, True)
    assert s is not None and (s.kind, s.amount, s.entry, s.cost) == ("selvala", 8, "p9", "G")
    # with Cryptolith Rite's line too, the order of granted abilities is unknown: not counted
    p.rules.insert(1, "{T}: Add one mana of any color.")
    assert sc._repeatable(ctx, p, True) is None
    # Selvala herself with Rite's line: her own ability first (the owner's game, seq 895: index 0)
    p.name = sc.SELVALA
    assert sc._repeatable(ctx, p, True).entry == "p9:1"


# ---- the development planner ----------------------------------------------------------------------------------------

def _board(**k):
    base = dict(power=lambda colours: 2 + len(colours), max_power=2, need=40, budget=2990)
    base.update(k)
    return SimpleNamespace(**base)


def _node(**k):
    base = dict(t=0, selvala=0, sisay=True, colours=frozenset("WUBRG"), legends=frozenset(sd.LOOP),
                srcs=(frozenset("BG"),))
    base.update(k)
    return SimpleNamespace(**base)


def test_planned_selvala_board_needs_x_above_four_her_green_and_the_budget():
    assert sd.selvala_x(_board(), _node()) == 7                         # Sisay's power with five colours
    assert sd.selvala_closes(_board(), _node())                         # 40 pings x (11 x 3 + 5) = 1520
    assert not sd.selvala_closes(_board(), _node(colours=frozenset("WUB")))   # X = 5: 40 x 82 > 2990
    assert sd.selvala_closes(_board(need=20), _node(colours=frozenset("WUB")))
    assert not sd.selvala_closes(_board(), _node(srcs=(frozenset("WU"),)))    # no green source for her {G}
    assert not sd.selvala_closes(_board(), _node(selvala=1))                  # arrives this turn: sick
    assert sd.selvala_closes(_board(), _node(selvala=1, t=1))
    assert not sd.selvala_closes(_board(), _node(sisay=False))                # X = Emiel's 4
