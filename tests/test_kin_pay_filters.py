"""Mana that costs mana (Simic Signet's {1}, Selvala's {G}): paid from what is there before, never from what it makes, and named
in the plan before what feeds it. Every answer of the payer against a search over every order of taps."""
from __future__ import annotations

import random
from collections import Counter
from itertools import product
from types import SimpleNamespace

from commander_lab.agents.csi import payment as P
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec as X
from commander_lab.agents.csi import win_search as W
from tests.test_kin_setup import decided
from tests.test_win_exec import BASALT, KINNAN, board, context

U = frozenset
SIGNET, SELVALA, SPHINX = "Simic Signet", "Selvala, Heart of the Wilds", "Consecrated Sphinx"


def rests(have: Counter, cost: R.Cost):
    """What every way to pay ``cost`` leaves of the mana ``have``."""
    if cost.pips:
        for c in cost.pips[0]:
            if have[c]:
                yield from rests(have - Counter({c: 1}), R.Cost(cost.pips[1:], cost.generic))
    elif cost.generic:
        for c in list(have):
            if have[c]:
                yield from rests(have - Counter({c: 1}), R.Cost((), cost.generic - 1))
    else:
        yield have


def reachable(cost: R.Cost, sources: list, have: Counter, used: frozenset = frozenset(), seen: set | None = None) -> bool:
    seen = set() if seen is None else seen
    key = (used, tuple(sorted((+have).items())))
    if key in seen:
        return False
    seen.add(key)
    if next(rests(have, cost), None) is not None:
        return True
    return any(reachable(cost, sources, left + Counter(made), used | {s.key}, seen) for s in sources if s.key not in used
               for left in rests(have, s.cost) for made in product(*s.units))


def runs(plan: list, cost: R.Cost, sources: list, pool: Counter) -> bool:
    """The plan as the engine reads it: the next entry pays whatever is asked for now, a tapped source's own cost first."""
    by = {s.entry: s for s in sources}
    words = {w: c for c, w in R.POOL_WORDS.items()}

    def pay(cost: R.Cost, have: Counter, i: int):
        """(mana left, entries read) of every way this cost is paid from what taps left over and the entries from ``i`` on."""
        for left in rests(have, cost):
            yield left, i
        if i < len(plan):
            e = plan[i]
            if e in words:
                yield from pay(cost, have + Counter({words[e]: 1}), i + 1)
            else:
                for left, j in (pay(by[e].cost, have, i + 1) if by[e].cost.total else [(have, i + 1)]):
                    for made in product(*by[e].units):
                        yield from pay(cost, left + Counter(made), j)
    return any(True for _ in pay(cost, Counter(), 0))


def a_board(r: random.Random) -> tuple[list, Counter]:
    kinds = [((U("G"),), "", 3), ((U("U"),), "", 3), ((U("GU"),), "", 2), ((U("C"), U("C")), "", 2), ((U("G"), U("U")), "{1}", 4),
             ((U("G"), U("G"), U("G")), "{G}", 2), ((U("WUBRG"),), "{1}", 1)]
    out = []
    for i in range(r.randint(1, 5)):
        units, cost, _w = r.choices(kinds, [k[2] for k in kinds])[0]
        out.append(R.Source(id=f"s{i}", name=f"s{i}", entry=f"s{i}", units=units, group=f"s{i}", cost=R.parse(cost)))
    return out, Counter({c: n for c in "GUC" if (n := r.choice((0, 0, 0, 1)))})


def test_every_payment_is_real_and_every_real_one_is_found():
    r, paid = random.Random(4), 0
    for _ in range(3000):
        sources, pool = a_board(r)
        cost = r.choice(("{1}", "{G}", "{U}", "{1}{U}", "{U}{U}", "{2}{G}", "{1}{G}{U}", "{3}", "{2}{U}{U}", "{4}{G}"))
        got, want = R.pay(cost, sources, pool), reachable(R.parse(cost), sources, pool)
        assert (got is not None) == want, (cost, sources, pool, got)
        if got is not None and any(s.cost.total for s, _c in got.taps):
            paid += 1
            assert runs((R.plan_of(got) or "").split(","), R.parse(cost), sources, pool), (cost, sources, pool, got)
    assert paid > 300


