"""The committed win: card roles (modules), the search (win_search), actions and prompts (win_exec), and the commitment and
mana reservation (coordinator). Positions are built from the scenario files and varied here; no name of a scenario, seed or
turn is known to the code under test."""
from __future__ import annotations

import re
import tomllib
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import coordinator, win_exec
from commander_lab.agents.csi import modules as M
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.generalist.view import PlayerView, build_perm
from commander_lab.catalogue import Catalogue

ROOT = Path(__file__).resolve().parents[1]
CAT = Catalogue.load(ROOT / "data" / "catalogue" / "lab-decks-v1.json")
BOARDS = ROOT / "tests" / "fixtures" / "combo-scenarios-SPOILERS"
KINNAN, BASALT, GRIM = "Kinnan, Bonder Prodigy", "Basalt Monolith", "Grim Monolith"
NYX, FINALE, THRASIOS = "Nyxbloom Ancient", "Finale of Devastation", "Thrasios, Triton Hero"
PROPHET, PACK = "Prophet of Distortion", "Stonework Packbeast"
SEATS = ("Sisay", "BlueFarm", "RogThras")


def deck(name: str = "kinnan") -> list[str]:
    text = (ROOT / "decks" / "benchmark" / "cedh-pod-v1" / f"{name}.txt").read_text(encoding="utf-8")
    return [re.sub(r"^\d+ ", "", x).split(" (")[0].strip() for x in text.splitlines() if x[:1].isdigit()]


DECK = deck()


def rules(name: str) -> list:
    return CAT.get(name).get("rules") or []


def perms(names, who, tapped=(), start=0, body=(1, 1)):
    tapped, out = list(tapped), []
    for i, n in enumerate(names):
        c = CAT.get(n) or {}
        raw = {"id": f"p{start + i}", "name": n, "rules": c.get("rules") or [], "tapped": n in tapped}
        if n in tapped:
            tapped.remove(n)
        if "Creature" in (c.get("types") or []) or not c:
            raw.update(power=c.get("power", body[0]), toughness=c.get("toughness", body[1]))
        out.append(build_perm(raw, who, CAT, []))
    return out


def board(bf, hand=(), tapped=(), lives=(40, 40, 40), blockers=(0, 0, 0), theirs=(), gy=(), exile=(), life=40, pool=None,
          land_drop=True, lib=None, goldfish=True):
    p = W.Pos()
    p.cat, p.name, p.goldfish, p.life, p.land_drop = CAT, "Kinnan", goldfish, life, land_drop
    p.bf, p.hand, p.gy = perms(bf, "Kinnan", tapped, 1), tuple(hand), frozenset(gy)
    p.pool = Counter(pool or {})
    seen = set(bf) | set(hand) | set(gy) | set(exile)
    if KINNAN not in seen:
        p.command = {KINNAN: "{G}{U}"}
    p.lib = frozenset(d for d in (DECK if lib is None else lib) if d not in seen and d not in p.command)
    p.lib_size = len(p.lib)
    p.ids = {n: f"h{i}" for i, n in enumerate(p.hand)}
    p.opps = tuple(PlayerView(name=o, life=lives[i], is_you=False, is_active=False, hand_size=7, library_size=90,
                              commanders=[], battlefield=perms(["Blocker"] * blockers[i] + (list(theirs) if i == 0 else []),
                                                               o, (), 100 * (i + 1)), graveyard=[])
                   for i, o in enumerate(SEATS[:len(lives)]))
    p.hate = W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=p.bf), opponents=p.opps))
    return p


def scenario(path: Path) -> W.Pos:
    t = tomllib.loads(path.read_text(encoding="utf-8"))["position"]
    k = t["Kinnan"]
    p = board(k.get("battlefield", []), k.get("hand", []), k.get("tapped", []), gy=k.get("graveyard", []),
              exile=k.get("exile", []), life=k.get("life", 40))
    p.opps = tuple(PlayerView(name=o, life=t.get(o, {}).get("life", 40), is_you=False, is_active=False, hand_size=7,
                              library_size=90, commanders=[], graveyard=[],
                              battlefield=perms(t.get(o, {}).get("battlefield", []), o, t.get(o, {}).get("tapped", []),
                                                1000 * (i + 1))) for i, o in enumerate(SEATS))
    p.hate = W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=p.bf), opponents=p.opps))
    return p


