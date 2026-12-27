"""How a seat goes about its win (csi/pace.py): fast, shielded, patient; each held to the same positions over several of our turns (data/training/forced-pace.toml)."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

from commander_lab.agents.csi import choice, pace
from commander_lab.agents.csi.interact import Interaction

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402

CASES = {c["id"]: c for c in F.load_pace()}


@pytest.mark.parametrize("name", CASES)
def test_case(name):
    got = F.run_pace(CASES[name])
    assert got["result"] == "pass", got["said"]


def test_every_deck_has_every_case():
    for x in ("bf", "kn", "si", "rt", "rs", "ha"):
        assert {n.split("-")[1] for n in CASES if n.startswith(x + "-")} >= {"p1", "p2", "p3", "p4", "p5", "p6", "p7"}


def _pilot(seat="BlueFarm"):
    return F._player({"seat": list(F.seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in F.seats(seat).items()]}, "ia")


def _ask(pilot, seat, position, others="up", turn=5, **more):
    r = F.row(F.stage(seat, position, {}, others), seat, turn=turn) | {"decision_id": f"pace:{turn}", "game_seq": turn} | more
    req = F.request_from_row(r)
    pilot.on_prompt(req)
    return pilot.decide(req)


ORACLE = CASES["bf-p1-fast"]["turns"][0]["position"]["BlueFarm"]


def test_baseline_asks_nothing(monkeypatch):
    monkeypatch.delenv(pace.FORCED, raising=False)
    monkeypatch.delenv(choice.VARIABLE, raising=False)
    p = _pilot()
    _ask(p, "BlueFarm", ORACLE)
    assert p.turn_plan is not None and pace.MEM not in p.memory.__dict__


def test_explore_draws_one_pace_a_game_from_its_seed(monkeypatch):
    monkeypatch.delenv(pace.FORCED, raising=False)
    monkeypatch.setenv(choice.VARIABLE, "explore")
    got = {}
    for seed in range(40):
        p = _pilot()
        p.memory.__dict__[choice.OWN] = choice.seed_of(seed)
        ctx = type("C", (), {"memory": p.memory, "view": type("V", (), {"turn": 1})(), "p": lambda self, k, d=0.0: 0.0})()
        first = pace.of(ctx)
        ctx.view.turn = 7
        assert pace.of(ctx) == first
        got[seed] = first
    assert set(got.values()) == set(pace.PACES)


def test_the_held_cards_are_not_discarded(monkeypatch):
    """A discard while the win is held: the pieces stay while there is another card."""
    monkeypatch.setenv(pace.FORCED, "patient")
    p = _pilot()
    mine = dict(ORACLE, hand=[*ORACLE["hand"], "Gemstone Caverns"])
    _ask(p, "BlueFarm", mine)
    hold = p.memory.__dict__[pace.MEM]["hold"]
    assert hold["cards"] >= {"Thassa's Oracle", "Demonic Consultation"}

    class Ctx:
        kind = "target"
        memory = p.memory
        req = type("R", (), {"message": "Select a card to discard"})()
        hand = [type("H", (), {"id": f"h{i}", "name": n})() for i, n in enumerate(mine["hand"])]
        view = type("V", (), {"turn": hold["at"][0], "active_player": hold["at"][1], "my_turn": True, "stack": [], "hand": hand,
                              "me": type("M", (), {"battlefield": []})()})()
        choices = [{"id": h.id, "name": h.name} for h in hand]
    assert sorted(r.action["choice"] for r in pace._spared(p, Ctx, hold)) == ["h0", "h1"]
    Ctx.choices = Ctx.choices[:2]
    assert pace._spared(p, Ctx, hold) == []             # only pieces left: one has to go
    # and it is kept until we can go again: through the others' turns, not into our next
    Ctx.view.my_turn, Ctx.view.active_player = False, "Kinnan"
    assert pace.still(Ctx) is hold and pace.held(Ctx) is None
    Ctx.view.my_turn, Ctx.view.turn = True, hold["at"][0] + 1
    assert pace.still(Ctx) is None


def test_a_channel_land_in_play_endangers_nothing():
    """Otawara takes a permanent from the hand, not from the battlefield (tr-v9 ia-fresh-07 Sisay, turn 4); what an opponent can use there does."""
    from types import SimpleNamespace as N
    channel = "Channel &mdash; {3}{U}, Discard this card: Return target artifact, creature, enchantment, or planeswalker to its owner's hand."
    mine = N(name="Marvin, Murderous Mimic", is_land=False, is_creature=True, card={"types": ["Artifact", "Creature"]})

    def danger(rule):
        theirs = N(name="Theirs", tapped=False, rules=[rule], card={})
        view = N(me=N(battlefield=[mine], graveyard=[]), hand=[], opponents=[N(alive=True, battlefield=[theirs])])
        return pace.danger(N(view=view), frozenset({mine.name}), {})
    assert danger(channel) == ""
    assert danger("{T}: Destroy target creature.") == "Theirs can take Marvin, Murderous Mimic"


def test_mana_that_floats_ends_no_wait_already_begun(monkeypatch):
    """Mana that floats when a win is found does not last; what is made while it is held pays for something else (tr-v9 ia-seen-08 Sisay, turn 6)."""
    monkeypatch.setenv(pace.FORCED, "patient")
    p = _pilot()
    monkeypatch.setattr(pace.resources, "floating", lambda ctx: Counter(G=2))
    _ask(p, "BlueFarm", ORACLE)
    assert p.memory.__dict__[pace.MEM]["go"][1] == "the mana that floats does not wait"
    p = _pilot()
    monkeypatch.setattr(pace.resources, "floating", lambda ctx: Counter())
    _ask(p, "BlueFarm", ORACLE)
    monkeypatch.setattr(pace.resources, "floating", lambda ctx: Counter(G=2))
    _ask(p, "BlueFarm", dict(ORACLE, battlefield=[*ORACLE["battlefield"], "Badlands"]), game_seq=6)
    assert p.memory.__dict__[pace.MEM]["go"] is None and p.memory.__dict__[pace.MEM]["hold"]


def test_no_part_hides_a_helper_of_another():
    """Interaction is made of many classes: a private name that two of them use answers the wrong caller. (What Safe, InVain and Ours wrap on purpose is public.)"""
    seen: dict[str, list[str]] = {}
    for k in Interaction.__mro__:
        for n in vars(k):
            if n.startswith("_") and not n.startswith("__"):
                seen.setdefault(n, []).append(k.__name__)
    assert not {n: v for n, v in seen.items() if len(v) > 1}