def test_a_filter_does_not_feed_itself():
    for up, cost in (([SIGNET], "{1}"), ([KINNAN, SIGNET], "{1}{U}"), ([SELVALA, SPHINX], "{G}{G}")):
        assert R.pay(cost, board(up).sources(), {}) is None
    assert R.pay("{G}{G}", board(["Forest", SELVALA, SPHINX]).sources(), {}) is not None


def test_the_filter_is_named_before_what_feeds_it():
    p = board([KINNAN, "Breeding Pool", SIGNET])
    ids = {x.name: str(x.id) for x in p.bf}
    assert R.plan_of(R.pay("{1}{U}", p.sources(), {})).split(":")[0] == f"{ids[SIGNET]},{ids['Breeding Pool']}"
    assert R.plan_of(R.pay("{1}{U}", board([KINNAN, SIGNET]).sources(), {"U": 1})).endswith(",BLUE")


def test_the_recorded_cast_that_was_undone():
    got, d, perm = decided("signet-before-its-land")
    entries = [perm[e.split(":")[0]] for e in d.params["mana_plan"].split(",")]
    assert (got, entries) == ("Dramatic Reversal", [SIGNET, "Breeding Pool"]), d.params


def as_the_engine_pays(cost: R.Cost, taps: list) -> Counter:
    """What is left when each tap's mana is spent at once on what is still owed, coloured pips first (ManaPool.pay: mana added since
    the payment began needs no naming)."""
    owed, generic, pool = list(cost.pips), cost.generic, Counter()
    for made in taps:
        pool += Counter(made)
        for p in list(owed):
            c = next((c for c in sorted(p) if pool[c]), None)
            if c:
                pool[c] -= 1
                owed.remove(p)
        for c in "CBUWGR" * generic:
            if generic and pool[c]:
                pool[c] -= 1
                generic -= 1
    assert not owed and not generic
    return +pool


def test_what_a_payment_says_it_leaves_is_what_the_engine_leaves():
    r, reordered = random.Random(7), 0
    kinds = [((U("G"),), 0), ((U("U"),), 0), ((U("G"),), 1), ((U("U"),), 1), ((U("C"),) * 3, 1), ((U("C"),) * 2, 0), ((U("C"),), 1)]
    for _ in range(3000):
        srcs = [R.Source(id=f"s{i}", name=f"s{i}", entry=f"s{i}", units=u, group=f"s{i}", extra=bool(x))
                for i, (u, x) in enumerate(r.choice(kinds) for _ in range(r.randint(2, 4)))]
        cost = r.choice(("{1}{U}", "{2}{U}", "{2}{G}", "{1}{G}{U}", "{3}", "{2}{U}{U}", "{4}{G}"))
        got = R.pay(cost, srcs, {}, keep=r.choice(((), ("{U}",), ("{G}",), ("{1}{U}",))))
        if got is None:
            continue
        by = {s.entry: [min(u) for u in s.units] + [min(s.units[0])] * s.extra for s in srcs}
        plan = R.plan_of(got).split(",")
        assert as_the_engine_pays(R.parse(cost), [by[e] for e in plan]) == +got.left, (cost, plan, got)
        reordered += bool(got.order)
    assert reordered > 50


def test_the_spare_blue_is_made_after_the_generic_part_is_paid():
    _got, d, perm = decided("spare-blue-made-last")
    assert [perm[e] for e in d.params["mana_plan"].split(",")] == ["Grim Monolith", "Birds of Paradise"]
    # near miss: one tap alone, or nothing spare, and the order is as it was
    lands = board(["Island", "Forest", "Forest"])
    assert not R.pay("{2}{U}", lands.sources(), {}).order


