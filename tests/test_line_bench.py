"""Line bench (scripts/line_bench.py) and the inert seat's adversarial choice (commander_lab/players/adversary.py)."""

import sys
from pathlib import Path

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.players.adversary import adversarial_pick, card_rank
from commander_lab.players.inert import InertPlayer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import line_bench  # noqa: E402


def _req(message, names, own=()):
    choices = [{"name": n, "target_type": "card", "index": i, "id": f"p{i}"} for i, n in enumerate(names)]
    board = [{"is_you": True, "hand": [{"name": n, "id": f"h{i}"} for i, n in enumerate(own)]}]
    return DecisionRequest(game_id="g", seat=1, player_name="Kinnan", seq=1, action_type="GAME_TARGET",
                           message=message, context="", turn=3, step=None, active_player="BlueFarm",
                           observation={"board": board}, legal=LegalSpec(response_type="index", choices=choices,
                                                                         required=True))


def test_intuition_hands_over_the_least_valuable_card():
    # held-out 86420 g03: the inert seat handed over Ad Nauseam, the first listed of Ad Nauseam, Brain Freeze, DT
    d = InertPlayer().decide(_req("Select a card", ["Ad Nauseam", "Brain Freeze", "Demonic Tutor"]))
    assert d.params == {"choice": "p0"}          # Ad Nauseam (engine) is below Demonic Tutor and Brain Freeze
    d = InertPlayer().decide(_req("Select a card", ["Thassa's Oracle", "Demonic Consultation", "Island"]))
    assert d.params == {"choice": "p2"}


def test_gifts_bins_the_most_valuable_cards():
    names = ["Demonic Consultation", "Lion's Eye Diamond", "Tainted Pact", "Underworld Breach"]
    d = InertPlayer().decide(_req("Select cards to put in graveyard (selected 0 of 2, min 2)", names))
    assert d.params == {"choice": "p3"}          # all four are line pieces: ties by name, last first
    d = InertPlayer().decide(_req("Select cards to put in graveyard (selected 0 of 2, min 2)",
                                  ["Sol Ring", "Thassa's Oracle", "Gamble"]))
    assert d.params == {"choice": "p1"}


def test_own_cards_are_not_adversarial():
    assert adversarial_pick(_req("Select a card to discard", ["Island"], own=())) is None
    r = _req("Select a card", ["Island"])
    r.observation["board"][0]["hand"] = [{"name": "Island", "id": "p0"}]
    assert adversarial_pick(r) is None


def test_rank_order():
    assert card_rank("Thassa's Oracle") > card_rank("Demonic Tutor") > card_rank("Necropotence") > \
        card_rank("Mana Vault") > card_rank("Force of Will") > card_rank("Orcish Bowmasters")


def test_position_text():
    sc = {"id": "x", "note": "n", "position": {"BlueFarm": {"hand": ["Thassa's Oracle", "Demonic Consultation"],
                                                             "battlefield": ["Tundra"], "life": 12}}}
    text = line_bench.position_text(sc, "BlueFarm")
    assert "[BlueFarm]\nstart = yes\nskip_draw = yes\nlife = 12\nhand = Thassa's Oracle | Demonic Consultation\n" in text
    assert "battlefield = Tundra" in text


def test_scenarios_parse():
    for deck in ("bluefarm",):
        for sc in line_bench.load_scenarios(deck):
            line_bench.position_text(sc, line_bench.PILOT[deck])


def test_a_position_with_cards_outside_the_deck_is_named_and_not_run(capsys):
    ok = {"id": "a", "position": {"RogThras": {"battlefield": ["Forest"]}}}
    token = {"id": "b", "position": {"RogThras": {"battlefield": ["Forest", "Squirrel Token"]}}}
    assert line_bench.playable([ok, token], "rogthras") == [ok]
    assert "NOT RUN: b: Squirrel Token" in capsys.readouterr().out


def test_a_small_library_exiles_the_rest_of_the_deck():
    pos = line_bench._small_library({"hand": ["Thassa's Oracle"], "library_size": 3}, "bluefarm")
    assert len(pos["exile"]) == 98 - 1 - 3 and "Thassa's Oracle" not in pos["exile"]
    assert "exile" not in line_bench._small_library({"library_size": 80}, "bluefarm")


def test_every_deck_is_benched_with_the_pilot_of_the_rounds():
    import train_round
    for deck, seat in line_bench.PILOT.items():
        assert line_bench.agent_of(deck) == train_round.AGENT["gf", seat] and line_bench.agent_of(deck, True) == train_round.AGENT["ia", seat]
        assert "csi-001" in line_bench.agent_of(deck)
