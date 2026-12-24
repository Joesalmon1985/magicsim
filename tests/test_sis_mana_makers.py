"""Every card of the Sisay list that makes mana or untaps something is known to the win search (tr-r11e fresh-12: Shang-Chi's
two mana were no source, and a win on turn 13 was missed)."""

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import sis_ahead as A
from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from tests.test_sisay_r11_chains import ROWS, ask, pilot, position

ROOT = Path(__file__).resolve().parents[1]
E11 = json.loads((ROOT / "tests/fixtures/sis-r11e-rows.json").read_text(encoding="utf-8"))
R4 = json.loads((ROOT / "tests/fixtures/sisay-development-r4.json").read_text(encoding="utf-8"))
SHANG = "Shang-Chi, Master of Kung Fu"
SISAY = "Sisay, Weatherlight Captain"


@pytest.fixture
def base(monkeypatch):
    return position(ROWS["r11-fresh-03"], monkeypatch)


def board(base, *names, hand=(), lands=(), sick=()):
    """Sisay and these permanents of ours alone in play, all able to act."""
    q = base.copy()
    q.bf = [replace(x, tapped=False, summoning_sick=False) for x in base.bf if x.name == SISAY]
    q.hand, q.pool, q.items, q.land_drop, q.main = (), Counter(), [], False, True
    q._src = None
    for n in tuple(lands) + tuple(names):
        q = L.enter(q, n)
        q.bf = q.bf[:-1] + [replace(q.bf[-1], tapped=False, summoning_sick=n in sick)]
    q.hand = tuple(hand)
    q._src = None
    return q


def pid(pos, name):
    return next(str(p.id) for p in pos.bf if p.name == name)


# ---- Shang-Chi ----------------------------------------------------------------------------------------------------

def test_the_missed_win_is_committed():
    """r11e fresh-12, turn 4: the seat has seen The One Ring's protection run out, floats Shang-Chi's mana and wins."""
    a = pilot(E11["r11e-fresh-12-35"])
    for n, k in enumerate(("35", "52"), 1):
        d = ask(E11[f"r11e-fresh-12-{k}"], a, n)
    assert "wins this turn" in d.rationale, d.rationale
    d = ask(E11["r11e-fresh-12-53"], a, 3)
    assert "[win] committed" in d.rationale, d.rationale


def test_the_win_stays_proved_while_held_mana_floats(monkeypatch):
    p = position(E11["r11e-fresh-12-53"], monkeypatch)
    p.shield = ()
    assert L.solve(p) is not None
    line = L._ROLES[("chain", "Sisay")]
    ch = C.Chain(p)
    logs, states = ch.write(line)
    ch._colours(logs, states, Counter())
    sim = L.Sim(p)
    sim.b = ch.start.info.b
    held = 0
    for n, (m, log, a, z) in enumerate(zip(line, logs, states, states[1:])):
        assert ch._act(sim, m, log, a, z)
        q = z.info.pos.copy()
        q.bf = [replace(x, id=str(x.id).replace("~", "new "), tapped=str(x.id) in z.tapped, summoning_sick=str(x.id) in z.sick) for x in q.bf]
        q._src = None
        q.pool, q.items = sim.tot + sim.held, L.Pool([sim.tot + sim.held])
        q.items.held = Counter(sim.held)
        held += sum(sim.held.values())
        q.hand, q.lib, q.lib_size, q.life, q.land_drop = z.hand, frozenset(p.lib) - z.gone, p.lib_size - len(z.gone), z.life, z.drop
        q.command = {k: v for k, v in p.command.items() if k in z.command}
        assert L.solve(q) is not None, (n, m)
    assert held


def test_shang_chi_pays_for_a_creatures_ability_only(base):
    p = board(base, SHANG, hand=("Birds of Paradise",), lands=("Tundra", "Badlands", "Taiga"))
    ch = C.Chain(p)
    assert ch.play(ch.start, C.Move("cast", "Sol Ring")) is None
    q = ch.play(ch.start, C.Move("search", "Selvala, Heart of the Wilds"))
    assert q is None                                                # five colours: three lands and one of two alike
    p = board(base, SHANG, hand=("Birds of Paradise",), lands=("Tundra", "Badlands", "Taiga", "Volcanic Island"))
    ch = C.Chain(p)
    q = ch.play(ch.start, C.Move("search", "Marvin, Murderous Mimic"))
    assert q is not None and len(q.pool) == 1 and q.pool[0] & C.RES
    assert ch.play(q, C.Move("cast", "Birds of Paradise")) is None  # the mana left is not for a spell
    p = board(base, SHANG, hand=("Birds of Paradise",))
    ch = C.Chain(p)
    assert ch.start.have() == 0 and ch.start.have(True) == 2
    assert ch.play(ch.start, C.Move("cast", "Birds of Paradise")) is None


