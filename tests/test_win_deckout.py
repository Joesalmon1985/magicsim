"""The win at instant speed (csi/win_deckout.py): what cards are from their text, the timing, the count, and the way there."""
from __future__ import annotations

import random
import tomllib
from collections import Counter
from dataclasses import replace

import pytest
from test_win_exec import BOARDS, CAT, DECK, KINNAN, PACK, board, deck

from commander_lab.agents.csi import win_deckout as D
from commander_lab.agents.csi import win_search as W

HULL, OTTER, BIRDS, VITALITY = "Hullbreaker Horror", "Valley Floodcaller", "Birds of Paradise", "Enduring Vitality"
FAERIE, RECYCLER, REVERSAL = "Faerie Mastermind", "Endurance", "Dramatic Reversal"
RING = (REVERSAL, "Fabricate", "Finale of Devastation", "Chord of Calling", "Nature's Rhythm")


def away(bf, hand=(), tapped=(), libs=(80, 80, 80), **kw):
    p = board(bf, hand, tapped=tapped, land_drop=False, **kw)
    p.main, p.instant = False, True
    for o, n in zip(p.opps, libs):
        o.library_size = n
    p.ids = {n: f"h{i}" for i, n in enumerate(p.hand)}
    return p


def won_position(**kw):
    return away([KINNAN, HULL, OTTER, FAERIE, PACK, "Sol Ring", "Rhystic Study"], ["Mana Vault", RECYCLER, *RING[:3]], **kw)


def test_roles_from_text():
    assert D.untaps_on_cast(CAT.get(OTTER)["rules"]) == {"Bird", "Frog", "Otter", "Rat"}
    assert D.everyone_draws(CAT.get(FAERIE)["rules"]) and not D.everyone_draws(CAT.get("Prophet of Distortion")["rules"])
    assert [n for n in DECK if D.recycler(CAT.get(n))] == [RECYCLER]
    assert {n for n in DECK if D.circulates(CAT.get(n))} == set(RING)


@pytest.mark.parametrize("name, can", [("kinnan", True), ("sisay", False), ("bluefarm", False), ("rogthras", False)])
def test_deck_can(name, can):
    assert D.deck_can(deck(name), CAT) is can


def test_timing():
    p = away([KINNAN], [HULL, "Thrasios, Triton Hero", "Fabricate", REVERSAL, "Island", "Sol Ring"])
    assert [n for n in p.hand if D.castable(p, n)] == [HULL, REVERSAL]
    p = away([KINNAN, OTTER], [HULL, "Thrasios, Triton Hero", "Fabricate", REVERSAL, "Island", "Sol Ring"])
    assert [n for n in p.hand if D.castable(p, n)] == [HULL, "Fabricate", REVERSAL, "Sol Ring"]


@pytest.mark.parametrize("name", ["kp16-offturn-floodcaller", "kp17-offturn-parts-in-play"])
def test_the_boards_are_won_on_another_players_turn(name):
    me = tomllib.loads((BOARDS / f"{name}.toml").read_text(encoding="utf-8"))["position"]["Kinnan"]
    route = W.prove(away(me["battlefield"], me["hand"], me["tapped"]))
    assert route is not None and "draws the table out" in route.why


def test_no_claim_without_the_parts():
    me = tomllib.loads((BOARDS / "kn07-offturn-no-recycler.toml").read_text(encoding="utf-8"))["position"]["Kinnan"]
    assert W.prove(away(me["battlefield"], me["hand"], me["tapped"], exile=me["exile"])) is None
    assert W.prove(away([KINNAN, HULL, FAERIE, PACK, "Sol Ring"], ["Mana Vault", RECYCLER, *RING[:3]])) is None     # rocks have no flash
    assert W.prove(won_position()) is not None


def test_no_claim_when_the_count_fails():
    p = away([KINNAN, HULL, OTTER, FAERIE, PACK, "Sol Ring"], ["Mana Vault", RECYCLER, REVERSAL], exile=RING[1:], libs=(95, 95, 95))
    assert not D.outlasts(p) and W.prove(p) is None
    for o in p.opps:
        o.library_size = 5                              # fewer cards than our own library: nothing has to go round
    assert D.outlasts(p) and W.prove(p) is not None


