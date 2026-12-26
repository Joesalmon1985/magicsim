"""An answer we hold keeps its mana when a cost can be paid otherwise (csi/reserve.pay_beside), and a tax takes only idle mana
(csi/optional_pay.idle), on recorded rows of Sisay, who runs without the card model."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay
from tests.test_turbo import CAT

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/held-answers.json").read_text(encoding="utf-8"))
DECK = ROWS["_decks"]["all"]


@pytest.fixture(autouse=True)
def exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


def decided(key, change=lambda row: None, gold=False):
    row = copy.deepcopy(ROWS[key])
    change(row)
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{row['agent']}.toml"), catalogue=CAT)
    if gold:
        a.config.params["csi_goldfish"] = 1
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=row["commander"], decklist=DECK))
    req = _replay(row)
    req.player_name = row["player"]
    return a.decide(req), row


def tapped(d, row):
    ids = {str(p["id"]): p["name"] for p in me(row)["battlefield"]}
    return {ids[e.split(":")[0]] for e in str(d.params.get("mana_plan") or "").split(",") if e.split(":")[0] in ids}


def test_the_search_leaves_silence_its_white_mana():
    d, row = decided("search")
    left = {p["name"] for p in me(row)["battlefield"] if not p.get("tapped")} - tapped(d, row)
    assert "Mount Doom" in tapped(d, row) and left & {"Tundra", "Forbidden Orchard", "Mox Amber"}, d.params    # Sisay is white: so is the Mox


def test_no_life_is_paid_for_it_when_little_is_left():
    d, row = decided("search", lambda row: me(row).update(life=9))
    assert "Mount Doom" not in tapped(d, row)


def test_without_an_answer_in_hand_nothing_is_kept():
    d, row = decided("search", lambda row: me(row).update(hand=[]))
    assert "Mount Doom" not in tapped(d, row)


def plateau_down(row):
    mine = me(row)
    mine["hand"] = [c for c in mine["hand"] if c["name"] != "Plateau"]
    mine["battlefield"].append({"id": "p990", "name": "Plateau", "tapped": False, "rules": ["({T}: Add {R} or {W}.)"]})
    row["observation"]["land_drops_used"] = 1
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"]


def test_the_line_taps_another_source_than_the_answers(monkeypatch):
    """Row 128 with the land down: the look-ahead chose the sources, and An Offer You Can't Refuse was left without blue mana."""
    from commander_lab.agents.csi import sis_ahead
    sent, send = [], sis_ahead._send
    monkeypatch.setattr(sis_ahead, "_send", lambda spec, ctx, pos, acts, why: sent.append(list(acts)) or send(spec, ctx, pos, acts, why))
    d, row = decided("line", plateau_down)
    assert sent and "sisay dev" in d.rationale, d.rationale
    n = next(k for k, a in enumerate(sent[-1]) if a.kind == "search")
    blue = {str(p["id"]) for p in me(row)["battlefield"] if p["name"] in ("Tundra", "Underground Sea", "Otawara, Soaring City")}
    assert blue - {a.pid for a in sent[-1][:n]}, [(a.kind, a.name, a.pid, a.colour) for a in sent[-1]]


def test_a_spell_of_the_line_is_paid_beside_the_answer_too(monkeypatch):
    """tr-r19 ia-fresh-02 row 135: Deadpool took four lands beside an untapped Mana Vault, and Silence could not be cast. Whether he is
    cast now at all is another rule's question."""
    from commander_lab.agents.csi import sis_ahead
    sent, send = [], sis_ahead._send
    monkeypatch.setattr(sis_ahead, "_send", lambda *a: sent.append(send(*a)) or sent[-1])
    _d, row = decided("vault")
    ids = {str(p["id"]): p["name"] for p in me(row)["battlefield"]}
    plan = [ids[e.split(":")[0]] for e in sent[-1][0].action["mana_plan"].split(",")]
    assert "cast Deadpool" in sent[-1][0].reason and "Mana Vault" in plan and len(plan) == 3, sent[-1]


def test_a_tax_takes_mana_that_nothing_can_use():
    """{G} floats and pays it; the engine may tap the only blue source instead, so it is paid only without a blue answer in hand."""
    d, _row = decided("tax")
    assert d.params["choice"] == "no" and "An Offer You Can't Refuse" in d.rationale, d.rationale
    d, _row = decided("tax", lambda row: me(row).update(hand=[h for h in me(row)["hand"] if h["name"] != "An Offer You Can't Refuse"]))
    assert d.params["choice"] == "yes", d.rationale


def test_a_tax_does_not_take_the_mana_of_an_answer():
    def swords(row):
        me(row)["hand"].append({"name": "Swords to Plowshares", "id": "p990", "mana_cost": "{W}", "rules": []})
        me(row).pop("mana_pool", None)
    d, _row = decided("tax", swords)
    assert d.params["choice"] == "no", d.rationale


def test_no_tax_is_paid_while_our_tutor_waits():
    """tr-r19 ia-fresh-07 row 137: Esper Sentinel's {1} under our own Demonic Tutor; the card it finds may need the mana."""
    d, _row = decided("tutor")
    assert d.params["choice"] == "no" and "Demonic Tutor" in d.rationale, d.rationale
