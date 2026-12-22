"""Untap and haste chains (csi/win_chain.py): recorded main phases of rounds tr-r10b and tr-r11 where Sisay could win and the
search saw nothing, because an untap by a planeswalker, a lone Ioreth or an artifact was not a play to it."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sis-r11-rows.json").read_text(encoding="utf-8"))
WINS = ["r10b-seen-03", "r10b-fresh-07", "r11-fresh-03", "r11-fresh-11", "r11-fresh-12"]


def pilot(row, cfg="csi-001-basic-goldfish"):
    a = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name="Sisay", commander=" + ".join(cmd), decklist=dl))
    return a


def ask(row, a=None, seq=1):
    q = _replay(row)
    q.player_name, q.seq = "Sisay", seq
    return (a or pilot(row)).decide(q)


def position(row, monkeypatch):
    """The position the pilot asks about at this row."""
    got = []
    real = W.position
    monkeypatch.setattr(W, "position", lambda *a, **k: got.append(real(*a, **k)) or got[-1])
    ask(row)
    monkeypatch.setattr(W, "position", real)
    L._ROLES.pop(("chain", "Sisay"), None)
    return got[0]


@pytest.mark.parametrize("key", WINS)
def test_the_pilot_commits_the_win(key):
    d = ask(ROWS[key])
    assert "[win] committed" in d.rationale, d.rationale


@pytest.mark.parametrize("key", WINS)
def test_the_win_stays_proved_after_every_play(key, monkeypatch):
    """The line is played on paper, each new permanent under an id the plan did not know, and asked for again each time."""
    p = position(ROWS[key], monkeypatch)
    assert L.solve(p) is not None
    line = L._ROLES[("chain", "Sisay")]
    ch = C.Chain(p)
    logs, states = ch.write(line)
    ch._colours(logs, states, Counter())
    sim = L.Sim(p)
    sim.b = ch.start.info.b
    for n, (m, log, a, z) in enumerate(zip(line, logs, states, states[1:])):
        assert ch._act(sim, m, log, a, z)
        q = z.info.pos.copy()
        q.bf = [replace(x, id=str(x.id).replace("~", "new "), tapped=str(x.id) in z.tapped, summoning_sick=str(x.id) in z.sick) for x in q.bf]
        q._src = None
        q.pool, q.items, q.hand, q.lib = Counter(sim.tot), [Counter(i) for i in sim.items], z.hand, frozenset(p.lib) - z.gone
        q.lib_size, q.life, q.land_drop = p.lib_size - len(z.gone), z.life, z.drop
        q.command = {k: v for k, v in p.command.items() if k in z.command}
        assert L.solve(q) is not None, (n, m)


@pytest.mark.parametrize("key", WINS)
def test_a_fresh_seat_finds_the_same_line_in_a_bounded_search(key, monkeypatch):
    p = position(ROWS[key], monkeypatch)
    a, b = L.solve(p), None
    L._ROLES.pop(("chain", "Sisay"), None)
    b = L.solve(p)
    assert [x.label() for x in a.acts] == [x.label() for x in b.acts] and b.nodes <= C.MAX_STATES


def test_no_win_without_the_mana(monkeypatch):
    """The same boards with the sources tapped, or with every opponent out of reach, are no wins."""
    p = position(ROWS["r10b-fresh-07"], monkeypatch)
    q = p.copy()
    q.bf = [replace(x, tapped=x.is_land) for x in q.bf]
    q._src = None
    q.land_drop = False
    assert L.solve(q) is None
    q = p.copy()
    q.lib = p.lib - {"Mount Doom", "Gleaming Splendor"}
    assert L.solve(q) is None                   # no outlet: mana without end is not a win


def test_a_sick_creature_is_not_tapped(monkeypatch):
    """r10b fresh-07 wins because Samut gives haste: Selvala is fetched and used at once. Without a source of haste within
    reach her mana does not come this turn."""
    p = position(ROWS["r10b-fresh-07"], monkeypatch)
    q = p.copy()
    q.bf = [x for x in q.bf if not x.name.startswith("Samut")]
    q._src = None
    q.lib = frozenset(n for n in p.lib if not L.roles(p.card(n)) & {"haste"} and not any(u.haste for u in C.untaps(p.card(n))))
    assert L.solve(q) is None


def test_untaps_are_read_from_the_rules(monkeypatch):
    p = position(ROWS["r10b-seen-03"], monkeypatch)

    def of(n):
        return [(u.how, u.what, u.haste) for u in C.untaps(p.card(n))]
    assert of("Derevi, Empyrial Tactician") == [("enter", ("permanent",), False)]
    assert of("Ioreth of the Healing House") == [("tap", ("permanent",), False), ("tap", ("legend", "legend"), False)]
    assert of("Tyvar, Jubilant Brawler") == [("loyalty", ("creature",), False)]
    assert of("Teferi, Who Slows the Sunset") == [("loyalty", ("artifact", "creature", "land"), False)]
    assert of("Loki's Scepter") == [("enter", ("creature",), True)]
    assert of("Legolas's Quick Reflexes") == [("spell", ("creature",), False)]
    assert of("Teferi, Time Raveler") == of("Sol Ring") == of("Mana Vault") == of("Emiel the Blessed") == []


def test_sisays_power_counts_the_other_legends_colours(monkeypatch):
    p = position(ROWS["r10b-seen-03"], monkeypatch)             # Selvala (green) is in play
    q = L.enter(p, "Sisay, Weatherlight Captain")
    assert int(q.bf[-1].power) == 3                             # not white: she does not count herself
    q = L.enter(q, "Derevi, Empyrial Tactician")
    assert next(int(x.power) for x in q.bf if x.name.startswith("Sisay")) == 5


def test_a_planeswalkers_prompts_take_the_planned_targets():
    from types import SimpleNamespace as NS
    act = L.LoopAct("loyalty", "p9", "Teferi, Who Slows the Sunset", targets=("p2", "p3"))

    def req(msg, *ids):
        ch = [{"id": i, "name": i} for i in ids]
        return NS(req=NS(message=msg, legal=NS()), kind="target", choices=ch)
    assert L.answer(req("Select up to one artifact", "p1", "p3", "p2"), act, None)[0] == {"choice": "p2"}
    assert L.answer(req("Select up to one creature", "p3", "p4"), act, None)[0] == {"choice": "p3"}
    assert L.answer(req("Select up to one land", "p5"), act, None)[0] == {"choice": "no"}