@pytest.mark.parametrize("hate", [{"no_draw": True}, {"noncreature_left": 1}, {"spells_left": 1}, {"artifacts_off": True}, {"unknown": "x"},
                                  {"draw_pain": 1}])
def test_opposing_restrictions(hate):
    p = won_position()
    p.hate = replace(p.hate, **hate)
    assert W.prove(p) is None


def test_our_own_main_phase_is_searched_as_before():
    p = won_position()
    p.instant = False
    assert W.prove(p) is None and D.finish(p) is None


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("libs", [(80, 80, 80), (95, 0, 0), (12, 90, 60)])
def test_the_count_holds_to_the_last_card(seed, libs):
    """Play the finish out over a shuffled library: every opponent draws from an empty library, we never do."""
    rnd = random.Random(seed)
    q = won_position(libs=libs)
    lib = sorted(q.lib)[:40] + [n for n in RING if n in q.lib and n not in sorted(q.lib)[:40]]
    rnd.shuffle(lib)
    q.lib, q.lib_size, q.inf, q.rock = frozenset(lib), len(lib), True, "bounce"
    if 0 in libs:
        q.opps = q.opps[:1]
    left, draws = {o.name: o.library_size for o in q.opps}, 0
    for _ in range(1500):
        got = D.finish(q)
        assert got is not None, (q.lib_size, q.hand, q.gy, left)
        st, q = got[0][0], q.copy()
        if st.kind == "draw":
            draws += 1
            for _i in range(1 + (len(left) if draws == 2 else 0)):
                assert lib, "our own library is empty"
                q.hand += (lib.pop(0),)
            left = {k: v - 1 for k, v in left.items()}
            if all(v < 0 for v in left.values()):
                return
            q.opps = tuple(replace(o, library_size=max(0, left[o.name])) for o in q.opps)
        else:
            assert Counter(q.hand)[st.name]
            q.drop(st.name)
            back = next((p for p in q.bf if str(p.id) == st.clear), None)
            assert back is not None or st.clear == D.NOTHING     # every return is one the plan can afford
            if back is not None:
                assert D.recycler(back.card)
                q.leave(st.clear)
                q.hand += (back.name,)
            if st.kind == "cycle":
                q.gy |= {st.name}
            else:
                q.add(st.name)
                if st.picks == (q.name,):
                    cards = sorted(q.gy)
                    rnd.shuffle(cards)
                    lib, q.gy = lib + cards, frozenset()
        q.lib, q.lib_size = frozenset(lib), len(lib)
    raise AssertionError("no end")


def test_a_return_the_plan_does_not_need_is_declined():
    """'Choose up to one': the action names the mode the bridge picks, and the prompt gets the same answer when it is asked."""
    from types import SimpleNamespace

    from commander_lab.agents.csi import win_exec
    p = away([KINNAN, HULL, OTTER, PACK, "Sol Ring"], ["Mana Vault", FAERIE, RECYCLER, *RING[:3]], pool={"C": 30})
    choices = [{"id": p.ids[n], "name": n, "action": "cast", "index": i} for i, n in enumerate(p.hand)]
    ctx = SimpleNamespace(choices=choices, view=SimpleNamespace(stack=[]), kind="priority", req=SimpleNamespace(message="", legal=None))
    act, why = win_exec.next_action(ctx, p, W.prove(p))
    assert act is not None and act.step.name == FAERIE and act.action["text"] == "done", why
    ctx.kind, ctx.req.message = "choose_ability", "Choose mode (selected 0 of 1, min 0): Hullbreaker Horror"
    ctx.choices = [{"id": "a", "index": 0, "name": "2. Return target nonland permanent to its owner's hand."}, {"id": "b", "index": 1, "name": "Done"}]
    got = win_exec.answer(ctx, act, p, [])
    assert got is not None and got[1] == "returns nothing"


def test_the_dig_never_gives_up():
    from types import SimpleNamespace

    from commander_lab.agents.csi import win_exec
    p = away([KINNAN, HULL], pool={"C": 9})
    act = win_exec.Act({}, "", W.Step("dig", KINNAN, picks=(RECYCLER,)))
    ctx = SimpleNamespace(choices=[], kind="ask", req=SimpleNamespace(message="Put a non-Human creature card onto the battlefield?", legal=None))
    assert win_exec.answer(ctx, act, p, [])[0] == {"choice": "yes"}
