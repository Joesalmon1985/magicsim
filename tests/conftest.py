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
