"""Cards of round 23 that were spent for nothing and searches that took the wrong card, asked again as they were recorded; beside each, a near board where the
old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-finish.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    """These cards are not among the choices any more."""
    def change(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in names]
    return change


# ---- a card for an opponent as well (tr-r23 ia-seen-11, Hashaton) ---------------------------------------------------------------------------

def test_no_shared_search_where_each_opponent_wins_with_the_card_first(monkeypatch):
    from commander_lab.agents.csi.interact import Interaction
    assert ask("Symmetry")[0] == "Scheming Symmetry"                    # Sisay is a turn further away than we are
    monkeypatch.setattr(Interaction, "helped", lambda self, ctx, names, cost=0: [(0.0, n) for n in sorted(names)])
    assert ask("Symmetry")[0] != "Scheming Symmetry"