LANDS = ("Forest", "Island", "Breeding Pool")
ENGINE = (KINNAN, BASALT) + LANDS


# ---- roles ----------------------------------------------------------------------------------------------------------

def test_engine_halves_from_text():
    b, g = M.untap_rock(rules(BASALT)), M.untap_rock(rules(GRIM))
    assert (b.untap, g.untap) == (3, 4)
    assert M.untap_rock(rules("Sol Ring")) is None and M.untap_rock(rules("Mana Vault")) is None
    assert M.tap_bonus(rules(KINNAN)) == 1 and M.tap_multiplier(rules(NYX)) == 3
    assert M.engine_net(b, 1, 1) == 1 and M.engine_net(b, 0, 1) == 0
    assert M.engine_net(g, 1, 1) == 0 and M.engine_net(g, 0, 3) == 5 and M.engine_net(g, 1, 3) == 6


@pytest.mark.parametrize("bf,live", [
    ((KINNAN, BASALT), True), ((KINNAN, GRIM), False), ((BASALT, GRIM), False), ((NYX, GRIM), True), ((NYX, BASALT), True),
    ((KINNAN, "Sol Ring"), False), ((KINNAN, BASALT, "Collector Ouphe"), False)])
def test_engines_functional_or_not(bf, live):
    assert bool(W.engines(board(bf))) == live


def test_engine_off_under_an_opposing_artifact_lock():
    assert not W.engines(board((KINNAN, BASALT), theirs=("Collector Ouphe",)))


def test_colour_makers():
    c = M.converter(rules(PACK))
    assert c.repeat and c.cost == 2 and len(c.colours) == 5
    v = M.converter(rules("Treasure Vault"))
    assert v.treasures and not v.repeat
    assert M.converter(rules("Birds of Paradise")) is None and M.converter(rules("Sol Ring")) is None


def test_draw_outlets():
    p, t = M.draw_outlet(rules(PROPHET)), M.draw_outlet(rules(THRASIOS))
    assert R.parse(p.cost).total == 4 and R.parse(t.cost).total == 4 and not p.everyone
    m = M.draw_outlet(rules("Faerie Mastermind"))
    assert m is not None and m.everyone
    assert M.draw_outlet(rules("Wan Shi Tong, Librarian")).x_per_card == 2
    assert M.draw_outlet(rules("Llanowar Elves")) is None


@pytest.mark.parametrize("tutor,card,x,ok", [
    ("Trophy Mage", BASALT, 0, True), ("Trophy Mage", GRIM, 0, False), ("Fabricate", GRIM, 0, True),
    ("Fabricate", THRASIOS, 0, False), ("Drift of Phantasms", BASALT, 0, True), ("Moonsilver Key", PACK, 0, True),
    ("Moonsilver Key", THRASIOS, 0, False), ("Green Sun's Zenith", PACK, 2, False), ("Chord of Calling", PACK, 2, True),
    ("Chord of Calling", PROPHET, 0, False)])
def test_tutors_find_by_text(tutor, card, x, ok):
    own = int(CAT.get(tutor).get("mana_value") or 0)
    ts = [t for t in M.tutors(CAT.get(tutor)) if t.mode in ("spell", "enters", "ability", "transmute")]
    c = CAT.get(card)
    got = any(t.finds(c, own_mv=own) and (t.mv != "X" or int(c.get("mana_value") or 0) <= x) for t in ts)
    assert got == ok


def test_finisher_and_clones():
    f = M.finisher(CAT.get(FINALE))
    assert f.min_x == 10 and f.fetches
    assert M.finisher(CAT.get("Chord of Calling")) is None
    assert M.clone(rules("Phyrexian Metamorph")) and M.clone(rules("Clever Impersonator"))
    assert M.spell_bounce(rules("Hullbreaker Horror"))


@pytest.mark.parametrize("name,can", [("kinnan", True), ("bluefarm", False)])
def test_deck_can(name, can):
    assert W.deck_can(deck(name), CAT) == can


# ---- the search -------------------------------------------------------------------------------------------------------

WON = [p for p in sorted(BOARDS.glob("kp*.toml")) if "offturn" not in p.stem] + [BOARDS / "kn06-lavinia.toml"] + [ROOT / "scenarios" / "kinnan" / f"{n}.toml" for n in
                                         ("hg3-g1-t6-prophet", "hg3-g1-t8-prophet", "hg3-g2-t5-blockers")]


