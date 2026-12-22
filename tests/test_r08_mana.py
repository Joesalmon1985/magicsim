"""tr-r08 mana fixes: optional payments only from the surplus after planned plays, payments counted from untapped
sources, no Sisay search without an exact payment, and the keep rule's colour test (commander_lab/agents/csi/
optional_pay.py, cushion.py, sisay_convert.py, sisay_dev.py, keep.py). Rows are cut from the seats' own decision
records (tests/fixtures/r08-mana.json, each with its `source`); every test failed on tp-b9.
"""
import json

import pytest
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_keep_rule import rule

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/r08-mana.json").read_text(encoding="utf-8"))

@pytest.fixture
def old_plan(monkeypatch):
    """The search planner alone, which still answers where the exact-board plan (sis_ahead, round 11) has nothing sooner."""
    from commander_lab.agents.csi import sis_ahead
    monkeypatch.setattr(sis_ahead, "recommend", lambda *_a: ([], None))


def _agent(row, deck, config):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / config))
    a.config.params["sisay_convert_budget"] = 2990
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _req(row, seq=1):
    req = _replay(row)
    req.player_name = row["player"]
    req.seq = seq
    return req


def _hand(row):
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    return [h["name"] for h in me["hand"]]


# ---- 1. optional payments only from the surplus after planned plays -------------------------------------------------

def test_d618_vault_untap_kept_off_the_search_colours():
    """d618 rows 178 and 220: Sisay's {W}{U}{B}{R}{G} search was legal in the upkeep; 'Pay {4} to untap Mana Vault?'
    was answered yes ('9 mana'), the {4} tapped Chrome Mox, Hierarch, Tropical Island and Tundra, and the search was
    gone in the main phase, two turns running. Now the {4} is declined: some choice of taps leaves no search."""
    for key in ("d618-178", "d618-220"):
        row = ROWS[key]
        assert row["decision"] == {"choice": "yes"}
        d = _agent(row, "sisay", "csi-001-basic.toml").decide(_req(row))
        assert d.params == {"choice": "no"}, (key, d.rationale)
        assert "Sisay's search cannot be paid" in d.rationale, d.rationale


def test_ecdf_vault_untap_declined_with_derevi_and_the_search_planned():
    row = ROWS["ecdf-153"]
    assert row["decision"] == {"choice": "yes"}
    d = _agent(row, "sisay", "csi-001-basic-goldfish.toml").decide(_req(row))
    assert d.params == {"choice": "no"}, d.rationale


def test_vault_check_passes_with_surplus():
    """The rule is a surplus test, not a ban: with nothing planned the {4} is the existing answers' call."""
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi import optional_pay as op
    row = ROWS["d618-178"]
    a = _agent(row, "sisay", "csi-001-basic.toml")
    seen = {}
    real = op.check
    op.check = lambda ctx, n, back=None: seen.setdefault("r", real(ctx, n, back))
    real_plays = op._plays
    op._plays = lambda ctx, avail: []
    try:
        a.decide(_req(row))
    finally:
        op.check, op._plays = real, real_plays
    assert seen["r"][0] is True, seen


# ---- 2. payments counted from untapped sources ----------------------------------------------------------------------

def test_c227_transmute_artifact_pays_the_difference_from_untapped_lands():
    """c227 rows 99-103: verified win kinnan_basalt_thrasios; Transmute Artifact sacrificed Mana Vault (MV 1) and
    picked Basalt Monolith (MV 3): X = 2 with Boseiju and Command Tower untapped. The old rule wanted 3 mana in all
    ('too little mana') and Basalt went to the graveyard. Now X is the difference and is paid."""
    assert ROWS["c227-103"]["decision"] == {"choice": "no"}
    a = _agent(ROWS["c227-99"], "kinnan", "csi-001.toml")
    for i in (99, 100, 101, 102):
        a.decide(_req(ROWS[f"c227-{i}"], seq=i))
    d = a.decide(_req(ROWS["c227-103"], seq=103))
    assert d.params == {"choice": "yes"}, d.rationale
    assert "X=2 for Basalt Monolith" in d.rationale, d.rationale


