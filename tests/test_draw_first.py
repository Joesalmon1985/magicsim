"""Against opponents a certain win waits until the deck is drawn, so that it meets the table with every counterspell we have, unless each draw gives
an opponent something (Joe, 26 Dec 2026)."""
import copy
from collections import Counter
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import drawpain as D
from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi import win_exec
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi import work
from tests import test_r21_planning as planning
from tests import test_r22_missed_wins as missed
from tests.test_rog_locks import drawn  # noqa: F401  (a RogThras board whose deck is drawn)
from tests.test_win_exec import BASALT, CAT, FINALE, KINNAN, THRASIOS, board, context, perms

TITHE, SPHINX, FAERIE, SPLENDOR, BOWMASTERS = "Smothering Tithe", "Consecrated Sphinx", "Faerie Mastermind", "Gleaming Splendor", "Orcish Bowmasters"
LANDS = ("Breeding Pool", "Forest", "Misty Rainforest", "Tropical Island")


def view(*theirs, my_turn=True):
    return NS(my_turn=my_turn, me=NS(life=20), opponents=[NS(alive=True, battlefield=perms(theirs, "Sisay"))])


@pytest.fixture(autouse=True)
def allowance():
    """A new decision, with its whole allowance of work."""
    work.begin(object())


# ---- the reading -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, what, each, tax", [(TITHE, D.MANA, True, 2), (SPHINX, D.CARD, True, 0), (FAERIE, D.CARD, False, 0),
                                                   (SPLENDOR, D.MANA, False, 0), (BOWMASTERS, D.DAMAGE, True, 0)])
def test_what_a_draw_of_ours_gives(name, what, each, tax):
    (g,) = D.gifts(view(name))
    assert (g.what, g.each, g.tax, g.name) == (what, each, tax, name)
    assert bool(D.given([g])) == (each and not tax)


def test_tataru_gives_nothing_in_our_own_turn_and_once_in_theirs():
    assert not D.gifts(view("Tataru Taru"))
    (g,) = D.gifts(view("Tataru Taru", my_turn=False))
    assert g.what == D.MANA and not g.each


@pytest.mark.parametrize("text, what", [
    ("If an opponent would draw a card except the first one they draw in each of their draw steps, instead that player skips that draw and you draw a card.", D.TAKEN),
    ("Each opponent can't draw more than one card each turn.", D.LIMIT), ("Whenever an opponent draws a card, they lose 2 life.", D.DAMAGE)])
def test_draws_taken_limited_and_punished(text, what):
    assert D.gift(text).what == what


def test_a_draw_of_theirs_or_of_their_own_is_no_gift():
    assert D.gift("Whenever you draw a card, each opponent loses 1 life.") is None


# ---- Kinnan: the committed win ---------------------------------------------------------------------------------------------------

def win(*theirs, first=True, shields=()):
    p = board((KINNAN, BASALT, THRASIOS) + LANDS, (FINALE,), theirs=theirs, goldfish=False)
    p.draws_first, p.shields = first, shields
    return p, W.prove(p)


def kinds(route):
    return [s.kind for s in route.steps]


@pytest.mark.parametrize("theirs", [(), (TITHE,), (FAERIE,), (SPLENDOR,)])
def test_the_deck_is_drawn_before_the_finisher(theirs):
    """Nothing given, a tax that the engine pays, a card or a Treasure that comes once a turn."""
    got = kinds(win(*theirs)[1])
    assert "draw" in got and got[-1] == "finish"


@pytest.mark.parametrize("theirs", [(SPHINX,), (BOWMASTERS,)])
def test_the_win_goes_at_once_when_each_draw_gives_something(theirs):
    assert kinds(win(*theirs)[1]) == ["engine", "finish"]


