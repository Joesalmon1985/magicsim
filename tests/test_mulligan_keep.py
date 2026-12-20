"""The paid second seven (I-035, family I-003 / F-076): a free-mulligan seven that casts three plays by turn 3 from two
mana lands is kept, because the mulligan swaps it for a random six. Recorded hands come from the round 7 decision
records (tests/fixtures/mulligan-keep-hands.json, cut from runs/tr-r07-*); each is replayed through the whole pilot with
the config its seat played (csi-001-basic-goldfish, csi-001-basic ...). The first four are keeps the old rules threw back
(the first is the Sisay game 3 hand: Command Tower, Tundra, Derevi, Esper Sentinel, Mockingbird, Mystic Remora and
Legolas's Quick Reflexes, mulliganed to four cards); the rest guard the existing mulligans."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.catalogue import Catalogue

from tests.test_keep_rule import ROOT, hand_of, rule

CASES = json.loads((ROOT / "tests/fixtures/mulligan-keep-hands.json").read_text(encoding="utf-8"))
CAT = ROOT / "data/catalogue/lab-decks-v1.json"
pytestmark = pytest.mark.skipif(not CAT.exists(), reason="lab catalogue not built")


def pilot(case, **overrides):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    cfg = AgentConfig.load(ROOT / f"configs/agents/{case['agent']}.toml")
    cfg.params.update(overrides)
    a = CsiPlayer(config=cfg)
    cmd, decklist = deck_lines(case["deck"])
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="Me", commander=" + ".join(cmd), decklist=decklist))
    return a


def ask(case, **overrides):
    # keep.py's rule is what these cases pin: in goldfish configs the keep plan (MK, csi/handplan.py, tested in
    # tests/test_keep_plan.py) answers first unless it is switched off
    from tests.test_competitive import _replay
    req = _replay(dict(case["row"], seat=0))
    req.player_name = "Me"
    overrides.setdefault("csi_keep_plan", 0)
    return pilot(case, **overrides).decide(req)


@pytest.mark.parametrize("key", sorted(CASES))
def test_the_pilot_decides_each_recorded_paid_seven(key):
    case = CASES[key]
    d = ask(case)
    assert d.params["choice"] == case["expect"], (key, d.rationale)


def test_the_sisay_game_3_seven_is_kept_for_its_plays():
    case = CASES["sisay-c548-tower-tundra-engines"]
    hand = hand_of(case)
    assert len(hand) == 7 and "Command Tower" in hand and "Mystic Remora" in hand
    v = rule("sisay").decide(hand, free=False)
    assert v is not None and not v.mulligan and v.level == "keep-paid-seven", v
    assert "Mystic Remora" in v.why and "Esper Sentinel" in v.why


def test_the_same_hand_on_the_free_seven_is_not_taken_by_the_paid_clause():
    # the free first seven is compared with another seven: the new clause is for the paid second seven only
    v = rule("sisay").decide(hand_of(CASES["sisay-c548-tower-tundra-engines"]), free=True)
    assert v is None or v.level != "keep-paid-seven", v


def test_two_lands_and_two_plays_without_a_draw_engine_still_go_through_the_old_logic():
    # Tower + Tundra, Esper Sentinel (draw engine) + one more play is enough; with two non-engine plays and a dead card it is not
    r = rule("sisay")
    engine = ["Command Tower", "Tundra", "Esper Sentinel", "Mystic Remora", "Derevi, Empyrial Tactician",
              "Heliod's Intervention", "Stoneforge Mystic"]
    v = r.decide(engine)
    assert v is not None and not v.mulligan and v.level == "keep-paid-seven"
    two_plays = ["Command Tower", "Tundra", "Legolas's Quick Reflexes", "Swords to Plowshares", "Derevi, Empyrial Tactician",
                 "Consecrated Sphinx", "Teferi, Who Slows the Sunset"]
    v = r.decide(two_plays)
    assert v is None or v.level != "keep-paid-seven", v


def test_a_partner_commander_castable_by_turn_3_counts_as_a_play():
    r = rule("rogthras")
    hand = ["Breeding Pool", "Command Tower", "Mockingbird", "Pact of Negation", "Gilded Drake", "Chatterstorm", "Flare of Denial"]
    rep = r.analyse(hand)
    assert "Thrasios, Triton Hero" in rep.cmdr_plays
    assert "Thrasios, Triton Hero" not in rep.plays[3]          # the old counts are unchanged


def test_protections_hold_on_the_paid_seven():
    r = rule("sisay")
    # no land that makes mana
    assert r.decide(["Chrome Mox", "Sol Ring", "Esper Sentinel", "Mystic Remora", "Swords to Plowshares", "Silence",
                     "Demonic Tutor"], free=False).mulligan
    # colourless-only lands: nothing castable in colour
    v = r.decide(["Gemstone Caverns", "Cavern of Souls", "Derevi, Empyrial Tactician", "Esper Sentinel", "Mystic Remora",
                  "Mockingbird", "Swords to Plowshares"], free=False)
    assert v is None or not v.level == "keep-paid-seven", v
    # one land and nothing else: not rescued by the paid-seven clause (it needs two mana lands)
    v = r.decide(["Command Tower", "Esper Sentinel", "Mystic Remora", "Mockingbird", "Swords to Plowshares", "Silence",
                  "Demonic Tutor"], free=False)
    assert v is not None and v.mulligan


# ---- every deck, both pilot configs (the owner's rule: a fix found on Sisay is checked on the others) ----------------
# No recorded BlueFarm or Kinnan paid seven in tr-r01..tr-r07 was thrown back that this clause now keeps (their only
# differences on replay are older-rule one-landers), so these hands are built from recorded hands' card pools.
SEVENS = {
    "bluefarm": ["Underground Sea", "Tundra", "Mystic Remora", "Esper Sentinel", "Rhystic Study", "Fierce Guardianship", "Necropotence"],
    "kinnan": ["Island", "Tropical Island", "Mystic Remora", "Elvish Mystic", "Rhystic Study", "Force of Will", "Consecrated Sphinx"],
    "rogthras": ["Breeding Pool", "Command Tower", "Mockingbird", "Mystic Remora", "Pact of Negation", "Gilded Drake", "Chatterstorm"],
    "sisay": ["Command Tower", "Tundra", "Mockingbird", "Mystic Remora", "Esper Sentinel", "Legolas's Quick Reflexes", "Swords to Plowshares"],
}
CONFIGS = {"bluefarm": ("csi-001", "csi-001-goldfish"), "kinnan": ("csi-001", "csi-001-goldfish"),
           "rogthras": ("csi-001-basic", "csi-001-basic-goldfish"), "sisay": ("csi-001-basic", "csi-001-basic-goldfish")}


def with_hand(case, names):
    import copy
    row = copy.deepcopy(case["row"])
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    cat = Catalogue.load(CAT)
    me["hand"] = [{"name": n, "id": f"p{i}", "rules": list((cat.get(n) or {}).get("rules") or []),
                   "mana_cost": (cat.get(n) or {}).get("mana_cost"), "is_land": "Land" in ((cat.get(n) or {}).get("types") or [])}
                  for i, n in enumerate(names)]
    me["hand_size"] = len(names)
    return dict(case, row=row)


@pytest.mark.parametrize("deck,agent", [(d, a) for d in SEVENS for a in CONFIGS[d]])
def test_each_deck_keeps_a_two_land_seven_with_cheap_engines_on_both_configs(deck, agent):
    base = CASES["sisay-c548-tower-tundra-engines"]
    case = with_hand(dict(base, deck=deck, agent=agent), SEVENS[deck])
    v = rule(deck).decide(SEVENS[deck], free=False)
    assert v is not None and not v.mulligan and v.level == "keep-paid-seven", (deck, v)
    d = ask(case)
    assert d.params["choice"] == "no", (deck, agent, d.rationale)


@pytest.mark.parametrize("deck", sorted(SEVENS))
def test_each_deck_still_sends_back_a_one_land_paid_seven_without_mana(deck):
    hand = [SEVENS[deck][0]] + SEVENS[deck][2:] + ["Silence"]     # one land, no second land or rock
    v = rule(deck).decide(hand, free=False)
    assert v is not None and v.mulligan, (deck, v)
