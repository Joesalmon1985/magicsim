"""Our last life pays for nothing (tr-r13b ia-seen-04 row 193: at 1 life Kraum was cast with all five lands, Mana Confluence among them, and
that was the game)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.model import Act, AState, apply, land_source, parse, pay
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT

ROW = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-last-life.json").read_text(encoding="utf-8"))["one-life"]
KRAUM, CONFLUENCE = "Kraum, Ludevic's Opus", "Mana Confluence"


@pytest.fixture(autouse=True)
def _deterministic(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def at(life, without=()):
    row = copy.deepcopy(ROW)
    next(p for p in row["observation"]["board"] if p["is_you"])["life"] = life
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in without]
    return row


def test_kraum_is_not_paid_with_our_last_life():
    name, d, _ = interactive([at(1)])
    assert name != KRAUM, d.rationale


def test_nor_when_it_is_the_only_play():
    others = [c["name"] for c in ROW["legal"]["choices"] if c["name"] != KRAUM]
    name, d, _ = interactive([at(1, others)])
    assert name != KRAUM, d.rationale


def test_with_two_lives_the_land_may_be_tapped():
    name, d, _ = interactive([at(2, ("Otawara, Soaring City",))])
    assert "last life" not in d.rationale and "p16" in (d.params.get("mana_plan") or ""), (name, d.rationale)


def test_a_tutor_that_loses_all_our_life_is_not_cast():
    only = [c["name"] for c in ROW["legal"]["choices"] if c["name"] != "Vampiric Tutor"]
    assert interactive([at(2, only)])[0] != "Vampiric Tutor"


def test_an_ability_that_offers_a_payment_is_no_price():
    row = at(2, [c["name"] for c in ROW["legal"]["choices"] if c["name"] != "Grinding Station"])
    from commander_lab.agents.csi.specialist import CsiSpecialist
    seen = []
    with pytest.MonkeyPatch.context() as mp:
        real = CsiSpecialist._last_life_guard
        mp.setattr("commander_lab.agents.csi.payment._card", lambda ctx, n: {"rules": ["At the beginning of your upkeep, you may pay 2 life."]})
        mp.setattr(CsiSpecialist, "_last_life_guard", lambda self, ctx: seen.extend(real(self, ctx)) or [])
        interactive([row])
    assert not seen


def state(life, *lands):
    return AState(hand=(), sources=tuple(land_source(n) for n in lands), library_size=60, life=life)


@pytest.mark.parametrize("land,cost,left", [
    (CONFLUENCE, "{1}", 4), (CONFLUENCE, "{U}", 4), ("City of Brass", "{1}", 4), ("Ancient Tomb", "{2}", 3),
    ("Starting Town", "{1}", 5), ("Starting Town", "{U}", 4), ("Plateau", "{R}", 5)])
def test_the_life_a_payment_takes(land, cost, left):
    assert pay(state(5, land), parse(cost)).life == left


@pytest.mark.parametrize("land,cost,life", [(CONFLUENCE, "{1}", 1), (CONFLUENCE, "{B}", 1), ("Ancient Tomb", "{2}", 2), ("Starting Town", "{B}", 1)])
def test_and_refuses_when_it_is_the_last(land, cost, life):
    assert pay(state(life, land), parse(cost)) is None
    assert pay(state(life + 1, land), parse(cost)) is not None


def test_a_painless_source_pays_instead():
    s = pay(state(1, CONFLUENCE, "Underground Sea"), parse("{B}"))
    assert s.life == 1 and [x.name for x in s.sources] == [CONFLUENCE]
    assert pay(state(1, "Starting Town"), parse("{1}")).life == 1


def test_a_fetch_land_at_one_life_stays():
    s = AState(hand=("Polluted Delta",), sources=(), library=frozenset({"Swamp", "Underground Sea"}), library_size=60, life=1, land_drop=True,
               my_turn=True, main=True, sorcery=True)
    act = Act("land", "Polluted Delta", "Underground Sea")
    from dataclasses import replace
    assert apply(s, act, CAT) is None and apply(replace(s, life=2), act, CAT).life == 1