def test_a_treasure_for_each_draw_without_a_tax_ends_the_wait():
    p, _r = win()
    p.opps[0].battlefield.extend(perms([SPHINX], "Sisay", (), 900))
    p.opps[0].battlefield[-1].rules[:] = ["Whenever an opponent draws a card, you create a Treasure token."]
    p.hate = W.read_hate(NS(me=NS(battlefield=p.bf), opponents=p.opps))
    assert "mana" in p.hate.draw_gift and kinds(W.prove(p)) == ["engine", "finish"]


def test_without_opponents_who_act_the_win_goes_at_once():
    assert kinds(win(first=False)[1]) == ["engine", "finish"]


def test_with_the_deck_drawn_the_win_goes():
    p, _r = win()
    p.lib, p.lib_size, p.hand = frozenset(), W.LAST_CARD, p.hand + ("Spellskite",)
    assert "draw" not in kinds(W.prove(p))


@pytest.mark.parametrize("ours", ["Wan Shi Tong, Librarian", FAERIE])
def test_cards_stay_for_a_permanent_of_ours_that_may_have_to_draw(ours):
    """An opponent's search or draw in response would draw the last card, and the next one loses the game before the attack."""
    p = board((KINNAN, BASALT, THRASIOS, ours) + LANDS, (FINALE,), goldfish=False)
    assert W.draw_first(p)[1].lib_size == W.SPARE > W.LAST_CARD == W.draw_first(win()[0])[1].lib_size
    p.lib, p.lib_size = frozenset(sorted(p.lib)[:W.SPARE]), W.SPARE
    assert W.draw_first(p) is None


def test_the_steps_of_the_win_leave_a_held_counterspell_its_mana():
    def blue_left(shields):
        p, r = win(shields=shields)
        used = {k for s in r.steps if s.pay for k in s.pay.used}
        return any(str(x.id) not in used for x in p.bf if x.name in ("Breeding Pool", "Tropical Island"))
    assert blue_left(("{U}",)) and not blue_left(())


@pytest.mark.parametrize("theirs, left, casts_at", [((), 2990, 20), ((TITHE,), 2990, 40), ((TITHE,), 850, 20)])
def test_a_spell_that_draws_many_cards_waits_for_the_tax_on_them_all(theirs, left, casts_at):
    """Wan Shi Tong for ten cards: the taxes are asked at once, so the pool holds them before he is cast, while the turn's interactions reach."""
    wan, lands = "Wan Shi Tong, Librarian", ("Island", "Island")
    for pool, cast in ((casts_at - 1, False), (casts_at, True)):
        p = board((KINNAN, BASALT, *lands), (wan,), theirs=theirs, pool={"C": pool}, goldfish=False)
        ctx = context(p)
        ctx.p, ctx.req.seq, ctx.req.active_player = (lambda _key, _default: left), 1, "Kinnan"
        route = W.Route([W.Step("engine", BASALT, pid=next(str(x.id) for x in p.bf if x.name == BASALT)), W.Step("drawx", wan, cost="{X}{U}{U}", x=20)])
        act, why = win_exec.next_action(ctx, p, route)
        assert act is not None and (act.step is not None) == cast, (pool, why, act)


# ---- RogThras: the line planner --------------------------------------------------------------------------------------------------

def rogthras(monkeypatch, *theirs, agent=None):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    rows = copy.deepcopy(missed.ROWS)
    if agent:
        rows["only a look at the library"]["agent"] = agent
    monkeypatch.setattr(planning, "ROWS", rows)

    def add(row, _me):
        seat = next(q for q in row["observation"]["board"] if not q.get("is_you"))
        seat["battlefield"] += [{"id": f"gift{i}", "name": n, "rules": CAT.get(n)["rules"], "tapped": False} for i, n in enumerate(theirs)]
    return planning.ask("only a look at the library", add)[1]


@pytest.mark.parametrize("theirs, draws", [((), True), ((TITHE,), True), ((FAERIE,), True), ((SPLENDOR,), True), ((SPHINX,), False)])
def test_the_loop_draws_the_deck_unless_each_draw_gives_something(monkeypatch, theirs, draws):
    why = rogthras(monkeypatch, *theirs)
    assert ("digs the deck first" in why) == draws and "finale_haste" in why, why


