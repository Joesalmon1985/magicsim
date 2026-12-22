"""Tutors the model left out (tr-r11): Demonic Consultation naming a card we need (fresh-11), a tutor escaped with
Underworld Breach (fresh-04), and Mox Opal coming back on with the third artifact."""
import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as B, model as M
from commander_lab.agents.csi.model import Act
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-named.json").read_text(encoding="utf-8"))


def name_prompt():
    """The prompt after row 43's cast: a card name to choose, our Consultation on the stack."""
    r = copy.deepcopy(ROWS["consult"][0])
    me = r["player"]
    r.update(message="Choose a card name", decision_type="GAME_CHOOSE_CHOICE")
    r["observation"]["stack"] = [{"name": M.CONSULT, "controller": me, "owner": me, "id": "c1"}]
    r["legal"] = {"response_type": "index", "choices": [{"id": str(i), "name": n, "description": n} for i, n in enumerate(
        ("Forest", M.STATION, M.LED, "Thrasios, Triton Hero", "Demonic Tutor"))]}
    return r


def test_consultation_finds_the_diamond_for_a_win_this_turn():
    name, d, ag = _play(ROWS["consult"])
    assert name == M.CONSULT and f"{M.CONSULT} -> {M.LED}" in d.rationale and "verified win" in d.rationale, d.rationale
    w = ag.csi_valuer.win(ag.csi_last.state)
    assert w.risk == pytest.approx(6 / 82, abs=0.005)            # the six cards it exiles first


def test_the_name_given_is_the_card_it_was_cast_for():
    name, d, _ag = _play([ROWS["consult"][0], name_prompt()])
    assert name == M.LED, d.rationale


def state(key):
    _n, _d, ag = _play(ROWS[key])
    return ag.csi_last.state


def test_consultation_is_no_tutor_while_the_library_is_needed():
    s = state("consult")
    assert any(a.card == M.CONSULT and a.target for a in B.actions(s, CAT))
    out = replace(s, graveyard=s.graveyard - {M.ORACLE}, library=s.library | {M.ORACLE})
    assert not any(a.card == M.CONSULT and a.target for a in B.actions(out, CAT))
    gone = replace(s, graveyard=s.graveyard - {M.ORACLE}, exile=s.exile | {M.ORACLE})
    assert not any(a.card == M.CONSULT and a.target for a in B.actions(gone, CAT))
    nxt = B.apply(s, Act("cast", M.CONSULT, M.LED), CAT)
    assert M.LED in nxt.hand and not nxt.library and not nxt.library_gone       # what is left is unknown


def test_the_third_artifact_turns_the_opal_on():
    s = state("consult")
    assert s.artifacts == 2 and not any(x.name == "Mox Opal" for x in s.sources + s.tapped)
    s = replace(s, hand=s.hand + (M.LED,))
    assert any(x.name == "Mox Opal" for x in B.apply(s, Act("cast", M.LED), CAT).sources)
    assert not any(x.name == "Mox Opal" for x in B.apply(s, Act("cast", "Orcish Bowmasters"), CAT).sources) \
        if B.apply(s, Act("cast", "Orcish Bowmasters"), CAT) else True
    locked = B.apply(replace(s, artifact_lock=True), Act("cast", M.LED), CAT)
    assert not any(x.name == "Mox Opal" for x in locked.sources)


def test_breach_brings_back_the_tutor_for_the_station():
    name, d, ag = _play(ROWS["gamble"])
    assert name == M.BREACH, d.rationale                                        # Kraum
    s = ag.csi_last.state
    w = ag.csi_valuer.win(s)
    after = B.apply(s, Act("cast", M.BREACH), CAT)
    assert Act("escape", "Gamble", M.STATION) in B.actions(after, CAT)
    # three other cards pay for the escape: with fewer it is not offered
    few = replace(after, graveyard=frozenset({"Gamble", "Mox Opal", "Imperial Seal"}))
    assert not any(a.kind == "escape" for a in B.actions(few, CAT))
    assert w.won and 0 < w.risk < 0.35                                          # the random discard is counted


def test_the_library_is_not_gone_while_our_named_consultation_resolves():
    s = state("consult")
    s = replace(s, hand=tuple(h for h in s.hand if h != M.CONSULT))
    found = B.resolve_stack(s, [M.CONSULT], CAT, {M.CONSULT: M.LED})
    assert M.LED in found.hand and M.CONSULT in found.graveyard and not found.library_gone
    # cast for nothing, or in answer to the Oracle's trigger, it empties the library as before
    assert B.resolve_stack(s, [M.CONSULT], CAT, {}).library_gone
