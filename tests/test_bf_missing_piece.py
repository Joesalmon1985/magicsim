"""What a route still needs once the card is found: Underworld Breach with Thassa's Oracle is no whole route while nothing empties the
library (tr-r18 gf-seen-04 row 13 and gf-fresh-05 row 7: Vampiric Tutor took Breach with the Oracle in hand, and Demonic Consultation was
the only card missing)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import bf_dig, model as M
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_piles import play
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-missing-piece.json").read_text(encoding="utf-8"))
LANDS = ["Underground Sea", "Volcanic Island"]


@pytest.mark.parametrize("key", list(ROWS))
@pytest.mark.parametrize("cfg", ["csi-001-goldfish", "csi-001"])
def test_the_tutor_takes_the_card_that_completes_the_oracle(monkeypatch, key, cfg):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    (d, name), = play(key, ROWS[key], cfg)
    assert name == M.CONSULT, d.rationale[:300]


def progress(hand, gy=(), bf=LANDS):
    return Valuer(CAT, Params()).progress(state(bf, hand, gy))


def test_breach_and_the_oracle_need_what_empties_the_library():
    lone, partner = progress((M.ORACLE, M.BREACH)), progress((M.ORACLE, M.CONSULT))
    assert lone < partner - 0.4
    # with a partner in the graveyard, or a mill spell in hand, that piece is there
    for more in (progress((M.ORACLE, M.BREACH), (M.CONSULT,)), progress((M.ORACLE, M.BREACH), (M.FREEZE,))):
        assert more > lone + 0.4
    assert progress((M.ORACLE, M.BREACH), ("Island",)) == pytest.approx(lone)


@pytest.mark.parametrize("wins, dealt", [(0, bf_dig.DEALS), (1, bf_dig.DEALS), (2, bf_dig.MORE)])
def test_a_close_call_is_dealt_out_further(wins, dealt):
    """Never a win, always one, and every other order."""
    asked = []

    def search(_s, _n):
        asked.append(1)
        return SimpleNamespace(won="oracle" if wins == 1 or wins == 2 and len(asked) % 2 else "", risk=0.0, acts=(), nodes=1)
    share = bf_dig.next_turn_share(state(LANDS, (), life=30), CAT, search, lambda s: s, lambda n: None)
    assert len(asked) == dealt and share == pytest.approx({0: 0.0, 1: 1.0, 2: 0.5}[wins])