@pytest.mark.parametrize("path", WON, ids=lambda p: p.stem)
def test_every_certain_win_is_proved(path):
    assert W.prove(scenario(path)) is not None


# kn06 was made as no win; Gilded Drake, drawn with the library, takes Lavinia (test_kin_clear_way.py has it without the Drake)
@pytest.mark.parametrize("path", [p for p in sorted(BOARDS.glob("kn*.toml")) if "offturn" not in p.stem and p.stem != "kn06-lavinia"], ids=lambda p: p.stem)
def test_no_false_claim(path):
    assert W.prove(scenario(path)) is None


@pytest.mark.parametrize("engine", [(KINNAN, BASALT), (NYX, GRIM), (NYX, BASALT), (KINNAN, NYX, BASALT)])
@pytest.mark.parametrize("outlet", [THRASIOS, PROPHET])
@pytest.mark.parametrize("walls", [(0, 0, 0), (2, 0, 5), (8, 8, 8)])
def test_any_engine_with_any_outlet(engine, outlet, walls):
    r = W.prove(board(engine + (outlet,) + LANDS, blockers=walls))
    assert r is not None and r.steps[-1].kind == "finish"


@pytest.mark.parametrize("lives", [(40, 40, 40), (120, 3, 61), (40, 40), (7,)])
def test_x_covers_the_highest_life_and_its_blockers(lives):
    r = W.prove(board(ENGINE + (PROPHET,), lives=lives, blockers=(4, 0, 0)))
    assert r is not None and r.x >= max(lives[0] + 4, *lives)


def test_tapped_rock_needs_a_first_untap():
    assert W.prove(board(ENGINE + (PROPHET,), tapped=(BASALT,))) is not None
    assert W.prove(board((KINNAN, BASALT, PROPHET, "Forest"), tapped=(BASALT, "Forest"), land_drop=False)) is None
    assert W.prove(board((KINNAN, BASALT, PROPHET, "Forest"), tapped=(BASALT, "Forest"), pool={"C": 3},
                         land_drop=False)) is not None


def test_finale_without_enough_attackers_is_no_win():
    p = board(ENGINE, (FINALE,), blockers=(3, 3, 3), lib=[NYX])
    assert W.prove(p) is None


def test_blockers_do_not_count_when_tapped_attackers_do_not_attack():
    # three attackers and no blockers win; the same three with one blocker each do not without a trampler
    mine = ENGINE + ("Llanowar Elves", "Birds of Paradise")
    assert W.prove(board(mine, (FINALE,), lib=["Llanowar Elves"])) is not None
    assert W.prove(board(mine, (FINALE,), blockers=(2, 2, 2), lib=["Llanowar Elves"])) is None


@pytest.mark.parametrize("hate,ok", [("Collector Ouphe", False), ("Orcish Bowmasters", False), ("Opposition Agent", True)])
def test_opposing_restrictions(hate, ok):
    assert (W.prove(board(ENGINE + (PROPHET,), theirs=(hate,))) is not None) == ok


def test_no_draw_from_an_empty_library():
    p = board(ENGINE + (PROPHET,), lib=[])
    assert W.prove(p) is None and not W.can_draw_out(p)


def test_symmetric_draws_only_against_a_goldfish():
    assert W.prove(board(ENGINE + ("Faerie Mastermind", PACK), lib=[FINALE, NYX, "Llanowar Elves", "Birds of Paradise", "Sol Ring"], goldfish=True)) is not None
    # four cards and three opponents: their second draws of the turn would draw us out (bench kp16)
    r = W.prove(board(ENGINE + ("Faerie Mastermind", PACK), lib=[FINALE, NYX, "Llanowar Elves", "Birds of Paradise"], goldfish=True))
    assert r is None or all(s.kind != "draw" for s in r.steps)
    r = W.prove(board(ENGINE + ("Faerie Mastermind", PACK), goldfish=False))
    assert r is None or all(s.name != "Faerie Mastermind" for s in r.steps)


def test_a_hint_keeps_the_plan():
    p = board(ENGINE + (PROPHET, THRASIOS))
    r = W.prove(p)
    again = W.prove(p, hint=[s.key for s in r.steps])
    assert again.labels() == r.labels()


