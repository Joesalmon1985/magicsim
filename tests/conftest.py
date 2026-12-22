import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _fallback_loop(request, monkeypatch):
    """Tests marked ``fallback_loop`` examine the older executors (specialist._kinnan_step, the turn plan's own prompts),
    which play only when no win is committed. The committed win would take their boards over, so it is switched off there;
    its own tests are test_win_exec.py."""
    if request.node.get_closest_marker("fallback_loop"):
        monkeypatch.setenv("COMMANDER_LAB_PARAMS", "csi_win_exec=0")


@pytest.fixture(autouse=True)
def _no_swallowed_errors(monkeypatch):
    """The agents play on when one of their layers raises and only count it (``memory.unsupported``): a missing import cost
    Blue Farm every combination it had, with all tests passing (22 Dec 2026). In the tests such an error is a failure."""
    from commander_lab.agents.csi.player import CsiPlayer
    decide = CsiPlayer.decide

    def checked(self, req):
        d = decide(self, req)
        broke = [k for k in self.memory.unsupported if "_error:" in str(k)]
        assert not broke, broke
        return d
    monkeypatch.setattr(CsiPlayer, "decide", checked)
