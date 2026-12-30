"""A handed over seat plays today's pilot, the other new ones at its table an older build: up to the handover the game is the one it was."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import train_round as tr  # noqa: E402

from commander_lab.agents.frozen import frozen_build  # noqa: E402

DECKS = ["RogSi", "BlueFarm", "Sisay", "Kinnan"]


def test_only_the_seat_handed_over_has_todays_pilot() -> None:
    cell = tr._deal_cell("x-w0", "w0", "ia", "seen", DECKS, DECKS, 7, {}) | {"pilots": ["new", "old", "old>new@5", "new"], "focal": 2}
    cell, = tr.with_rest([cell], "v11-a")
    seats = tr.config_text(cell).split("[[seats]]")[1:]
    assert ['build = "v11-a"' in s for s in seats] == [True, False, False, True]
    assert "relay_at = 5" in seats[2] and tr.NEW_PILOT in seats[2]


def test_the_build_is_known() -> None:
    assert frozen_build("v11-a")["commit"].startswith("e671f284")