def test_a_granted_ability_is_not_counted_among_its_permanent_s_own():
    p = board([KINNAN, "Enduring Vitality", "Talisman of Curiosity"])
    vit = next(x for x in p.bf if x.name == "Enduring Vitality")
    vit.rules = list(p.rules(vit)) + ["{T}: Add one mana of any color."]        # as a view shows it: what it grants, then what it has
    by = {s.name: s.entry for s in p.sources()}
    assert ":" not in by["Enduring Vitality"] and ":" in by["Talisman of Curiosity"]
    got, d, perm = decided("vitality-swaps-the-rocks")
    assert (got, perm[d.params["mana_plan"]]) == ("Sol Ring", "Enduring Vitality")      # "p19:1" answered the return trigger's mode


def test_an_index_the_engine_may_not_ask_for_is_not_left_for_the_bounce_trigger():
    def first(up):
        p = board(up, hand=["Swan Song", "Sol Ring"])
        s = next(s for s in p.sources() if s.name == "Breeding Pool" and s.entry.endswith(":1"))
        offers = [{"id": "h0", "name": "Swan Song", "action": "cast"}]
        step = W.Step("cast", "Swan Song", cost="{U}", pay=R.pay("{U}", [s], {}))
        return X.next_action(context(p, "Play spells and abilities", "priority", offers), p, W.Route([step]))[0]
    horror, none = first([KINNAN, "Breeding Pool", "Hullbreaker Horror"]), first([KINNAN, "Breeding Pool"])
    assert horror.action["choice"].startswith("mana:") and none.action["choice"] == "h0" and none.action["mana_plan"].endswith(":1")


def test_a_dig_of_a_win_always_looks_at_what_it_found():
    """An engine asks this question a dozen times in a turn, and the general rule declines a question repeated so often."""
    p = board([KINNAN, BASALT])
    ask = context(p, "Put a non-Human creature card onto the battlefield?", "ask", [])
    dig, cast = X.Act({}, "", W.Step("dig", KINNAN)), X.Act({}, "", W.Step("cast", "Sol Ring"))
    assert X.answer(ask, dig, p, [])[0] == {"choice": "yes"} and X.answer(ask, cast, p, []) is None


def test_the_attack_that_kills_everyone_comes_before_any_step():
    from commander_lab.agents.csi import kinnan_dev as K
    from types import SimpleNamespace as N

    def view(power, sick=False, tapped=False, lives=(40, 40, 40)):
        me = N(name="Kinnan", battlefield=[N(id=f"a{i}", name="Body", is_creature=True, tapped=tapped, summoning_sick=sick, keywords=set(),
                                           power=power, toughness=1, has=lambda k: False) for i in range(3)])
        opps = [N(name=f"o{i}", life=n, alive=True, creatures=[], battlefield=[]) for i, n in enumerate(lives)]
        return N(view=N(me=me, opponents=opps, stack=[], my_turn=True, precombat=True, turn=3), memory=N(), req=N(observation={}, active_player="Kinnan"))
    assert K.kill_on_the_board(view(40)) is not None
    for near in (view(39), view(40, sick=True), view(40, tapped=True), view(40, lives=(40, 40, 41))):
        assert K.kill_on_the_board(near) is None
    p = board([KINNAN, BASALT, "Thrasios, Triton Hero"], hand=["Finale of Devastation"])
    assert W.prove(p) is not None
    p.kill = True
    assert W.prove(p) is None and W.look(p) is None


def test_a_spell_returns_what_stops_us_from_drawing_the_library():
    up = [KINNAN, BASALT, "Thrasios, Triton Hero", "Stonework Packbeast", "Breeding Pool", "Hullbreaker Horror"]

    def route(up, hand, theirs):
        r = W.prove(board(up, hand=hand, theirs=theirs, land_drop=False))
        return None if r is None else [(s.kind, s.name, bool(s.clear)) for s in r.steps]
    got = route(up, ["Spellskite"], ["Orcish Bowmasters"])
    assert ("cast", "Spellskite", True) in got and got[-1][1] == "Finale of Devastation"
    assert not any(clear for _k, _n, clear in route(up, ["Spellskite"], []))                   # nothing hurts: drawn at once
    assert route(up, [], ["Orcish Bowmasters"]) is None                                        # no spell to set the trigger off
    assert ("dig", KINNAN, False) in route(up[:-1], ["Spellskite"], ["Orcish Bowmasters"])      # the dig finds the Horror first


