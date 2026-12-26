"""What a spell lets us cast from the opponents' graveyards is a win like any other (F-047; commander_lab/agents/csi/borrowed.py)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model, borrowed, model as M, turnplan
from commander_lab.agents.csi.model import Act, Src, replace
from commander_lab.agents.csi.planner import Params, search_win
from tests import test_r21_planning as planning
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).parent / "fixtures" / "borrowed.json").read_text(encoding="utf-8"))
KEY = "win in their graveyards"             # tr-r22 ia-fresh-16 s0 row 227
SPELL = "Mnemonic Betrayal"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


# -- the model ---------------------------------------------------------------------------------------------------------------------------------
def held(*lands, hand=(M.ORACLE,), graves=(M.CONSULT,), **kw):
    s = state((), hand=(SPELL, *hand), graves=borrowed.useful(graves, CAT), **kw)
    return replace(s, land_drop=False, sources=tuple(Src("Underground Sea", c, land=True) for c in lands))


def won(s):
    return search_win(s, CAT, Params())


SIX = ("UB",) * 6


def test_a_win_from_their_graveyards_is_found_and_proved():
    r = won(held(*SIX))
    assert r.won and r.risk == 0
    assert [a.card for a in r.acts] == [SPELL, M.ORACLE, M.CONSULT]
    assert turnplan.committable(held(*SIX), r.acts, r.risk, CAT)
    r = won(held(*SIX, hand=(), graves=(M.CONSULT, M.ORACLE)))
    assert r.won and {a.card for a in r.acts} == {SPELL, M.ORACLE, M.CONSULT}


def test_no_win_without_the_mana_or_the_cards():
    assert not won(held(*SIX[:5])).won
    assert not won(held(*SIX, graves=())).won                                    # nothing lies there (Rest in Peace)
    assert not won(held(*SIX, graves=("Taiga", "Swan Song"))).won
    assert not won(replace(held(*SIX), hand=(M.ORACLE,))).won                    # and nothing lends it


def test_any_mana_pays_for_theirs_and_for_theirs_alone():
    assert won(held("U", "B", "U", "U", "W", "G")).won                           # {B} of the Consultation out of a Plains
    assert not won(held("U", "B", "U", "W", "W", "G")).won                       # our own Oracle still asks {U}{U}
    assert won(held("U", "B", "W", "W", "W", "G", hand=(), graves=(M.CONSULT, M.ORACLE))).won


def lent(*names, **kw):
    return replace(state((), hand=kw.pop("hand", ()), lent=frozenset(names), **kw), land_drop=False, sources=tuple(Src("Badlands", "BR", land=True) for _ in range(4)))


def test_what_is_lent_is_not_in_our_hand():
    s = lent(M.CONSULT, hand=("Chrome Mox",))
    assert Act("cast", M.CONSULT) in bf_model.actions(s, CAT)
    assert [a.target for a in bf_model.actions(s, CAT) if a.card == "Chrome Mox"] == [""]        # it is not there to be exiled
    s = replace(lent(M.CONSULT, hand=("Dark Ritual",)), battlefield=frozenset({M.LED}))
    x = bf_model.apply(s, Act("crack", M.LED), CAT)
    assert x.hand == () and x.lent == {M.CONSULT}                                # the Diamond discards our hand


def test_what_was_theirs_never_comes_to_our_graveyard():
    x = bf_model.apply(lent("Dark Ritual"), Act("cast", "Dark Ritual"), CAT)
    assert "Dark Ritual" not in x.graveyard and x.pool == (("B", 3),) and not x.any_mana and not x.lent
    x = bf_model.apply(lent(M.LED, hand=(M.BREACH,)), Act("cast", M.LED), CAT)
    assert M.LED in x.battlefield and bf_model.apply(x, Act("cast", M.BREACH), CAT) is None      # their Diamond makes no loop
    assert M.LED not in bf_model.apply(x, Act("crack", M.LED), CAT).graveyard
    assert not any(a.card == M.LED for a in bf_model.actions(replace(lent(M.LED), breach=True), CAT))


def test_it_is_over_with_the_turn():
    s = M.next_turn(replace(lent(M.CONSULT), graves=frozenset({M.CONSULT})))
    assert not s.lent and not s.graves


# -- the pilot ---------------------------------------------------------------------------------------------------------------------------------
def seats(row):
    return [b for b in row["observation"]["board"] if not b.get("is_you")]


def emptied(row, _me):
    for b in seats(row):
        b["graveyard"] = []


def test_the_recorded_win_is_found():
    pick, why = planning.ask(KEY)
    assert pick == "Phyrexian Tower" and "verified win (oracle_consultation)" in why


@pytest.mark.parametrize("change", ["no graveyards", "from hand only", "no mana"])
def test_where_it_cannot_be_it_is_not_begun(change):
    def edit(row, me):
        if change == "no graveyards":
            emptied(row, me)
        elif change == "from hand only":
            p = seats(row)[0]["battlefield"][0]
            p["rules"] = [*(p.get("rules") or []), "Your opponents can't cast spells from anywhere other than their hands."]
        else:
            for p in me["battlefield"]:
                p["tapped"] = p["name"] != "Lion's Eye Diamond"
    pick, why = planning.ask(KEY, edit)
    assert pick != SPELL and "verified win (oracle_consultation)" not in why, (pick, why)


def test_once_it_has_resolved_the_lent_cards_are_played():
    """The engine offers a card we may cast from exile as {'action': 'activate', 'playable_abilities': ['Cast ...']} (row 286 of the same game)."""
    case = copy.deepcopy(ROWS[KEY])
    after = copy.deepcopy(case["rows"][0])
    me = next(b for b in after["observation"]["board"] if b.get("is_you"))
    me["exile"] = [*me["exile"], {"name": SPELL, "id": "x1"}]
    for b in seats(after):
        b["exile"], b["graveyard"] = [*(b.get("exile") or []), *b["graveyard"]], []
    for zone in (after["observation"].get("hand"), me.get("hand")):
        if zone:
            zone[:] = [c for c in zone if (c.get("name") if isinstance(c, dict) else c) != SPELL]
    after["legal"]["choices"] = [c for c in after["legal"]["choices"] if c.get("name") != SPELL] + [
        {"name": n, "action": "activate", "playable_abilities": [f"Cast {n}"], "id": f"x{i}"} for i, n in enumerate(("Lotus Petal", M.CONSULT), 2)]
    case["rows"].append(after)
    ROWS["resolved"] = case
    try:
        pick, why = planning.ask("resolved")
    finally:
        del ROWS["resolved"]
    assert "verified win" in why, (pick, why)
