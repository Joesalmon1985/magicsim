"""You against XMage's own computer player on our best Bracket 3 decks."""

import importlib.util
import os
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def race(monkeypatch, tmp_path):
    monkeypatch.setenv("COMMANDER_LAB_AI_SKILL", "1")
    spec = importlib.util.spec_from_file_location("race_xmage", ROOT / "scripts" / "race.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    there = tmp_path / "mage/client/table/TablesPanel.class"
    there.parent.mkdir(parents=True)
    there.write_bytes(b"")
    m.PATCH = str(tmp_path)
    return m


def test_three_computer_players_at_the_highest_skill(race) -> None:
    race.xmage_three()
    for deck in sorted((ROOT / "decks/benchmark/battle-box-162/B3").glob("*.txt"))[:6]:
        cfg = tomllib.loads(race.config_text(deck, 2 ** 31 + 5, True, ROOT / "runs", mirror=False))
        ai = [s for s in cfg["seats"] if s["type"] == "native"]
        assert len(ai) == 3 and [s["type"] for s in cfg["seats"]].count("human") == 1
        assert all((ROOT / s["deck"]).is_file() and "build" not in s and "agent_config" not in s for s in ai)
        assert deck.stem not in {Path(s["deck"]).stem for s in ai}
    assert os.environ["COMMANDER_LAB_AI_SKILL"] == "10"


def test_every_deck_offered_is_bracket_three_and_playable(race) -> None:
    race.xmage_three()
    assert len(race.LAB) == 35 and "yshtola" not in race.LAB and all("/B3/" in d for d in race.LAB.values())
    assert race.CEDH.match("B3.0 Karlov") and not race.CEDH.match("B4.0 Shabraz") and not race.CEDH.match("B3 Y'shtola")


def test_without_the_class_it_does_not_play_at_the_lowest_skill_unsaid(race, tmp_path) -> None:
    race.PATCH = str(tmp_path / "nothing")
    with pytest.raises(SystemExit, match="skill"):
        race.xmage_three()