def test_6068_flusterstorm_counter_tax_counts_untapped_sources():
    """6068 RogThras1 row 123: two Flusterstorms on our Green Sun's Zenith; 'Pay {1}?' declined by the generic
    'decline costs that hurt us'. The review read Chrome Mox and Mox Amber as untapped mana, but an opposing
    Collector Ouphe stops both (their rules carry "Can't use activated abilities"): the decline was right. The tax
    rule now answers counter taxes for decks without the card model too, from the untapped sources: no here, and yes
    on the same board without the Ouphe."""
    import copy
    row = ROWS["6068-123"]
    assert row["decision"] == {"choice": "no"}
    d = _agent(row, "rogthras", "csi-001-basic.toml").decide(_req(row))
    assert d.params == {"choice": "no"} and "counter unless paid" in d.rationale, d.rationale
    free = copy.deepcopy(row)
    for b in free["observation"]["board"]:
        b["battlefield"] = [p for p in b["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in b["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "Collector Ouphe" not in r]
    d = _agent(free, "rogthras", "csi-001-basic.toml").decide(_req(free))
    assert d.params == {"choice": "yes"}, d.rationale
    assert "counter unless paid" in d.rationale


# ---- 3. Sisay's search: Chrome Mox's colours, and no activation without an exact payment ----------------------------

def test_e91e_search_paid_with_chrome_mox_imprint(old_plan):
    """e91e Sisay1 row 124: Chrome Mox imprinted Spider-Woman ({1}{W/U}) was not a source of the search's payment;
    with no exact plan the search went to the generic payer, rolled back, and was hidden for the turn. Now the Mox
    pays W or U and the activation carries the exact plan."""
    row = ROWS["e91e-124"]
    assert "mana_plan" not in row["decision"]
    d = _agent(row, "sisay", "csi-001-basic-goldfish.toml").decide(_req(row))
    assert d.params.get("choice") == row["decision"]["choice"], d.rationale
    plan = d.params.get("mana_plan", "")
    assert plan and "p252" in plan.split(","), d.params         # p252: Chrome Mox


def test_no_search_without_an_exact_payment():
    """The same board without Chrome Mox: no exact {W}{U}{B}{R}{G}; the search is not activated (by sisay dev or the
    reference's card_adviser)."""
    import copy
    row = copy.deepcopy(ROWS["e91e-124"])
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Chrome Mox"]
    d = _agent(row, "sisay", "csi-001-basic-goldfish.toml").decide(_req(row))
    sisay = next(c["id"] for c in row["legal"]["choices"] if c["name"] == "Sisay, Weatherlight Captain")
    assert d.params.get("choice") != sisay, d.rationale


# ---- 4. the keep rule's colour test -----------------------------------------------------------------------------------

def test_2c4f_seven_with_birds_and_command_tower_is_not_a_colour_mulligan():
    """2c4f Sisay row 1: four lands (Command Tower, Plateau, two fetches), Birds, Bloom Tender, Mox Amber: '[colours]
    cast nothing' because the only spells were mana pieces. Birds and Sisay are castable in colour: no colour verdict
    (the pilot's own keep decides)."""
    row = ROWS["2c4f-1"]
    assert row["decision"] == {"choice": "yes"} and "[colours]" in row["rationale"]
    v = rule("sisay").decide(_hand(row), True)
    assert v is None or not v.mulligan, v


def test_2d4b_one_lander_not_exempted_by_an_uncastable_tutor():
    """2d4b RogThras1 row 1 (free seven): Minamo (blue), Sol Ring, Lotus Petal; Chord of Calling ({X}{G}{G}{G}) was
    the 'tutor with a turn-1 source' that exempted it from the one-land rule. A piece the hand cannot cast in colour
    no longer exempts: mulligan."""
    row = ROWS["2d4b-1"]
    assert row["decision"] == {"choice": "no"}
    v = rule("rogthras").decide(_hand(row), True)
    assert v is not None and v.mulligan and v.level == "one-land", v