def test_mana_that_a_filter_costs_is_not_counted_twice(monkeypatch):
    """Too little mana once each filter has paid for itself: refused without a search, and one more land pays."""
    def srcs(lands):
        out = [R.Source(id="signet", entry="signet", units=(frozenset("G"), frozenset("U")), cost=R.parse("{1}"), name="Simic Signet")]
        return out + [R.Source(id=f"i{i}", entry=f"i{i}", units=(frozenset("U"),), name="Island") for i in range(lands)]
    assert R.pay("{3}{U}", srcs(3)) is not None
    looks = []
    monkeypatch.setattr(R, "fits", lambda *a, **k: looks.append(a) or True)
    assert R.pay("{3}{U}", srcs(2)) is None and not looks


HORROR = ["Whenever you cast a spell, choose up to one \u2014 &bull Return target spell you don't control to its owner's hand. "
          "&bull Return target nonland permanent to its owner's hand."]
TROPICAL = ["{T}: Add {G}.", "{T}: Add {U}."]


def _own(cost, plan, perms, horror=True, action="cast"):
    """payment.own_index for a spell of ``cost`` with these permanents: {id: rules}."""
    bf = [SimpleNamespace(id=i, name=i, rules=r, card={"types": ["Land"], "rules": r}, tapped=False, is_creature=False, is_land=True, keywords=[],
                          summoning_sick=False, has=lambda k: False) for i, r in perms.items()]
    if horror:
        bf.append(SimpleNamespace(id="h", name="Hullbreaker Horror", rules=HORROR, card={"types": ["Creature"], "rules": HORROR}, tapped=False,
                                  is_creature=True, is_land=False, keywords=[], summoning_sick=True,
                                  has=lambda k: False))
    ctx = SimpleNamespace(choices=[{"id": "p7", "name": "Spell", "action": action, "mana_cost": cost}], catalogue=None, memory=SimpleNamespace(),
                          view=SimpleNamespace(me=SimpleNamespace(battlefield=bf, hand=[], name="me", mana_pool={}), opponents=[], turn=1, step="main"))
    return P.own_index(ctx, {"choice": "p7"}, plan)


def test_an_ability_index_no_picker_will_take_is_not_left_for_the_bounce_trigger():
    two = {"a": TROPICAL, "b": TROPICAL}
    assert _own("{G}{U}", "a:0,b:1", two) == "a:0,b"             # only {U} is owed: the engine takes the blue ability unasked
    assert _own("{2}", "a:0,b:1", two) == "a:0,b"                # only generic is owed: it takes the first
    assert _own("{G/U}", "b:1", two) == "b:1"                    # both abilities pay: it asks, and the index answers it
    assert _own("{G}{U}", "a:0,b:1", two, horror=False) == "a:0,b:1"     # no trigger asks anything
    assert _own("{G}{U}", "b:1,a:0", two) == "b:1,a:0"           # not the last tap: the next mana prompt drops it
    mixed = {"a": TROPICAL, "b": ["{T}: Add {C}.", "{1}, {T}: Add {U}."]}
    assert _own("{G}{U}", "a:0,b:1", mixed) == "a:0,b:1"         # a filter beside a plain ability: it asks
    rite = {"a": TROPICAL, "b": ["Creatures you control have \"{T}: Add one mana of any color.\"", "{T}: Add one mana of any color."]}
    assert _own("{G}{U}", "a:0,b:1", rite) == "a:0,b"            # one ability of its own; the quoted one is the others'


def test_every_payment_outside_a_plan_goes_through_it(monkeypatch):
    monkeypatch.setattr(P, "_repair", lambda ctx, st, action, plan: plan)
    monkeypatch.setattr(P, "own_index", lambda ctx, action, plan: "seen " + plan)
    ctx = SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=[])))
    assert P.repair(ctx, None, {}, "GREEN") == "seen GREEN" and P.repair(ctx, None, {}, None) is None
