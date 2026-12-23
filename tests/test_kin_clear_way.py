"""A plan may first take, return or destroy the opposing permanent that forbids its next part (tr-r13 ia-fresh-03: Lavinia, Azorius
Renegade kept Finale of Devastation at our land count, and Gilded Drake was in hand)."""

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec as X
from commander_lab.agents.csi import win_search as W
from tests.test_kin_setup import _pos
from tests.test_win_exec import BOARDS, CAT, ENGINE, FINALE, PROPHET, board, context, scenario

LAVINIA, DRAKE, PACK, NYX = "Lavinia, Azorius Renegade", "Gilded Drake", "Stonework Packbeast", "Nyxbloom Ancient"
LIB = [FINALE, PACK, NYX, "Llanowar Elves", "Birds of Paradise", "Fyndhorn Elves"]


def route(hand=(), theirs=(LAVINIA,), lib=LIB, keywords=(), **kw):
    p = board(ENGINE + (PROPHET,), hand=hand, theirs=theirs, lib=lib, **kw)
    if keywords:
        for q in p.opps[0].battlefield:
            q.keywords = set(q.keywords) | set(keywords)
    r = W.prove(p)
    return None if r is None else r.steps


@pytest.mark.parametrize("key", ["lavinia-over-the-finale", "lavinia-over-the-finale-2"])
def test_the_recorded_rows_are_wins(key):
    steps = W.prove(_pos(key)).steps
    swap = next(s for s in steps if s.name == DRAKE)
    assert swap.picks == (LAVINIA,) and swap.clear and steps[-1].name == FINALE and steps.index(swap) < len(steps) - 1


def test_the_drake_takes_what_forbids_the_finisher_and_only_then_it_is_cast():
    names = [s.name for s in route([DRAKE])]
    assert names.index(DRAKE) < names.index(FINALE)
    assert DRAKE in [s.name for s in route(lib=LIB + [DRAKE])]            # found by the draw


def test_near_misses():
    assert route() is None                                               # nothing takes her away
    assert route([DRAKE], keywords=("hexproof",)) is None                # she cannot be the target
    assert route([DRAKE], theirs=(LAVINIA, LAVINIA)) is None             # one Drake, and the second still forbids it
    assert all(s.name != DRAKE or not s.clear for s in route([DRAKE], theirs=()))        # nothing forbids anything


def test_the_audit_board_is_a_win_by_the_drake_alone():
    def steps(gone=()):
        p = scenario(BOARDS / "kn06-lavinia.toml")
        p.lib, p.lib_size = p.lib - set(gone), p.lib_size - len(gone)
        return W.prove(p)
    assert DRAKE in [s.name for s in steps().steps] and steps([DRAKE]) is None


def test_a_spell_may_do_it_within_its_own_limit():
    assert any(s.name == "Snap" and s.clear for s in route(["Snap"]))
    p = board(("Kinnan, Bonder Prodigy", "Basalt Monolith", "Island", PROPHET), hand=["Sink into Stupor"], theirs=(LAVINIA,), lib=LIB)
    assert W.prove(p) is None                                            # one land: Lavinia forbids that spell too


def test_the_drake_is_theirs_afterwards_and_her_limit_holds_no_more():
    p = board(ENGINE + (PROPHET,), hand=[DRAKE, FINALE], theirs=(LAVINIA,), lib=LIB, pool={"C": 40, "U": 5, "G": 5})
    (st, q), = W._clear_the_way(p)
    assert (st.name, st.picks) == (DRAKE, (LAVINIA,)) and q.hate.mv_cap > 100 and p.hate.mv_cap == 3
    assert [b.name for b in q.opps[0].battlefield] == [DRAKE] and LAVINIA in {b.name for b in q.bf} and DRAKE not in {b.name for b in q.bf}


def test_a_draw_limit_goes_the_same_way():
    steps = route([DRAKE], theirs=("Orcish Bowmasters",), life=5)
    assert [s.name for s in steps].index(DRAKE) < [s.kind for s in steps].index("draw")


def test_the_target_prompt_takes_that_permanent_not_its_namesake():
    p = board(ENGINE + (PROPHET,), hand=[DRAKE], theirs=(LAVINIA,), lib=LIB)
    step = W.Step("cast", DRAKE, picks=(LAVINIA,), clear="p9")
    ch = [{"id": "p8", "name": LAVINIA, "index": 0}, {"id": "p9", "name": LAVINIA, "index": 1}]
    ctx = context(p, "Select up to one creature an opponent controls", "target", ch)
    ctx.view.stack = []
    assert X.answer(ctx, X.Act({}, "", step), p, [])[0] == {"choice": "p9"}


def test_which_cards_take_a_permanent_away():
    creature, rock = SimpleNamespace(is_creature=True, keywords=[]), SimpleNamespace(is_creature=False, keywords=[])
    assert [W._removes(CAT.get(n), creature) for n in ("Snap", "Sink into Stupor", "Pongify", "Into the Flood Maw")] == [True, True, False, False]
    assert [W._removes(CAT.get(n), rock) for n in ("Snap", "Sink into Stupor")] == [False, True]
    assert W._exchanger(CAT.get(DRAKE)) and not W._exchanger(CAT.get("Phantasmal Image"))