def test_only_a_game_with_opponents_who_act_asks_what_the_draws_give(drawn):  # noqa: F811
    b = rog.replace(drawn, gifts=tuple(D.gifts(view(SPHINX))))
    assert rog.draws_give(rog.replace(b, interactive=True), None, "") and not rog.draws_give(rog.replace(b, interactive=False), None, "")


@pytest.mark.parametrize("net, gives", [(1, True), (4, False)])
def test_a_loop_that_casts_its_pieces_pays_the_tax_or_gives_a_card(drawn, net, gives):  # noqa: F811
    b = rog.replace(drawn, interactive=True, opps=view("Rhystic Study").opponents)
    assert bool(rog.draws_give(b, NS(net=net), "witness_snap_cradle")) == gives and not rog.draws_give(b, NS(net=net), "oboro_talon_cradle")


def test_finale_leaves_a_held_counterspell_its_mana(drawn):  # noqa: F811
    b = drawn
    plain, held = rog.finale_payment(b, 10), rog.finale_payment(rog.replace(b, shields=("{U}",)), 10)
    left = {s: t for s, t in b.taps.items() if s not in held[1].used}
    assert rog.pay(rog.replace(b, pool=Counter(held[1].pool), taps=left), "{U}") is not None
    assert held[0] >= 10 and rog.pay(rog.replace(b, pool=Counter(plain[1].pool), taps={s: t for s, t in b.taps.items() if s not in plain[1].used}), "{U}") is None


# ---- the whole pilot -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("agent, draws", [("csi-001-basic", True), ("csi-001-goldfish", False)])
def test_kinnan_draws_first_only_against_opponents(agent, draws):
    """Basalt Monolith, Thrasios and Finale of Devastation in hand; two Smothering Tithes across the table, which the engine pays."""
    from tests.test_kinnan_drawall import ROWS, _agent, _req
    why = _agent(agent).decide(_req(copy.deepcopy(ROWS["435"]))).rationale
    assert "finish Finale of Devastation" in why and (f"draw {THRASIOS}" in why) == draws, why


@pytest.mark.parametrize("theirs", [(), (SPHINX,), (BOWMASTERS,)])
def test_a_kill_that_is_not_ready_is_dug_for_whatever_the_draws_give(theirs):
    """Finale of Devastation in hand and no green but the engine's: the draws find the rock that pays for it. Each gives an opponent a card or a point
    of damage, and without them the turn, with its endless mana, is lost."""
    from commander_lab.agents.csi import coordinator
    from tests.test_r08_finish import _kinnan, _req, _row
    row = copy.deepcopy(_row("fde3-404"))
    pilot = _kinnan(row["seat"])
    seat = next(q for q in row["observation"]["board"] if not q.get("is_you"))
    seat["battlefield"] += [{"id": f"gift{i}", "name": n, "rules": CAT.get(n)["rules"], "tapped": False, "power": "1", "toughness": "1"} for i, n in enumerate(theirs)]
    coordinator.seed_budget(pilot.memory, row["turn"], row["active_player"], 100)
    d = pilot.decide(_req(row))
    assert str(d.params.get("choice")) != "no", d.rationale


def test_the_interaction_part_names_the_counterspells_a_win_leaves_payable():
    from commander_lab.agents.csi import port
    from commander_lab.agents.csi.interact import Interaction

    def asked(goldfish, *hand):
        ctx = NS(memory=NS(), view=NS(hand=[NS(name=n, card=CAT.get(n), mana_cost="") for n in hand], me=NS(battlefield=[], commanders=[])))
        ctx.memory.csi_spec = NS(interact=Interaction(NS(goldfish=goldfish)))
        return port.part(ctx).for_the_win(ctx)
    assert asked(False, "Swan Song", FINALE) == ("Swan Song",) and asked(True, "Swan Song", FINALE) == ()
    assert port.part(NS()).for_the_win(NS()) == ()