def test_a_refused_step_gives_another_route_or_none():
    p = board(ENGINE + (PROPHET, THRASIOS))
    r = W.prove(p, banned=[("draw", PROPHET, ())])
    assert r is not None and all(s.name != PROPHET or s.kind != "draw" for s in r.steps)


# ---- actions ------------------------------------------------------------------------------------------------------------

def context(p: W.Pos, message="Play spells and abilities", kind="priority", choices=None):
    ch = choices
    if ch is None:
        ch = [{"id": str(x.id), "name": x.name, "action": "activate"} for x in p.bf] + \
             [{"id": p.ids[n], "name": n, "action": "cast"} for n in p.hand]
    return SimpleNamespace(choices=ch, kind=kind, req=SimpleNamespace(message=message, legal=SimpleNamespace(max=None)),
                           view=SimpleNamespace(turn=1), memory=SimpleNamespace())


def test_the_engine_runs_to_the_step_and_no_further():
    for pool, tapped, words in ((0, (), None), (3, (BASALT,), "COLORLESS,COLORLESS,COLORLESS"), (6, (), "p6")):
        p = board(ENGINE + (PROPHET,), tapped=tapped, pool={"C": pool})
        act, why = win_exec.next_action(context(p), p, W.prove(p))
        assert act is not None, why
        assert (act.step is not None) == (pool >= 4 and BASALT not in tapped)


def test_a_tapped_engine_keeps_its_untap():
    p = board(ENGINE + (PROPHET,), tapped=(BASALT,), pool={"C": 6})
    act, _ = win_exec.next_action(context(p), p, W.prove(p))
    assert act.step is None                                         # 6 - 4 would strand the rock
    p = board(ENGINE + (PROPHET,), tapped=(BASALT,), pool={"C": 7})
    act, _ = win_exec.next_action(context(p), p, W.prove(p))
    assert act.step.kind == "draw" and act.action["mana_plan"] == ",".join(["COLORLESS"] * 4)


def test_coloured_costs_name_the_filter():
    p = board(ENGINE + (PACK,), (NYX,), pool={"C": 40})
    q = win_exec.live(p, W.Step("engine", BASALT, pid=str(p.bf[1].id)))
    pay = win_exec.live_pay(q, "{4}{G}{G}{G}")
    pack = str(p.bf[-1].id)
    assert pay.need == 10 and pay.plan.split(",").count(pack) == 3 and pay.colours == ["G"] * 3


def test_every_action_has_a_plan_or_clears_the_old_one():
    for pool in range(0, 9):
        for tapped in ((), (BASALT,)):
            p = board(ENGINE + (PROPHET,), tapped=tapped, pool={"C": pool})
            act, _ = win_exec.next_action(context(p), p, W.prove(p))
            assert act.action.get("mana_plan") or act.action.get("auto_tap")


def test_prompts():
    p = board(ENGINE + (PACK,), (FINALE,), pool={"C": 60})
    act = win_exec.Act({}, "", W.Step("finish", FINALE, x=53, picks=(NYX,)))
    x = win_exec.answer(context(p, "Announce the value for {X} (source: Finale)", "amount", []), act, p, [])
    assert x[0] == {"amount": 53}
    pick = [{"id": "c1", "name": "Spellskite"}, {"id": "c2", "name": NYX}]
    assert win_exec.answer(context(p, "Select a creature card", "target", pick), act, p, [])[0] == {"choice": "c2"}
    tax = context(p, "Pay {2} to prevent this effect?", "ask", [])
    from commander_lab.agents.generalist.core import Memory
    tithe = {"name": "Smothering Tithe", "controller": "Sisay", "ability_text": "that player may pay {2}. If the player doesn't, you create a Treasure token."}
    tax.memory, tax.p = Memory(), lambda _k, d=0: d
    tax.req.observation = {"board": [{"is_you": True, "mana_pool": {"C": 60}}]}
    tax.view = SimpleNamespace(turn=1, my_turn=True, hand=[], stack=[tithe], me=SimpleNamespace(name="Kinnan"))
    assert win_exec.answer(tax, act, p, [])[0] == {"choice": "no"}          # an inert table's Treasures do nothing
    p.goldfish = False
    assert win_exec.answer(tax, act, p, [])[0] == {"choice": "yes"}
    p.pool = Counter({"C": 1})
    tax.req.observation["board"][0]["mana_pool"] = {"C": 1}
    assert win_exec.answer(tax, act, p, [])[0] == {"choice": "no"}
    cols = [{"id": "0", "name": "Blue"}, {"id": "1", "name": "Green"}]
    assert win_exec.answer(context(p, "Pick a mana color", "choose_choice", cols), act, p, ["U"])[0] == {"choice": "0"}


