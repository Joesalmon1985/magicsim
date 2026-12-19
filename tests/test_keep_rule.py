"""The opening-hand keep rule (commander_lab/agents/csi/keep.py), checked on real opening hands cut from the training
rounds' decision records (tests/fixtures/keep-rule-hands.json: tr-r01 / tr-r01g / tr-r02), for all four decks and
both pilot configs (csi-001: BlueFarm, Kinnan; csi-001-basic: RogThras, Sisay)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from commander_lab.catalogue import Catalogue

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "data/catalogue/lab-decks-v1.json"
CASES = json.loads((ROOT / "tests/fixtures/keep-rule-hands.json").read_text(encoding="utf-8"))
CONFIG = {"bluefarm": "csi-001", "kinnan": "csi-001", "rogthras": "csi-001-basic", "sisay": "csi-001-basic"}
pytestmark = pytest.mark.skipif(not CAT.exists(), reason="lab catalogue not built")

_cat = None


def catalogue():
    global _cat
    if _cat is None:
        _cat = Catalogue.load(CAT)
    return _cat


def deck_lists(deck):
    cards, cmd, sec = [], [], None
    for line in (ROOT / f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line in ("Commander", "Deck"):
            sec = line
            continue
        m = re.match(r"(\d+) (.+)", line)
        if m:
            (cmd if sec == "Commander" else cards).append(m.group(2))
    return cards + cmd, cmd


def rule(deck, **params):
    from commander_lab.agents.csi.keep import KeepRule
    cards, cmd = deck_lists(deck)
    return KeepRule(catalogue(), cards, cmd, (lambda k, d: params.get(k, d)) if params else None)


def hand_of(case):
    me = next(b for b in case["row"]["observation"]["board"] if b.get("is_you"))
    return [h["name"] for h in me["hand"]]


def pilot(deck, **overrides):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    cfg = AgentConfig.load(ROOT / f"configs/agents/{CONFIG[deck]}.toml")
    cfg.params.update(overrides)
    a = CsiPlayer(config=cfg)
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="Me", commander=" + ".join(cmd), decklist=decklist))
    return a


def ask(a, case):
    from tests.test_competitive import _replay
    req = _replay(dict(case["row"], seat=0))
    req.player_name = "Me"
    return a.decide(req)


# ---- the recorded hands -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(CASES))
def test_the_rule_decides_each_recorded_hand(key):
    case = CASES[key]
    v = rule(case["deck"]).decide(hand_of(case), case["row"]["message"].startswith("Mulligan for free"))
    if case["expect"] == "yes":
        assert v is not None and v.mulligan, (key, v)
    else:
        assert v is None or not v.mulligan, (key, v)


@pytest.mark.parametrize("key", sorted(CASES))
def test_each_pilot_config_takes_the_rules_decision(key):
    # the whole pilot, not the rule alone: csi-001 for BlueFarm and Kinnan, csi-001-basic for RogThras and Sisay
    case = CASES[key]
    d = ask(pilot(case["deck"]), case)
    assert d.params["choice"] == case["expect"], (key, d.rationale)


@pytest.mark.parametrize("key", sorted(k for k, c in CASES.items() if c["expect"] == "yes"))
def test_with_the_rule_off_the_recorded_keep_comes_back(key):
    if CASES[key]["role"] == "tr-r03-chain":
        pytest.skip("tr-r03 rows record the rule's own answers")
    # csi_keep = 0 is the old behaviour: the pilots kept these hands (as the records show)
    case = CASES[key]
    d = ask(pilot(case["deck"], csi_keep=0), case)
    assert d.params["choice"] == case["recorded"], (key, d.rationale)


def test_every_deck_has_a_hand_the_rule_sends_back_and_one_it_keeps():
    for deck in CONFIG:
        mine = [c for c in CASES.values() if c["deck"] == deck]
        assert any(c["expect"] == "yes" for c in mine), deck
        assert any(c["expect"] == "no" for c in mine), deck


def test_the_58eb_hand_is_sent_back_for_its_colours():
    # tr-r02 ia g03-58eb: RogThras kept Ancient Tomb, Emergence Zone, Sol Ring, Springleaf Drum, Biomancer's Familiar
    # and Wild Growth: every land and the rock make colourless, the spells need G and U
    case = CASES["rog-58eb-colourless-six"]
    hand = hand_of(case)
    assert len(hand) == 6 and "Ancient Tomb" in hand and "Sol Ring" in hand
    v = rule("rogthras").decide(hand)
    assert v.mulligan and v.level == "colours", v


# ---- the rule's parts ---------------------------------------------------------------------------------------------

def test_a_hand_of_four_cards_or_fewer_is_always_kept():
    r = rule("kinnan")
    assert not r.decide(["Basalt Monolith", "Mana Vault", "Sol Ring", "Chrome Mox"]).mulligan      # no land at all: the floor
    assert not r.decide(["Island", "Reshape", "Fierce Guardianship"]).mulligan


def test_five_cards_go_back_only_with_no_mana_at_all():
    r = rule("kinnan")
    assert r.decide(["Reshape", "Consecrated Sphinx", "Force of Will", "Mindbreak Trap", "Pongify"]).mulligan
    assert r.decide(["Island", "Reshape", "Consecrated Sphinx", "Force of Will", "Mindbreak Trap"]) is None


def test_one_land_needs_two_more_sources_and_two_plays():
    r = rule("kinnan")
    ok = ["Forest", "Sol Ring", "Llanowar Elves", "Elvish Mystic", "Badgermole Cub", "Enduring Vitality", "Endurance"]
    assert r.decide(ok, True) is None, r.decide(ok, True)
    # Sol Ring alone is one source, not two
    assert r.decide(["Forest", "Sol Ring", "Consecrated Sphinx", "Mirage Mirror", "Endurance", "Pongify", "Gilded Drake"], True).level == "one-land"
    # the same hand with blue spells only: the colours do not meet the cards
    assert r.decide(["Forest", "Sol Ring", "Llanowar Elves", "Elvish Mystic", "Valley Floodcaller", "Pongify", "Reshape"], True).mulligan
    # dorks the land's colour cannot cast do not count (Island makes no G)
    assert r.decide(["Island", "Sol Ring", "Llanowar Elves", "Elvish Mystic", "Fyndhorn Elves", "Consecrated Sphinx", "Hullbreaker Horror"], True).mulligan


def test_one_shot_mana_is_not_a_second_source():
    r = rule("bluefarm")
    hand = ["Marsh Flats", "Lotus Petal", "Dark Ritual", "Cabal Ritual", "Demonic Tutor", "Silence", "Force of Will"]
    assert r.decide(hand, True).level == "one-land"
    assert r.decide(hand, False) is None                  # a paid seven: Lotus Petal and the rituals are other mana
    assert r.decide(["Marsh Flats", "Demonic Tutor", "Silence", "Force of Will", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"], False).level == "one-land"


def test_gaeas_cradle_and_the_colourless_lands_are_counted_for_what_they_make():
    r = rule("kinnan")
    rep = r.analyse(["Gaea's Cradle", "Forest", "Island", "Reshape", "Pongify", "Sol Ring", "Subtlety"])
    assert rep.lands == 2                      # Cradle makes nothing without a creature
    caverns = r.analyse(["Gemstone Caverns", "Ancient Tomb", "Reshape", "Pongify", "Subtlety", "Sol Ring", "Mana Vault"])
    assert caverns.colours == ""               # Gemstone Caverns is colourless unless it starts on the battlefield


def test_mox_diamond_needs_a_land_to_discard_and_chrome_mox_a_card_to_exile():
    r = rule("sisay")
    two = r.analyse(["Mox Diamond", "Tundra", "Tarnished Citadel", "Dismember", "Teferi, Time Raveler", "Esper Sentinel", "Swan Song"])
    assert "Mox Diamond" not in two.sources                # two lands: the discard would leave one
    three = r.analyse(["Mox Diamond", "Tundra", "Tarnished Citadel", "Plateau", "Dismember", "Teferi, Time Raveler", "Esper Sentinel"])
    assert "Mox Diamond" in three.sources
    lone = r.analyse(["Chrome Mox", "Tundra", "Forest"])   # a three-card hand has nothing to exile
    assert "Chrome Mox" not in lone.sources


def test_a_six_card_hand_with_two_lands_and_two_plays_is_not_thrown_back_for_its_score():
    r = rule("rogthras")
    hand = ["Forest", "Island", "Faerie Mastermind", "Delighted Halfling", "Snap", "Force of Will"]
    v = r.decide(hand)
    assert v is not None and not v.mulligan and v.level == "keep-six", v


def test_the_parameters_are_in_every_generated_config():
    for name in ("csi-001", "csi-001-basic", "csi-001-goldfish", "csi-001-basic-goldfish"):
        text = (ROOT / f"configs/agents/{name}.toml").read_text(encoding="utf-8")
        for k in ("csi_keep", "csi_keep_floor", "csi_keep_one_land_sources", "csi_keep_one_land_plays"):
            assert re.search(rf"^{k} = ", text, flags=re.M), (name, k)


def test_a_paid_seven_with_a_rock_is_not_refused_for_one_land():
    # tr-r03 chains: the second seven costs a card; only a one-lander with no other mana at all goes back
    r = rule("bluefarm")
    hand = ["Marsh Flats", "Mana Vault", "Ad Nauseam", "Chain of Vapor", "Mindbreak Trap", "Redirect Lightning", "Silence"]
    assert r.decide(hand, True).mulligan
    assert r.decide(hand, False) is None


def test_six_cards_are_not_refused_for_one_land_but_are_for_no_land():
    r = rule("bluefarm")
    assert r.decide(["Volcanic Island", "Culling the Weak", "Delney, Streetwise Lookout", "Flusterstorm", "Intuition", "Redirect Lightning"]) is None
    assert r.decide(["Culling the Weak", "Delney, Streetwise Lookout", "Flusterstorm", "Intuition", "Redirect Lightning", "Silence"]).level == "no-land"


def test_a_tutor_with_a_turn_one_mana_source_keeps_a_one_land_free_seven():
    r = rule("bluefarm")
    hand = ["Marsh Flats", "Sol Ring", "Demonic Tutor", "Intuition", "Silence", "Chain of Vapor", "Redirect Lightning"]
    assert r.decide(hand, True) is None
    assert r.decide(["Marsh Flats", "Demonic Tutor", "Intuition", "Silence", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"], True).mulligan   # no source


def test_the_loosening_parameters_are_in_every_generated_config():
    for name in ("csi-001", "csi-001-basic", "csi-001-goldfish", "csi-001-basic-goldfish"):
        text = (ROOT / f"configs/agents/{name}.toml").read_text(encoding="utf-8")
        for k in ("csi_keep_one_land_down_to", "csi_keep_one_land_paid", "csi_keep_exempt_pieces"):
            assert re.search(rf"^{k} = ", text, flags=re.M), (name, k)


def test_arcane_signet_costs_two_so_a_lone_land_does_not_cast_it_but_land_plus_sol_ring_does():
    r = rule("bluefarm")
    lone = ["Marsh Flats", "Arcane Signet", "Intuition", "Silence", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"]
    assert "Arcane Signet" not in r.analyse(lone).sources          # {2}: one land cannot cast it on turn 2
    assert r.decide(lone, True).mulligan
    with_ring = ["Marsh Flats", "Sol Ring", "Arcane Signet", "Intuition", "Silence", "Chain of Vapor", "Redirect Lightning"]
    rep = r.analyse(with_ring)
    assert "Sol Ring" in rep.t1_sources and "Arcane Signet" in rep.sources   # land + Sol Ring pay for it by turn 2


def test_lion_eye_diamond_alone_is_not_mana_for_a_one_land_hand():
    r = rule("bluefarm")
    hand = ["Marsh Flats", "Lion's Eye Diamond", "Intuition", "Silence", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"]
    assert "Lion's Eye Diamond" not in r.analyse(hand).sources
    assert r.decide(hand, True).mulligan
    no_freeze = ["Marsh Flats", "Lion's Eye Diamond", "Underworld Breach", "Silence", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"]
    assert r.decide(no_freeze, True).mulligan


def test_a_one_land_hand_with_the_breach_line_is_kept_for_lion_eye_diamond():
    r = rule("bluefarm")
    hand = ["Volcanic Island", "Lion's Eye Diamond", "Underworld Breach", "Brain Freeze", "Silence", "Chain of Vapor", "Redirect Lightning"]
    assert r.decide(hand, True) is None
    assert r.decide(hand, False) is None
    nolands = ["Lion's Eye Diamond", "Underworld Breach", "Brain Freeze", "Silence", "Chain of Vapor", "Redirect Lightning", "Flusterstorm"]
    assert r.decide(nolands, True).level == "no-land"
