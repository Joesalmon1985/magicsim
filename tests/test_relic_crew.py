"""Relic of Legends beside Kinnan: "Tap an untapped legendary creature you control: Add one mana of any color" taps the legend as a
cost, so no permanent is tapped for mana and Kinnan adds nothing; Relic's own {T} makes two. The win search of tr-r13 ia-seen-05
(Sisay, tests/fixtures/relic-crew-rows.json) counted two for both, and promised a win that was one mana short."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from tests.test_pay_legal_mana import _agent, _decide, _me

ROWS = json.loads((Path(__file__).parent / "fixtures/relic-crew-rows.json").read_text(encoding="utf-8"))


G = C.BIT["G"]


def _ask(monkeypatch, key, change=None):
    """The decision at a row, and every position its win search was given with the turn's plays open."""
    got, init = [], C.Chain.__init__

    def seen(self, pos, *a, **k):
        init(self, pos, *a, **k)
        if pos.main:
            got.append(pos)
    monkeypatch.setattr(C.Chain, "__init__", seen)
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    d = _decide(_agent(row), row)
    monkeypatch.undo()
    return d, got


def _without_kinnan(row):
    me = _me(row)
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Kinnan, Bonder Prodigy"]


def _amounts(board):
    return {s.amount for s in board.ones if s.entry == "crew"}, \
        {s.amount for s in board.ones + [t.src for t in board.tappers] if s.name == "Relic of Legends" and s.entry != "crew"}


def test_a_legend_tapped_for_relic_makes_one_mana_and_relics_own_tap_two(monkeypatch):
    board = L.Board(_ask(monkeypatch, "109")[1][-1])
    assert board.bonus and _amounts(board) == ({1}, {2})
    board = L.Board(_ask(monkeypatch, "109", _without_kinnan)[1][-1])
    assert not board.bonus and _amounts(board) == ({1}, {1})


def test_two_twiddlers_that_untap_the_relics_legend_net_one_mana_a_turn(monkeypatch):
    board = L.Board(_ask(monkeypatch, "109")[1][-1])
    board.tappers, board.twiddlers = [], ["a", "b"]
    assert [(e[0], e[1]) for e in board._engines() if e[1] == "twiddle"] == [(1, "twiddle")]


def test_the_win_of_round_three_is_promised_only_where_the_mana_is_there(monkeypatch):
    d, _ = _ask(monkeypatch, "80")
    assert (d.rationale or "").startswith("[win] committed")
    assert "crew Relic of Legends for R" in d.rationale and "float Relic of Legends for GG" in d.rationale
    # after the plays of the false count the same turn is one mana short
    d, _ = _ask(monkeypatch, "109")
    assert "[win]" not in (d.rationale or "")


def _pay(single, pool, limited=()):
    st = C.State.__new__(C.State)
    st.info = NS(limited=limited)
    st.tapped, st.sick, st.life, st.pool = frozenset(s.gid for s in limited), frozenset(), 40, list(pool)
    assert C.Payer(st, (), None).pay((G,), 0, [single], [])
    return st.pool


def test_what_kinnan_added_keeps_its_colours_when_a_tapped_legend_pays():
    echo = C.ANY | C.ECHO
    shang = C.Src("shang", (C.ANY | C.RES, echo | C.RES, echo), creature=True)
    legend, relic = C.Src("legend", (C.ANY,)), C.Src("relic", (C.ANY, echo))
    assert _pay(legend, [echo]) == [echo]                   # no mana was added to the legend's
    assert _pay(relic, []) == [G]                           # Relic's own twin is what its tap made
    assert _pay(relic, [echo], (shang,)) == [echo, G] or _pay(relic, [echo], (shang,)) == [G, echo]


def test_a_line_that_cannot_be_paid_does_not_use_up_the_proofs(monkeypatch):
    pos = _ask(monkeypatch, "80")[1][-1]
    monkeypatch.setattr(C, "MAX_PROOFS", 1)
    first = C.Chain(pos)
    assert first.run(C.MAX_STATES) is not None              # the first line to reach an engine wins
    chain, refused = C.Chain(pos), []
    write = chain.write

    def short(line):
        out = write(line)
        if refused and line != refused[0]:
            return out
        refused[:], chain.wrote = [line], len(line) - 1     # its last play is one mana short
        return None
    chain.write = short
    got = chain.run(C.MAX_STATES)
    assert got is not None and got[1] != refused[0]
    # a line that can be paid and does not kill is a proof used
    chain = C.Chain(pos)
    chain.prove = lambda line: None
    assert chain.run(C.MAX_STATES) is None and chain.proofs == 1