# ---- commitment and reservation -------------------------------------------------------------------------------------------

def test_reserve():
    assert coordinator.spend_ok(6, 3, 3) and not coordinator.spend_ok(5, 3, 3) and coordinator.spend_ok(5, 3, 3, gain=1)
    assert coordinator.loop_reserve(board(ENGINE, tapped=(BASALT,)))[0] == 3
    assert coordinator.loop_reserve(board(ENGINE))[0] == 0
    assert coordinator.loop_reserve(board((KINNAN, GRIM), tapped=(GRIM,)))[0] == 0      # no engine: nothing to keep


def test_a_side_cast_does_not_strand_the_loop():
    p = board(ENGINE, ("Llanowar Elves", "Sol Ring"), tapped=(BASALT,) + LANDS, pool={"C": 3})
    c = context(p, choices=[{"id": "h1", "name": "Sol Ring", "action": "cast"}, {"id": "p2", "name": BASALT, "action": "activate"}])
    c.view.stack = []
    c.memory = SimpleNamespace()
    c.req.observation = {"board": [{"is_you": True, "mana_pool": {"C": 3}}]}
    got = coordinator.reserve_vetoes(c, p, lambda a, s, w: (a, s, w), lambda ch: 1)
    assert [g[0]["choice"] for g in got] == ["h1"]


# ---- the pilot on recorded rows ---------------------------------------------------------------------------------------------

def _pilot(cfg):
    import test_protect_own_win as t
    a = t._agent(2, "Kinnan", cfg)
    import copy
    pick, d, _ev = t._decide(a, copy.deepcopy(t.ROWS["2cec-212"]), "Kinnan")
    return t, a, copy, pick, d


def test_the_pilot_commits_and_drops_its_turn_plan():
    _t, a, _copy, pick, d = _pilot("csi-001")
    assert pick == BASALT and "committed" in d.rationale
    assert a.memory.__dict__[coordinator.WIN] is not None and a.turn_plan is None


def test_an_interactive_seat_defends_its_committed_win_and_keeps_it():
    t, a, copy, _pick, _d = _pilot("csi-001")
    a.memory.__dict__["csi_win_casts"] = (a.memory.__dict__[coordinator.WIN].turn, {"Green Sun's Zenith"})
    row = copy.deepcopy(t.ROWS["2cec-216"])                 # Flare of Denial aimed at our spell, Pact of Negation in hand
    pick, d, _ev = t._decide(a, row, "Kinnan")
    assert pick == "Pact of Negation", d.rationale
    row = copy.deepcopy(t.ROWS["2cec-216"])
    row["observation"]["stack"] = [{"owner": "Kinnan", "name": "Pact of Negation", "targets": [
        {"name": "Flare of Denial", "id": "p900"}]}] + row["observation"]["stack"]
    pick, d, _ev = t._decide(a, row, "Kinnan")
    assert pick == "no" and "committed win" in d.rationale
    assert a.memory.__dict__[coordinator.WIN] is not None


def test_the_executor_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "csi_win_exec=0")
    _t, a, _copy, _pick, _d = _pilot("csi-001")
    assert a.memory.__dict__.get(coordinator.WIN) is None


def test_a_transmute_names_its_ability_and_its_payment():
    """A plan alone makes the bridge take the first entry, the spell; the words alone make it tap what the next steps need."""
    p = board(["Kinnan, Bonder Prodigy", "Island", "Forest"], hand=["Drift of Phantasms"], pool={"U": 2, "G": 2})
    step = W.Step("transmute", "Drift of Phantasms", cost="{1}{U}{U}", pay=R.pay(R.parse("{1}{U}{U}"), [], p.pool))
    act, _ = win_exec._finite(context(p), p, step, [])
    assert act.action["text"] == "transmute"
    assert sorted(act.action["mana_plan"].split(",")) == ["BLUE", "BLUE", "GREEN"]


