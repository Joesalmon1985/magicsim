"""What a later step still needs (csi/reserve.py): the one question, on recorded rows."""
import copy
import json

import pytest

from commander_lab.agents.csi import controller, pact, reserve
from commander_lab.agents.generalist.core import choice_key
from tests import rogsi_rows, test_pact_debt as debt
from tests.rogsi_rows import ROOT

PIECES = json.loads((ROOT / "tests/fixtures/own-pieces.json").read_text(encoding="utf-8"))


def asked(monkeypatch, row, change=lambda row: None):
    """(the pilot, the context its answer to this row was chosen in)."""
    row, seen = copy.deepcopy(row), []
    change(row)
    real = controller.Controller.choose
    monkeypatch.setattr(controller.Controller, "choose", lambda self, ctx, *a, **k: seen.append(ctx) or real(self, ctx, *a, **k))
    a = rogsi_rows.agent(row)
    rogsi_rows.decide(a, row)
    return a, seen[-1]


def key(ctx, name):
    return choice_key(next(c for c in ctx.choices if c.get("name") == name))


def test_the_debt_that_loses_the_game():
    p = debt._pilot("Hashaton")
    row = debt._row("hashaton", 285)
    ctx = debt._ctx(p, row)
    names = {c["name"]: reserve.takes(p, ctx, choice_key(c)) for c in ctx.choices}
    assert names["Deadly Rollick"].need == "debt"
    row["observation"]["stack"] = []
    ctx = debt._ctx(p, row)
    assert not any(reserve.takes(p, ctx, choice_key(c)) for c in ctx.choices)


def test_the_payment_that_is_sent_is_judged_too():
    p, row = debt._pilot("Hashaton"), debt._more_lands(debt._row("hashaton", 285), 6)
    ctx = debt._ctx(p, row)
    vault = str(next(c["id"] for c in row["legal"]["choices"] if c["name"] == "Lim-Dul's Vault"))
    good = pact.spare(ctx, {"choice": vault}, None)
    assert reserve.takes(p, ctx, vault) is None and reserve.takes(p, ctx, vault, good) is None
    every = ",".join(str(x["id"]) for x in debt._me(row)["battlefield"])
    assert reserve.takes(p, ctx, vault, every).need == "debt"


def test_a_card_of_a_near_win(monkeypatch):
    a, ctx = asked(monkeypatch, PIECES["pitch"])
    got = reserve.takes(a, ctx, key(ctx, "Force of Will"))
    assert got.need == "card" and "Force of Will waits" in got.why
    assert reserve.takes(a, ctx, {"choice": key(ctx, "Force of Will")}) == got


@pytest.mark.parametrize("choice", ["no", "nothing of the kind", {}, None])
def test_an_unknown_choice_takes_nothing(monkeypatch, choice):
    a, ctx = asked(monkeypatch, PIECES["pitch"])
    assert reserve.takes(a, ctx, choice) is None


def test_a_rule_that_breaks_costs_no_decision(monkeypatch):
    a, ctx = asked(monkeypatch, PIECES["pitch"])
    def broken(*_a):
        raise ValueError
    monkeypatch.setattr(reserve, "ASKED", (broken, *reserve.ASKED))
    assert reserve.takes(a, ctx, key(ctx, "Force of Will")).need == "card"
    assert any("reserve_error:broken" in k for k in ctx.memory.unsupported)
