"""The deals a person won, as targets (scripts/human_targets.py): the same seat and cards, and nothing of them known to the pilot."""

import json
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]
import human_targets as ht  # noqa: E402

TARGETS = json.loads(ht.TARGETS.read_text(encoding="utf-8"))["targets"]


@pytest.mark.parametrize("t", TARGETS, ids=lambda t: t["id"])
def test_the_pilot_sits_in_the_person_s_seat(t: dict, tmp_path: Path) -> None:
    cfg = tomllib.loads(ht.config(t, t["game_seed"], None, tmp_path))
    assert cfg["sim"]["seed"] == t["game_seed"] and not cfg["sim"]["rotate_seats"] and cfg["game"]["engine_seed"]
    assert [s["name"] for s in cfg["seats"]] == [s["name"] for s in t["seats"]] and len(cfg["seats"]) == 4
    assert all((ROOT / s["deck"]).is_file() and s.get("build") == (None if s["name"] == ht.SEAT else t["opponents"]) for s in cfg["seats"])
    assert len(t["others"]) >= 5 and t["game_seed"] not in t["others"]


def test_no_pilot_knows_a_target() -> None:
    seeds = {str(s) for t in TARGETS for _n, s in ht.deals(t)}
    for f in [*(ROOT / "commander_lab").rglob("*.py"), *(ROOT / "configs").rglob("*.toml")]:
        text = f.read_text(encoding="utf-8")
        assert not any(s in text for s in seeds), f
