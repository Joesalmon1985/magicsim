"""Every card of the Sisay list that makes mana or untaps something is known to the win search (tr-r11e fresh-12: Shang-Chi's
two mana were no source, and a win on turn 13 was missed)."""

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from tests.test_sisay_r11_chains import ROWS, ask, pilot, position

ROOT = Path(__file__).resolve().parents[1]
E11 = json.loads((ROOT / "tests/fixtures/sis-r11e-rows.json").read_text(encoding="utf-8"))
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
