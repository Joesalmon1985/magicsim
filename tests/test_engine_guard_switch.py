"""Per-deck switch for the engine attack guard (goldfish gate tr-r07: off for Kinnan in goldfish only)."""
import tomllib
from pathlib import Path
from types import SimpleNamespace

from commander_lab.agents.csi.engine_guard import guard_on

ROOT = Path(__file__).resolve().parents[1]


class Spec:
    def __init__(self, params):
        self.params = params

    def p(self, key, default):
        return self.params.get(key, default)


def ctx(deck):
    return SimpleNamespace(cedh=SimpleNamespace(deck=deck))


def test_per_deck_switch_overrides_the_global_one():
    spec = Spec({"csi_engine_attack_guard": 1.0, "csi_engine_attack_guard_kinnan": 0.0})
    assert not guard_on(spec, ctx("kinnan"))
    assert guard_on(spec, ctx("sisay"))
    assert guard_on(spec, ctx(None))


def test_global_switch_still_applies_without_a_deck_key():
    assert not guard_on(Spec({"csi_engine_attack_guard": 0.0}), ctx("sisay"))


def test_generated_configs():
    gold = tomllib.load(open(ROOT / "configs/agents/csi-001-goldfish.toml", "rb"))["params"]
    inter = tomllib.load(open(ROOT / "configs/agents/csi-001.toml", "rb"))["params"]
    assert gold["csi_engine_attack_guard_kinnan"] == 0
    assert gold["csi_engine_attack_guard_bluefarm"] == 1.0
    assert inter["csi_engine_attack_guard_kinnan"] == 1.0
