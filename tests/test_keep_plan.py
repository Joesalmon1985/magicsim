"""Migration step MK: the goldfish keep decision asks each deck's development plan (csi/handplan.py) how many turns a
hand needs to reach its first engine or win line, on the shared resource model, against the mulligan's calibrated
value (data/csi/keep-plan-table.json).

The recorded hands are every mulligan prompt (and London bottom) of the 14 round 9 seats whose verdict layer is
"mulligan" (runs/tr-r09/verdicts/*-gf.jsonl; tests/fixtures/r09-mulligan-seats.json). Each case's ``expect`` is the
verdict's reading: the loose keeps mulligan, the good throw-backs keep; ``None`` where the verdict shows neither
decision faster."""

from __future__ import annotations

import json
import time

import pytest

from tests.test_keep_rule import CAT, ROOT, catalogue, deck_lists

CASES = json.loads((ROOT / "tests/fixtures/r09-mulligan-seats.json").read_text(encoding="utf-8"))
MULLS = {k: c for k, c in CASES.items() if c["message"].startswith("Mulligan")}
BOTTOMS = {k: c for k, c in CASES.items() if c["message"].startswith("Select a card")}
pytestmark = pytest.mark.skipif(not CAT.exists(), reason="lab catalogue not built")

_plans: dict = {}


def plan(deck: str):
    from commander_lab.agents.csi import handplan
    if deck not in _plans:
        cards, cmd = deck_lists(deck)
        _plans[deck] = handplan.plan_for(catalogue(), cards, cmd)
    return _plans[deck]


def verdict(case):
    from commander_lab.agents.csi import handplan
    return handplan.decide(plan(case["deck"].lower()), case["hand"], case["message"].startswith("Mulligan for free"))


def pilot(deck, config="csi-001-basic-goldfish", **overrides):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    if deck in ("bluefarm", "kinnan"):
        config = config.replace("-basic", "")
    cfg = AgentConfig.load(ROOT / f"configs/agents/{config}.toml")
    cfg.params.update(overrides)
    a = CsiPlayer(config=cfg)
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="Me", commander=" + ".join(cmd), decklist=decklist))
    return a


def ask(case, config="csi-001-basic-goldfish", **overrides):
    from tests.test_competitive import _replay
    req = _replay(dict(case["row"], seat=0))
    req.player_name = "Me"
    return pilot(case["deck"].lower(), config, **overrides).decide(req)


# ---- the round 9 mulligan seats -------------------------------------------------------------------------------------

# Where the plan and the verdict's reading differ, and why (the plan's estimate T against the mulligan's value V, own
# turns; the margin is 0.25). These pin the plan's decision so that a model change shows here.
DISAGREE = {
    # within the margin: the plan sees the hand as about as fast as the mulligan
    "bluefarm-gf24-fresh-01-2": "Gemstone Caverns + Mox Diamond + Gifts: T 8.15 against V(6) 8.10",
    # the plan rates the hand faster than the mulligan: Consultation + Intuition is one or two cards from the line,
    # and Watery Grave + Cabal Ritual pay Intuition on turn 2-3 once a second land comes
    "bluefarm-gf24-seen-07-1": "Consultation, Intuition, Cabal Ritual, Watery Grave: T 6.90 against V(paid7) 7.63",
    # rogthras's first engine piece: Sylvan Scrying finds Gaea's Cradle for two bodies (Ouphe, Marwyn) with Thrasios
    "rogthras-gf24-fresh-11-2": "Forest, Sokenzan, Sylvan Scrying, Ouphe, Marwyn: T 4.80 against V(6) 6.07",
    # Pia digs, Mox Diamond and three lands cast Thrasios on turn 2: the plan sees a fast first engine piece
    "rogthras-gf24-fresh-05-4": "Deserted Temple, Caverns, Sokenzan, Mox Diamond, Pia: T 4.40 against V(5) 6.89",
}
AGREE = sorted(k for k, c in MULLS.items() if c["expect"] and k not in DISAGREE)


@pytest.mark.parametrize("key", AGREE)
def test_each_round9_mulligan_seat_takes_the_verdicts_decision(key):
    case = MULLS[key]
    v = verdict(case)
    assert ("yes" if v.mulligan else "no") == case["expect"], (key, case["why"], v.why)


@pytest.mark.parametrize("key", sorted(DISAGREE))
def test_where_the_plan_differs_from_the_verdict_it_says_why(key):
    case = MULLS[key]
    v = verdict(case)
    assert ("yes" if v.mulligan else "no") != case["expect"], (key, v.why)
    assert v.estimate is not None and v.value is not None, v


@pytest.mark.parametrize("key", AGREE)
def test_the_goldfish_pilot_takes_the_keep_plans_decision(key):
    case = MULLS[key]
    d = ask(case)
    assert d.params["choice"] == case["expect"], (key, d.rationale)
    assert "keep plan" in d.rationale, d.rationale


def test_every_round9_mulligan_seat_is_covered():
    seats = {(c["cell"], c["deck"]) for c in CASES.values()}
    assert len(seats) == 14, seats


def test_most_loose_keeps_now_mulligan_and_most_good_throw_backs_keep():
    # the round 9 classes, counted: recorded keeps the verdict calls loose, and recorded mulligans it calls good hands
    loose = [k for k, c in MULLS.items() if c["expect"] == "yes" and c["recorded"] == "no"]
    good = [k for k, c in MULLS.items() if c["expect"] == "no" and c["recorded"] == "yes"]
    fixed_loose = [k for k in loose if verdict(MULLS[k]).mulligan]
    fixed_good = [k for k in good if not verdict(MULLS[k]).mulligan]
    assert (len(fixed_loose), len(loose)) == (5, 8), fixed_loose
    assert (len(fixed_good), len(good)) == (5, 5), fixed_good