def test_both_halves_are_one_colour(base):
    p = board(base, SHANG, lands=("Tundra", "Badlands", "Badlands", "Badlands"))
    ch = C.Chain(p)                         # W, U, B, R and G: Tundra has to be white and blue
    assert ch.play(ch.start, C.Move("search", "Marvin, Murderous Mimic")) is None


def test_a_sick_shang_chi_uses_his_own_haste(base):
    p = board(base, SHANG, sick=(SHANG,))
    assert C.Chain(p).start.have(True) == 2


def note_ctx(pos, items):
    return SimpleNamespace(memory=SimpleNamespace(csi_pool_items=("now", items)),
                           view=SimpleNamespace(me=SimpleNamespace(battlefield=pos.bf, name=pos.name), opponents=[]), catalogue=pos.cat, cedh=None)


def test_the_pool_remembers_what_is_held(base):
    """The engine shows one pool: made by the tap, spent first by a creature's ability, never by a spell."""
    p = board(base, SHANG)
    text = L._wanted(L.R.mana_lines(p.bf[-1].rules)[0])
    ctx = note_ctx(p, L.track(None, Counter()))
    L.note(ctx, L.LoopAct("tap", pid(p, SHANG), SHANG, colour="G", split={"G": 2}, text=text))
    items = ctx.memory.csi_pool_items[1]
    assert not L.track(items, Counter()).held                       # nothing happened yet
    items = L.track(items, Counter("GG"))
    assert items.held == Counter("GG") and L.track(items, Counter("GG")).held == Counter("GG")
    items = L.track(items, Counter("GGG"))                          # a land besides
    ctx.memory.csi_pool_items = ("now", items)
    L.note(ctx, L.LoopAct("cast", "", "Birds of Paradise", words=["G"]))
    assert L.track(ctx.memory.csi_pool_items[1], Counter("GG")).held == Counter("GG")
    ctx.memory.csi_pool_items = ("now", items)
    L.note(ctx, L.LoopAct("search", pid(p, SISAY), SISAY, words=["G"]))
    items = L.track(ctx.memory.csi_pool_items[1], Counter("GG"))
    assert items.held == Counter("G")
    ctx.memory.csi_pool_items = ("now", items)
    L.note(ctx, L.LoopAct("search", pid(p, SISAY), SISAY, words=["G"]))
    items = L.track(ctx.memory.csi_pool_items[1], Counter("G"))
    assert not items.held
    ctx.memory.csi_pool_items = ("now", items)
    L.note(ctx, L.LoopAct("cast", "", "Birds of Paradise", words=["G"]))    # an old note does not bring it back
    assert not L.track(ctx.memory.csi_pool_items[1], Counter("GG")).held


# ---- Treasures and Food ---------------------------------------------------------------------------------------------

LOTHO, MAGDA, RAGAVAN = "Lotho, Corrupt Shirriff", "Magda, Brazen Outlaw", "Ragavan, Nimble Pilferer"


def treasures(st):
    return [i for i, n in st.info.b.names.items() if n == "Treasure Token"]


def test_our_second_spell_makes_a_treasure_under_lotho():
    """tr-r11e fresh-06, round 2: Ioreth first, then Lotho and Sisay (the second spell) in one turn, wins a round sooner
    than Sisay now."""
    d = ask(E11["r11e-fresh-06-37"])
    assert "cast Ioreth" in d.rationale and "wins in 2 turn(s)" in d.rationale, d.rationale


def test_lotho_counts_our_spells(base):
    p = board(base, LOTHO, hand=("Sol Ring", "Mox Amber", "Lotus Petal"), lands=("Tundra",))
    p.casts_now = 0
    ch = C.Chain(p)
    a = ch.play(ch.start, C.Move("cast", "Sol Ring"))
    assert not treasures(a)
    b = ch.play(a, C.Move("cast", "Mox Amber"))
    assert len(treasures(b)) == 1 and b.life == a.life - 1
    assert len(treasures(ch.play(b, C.Move("cast", "Lotus Petal")))) == 1        # the third makes none
    q = ch.play(b, C.Move("turn", ""))
    assert len(treasures(q)) == 1                                   # and the opponents' spells are not counted on
    t = treasures(b)[0]
    assert b.ready(b.info.src[t]) and b.info.src[t].sac
    del p.casts_now                                                 # how many were cast before now is not known: no Treasure
    ch = C.Chain(p)
    assert not treasures(ch.play(ch.play(ch.start, C.Move("cast", "Sol Ring")), C.Move("cast", "Mox Amber")))
    p.casts_now = 2
    ch = C.Chain(p)
    assert not treasures(ch.play(ch.start, C.Move("cast", "Sol Ring")))
    p = board(base, hand=(LOTHO,), lands=("Tundra", "Badlands"))
    p.casts_now = 1
    ch = C.Chain(p)
    assert not treasures(ch.play(ch.start, C.Move("cast", LOTHO)))  # not there yet when he is the second spell