def test_mana_the_engine_does_not_count_is_floated_first():
    """Kinnan's extra mana is no part of the engine's own count, so it hid a payable transmute (tr-r10b fresh-03)."""
    p = board([KINNAN, "Arcane Signet", "Forest"], hand=["Drift of Phantasms"])
    step = W.Step("transmute", "Drift of Phantasms", cost="{1}{U}{U}", pay=W.pays(p, "{1}{U}{U}")[0])
    act, why = win_exec._finite(context(p), p, step, [])
    assert act is not None and str(act.action["choice"]).startswith("mana:"), why
    tap = win_exec.float_next(p, step)
    assert tap.name == "Arcane Signet" and tap.act.colour == "U"
    p = board([KINNAN, "Arcane Signet", "Forest"], hand=["Drift of Phantasms"], tapped=("Arcane Signet",), pool={"U": 2})
    assert win_exec.float_next(p, step).name == "Forest"                    # the generic mana too
    p.pool = Counter(U=2, G=1)
    assert win_exec.float_next(p, step) is None                             # the pool pays: now the transmute itself
    act, _ = win_exec._finite(context(p), p, step, [])
    assert act.action["choice"] == p.ids["Drift of Phantasms"]


def test_a_spell_the_engine_offers_is_not_floated_for():
    p = board([KINNAN, "Arcane Signet", "Forest"], hand=["Basalt Monolith"])
    step = W.Step("cast", "Basalt Monolith", cost="{3}", pay=W.pays(p, "{3}")[0])
    act, _ = win_exec._finite(context(p), p, step, [])
    assert act.action["choice"] == p.ids["Basalt Monolith"]
    act, _ = win_exec._finite(context(p, choices=[]), p, step, [])          # not listed: its mana is floated
    assert str(act.action["choice"]).startswith("mana:")


EVADERS = [n for n in DECK if "Creature" in ((CAT.get(n) or {}).get("types") or [])
           and any(W._has(board([]), n, k) for k in ("flying", "trample", "menace", "shadow"))]
CLEAR = [KINNAN, BASALT, "Thrasios, Triton Hero", *LANDS]


def test_a_spell_bounce_creature_clears_the_board_when_nothing_tramples():
    r = W.prove(board(CLEAR, blockers=(8, 8, 8), exile=EVADERS))
    cleared = [s.clear for s in r.steps if s.clear]
    assert "cast Hullbreaker Horror" in r.labels() and cleared and len(set(cleared)) == len(cleared)


@pytest.mark.parametrize("blockers,gone", [((60, 60, 60), []), ((8, 8, 8), ["Hullbreaker Horror"])])
def test_the_board_clear_is_bounded_by_the_spells_in_hand(blockers, gone):
    assert W.prove(board(CLEAR, blockers=blockers, exile=EVADERS + gone)) is None


def test_a_surveil_never_buries_the_line():
    """Thrasios put Hedge Maze into play and the ordinary choice buried Finale of Devastation, the only finisher."""
    p = board(ENGINE + ("Thrasios, Triton Hero",), pool={"C": 60})
    act = win_exec.Act({}, "", W.Step("draw", "Thrasios, Triton Hero"))
    ask = context(p, "Select up to one card to PUT into your GRAVEYARD (Surveil)", "target", [{"id": "c1", "name": FINALE}])
    assert win_exec.answer(ask, act, p, [])[0] == {"choice": "no"}


def test_the_bounce_trigger_takes_the_blocker_and_a_clone_still_copies():
    p = board(CLEAR + ["Hullbreaker Horror"], blockers=(2, 2, 2), pool={"C": 60})
    them = [{"id": "p101", "name": "Blocker", "controller": "Sisay", "toughness": "1"},
            {"id": "p102", "name": "Blocker", "controller": "Sisay", "toughness": "1"}]
    pick = [{"id": "p2", "name": BASALT}, {"id": "p9", "name": NYX, "toughness": "5"}] + them
    act = win_exec.Act({}, "", W.Step("cast", "Clever Impersonator", picks=(NYX,), clear="p102"))
    ask = context(p, "Select a nonland permanent", "target", pick)
    trigger = {"name": "Hullbreaker Horror", "ability_text": "Whenever you cast a spell, choose up to one &mdash;: &bull Return target "
               "spell you don't control to its owner's hand.: &bull Return target nonland permanent to its owner's hand.: "}
    ask.view.stack = [{"name": "Clever Impersonator"}, trigger]                 # the top is last
    assert win_exec.answer(ask, act, p, [])[0] == {"choice": "p102"}
    for stack in ([{"name": "Clever Impersonator"}], []):                       # it resolves: what to copy
        ask.view.stack = stack
        assert win_exec.answer(ask, act, p, [])[0] == {"choice": "p9"}
    # the same when a dig puts the clone into play: the ability that found it is on top, and names the step
    dig = win_exec.Act({}, "", W.Step("dig", KINNAN, picks=("Clever Impersonator",)))
    ask.view.stack = [{"name": KINNAN, "ability_text": "{5}{G}{U}: Look at the top five cards of your library."}]
    assert win_exec.answer(ask, dig, p, [])[0] == {"choice": "p9"}
    # a spell of ours that is no clone still asks for its own target
    sink = win_exec.Act({}, "", W.Step("cast", "Sink into Stupor", clear="p101"))
    ask = context(p, "Select a spell or nonland permanent an opponent controls", "target", them)
    ask.view.stack = [{"name": "Sink into Stupor"}]
    assert win_exec.answer(ask, sink, p, [])[0] == {"choice": "p101"}


