"""The seat two pilots share (commander_lab/players/relay.py)."""
from types import SimpleNamespace

from commander_lab.decisions import Decision, DecisionRequest, LegalSpec
from commander_lab.players.base import Player, SeatInfo
from commander_lab.players.relay import RelayPlayer


class Told(Player):
    def __init__(self, name, strict):
        self.name, self.strict_link, self.log = name, strict, []

    def on_prompt(self, req):
        self.log.append(("seen", req.seq))

    def decide(self, req):
        self.log.append(("asked", req.seq))
        return Decision(params={"choice": "no"}, source=self.name)

    def on_rejected(self, req, decision, reason):
        self.log.append(("refused", req.seq))


def ask(seq, turn, active):
    return DecisionRequest("g", 0, "me", seq, "GAME_SELECT", "", "", turn, "MAIN", active, {}, LegalSpec("boolean"))


def seat(at=3):
    a, b = Told("a", False), Told("b", True)
    r = RelayPlayer(a, b, at)
    r.on_game_start(SeatInfo("g", 0, "me", "", []))
    return a, b, r


def test_the_second_takes_over_as_our_own_turn_begins_and_not_before():
    a, b, r = seat()
    who = []
    for seq, (turn, active) in enumerate([(0, ""), (1, "me"), (1, "me"), (2, "o"), (5, "me"), (6, "o"), (9, "me"), (10, "o"), (13, "me")]):
        req = ask(seq, turn, active)
        r.on_prompt(req)
        who.append((r.decide(req).source, r.strict_now))
    assert who == [("a", False)] * 6 + [("b", True)] * 3
    assert [x for x in b.log if x[0] == "seen"] == [("seen", i) for i in range(9)]            # it watched all, and once each
    assert [x for x in b.log if x[0] == "asked"] == [("asked", i) for i in (6, 7, 8)]
    assert max(i for _, i in a.log) == 5                                                      # the first is told nothing any more
    assert r.taken == {"own_turn": 3, "turn": 9, "seq": 6}


def test_a_refusal_goes_to_the_one_that_plays():
    a, b, r = seat(1)
    req = ask(0, 1, "me")
    r.on_prompt(req)
    r.on_rejected(req, r.decide(req), "no")
    assert ("refused", 0) in b.log and not a.log


def test_the_seat_sends_as_the_one_that_plays_does():
    from commander_lab.seat import SeatController
    a, b, r = seat(2)
    s = SimpleNamespace(strict_link=True, player=r)
    r.on_prompt(ask(0, 1, "me"))
    assert not SeatController._strict(s)
    r.on_prompt(ask(1, 5, "me"))
    assert SeatController._strict(s)
    assert SeatController._strict(SimpleNamespace(strict_link=True, player=b)) and not SeatController._strict(SimpleNamespace(strict_link=False, player=b))