def test_magda_tapped_makes_a_treasure(base):
    p = board(base, "Cryptolith Rite", MAGDA, hand=("Sol Ring",))
    ch = C.Chain(p)
    st = ch.start
    for i in (pid(p, MAGDA), pid(p, SISAY)):
        q = ch.start.copy()
        q.tapped = st.tapped | {i}
    q = ch.play(st, C.Move("cast", "Sol Ring"))
    dwarf = pid(p, MAGDA) in q.tapped
    assert len(treasures(q)) == int(dwarf)
    p = board(base, "Cryptolith Rite", MAGDA, hand=("Sol Ring",))
    p.bf = [x for x in p.bf if x.name != SISAY]
    p._src = None
    ch = C.Chain(p)
    assert len(treasures(ch.play(ch.start, C.Move("cast", "Sol Ring")))) == 1


@pytest.mark.parametrize("name", [MAGDA, RAGAVAN])
def test_a_sure_attack_makes_a_treasure(base, name):
    p = board(base, name)
    p.precombat = True
    for o in p.opps:
        assert o.life > 0
    q = p.copy()
    q.opps = [replace(o, battlefield=[]) for o in p.opps]
    ch = C.Chain(q)
    ch.start.hit = False
    z = ch.play(ch.start, C.Move("attack", ""))
    assert len(treasures(z)) == 1
    assert C.Move("attack", "") in ch.moves(ch.start)
    sick = board(base, name, sick=(name,))                          # cannot attack yet
    sick.opps = q.opps
    ch = C.Chain(sick)
    ch.start.hit = False
    assert not treasures(ch.play(ch.start, C.Move("attack", "")))


def test_elvish_spirit_guide_is_one_green_mana(base):
    p = board(base, hand=("Elvish Spirit Guide", "Birds of Paradise"))
    p.ids = {"Elvish Spirit Guide": "p900", "Birds of Paradise": "p901"}
    ch = C.Chain(p)
    m = C.Move("guide", "Elvish Spirit Guide")
    assert m in ch.moves(ch.start)
    acts = ch.acts([m, C.Move("cast", "Birds of Paradise")])
    assert [(a.kind, a.pid, a.words) for a in acts] == [("tap", "p900", []), ("cast", "", ["G"])]
    # perf-base seen-10, Sisay round 3: the engine asked which ability, nobody answered for the win, and the Guide was cast for the mana
    # that was to win
    ask = SimpleNamespace(kind="choose_ability", req=SimpleNamespace(message="Choose spell or ability to play: Elvish Spirit Guide"), choices=[
        {"index": 0, "description": "Cast Elvish Spirit Guide"},
        {"index": 1, "description": "Exile Elvish Spirit Guide from your hand: Add {G}."}])
    assert str(L.answer(ask, acts[0], p)[0]["choice"]) == "1"
    assert str(L.answer(ask, L.LoopAct("cast", "", "Elvish Spirit Guide"), p)[0]["choice"]) == "0"     # cast as a creature it still is
    q = ch.play(ch.start, m)
    assert "Elvish Spirit Guide" not in q.hand and ch.play(q, m) is None
    assert ch.acts([m, C.Move("cast", "Ragavan, Nimble Pilferer")]) == []


def test_two_foods_are_one_mana_with_the_cabbage_merchant(base):
    p = board(base, "The Cabbage Merchant", hand=("Birds of Paradise",))
    m = C.Move("food", "The Cabbage Merchant", pid=pid(p, "The Cabbage Merchant"))
    i = C.Info(p)
    for _ in range(2):
        assert m not in C.Chain(i.pos).moves(C.Chain(i.pos).start)
        i = i.coin("Food Token")[0]
    ch = C.Chain(i.pos)
    assert m in ch.moves(ch.start)
    acts = ch.acts([m, C.Move("cast", "Birds of Paradise")])
    assert acts[0].kind == "food" and len(acts[0].targets) == 2 and acts[0].colour == "G" and acts[1].words == ["G"]
    q = ch.play(ch.start, m)
    assert ch.play(q, m) is None                                    # both are tapped
    assert ch.play(ch.play(q, C.Move("turn", "")), m) is not None   # and untap


