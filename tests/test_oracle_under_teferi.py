"""Thassa's Oracle + Demonic Consultation while an opponent controls Teferi, Time Raveler (training round tr-r01).

Teferi: 'Each opponent can cast spells only any time they could cast a sorcery.' With Thassa's Oracle's trigger on
the stack Demonic Consultation cannot be cast, so 'Oracle, then Consultation in response' throws the win away
(tr-r01-ia-seen-single g03-1c70 row 274: the engine listed no playable spell with the trigger up; g01-5190 rows
364-372, the Breach line; tr-r01-ia-fresh-single g01-da52 rows 259-270, the Sevinne's Reclamation line). Under Teferi
the order is Consultation first, with an empty stack, then the Oracle. Without Teferi nothing changes.

Fixture tests/fixtures/oracle-under-teferi.json: the seat's own decision rows (nothing privileged); rows named
'<game>-<row>', row numbers 1-based in decisions/seat2.jsonl (g03, g01s) or the BlueFarm seat file (g01f)."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/oracle-under-teferi.json").read_text(encoding="utf-8"))
TEFERI = "Teferi, Time Raveler"


def _agent():
    cfg = AgentConfig.load(ROOT / "configs/agents/csi-001.toml")
    a = CsiPlayer(config=cfg, catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("bluefarm")
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="BlueFarm", commander=" + ".join(cmd), decklist=decklist))
    return a


def _row(key, teferi=True):
    r = copy.deepcopy(ROWS[key])
    if not teferi:
        for b in r["observation"]["board"]:
            b["battlefield"] = [c for c in b.get("battlefield", []) if c.get("name") != TEFERI]
    assert teferi == any(c.get("name") == TEFERI for b in r["observation"]["board"] for c in b.get("battlefield", []))
    return r


def _decide(a, r):
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = a.decide(req)
    names = {str(c["id"]): c["name"] for c in r["legal"].get("choices", []) if "id" in c}
    return names.get(str(d.params.get("choice")), d.params), d


def _order(a):
    labels = a.turn_plan.labels() if a.turn_plan else []
    cons = next(i for i, x in enumerate(labels) if "Demonic Consultation" in x)
    ora = next(i for i, x in enumerate(labels) if x.endswith("Thassa's Oracle"))
    return cons, ora, labels


# ---- (i) g03-1c70 rows 272 / 274 ---------------------------------------------------------------------------------
def test_state_sees_teferi_only_when_an_opponent_controls_it():
    for teferi in (True, False):
        a = _agent()
        _decide(a, _row("g03-274", teferi))
        assert a.csi_last.state.teferi is teferi


def test_row_272_plan_orders_consultation_before_oracle_under_teferi():
    a = _agent()
    pick, d = _decide(a, _row("g03-272"))
    assert pick == "Voice of Victory", d.rationale          # the proactive protection still goes first
    cons, ora, labels = _order(a)
    assert cons < ora, labels
    assert "protected" in a.turn_plan.objective, a.turn_plan.objective
    assert a.csi_last.base.win_now.won == "oracle (library exiled)"


def test_row_274_casts_consultation_first_under_teferi():
    a = _agent()
    pick, d = _decide(a, _row("g03-274"))
    assert pick == "Demonic Consultation", d.rationale
    cons, ora, labels = _order(a)
    assert (cons, ora) == (0, 1), labels
    assert a.turn_plan.record()["next"] == 1


def test_row_274_once_consultation_has_resolved_the_oracle_is_cast():
    r = _row("g03-274")
    me = next(b for b in r["observation"]["board"] if b.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != "Demonic Consultation"]
    me["hand_size"] = str(len(me["hand"]))
    me["graveyard"] = me["graveyard"] + [{"name": "Demonic Consultation", "id": "p189", "rules": []}]
    me["library_size"] = 0
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != "Demonic Consultation"]
    a = _agent()
    pick, d = _decide(a, r)
    assert pick == "Thassa's Oracle", d.rationale
    assert a.csi_last.state.library_gone and a.csi_last.base.win_now.won, a.csi_last.base.win_now.won


def test_consultation_on_the_stack_is_let_resolve_and_names_a_card_not_in_the_library():
    # our Consultation on the stack alone (Oracle still in hand): the pilot passes; its name prompt names a card
    # that is not in the library, as the verified win needs
    r = _row("g03-274")
    me = next(b for b in r["observation"]["board"] if b.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != "Demonic Consultation"]
    r["observation"]["stack"] = [{"owner": "BlueFarm", "name": "Demonic Consultation"}]
    r["message"] = "Play instants and activated abilities"
    r["legal"] = {"response_type": "select", "choices": [], "respond_with": "choice=pN to play, or choice=no to pass"}
    a = _agent()
    pick, d = _decide(a, r)
    assert d.params.get("choice") == "no", d.rationale
    prompt = copy.deepcopy(r)
    prompt["decision_type"], prompt["message"] = "GAME_CHOOSE_CHOICE", "Choose a card name"
    names = ["Ad Nauseam", "Ancient Tomb", "Brain Freeze", "Valley Floodcaller"]
    prompt["legal"] = {"response_type": "index", "choices": [{"index": i, "description": n} for i, n in enumerate(names)]}
    _, d = _decide(a, prompt)
    # the existing executor's answer: a name outside the library (the commander in the command zone), as free text
    assert d.params.get("text") == "Kraum, Ludevic's Opus", (d.params, d.rationale)
    assert "verified win (oracle (library exiled))" in d.rationale and "not in the library" in d.rationale, d.rationale


# ---- (ii) the same rows with Teferi removed: the old order ---------------------------------------------------------
def test_without_teferi_row_274_is_the_old_order_oracle_then_consultation_in_response():
    a = _agent()
    pick, d = _decide(a, _row("g03-274", teferi=False))
    assert pick == "Thassa's Oracle", d.rationale
    cons, ora, labels = _order(a)
    assert ora < cons, labels
    assert a.csi_last.base.win_now.won == "oracle_consultation"


def test_without_teferi_row_272_is_the_old_plan():
    a = _agent()
    pick, d = _decide(a, _row("g03-272", teferi=False))
    assert pick == "Voice of Victory", d.rationale
    cons, ora, labels = _order(a)
    assert ora < cons, labels
    assert "oracle_consultation" in a.turn_plan.objective


# ---- (iii) the other reported games: the same defect ----------------------------------------------------------------
def test_g01_da52_reclamation_line_casts_consultation_before_the_oracle_returns():
    # tr-r01-ia-fresh-single g01-da52: Sevinne's Reclamation returned the Oracle, its trigger went up, and Consultation
    # and Tainted Pact in hand could not be cast. Under Teferi: Consultation first, then the flashback
    for key in ("g01f-259", "g01f-260"):
        a = _agent()
        _decide(a, _row(key))
        labels = a.turn_plan.labels()
        assert labels.index(next(x for x in labels if "Demonic Consultation" in x)) < \
            labels.index(next(x for x in labels if x.startswith("flashback Sevinne"))), (key, labels)
    a = _agent()
    pick, _d = _decide(a, _row("g01f-260"))
    assert pick == "Demonic Consultation"
    a = _agent()
    pick, _d = _decide(a, _row("g01f-260", teferi=False))
    labels = a.turn_plan.labels() if a.turn_plan else []
    assert pick != "Demonic Consultation" or not labels, (pick, labels)      # old order: Reclamation first


def test_g01_5190_breach_line_escapes_consultation_before_the_oracle():
    # tr-r01-ia-seen-single g01-5190: Breach line, 'escape Oracle, escape Consultation in response'. Under Teferi the
    # escapes go in the other order, one at a time
    for key in ("g01s-346", "g01s-354", "g01s-364"):
        a = _agent()
        _decide(a, _row(key))
        cons, ora, labels = _order(a)
        assert cons < ora, (key, labels)
    a = _agent()
    _decide(a, _row("g01s-364", teferi=False))
    cons, ora, labels = _order(a)
    assert ora < cons, labels


def test_under_teferi_no_response_is_counted_as_available_in_the_model():
    # the model: Oracle cast (trigger up, empty-stack sorcery speed gone) offers no Consultation, Pact, instant
    # protection or free spell; with Teferi gone the same state offers them
    from commander_lab.agents.csi.model import actions, apply, replace, Act
    a = _agent()
    _decide(a, _row("g03-274"))
    s = a.csi_last.state
    cat = a.catalogue
    for teferi in (True, False):
        s1 = apply(replace(s, teferi=teferi), Act("cast", "Thassa's Oracle"), cat)
        assert s1 is not None and s1.oracle_trigger
        offered = {x.card for x in actions(s1, cat)}
        assert ("Demonic Consultation" in offered) is (not teferi), (teferi, offered)
        assert not {"Pact of Negation", "Force of Negation"} & offered or not teferi