def test_attackers_left_out_never_leave_the_rest_unpaid():
    """Three coloured sources: Nyxbloom Ancient's {G}{G}{G} is only paid through Stonework Packbeast, which does not attack."""
    p = board([KINNAN, BASALT, "Command Tower", "Tropical Island", "Trophy Mage", PROPHET],
              [FINALE, "Stonework Packbeast", NYX, "Clever Impersonator", "Phyrexian Metamorph"], blockers=(4, 4, 4), lib=[])
    p.lib_size = 0
    r = W.prove(p)
    names = [s.name for s in r.steps]
    assert "Stonework Packbeast" in names and names.index("Stonework Packbeast") < names.index(NYX)
    p.hand = tuple(n for n in p.hand if n != "Stonework Packbeast")
    assert W.prove(p) is None


def test_a_clone_the_dig_found_never_copies_our_legend():
    p = board(ENGINE + ("Trophy Mage",), pool={"C": 60})
    act = win_exec.Act({}, "", W.Step("dig", KINNAN, picks=("Stonework Packbeast",)))
    ch = [{"id": "p1", "name": KINNAN, "target_type": "permanent", "power": "2"}]
    ask = context(p, "Select an artifact or creature", "target", ch)
    assert win_exec.answer(ask, act, p, [])[0] == {"choice": "no"}
    ch.append({"id": "p6", "name": "Trophy Mage", "target_type": "permanent", "power": "2"})
    assert win_exec.answer(ask, act, p, [])[0] == {"choice": "p6"}


def test_a_mana_ability_granted_after_the_printed_one_keeps_the_plan():
    """Under Enduring Vitality Kinnan taps for mana too; the dig is still the first ability, and only a plan makes Stonework
    Packbeast pay for its colours (the engine's own tapping passes it over)."""
    p = board(ENGINE + (PACK, "Treasure Vault"), pool={"C": 60})
    kin = next(x for x in p.bf if x.name == KINNAN)
    kin.rules = list(p.rules(kin)) + ["{T}: Add one mana of any color."]
    dig = M.digger(p.rules(kin))
    assert not win_exec._own_mana(p, W.Step("dig", KINNAN, pid=str(kin.id), text=dig.text))
    vault = next(x for x in p.bf if x.name == "Treasure Vault")
    assert win_exec._own_mana(p, W.Step("treasure", "Treasure Vault", pid=str(vault.id), text="Treasure tokens"))


def test_digs_that_find_nothing_are_progress_until_the_library_was_seen():
    """A look moves its cards to the bottom: the position repeats, yet the next look sees other cards. Bounded by the
    library over the cards per look, so a dig that can find nothing still ends."""
    step = SimpleNamespace(kind="dig", text="{5}{G}{U}: Look at the top five cards of your library. You may put a creature")
    plan = coordinator.WinPlan(1, SimpleNamespace(steps=[step], labels=lambda: ["dig"]))
    plan.act = SimpleNamespace(step=step)
    assert coordinator.looks_left(plan, 97) == 21
    plan.looks = (97, 20)
    assert coordinator.looks_left(plan, 97) == 1
    plan.looks = (97, 21)
    assert coordinator.looks_left(plan, 97) == 0
    assert coordinator.looks_left(plan, 96) == 21          # a card was taken: the count starts again
