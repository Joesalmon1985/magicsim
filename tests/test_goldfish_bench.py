"""The absolute goldfish benchmark covers all six decks: a config each, the pilot the rounds use, own winning turns."""
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import goldfish_gate as gg  # noqa: E402
import train_round as tr  # noqa: E402


@pytest.mark.parametrize("deck", gg.SIX)
def test_each_deck_has_a_fixed_goldfish_game(deck, tmp_path):
    out = gg.gate_config(deck, tmp_path / f"{deck}.toml", 10, 6000, gg.BENCH_GAMES, "csi-goldfish")
    seats = tomllib.loads(out.read_text(encoding="utf-8"))["seats"]
    assert sorted(s["type"] for s in seats) == ["competitive", "inert", "inert", "inert"]
    pilot = next(s for s in seats if s["type"] == "competitive")
    assert pilot["name"] == gg.PILOT[deck] and pilot["agent_config"] == tr.AGENT[("gf", gg.PILOT[deck])]
    assert gg.SEEDS[deck] and len(set(gg.SEEDS.values())) == 6


def test_the_table_reports_own_wins():
    res = {"rogsi": [{"winner": "RogSi", "own_turns": 4}, {"winner": "RogSi", "own_turns": 2},
                     {"winner": None, "own_turns": 10, "why": "cut off"}]}
    assert "| RogSi | 3 | 2 | 2 | 3.0 | 3 | cut off |" in gg.benchmark_table(res)