def test_an_opponents_likely_treasure_is_hoped_for_only_when_it_costs_nothing(monkeypatch):
    """r11e fresh-06, round 3: Lotho now wins next turn if one opponent casts two spells in a turn, and in two turns, as
    Sisay's own plan, if none does."""
    p = position(E11["r11e-fresh-06-51"], monkeypatch)
    p.casts_now = 0
    sure = C.Chain(p).ahead(A.TURNS, A.MAX_STATES)
    got = A._lucky(p, set(), sure)
    assert A.turns_of(sure) == 2 and A.turns_of(got) == 1
    assert not C.Chain(p).holds(got)                                # never a proved win
    k = next(i for i, m in enumerate(got) if m.kind == "turn")
    assert A.turns_of(C.Chain(p).at(got[:k + 1]).ahead(1, A.MAX_STATES)) == 1
    q = p.copy()
    q.casts_now, q.hand = 0, tuple(x for x in p.hand if x != LOTHO)
    assert A._lucky(q, set(), sure) is None


@pytest.mark.parametrize("name, kind", [("Smothering Tithe", "Treasure Token"), (LOTHO, "Treasure Token"), ("The Cabbage Merchant", "Food Token")])
def test_hoped_tokens_are_not_in_a_proof(base, name, kind):
    ch = C.Chain(board(base, name))
    assert kind not in ch.play(ch.start, C.Move("turn", "")).info.b.names.values()
    ch.hope = True
    assert kind in ch.play(ch.start, C.Move("turn", "")).info.b.names.values()


def test_tataru_tarus_treasure_is_tapped_and_hoped_for(base):
    ch = C.Chain(board(base, hand=("Tataru Taru",), lands=("Tundra", "Tundra")))
    assert not treasures(ch.play(ch.start, C.Move("cast", "Tataru Taru")))
    ch.hope = True
    q = ch.play(ch.start, C.Move("cast", "Tataru Taru"))
    assert treasures(q) and set(treasures(q)) <= q.tapped
    assert not set(treasures(q)) & ch.play(q, C.Move("turn", "")).tapped


# ---- a tutor with no win in sight -----------------------------------------------------------------------------------

def test_a_blind_tutor_finds_what_the_mana_can_use():
    """tr-r11e fresh-01, round 4: two lands, none in hand, and Vampiric Tutor took Derevi for three mana."""
    row = E11["r11e-fresh-01-42"]
    d = ask(row)
    name = next(c["name"] for c in row["legal"]["choices"] if str(c["id"]) == d.params["choice"])
    assert "sampled draws" in d.rationale and name != "Derevi, Empyrial Tactician", d.rationale


def test_sampled_draws_are_the_same_for_every_name_and_every_time(base):
    p = board(base, hand=("Tundra",), lands=("Savannah", "Badlands"))
    p.casts_now = 0
    names = ["Derevi, Empyrial Tactician", "Mana Vault", "Command Tower"]
    a = A.sampled(p, names, True)
    assert a == A.sampled(p, names, True) and set(a) == set(names)
    q = p.copy()
    q.lib = frozenset(names)                                        # nothing to win with
    assert all(v > A.TURNS + 1 for v in A.sampled(q, names, True).values())


def test_a_treasure_a_turn_sooner_comes_before_the_only_land(monkeypatch):
    """development r4 c4e2 row 52: Lotho, then Mox Amber as the second spell and Mox Diamond for the only land, wins in two
    turns; with the land played first it takes three."""
    row = R4["c4e2-52"]
    d = ask(row)
    assert "cast Lotho" in d.rationale and "wins in 2 turn(s)" in d.rationale, d.rationale
    p = position(row, monkeypatch)
    q = L.enter(p, "Wooded Foothills")
    q.hand, q.land_drop = C._less(tuple(p.hand), "Wooded Foothills"), False
    for x in (p, q):
        x.casts_now, x.precombat = 0, True
    assert A.turns_of(C.Chain(p).ahead(A.TURNS, A.MAX_STATES)) == 2
    assert A.turns_of(C.Chain(q).ahead(A.TURNS, A.MAX_STATES)) == 3


