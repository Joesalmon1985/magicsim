"""Round 14's reviews: a finisher that comes back, a loop that keeps what its next turn costs, creatures before the land that counts
them, a commander somebody else controls, and mana kept while a land's own trigger resolves. Each recorded prompt is replayed."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-returns.json").read_text(encoding="utf-8"))
THRASIOS, FINALE, ENDURANCE, STUDY = "Thrasios, Triton Hero", "Finale of Devastation", "Endurance", "Rhystic Study"


def replayed(key: str, cfg: str = "csi-001") -> list:
    """[(what was chosen by name, the decision)] for the recorded prompts, one pilot for all of them."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=ROWS[key][0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    out = []
    for r in ROWS[key]:
        q = _replay(r)
        q.player_name = "Kinnan"
        d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        out.append((names.get(str(d.params.get("choice")), d.params.get("choice")), d))
    return out


# ---- the finisher comes back ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["returns", "returns-2"])
def test_a_used_finisher_is_put_back_and_drawn_again(key):
    (name, d), = replayed(key, "csi-001-basic-goldfish")
    assert name == BASALT and "cast Finale of Devastation X=2" in d.rationale
    assert "cast Endurance -> Kinnan" in d.rationale and "finish Finale of Devastation" in d.rationale


def test_what_gives_a_card_back_is_read_from_its_text():
    assert W.gives_back(CAT.get(ENDURANCE)) == "library"
    assert W.gives_back({"rules": ["When {this} enters, return target card from your graveyard to your hand."]}) == "hand"
    for text in ("When {this} enters, exile target player's graveyard.",
                 "When {this} enters, return target creature card from your graveyard to your hand.",
                 "When {this} dies, return target card from your graveyard to your hand.",
                 "When {this} enters, target opponent shuffles their graveyard into their library."):
        assert W.gives_back({"rules": [text]}) == ""


def rich(hand=(ENDURANCE,), bf=(), gy=(FINALE,), lib=("Island", "Lotus Petal"), pool=None):
    p = board([KINNAN, BASALT, THRASIOS, "Forest", "Breeding Pool", *bf], hand, gy=gy, lib=lib, pool=pool or {"G": 6, "U": 2, "C": 8})
    p.inf = True
    return p


def test_the_graveyard_goes_back_to_our_own_library():
    p = rich()
    (st, q), *_ = W._again(p)
    assert st.name == ENDURANCE and st.picks == ("Kinnan",)
    assert FINALE in q.lib and not q.gy and q.lib_size == p.lib_size + 1 and q.again


@pytest.mark.parametrize("change", [
    {"gy": ()},                                                 # nothing has been used
    {"gy": (), "lib": (FINALE, "Island")},                      # it is still to be drawn
    {"hand": (ENDURANCE, FINALE), "gy": ()},                    # it is in hand
    {"hand": ("Stonework Packbeast",)},                         # nothing gives it back
    {"gy": ("Fabricate", "Lotus Petal")},                       # what is in the graveyard ends nothing
])
def test_nothing_is_put_back_without_need(change):
    assert W._again(rich(**change)) == []


def test_only_our_own_graveyard_counts():
    p = rich(gy=())
    p.graves = (FINALE,)
    assert W._again(p) == []


def test_it_needs_its_green_and_something_that_draws():
    p = board([KINNAN, BASALT, THRASIOS, "Island"], [ENDURANCE], gy=[FINALE], lib=["Island"], pool={"C": 20})
    p.inf = True
    assert W._again(p) == []
    q = rich()
    q.bf = [x for x in q.bf if x.name not in (THRASIOS, KINNAN)]
    q._src = None
    assert W._again(q) == []