def test_kinnan_s_mana_led_goal_keeps_mana_hands():
    # kinnan_dev: Kinnan with the mana for its dig is the first engine (the r09 throw-back with Mox Diamond, Signet
    # and Cradle is kept; MK's first version wanted Basalt or Monolith in it)
    v = verdict(MULLS["kinnan-gf24-seen-04-1"])
    assert not v.mulligan and v.estimate.goal in ("kinnan_dig", "kinnan_thrasios"), v


def test_rogthras_keeps_the_tp_b10m1_winning_paid_seven():
    # tp-b10m1 fresh-01: RogThras kept this paid seven and won on turn 7
    from commander_lab.agents.csi import handplan
    hand = ["Badgermole Cub", "Commandeer", "Faerie Mastermind", "Mindbreak Trap", "Tropical Island",
            "Verdant Catacombs", "Wooded Foothills"]
    v = handplan.decide(plan("rogthras"), hand, False)
    assert not v.mulligan, v


def test_interaction_is_worth_nothing_in_goldfish():
    # F-104 (rogthras fresh-09): Swat, Force of Negation, Mindbreak Trap; other interaction in their place changes
    # nothing but the draws (the seed is the hand), so the two estimates agree within sampling noise
    from commander_lab.agents.csi import handplan
    p = plan("rogthras")
    hand = MULLS["rogthras-gf24-fresh-09-2"]["hand"]
    other = {"Deflecting Swat": "Snapback", "Force of Negation": "Swan Song", "Mindbreak Trap": "Flusterstorm"}
    blank = [other.get(h, h) for h in hand]
    lib = handplan.library_of(p, hand)
    a = handplan.hand_turns(p, hand, library=lib, samples=600).turn
    b = handplan.hand_turns(p, blank, library=lib, samples=600).turn
    assert abs(a - b) < 0.35, (a, b)


def test_colour_sources_count_for_what_they_make():
    # F-092 (bluefarm seen-07): Cavern of Souls' colour is creature-only and Mox Opal needs metalcraft; the same hand
    # with Underground Sea and Chrome Mox for them is faster
    from commander_lab.agents.csi import handplan
    p = plan("bluefarm")
    hand = MULLS["bluefarm-gf24-seen-07-1"]["hand"]
    good = [{"Cavern of Souls": "Underground Sea", "Mox Opal": "Sol Ring"}.get(h, h) for h in hand]
    lib = handplan.library_of(p, hand)
    assert handplan.hand_turns(p, good, library=lib).turn < handplan.hand_turns(p, hand, library=lib).turn


def test_the_estimate_is_deterministic_and_reads_no_library_order():
    from commander_lab.agents.csi import handplan
    p = plan("sisay")
    hand = MULLS["sisay-gf24-seen-02-2"]["hand"]
    a = handplan.hand_turns(p, hand)
    b = handplan.hand_turns(p, list(reversed(hand)))
    assert a.turn == b.turn and a.firsts == b.firsts


# ---- the London bottom ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(BOTTOMS))
def test_the_bottom_is_no_worse_than_the_recorded_bottom(key):
    from commander_lab.agents.csi import handplan
    case = BOTTOMS[key]
    p = plan(case["deck"].lower())
    hand = case["hand"]
    pick = handplan.bottom(p, hand, 1)[0]
    lib = handplan.library_of(p, hand)

    def after(c):
        rest = list(hand)
        rest.remove(c)
        return handplan.hand_turns(p, rest, library=lib).turn
    assert after(pick) <= after(case["recorded"]), (key, pick, case["recorded"])


def test_the_bottom_sends_goldfish_interaction_first():
    from commander_lab.agents.csi import handplan
    hand = BOTTOMS["rogthras-gf24-fresh-12-3"]["hand"]   # Commandeer, Force of Negation, Gilded Drake, Petal, ...
    picks = handplan.bottom(plan("rogthras"), hand, 2)
    assert "Misty Rainforest" not in picks and "Scalding Tarn" not in picks, picks


@pytest.mark.parametrize("key", ["rogthras-gf24-fresh-12-3", "sisay-gf24-seen-02-3"])
def test_the_goldfish_pilot_bottoms_by_the_keep_plan(key):
    case = BOTTOMS[key]
    d = ask(case)
    assert "keep plan bottom" in d.rationale, d.rationale


# ---- latency and the interactive pilot ------------------------------------------------------------------------------

def test_a_keep_decision_takes_under_two_seconds():
    worst = 0.0
    for case in MULLS.values():
        t = time.process_time()
        verdict(case)
        worst = max(worst, time.process_time() - t)
    assert worst < 2.0, worst


def test_interactive_mode_keeps_keep_py():
    # the interactive configs never ask the keep plan
    case = MULLS["rogthras-gf24-fresh-09-2"]
    d = ask(case, config="csi-001-basic")
    assert "keep plan" not in d.rationale, d.rationale


def test_the_keep_plan_switch_restores_keep_py_in_goldfish():
    case = MULLS["sisay-gf24-seen-02-2"]
    d = ask(case, csi_keep_plan=0)
    assert "keep plan" not in d.rationale and d.params["choice"] == "yes", d.rationale


def test_every_deck_has_a_calibrated_table():
    from commander_lab.agents.csi import handplan
    for deck in ("bluefarm", "kinnan", "rogthras", "sisay"):
        vals = handplan.table().get(deck)
        assert vals and all(k in vals for k in ("4", "5", "6", "paid7", "free7")), deck
        # a mulligan never helps more the deeper it goes
        assert vals["free7"] <= vals["paid7"] <= vals["6"] <= vals["5"] <= vals["4"], (deck, vals)
