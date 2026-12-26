"""Payments with mana that is not for the spell or lacks its colours, and undone casts sent again: training round 13, replayed from the
seats' own decision records (tests/fixtures/pay-block-rows.json), each with its near miss."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import payment
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/pay-block-rows.json").read_text(encoding="utf-8"))
RIFT, AMBER_LEGEND = "p32", "Deadpool"


def _row(key):
    return copy.deepcopy(ROWS[key])


def _agent(row, agent=None):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{agent or row['agent']}.toml"), catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines(row["player"].lower())
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(a, row):
    req = _replay(row)
    req.player_name = row["player"]
    return a.decide(req)


def _players(row):
    return row["observation"]["board"]


def _perm(row, pid):
    return next(p for q in _players(row) for p in q.get("battlefield") or [] if p.get("id") == pid)


def _me(row):
    return next(q for q in _players(row) if q.get("is_you"))


# ---- payments --------------------------------------------------------------------------------------------------------

CAVERN = "{T}: Add one mana of any color. Spend this mana only to cast a creature spell of the chosen type, and that spell can't be countered."


def test_restricted_mana_reads_its_own_words():
    def card(*types, sub=(), sup=()):
        return {"types": list(types), "subtypes": list(sub), "supertypes": list(sup)}
    wizard = ["Chosen type: Wizard"]
    assert payment.pays_for(CAVERN, wizard, card("Creature", sub=["Merfolk", "Wizard"]))
    assert not payment.pays_for(CAVERN, wizard, card("Creature", sub=["Elf"]))
    assert not payment.pays_for(CAVERN, wizard, card("Sorcery"))
    assert not payment.pays_for(CAVERN, [], card("Creature", sub=["Wizard"]))           # the choice is not known
    only = "{T}: Add two mana of any one color. Spend this mana only to activate abilities of creature sources."
    assert not payment.pays_for(only, [], card("Creature"))
    legend = "{T}: Add one mana of any color. Spend this mana only to cast a legendary spell."
    assert payment.pays_for(legend, [], card("Artifact", sup=["Legendary"])) and not payment.pays_for(legend, [], card("Artifact"))
    assert payment.pays_for("{T}: Add {G}.", [], card("Sorcery"))


def test_creature_only_mana_does_not_pay_a_sorcery():
    d = _decide(_agent(_row("BlueFarm-fresh-04-17")), _row("BlueFarm-fresh-04-17"))
    assert d.params["choice"] == "p15" and d.params["mana_plan"] == "p13"               # City of Brass, not the Cavern


def test_mana_for_abilities_does_not_pay_an_enchantment():
    d = _decide(_agent(_row("Sisay-fresh-02-51")), _row("Sisay-fresh-02-51"))
    assert d.params["choice"] == "p179" and d.params.get("mana_plan") == "GREEN,p273" and "auto_tap" not in d.params


def test_the_pool_colour_that_did_not_pay_is_not_named_again():
    row = _row("Sisay-fresh-02-52")
    a = _agent(row)
    first = _decide(a, row).params["choice"]
    second = _decide(a, row).params["choice"]
    assert second != first
    seen = {first, second}
    for _ in range(len(row["legal"]["choices"])):
        last = _decide(a, row).params["choice"]
        if last == "no":
            break
        assert last not in seen
        seen.add(last)
    assert last == "no"


def test_the_same_colour_pays_another_cost():
    # near miss: the first {1} was paid, a different amount is asked now
    row = _row("Sisay-fresh-02-52")
    a = _agent(row)
    first = _decide(a, row).params["choice"]
    row["message"] = row["message"].replace("{1}", "{2}")
    assert _decide(a, row).params["choice"] == first


def _plan(key, change=None, plan="p37:0,p36"):
    """The recorded payment of a spell, as the payment step sends it on."""
    row = _row(key)
    if change:
        change(row)
    a, sent = _agent(row), {}
    old = payment.cast_plan

    def spy(ctx, action, p):
        sent.setdefault("ctx", ctx)
        return old(ctx, action, p)
    payment.cast_plan = spy
    try:
        _decide(a, row)
    finally:
        payment.cast_plan = old
    ctx = sent.get("ctx")
    assert ctx is not None
    return old(ctx, {"choice": RIFT, "mana_plan": plan}, plan)


def test_mox_amber_makes_the_colours_of_our_legends():
    new = _plan("Sisay-fresh-05-83")                # Deadpool is black and red: Amber (p36) has no blue, Starting Town's {C} neither
    assert new != "p37:0,p36" and "p36" not in new and "p37:1" in new

    def blue(row):                                  # near miss: a blue legend beside it, and Amber pays the {U}
        next(p for p in _me(row)["battlefield"] if p["name"].startswith(AMBER_LEGEND))["name"] = "Thrasios, Triton Hero"
    assert _plan("Sisay-fresh-05-83", blue) == "p37:0,p36"


def _undone(row):
    row["observation"]["cancelled"] = {"reason": "no mana source left", "id": RIFT, "prompt": "Pay {U} Cyclonic Rift"}
    return row


@pytest.fixture
def bounce_at_once(monkeypatch):
    """The rows are our own turn, where Cyclonic Rift now waits for the turn of whose permanent it returns (F-142, interact/moment.py). These tests are
    about a cast that the engine undid, whichever it is: here it is sent as it was then."""
    from commander_lab.agents.csi.interact import Interaction
    monkeypatch.setattr(Interaction, "not_yet", lambda *a: [])


def test_the_rift_waits_for_their_turn():
    row = _row("Sisay-fresh-05-83")
    assert _decide(_agent(row), row).params["choice"] != RIFT


def test_an_undone_cast_is_not_sent_again_on_the_same_mana(bounce_at_once):
    first = _row("Sisay-fresh-05-83")
    a = _agent(first)
    sent = _decide(a, first).params
    assert sent["choice"] == RIFT
    again = _undone(_row("Sisay-fresh-05-83"))
    again["observation"]["stack"] = again["observation"]["stack"][:1]       # another stack, the same mana
    d = _decide(a, again).params
    assert d["choice"] != RIFT or d.get("mana_plan") != sent["mana_plan"]          # at most once more, paid another way
    third = _undone(_row("Sisay-fresh-05-83"))
    third["observation"]["stack"] = []
    assert _decide(a, third).params["choice"] != RIFT


def test_a_cast_not_undone_may_be_sent_again_on_another_stack(bounce_at_once):
    first = _row("Sisay-fresh-05-83")
    a = _agent(first)
    sent = _decide(a, first).params
    again = _row("Sisay-fresh-05-83")
    again["observation"]["stack"] = again["observation"]["stack"][:1]
    assert _decide(a, again).params == sent
