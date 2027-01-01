"""The Bracket 4 table of the launcher: the new pilot, frozen, on its three best decks."""

import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from commander_lab.agents.frozen import frozen_build

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def race():
    spec = importlib.util.spec_from_file_location("race_b4", ROOT / "scripts" / "race.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.bracket_four()
    return m


def test_you_meet_the_new_pilot_on_three_bracket_4_decks(race, tmp_path) -> None:
    for name in ("teneb", "hakbal"):
        cfg = tomllib.loads(race.config_text(ROOT / race.LAB[name], race.TRAINED_BELOW + 3, True, tmp_path))
        ai = [s for s in cfg["seats"] if s["type"] != "human"]
        assert {s["name"] for s in ai} == {"Hakbal", "Brallin", "Oloro"} and len(cfg["seats"]) == 4
        assert all(s["build"] == race.B4_BUILD and (ROOT / s["deck"]).is_file() and (ROOT / s["agent_config"]).is_file() for s in ai)
        assert not any("build" in s for s in cfg["seats"] if s["type"] == "human")
    assert frozen_build(race.B4_BUILD)


def test_the_menu_offers_what_the_engine_can_play(race) -> None:
    assert len(race.LAB) >= 30 and not race.NOT_YET & set(race.LAB)
    assert race.CEDH.match("B4.0 Shabraz") and not race.CEDH.match("B5.0 Ral")


def test_a_note_under_way_keeps_no_program_waiting() -> None:
    code = ("import importlib.util, subprocess, sys, threading\n"
            f"s = importlib.util.spec_from_file_location('r', {str(ROOT / 'scripts' / 'race.py')!r}); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
            "k = m.own_keyboard(); got = []\n"
            "t = threading.Thread(target=lambda: got.append(k.readline()), daemon=True); t.start()\n"
            "print(subprocess.run(['git', '--version'], capture_output=True, text=True, timeout=10).returncode, flush=True)\n"
            "t.join(20); print(got)\n")
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "0"
    out, _ = p.communicate("a remark\n", timeout=30)
    assert "a remark" in out