# ---- a limit on spells over several turns ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("limit,left,again", [("noncreature_left", 0, True), ("noncreature_left", 1, True), ("spells_left", 0, False)])
def test_a_limit_used_up_this_turn_is_whole_again_the_next(base, limit, left, again):
    """Deafening Silence's one noncreature spell was cast: the search called every later turn of its line closed to them too."""
    p = board(base, hand=("Birds of Paradise", "Mox Diamond", "Sol Ring", "Mana Vault"), lands=("Tundra", "Taiga"))
    p.hate = replace(p.hate, **{limit: left})
    ch = C.Chain(p)
    ch.turns = 2
    assert ch.castable(ch.start, "Sol Ring") == bool(left)
    assert ch.castable(ch.start, "Birds of Paradise") == (limit == "noncreature_left")
    q = ch.play(ch.start, C.Move("turn", ""))
    assert ch.castable(q, "Sol Ring") and ch.castable(q, "Birds of Paradise")
    r = ch.play(q, C.Move("cast", "Sol Ring"))
    assert not ch.castable(r, "Mana Vault") and ch.castable(r, "Birds of Paradise") == again       # near miss: one, not more
    later = ch.at([C.Move("turn", "")])
    assert later.castable(later.start, "Sol Ring") and not later.castable(later.play(later.start, C.Move("cast", "Sol Ring")), "Mana Vault")


@pytest.mark.parametrize("lock,after", [(99, True), (1, False)])
def test_a_chant_closes_this_turn_alone(base, monkeypatch, lock, after):
    """Orim's Chant: no spell now, any number next turn. Near miss: Rule of Law beside it, and next turn has its one spell."""
    from commander_lab.agents.csi import win_search as W
    p = board(base, hand=("Sol Ring", "Mana Vault"), lands=("Tundra", "Taiga"))
    p.hate = replace(p.hate, spells_left=0, noncreature_left=0)
    monkeypatch.setattr(W, "next_hate", lambda pos: replace(pos.hate, spells_left=lock, noncreature_left=99), raising=False)     # win_search's own answer
    ch = C.Chain(p)
    ch.turns = 2
    assert not ch.castable(ch.start, "Sol Ring")
    r = ch.play(ch.play(ch.start, C.Move("turn", "")), C.Move("cast", "Sol Ring"))
    assert r is not None and ch.castable(r, "Mana Vault") == after
    later = ch.at([C.Move("turn", "")])
    assert later.pos.hate.spells_left == lock and later.pos.hate.noncreature_left == 99


def test_without_a_limit_nothing_is_closed(base):
    p = board(base, hand=("Sol Ring", "Mana Vault"), lands=("Tundra", "Taiga"))
    ch = C.Chain(p)
    ch.turns = 2
    later = ch.at([C.Move("cast", "Sol Ring"), C.Move("turn", "")])
    assert later.pos.hate.noncreature_left == later.pos.hate.spells_left == 99


def test_a_price_that_grows_with_each_cast_is_counted_along_the_line(base, monkeypatch):
    """Damping Sphere: each spell costs {1} more for each one cast before it this turn. The search kept the first price it asked."""
    from commander_lab.agents.csi import win_search as W
    p = board(base, hand=("Sol Ring", "Mana Vault", "Birds of Paradise"), lands=("Tundra", "Taiga", "Badlands", "Badlands"))
    p.hate, p.casts_now = replace(p.hate), 1
    p.hate.per_spell = 1
    real = W.cost_of
    asked = getattr(W, "tax_of", None)
    if asked is None:                               # win_search does not read the card yet: its price as this module asks for it
        monkeypatch.setattr(W, "cost_of", lambda pos, n, later=0: "{%d}" % ((pos.casts_now or 0) + later) + real(pos, n))
    ch = C.Chain(p)
    ch.turns = 2
    assert [ch.price_of("Sol Ring", ch.start), ch.price_of("Mana Vault", ch.start)] == [2, 2]
    q = ch.play(ch.start, C.Move("cast", "Birds of Paradise"))
    assert q is not None and ch.price_of("Sol Ring", q) == 3 and q.key() != ch.start.key()
    assert ch.play(q, C.Move("cast", "Sol Ring")) is None                                          # two lands left for three mana
    z = ch.play(q, C.Move("turn", ""))
    assert ch.price_of("Sol Ring", z) == 1 and ch.play(z, C.Move("cast", "Sol Ring")) is not None      # the next turn begins anew
    p = p.copy()
    p.hate = replace(p.hate)
    p.hate.per_spell = 0                                                                                # near miss: no such card
    monkeypatch.setattr(W, "cost_of", lambda pos, n, later=0: real(pos, n))
    ch = C.Chain(p)
    assert ch.price_of("Mana Vault", ch.play(ch.start, C.Move("cast", "Sol Ring"))) == 1
