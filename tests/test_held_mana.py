"""A payment keeps the mana a card in hand needs, the answers the interaction part names first (training rounds 14 and 15,
tests/fixtures/held-mana-rows.json)."""

import copy
import json
from pathlib import Path

from commander_lab.agents.csi import payment
from commander_lab.agents.csi.interact import Interaction
from tests.test_pay_legal_mana import _agent, _decide, _me

FIX = Path(__file__).parent / "fixtures"
HELD = json.loads((FIX / "held-mana-rows.json").read_text(encoding="utf-8"))


def _plan(key, change=None, agent=None):
    row = copy.deepcopy(HELD[key])
    if change:
        change(row)
    d = _decide(_agent(row, agent), row)
    assert d.params["choice"] == HELD[key]["decision"]["choice"]        # the same spell is cast
    return d.params.get("mana_plan")


def _more_red(row):
    land = next(p for p in _me(row)["battlefield"] if p["id"] == "p14")
    _me(row)["battlefield"] += [dict(copy.deepcopy(land), id=i) for i in ("p996", "p997", "p998")]
    # the payment is asked for, not the play: with three lands more Kraum is a play of its own, and as good
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["id"] != "p5"]


def test_one_blue_mana_is_named_when_a_held_answer_needs_the_other_land():
    assert _plan("s6-154") == "p472:0"                                  # Volcanic Island; Scrubland is Silence's {W}


def test_two_sources_leave_the_red_for_the_held_redirect():
    plan = _plan("f6-130")
    assert not {"p14", "p16"} <= {e.partition(":")[0] for e in plan.split(",")}     # one red source stays up
    # near miss: with red to spare nothing is stranded, and the payment is the planner's own
    assert _plan("f6-130", _more_red) == HELD["f6-130"]["decision"]["mana_plan"]


def _ids(plan):
    return {e.partition(":")[0] for e in plan.split(",")}


def test_an_ability_of_a_line_spares_the_blue_land_of_the_best_answer(monkeypatch):
    """Thrasios's {4}: Shang-Chi's two, Forest and Sokenzan leave Otawara and Tropical Island for Flare of Denial; the line's own
    payment took Otawara, and Swan Song alone was left."""
    old, new = _ids(HELD["s6-thrasios"]["decision"]["mana_plan"]), _ids(_plan("s6-thrasios"))
    assert "p49" in old and new == old - {"p49"} | {"p50"}
    # RogThras's own rule for its draws (rogthras.draw_payment, F-132) comes to the same payment by itself, a win of this turn or not; without it, the
    # shared rule alone
    from commander_lab.agents.csi import reserve
    monkeypatch.setattr(reserve, "spared", lambda *a, **k: set())
    assert _ids(_plan("s6-thrasios")) == new
    # near misses: a win of ours this turn is not touched, nor a line while no opponent is near a win
    with monkeypatch.context() as m:
        m.setattr(payment, "wins_now", lambda ctx: True)
        assert _ids(_plan("s6-thrasios")) == old
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: ())
    assert _ids(_plan("s6-thrasios")) == old


def test_a_spell_is_paid_beside_the_named_answers_mana(monkeypatch):
    # RogThras holds our Sisay, whose Marvin and Ioreth are not in that library: the clock names no answer here any more (F-219), the payment is the same
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: ("Abrupt Decay", "Mindbreak Trap"))
    assert _ids(_plan("s3-touch")) == {"p125", "p33"}
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: ())
    assert _ids(_plan("s3-touch")) == _ids(HELD["s3-touch"]["decision"]["mana_plan"])


def test_without_another_payment_the_spell_is_paid_as_before():
    """Three lands for Rhystic Study's {2}{U}: Swan Song cannot be kept by any payment."""
    assert _plan("s6-229") == HELD["s6-229"]["decision"]["mana_plan"]


def test_the_mana_of_a_channel_and_of_x():
    from types import SimpleNamespace as NS

    from tests.test_csi import _catalogue
    legend = NS(name="Thrasios, Triton Hero", card=None)
    ctx = NS(catalogue=_catalogue(), view=NS(me=NS(creatures=[legend])))
    assert payment.answer_cost(ctx, "Otawara, Soaring City") == "{2}{U}"        # {3}{U}, one legend
    assert payment.answer_cost(ctx, "Swan Song") == "{U}" and payment.answer_cost(ctx, "Island") == ""
    assert payment.symbols("{X}, {T}: Untap X target lands.") == "{X}"


def _spared(monkeypatch, life, plan, land=False):
    """What spare_life makes of ``plan`` for Kraum at the row, at ``life``; ``land``: with an Island more."""
    row, got = copy.deepcopy(HELD["s4-kraum"]), []
    _me(row)["life"] = life
    if land:
        _me(row)["battlefield"].append({"name": "Island", "id": "p997", "tapped": False, "rules": ["{T}: Add {U}."]})
    monkeypatch.setattr(payment, "repair", lambda ctx, st, action, p: got.append(payment.spare_life(ctx, HELD["s4-kraum"]["decision"], plan)))
    _decide(_agent(row), row)
    return got[-1]


def test_no_payment_takes_our_last_life(monkeypatch):
    """Mana Confluence (p16) for Kraum at 1 life: Blue Farm was dead before he was cast."""
    pain = HELD["s4-kraum"]["decision"]["mana_plan"]
    assert "p16" not in _ids(_spared(monkeypatch, 1, pain, land=True)) and "p997" in _ids(_spared(monkeypatch, 1, pain, land=True))
    assert "p16" not in _ids(_spared(monkeypatch, 1, None, land=True))           # the engine would take any land
    # near misses: with a life to spare the plan stands, and where all five lands are needed no other payment exists
    assert _spared(monkeypatch, 2, pain, land=True) == pain and _spared(monkeypatch, 2, None, land=True) is None
    assert _spared(monkeypatch, 1, pain) == pain
