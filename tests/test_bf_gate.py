"""The gate in front of Blue Farm's win search says no only when there is no win: a tutor in the graveyard that Underworld Breach
casts again counts (tr-r12 fresh-12), and so does what a bargained Beseech the Mirror casts free (tr-r12 fresh-05)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as B, model as M, planner as P
from commander_lab.agents.csi.castable import Way, castable, ways
from commander_lab.agents.csi.model import Src, replace
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-gate.json").read_text(encoding="utf-8"))
BREACH = (M.BREACH,)


@pytest.fixture(scope="module")
def states():
    return {k: _play(r)[2].csi_last.state for k, r in ROWS.items()}


def opened(s, monkeypatch):
    """The search with no gate at all."""
    with monkeypatch.context() as m:
        m.setattr(P, "may_win", lambda *_: True)
        m.setattr(P, "in_reach", lambda *_: True)
        return P.search_win(s, CAT, P.Params())


def search(s):
    return P.search_win(s, CAT, P.Params())


# ---- what can be cast from the graveyard
def test_ways_come_from_the_rules_text():
    assert ways("Nature's Rhythm", CAT) == (Way("harmonize", "{X}{G}{G}{G}{G}", 0, True),)
    assert ways("Sevinne's Reclamation", CAT) == (Way("flashback", "{4}{W}"),)
    assert ways("Demonic Tutor", CAT, BREACH) == (Way("escape", "{1}{B}", 3),)
    assert ways("Demonic Tutor", CAT) == () and ways("Tundra", CAT, BREACH) == ()          # no Breach; a land has no escape


def test_the_ways_follow_the_catalogue_not_its_address():
    cat = {"X": {"types": ["Sorcery"], "mana_cost": "{B}", "rules": ["Flashback {2}{B}"]}}
    assert ways("X", cat) == (Way("flashback", "{2}{B}"),)
    cat["X"] = {"types": ["Sorcery"], "mana_cost": "{B}", "rules": ["Draw a card."]}      # a pooled process's next game
    assert ways("X", cat) == ()


def test_an_escape_needs_three_other_cards():
    assert "Demonic Tutor" in castable(["Demonic Tutor", "Tundra", "Sol Ring", "Snapback"], CAT, BREACH)
    assert castable(["Demonic Tutor", "Tundra", "Sol Ring"], CAT, BREACH) == {}
    assert "Sevinne's Reclamation" in castable(["Sevinne's Reclamation"], CAT)              # flashback exiles nothing else


# ---- a tutor in the graveyard, Underworld Breach in hand
def test_the_recorded_row_casts_breach_for_the_win():
    name, d, _ag = _play(ROWS["breach"])
    assert name == M.BREACH and "verified win" in d.rationale, d.rationale


def test_too_few_cards_to_escape_the_tutor(states):
    s = states["breach"]
    few = replace(s, graveyard=frozenset({"Demonic Tutor", "City of Traitors", "Polluted Delta"}))
    assert B.in_reach(s, CAT) and not B.in_reach(few, CAT)
    assert search(s).won and not search(few).won


def test_no_black_mana_for_the_tutor(states, monkeypatch):
    s = states["breach"]
    dry = replace(s, sources=tuple(replace_colours(x) for x in s.sources), hand=tuple(h for h in s.hand if "Land" not in M.card_types(h, CAT)),
                  graveyard=s.graveyard - {"Lotus Petal", "Culling the Weak"})
    assert not opened(dry, monkeypatch).won and not search(dry).won


def replace_colours(x: Src) -> Src:
    return Src(x.name, "R" if x.land else "C", x.amount, x.one_shot, x.pain, x.land)


# ---- Beseech the Mirror, bargained
def test_the_recorded_row_bargains_for_the_win(states):
    name, d, _ag = _play(ROWS["bargain"])
    assert name == "Scrubland" and "verified win" in d.rationale, d.rationale
    w = search(states["bargain"])
    assert w.risk == 0 and "cast Beseech the Mirror -> Thassa's Oracle [free]" in w.sequence


def test_one_treasure_fewer_is_no_win(states, monkeypatch):
    s = states["bargain"]
    t = next(x for x in s.sources if x.name == "Treasure Token")
    less = replace(s, sources=tuple(x for x in s.sources if x is not t))
    assert not opened(less, monkeypatch).won and not search(less).won


def test_the_bargain_takes_what_the_turn_no_longer_needs(states):
    s = states["bargain"]
    mox = next(x for x in s.sources if x.name == "Mox Diamond")
    spent = replace(s, sources=tuple(x for x in s.sources if x is not mox), tapped=(mox,))
    assert M.bargain_victim(spent) == "Mox Diamond"                       # tapped: the Treasure still pays for something
    assert M.bargain_victim(s) == "Treasure Token"                        # untapped, the Mox pays every turn
    clue = replace(s, battlefield=s.battlefield | {"Clue Token"})
    assert M.bargain_victim(clue) == "Clue Token"


def test_no_more_than_the_open_search_finds(states, monkeypatch):
    for s in states.values():
        for x in (s, M.next_turn(s, None)):
            a, b = search(x), opened(x, monkeypatch)
            assert (a.won, a.risk) == (b.won, b.risk)


def test_the_uncertain_step_comes_first():
    """Demonic Consultation may exile the card it names: Underworld Breach is not in play already when it does."""
    from tests.test_bf_named import ROWS as NAMED
    s = _play(NAMED["consult"])[2].csi_last.state
    acts = P.search_win(s, CAT, P.Params()).acts
    assert [a.card for a in acts][:1] == [M.CONSULT] and acts[0].target == M.LED
