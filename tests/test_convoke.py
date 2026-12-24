"""Creatures tapped to pay for a convoke spell (csi/convoke.py, engine patch 0023). The position is tr-r16-ia-seen-03, seat 0, row 1888:
RogThras, 52 untapped creatures, every land tapped, casts Chord of Calling on Sisay's turn, and the engine undoes it."""
import copy
import importlib.util
import json

import pytest

from commander_lab.agents.csi import convoke, resources, rogthras
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.bridge import BridgeClient, BridgeError
from commander_lab.decisions import LegalSpec
from commander_lab.players.base import SeatInfo
from commander_lab.seat import SeatController
from tests.test_competitive import deck_lines
from tests.test_pact_debt import ROOT, _ctx, _me, _request

ROW = json.loads((ROOT / "tests/fixtures/convoke.json").read_text(encoding="utf-8"))["chord"]
CHORD, COST = "Chord of Calling", "{X}{G}{G}{G}"
FOREST = {"id": "p990", "name": "Forest", "tapped": False, "types": ["Land"], "subtypes": ["Forest"], "rules": ["{T}: Add {G}."]}


def _pilot(on=True):
    cmd, cards = deck_lines("rogthras")
    p = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="RogThras", commander=" + ".join(cmd), decklist=cards))
    p.on_engine(convoke=on)
    return p


@pytest.fixture
def row(monkeypatch):
    if importlib.util.find_spec("commander_lab.agents.csi.unpayable"):             # its count of what pays is not what is tested here
        monkeypatch.setattr("commander_lab.agents.csi.unpayable.reason", lambda *a, **k: "")
    return copy.deepcopy(ROW)


def _only(row, *creatures, lands=()):
    """The table with these creatures and lands of ours and nothing else."""
    for b in row["observation"]["board"]:
        b["battlefield"] = []
    _me(row)["battlefield"] = [dict(id=f"c{i}", tapped=False, summoning_sick=True, power="1", toughness="1", **c) for i, c in enumerate(creatures)] + list(lands)
    return row


SQUIRREL, BLUE = dict(name="Squirrel Token", token=True), dict(name="Faerie Mastermind")


def _split(row, x, on=True):
    ctx = _ctx(_pilot(on), row)
    card = ctx.catalogue.get(CHORD)
    srcs = resources.read(ctx)
    got = convoke.split(ctx, card, COST, x, lambda c: resources.pay(c, srcs) if c.total else resources.Payment([], [], [], set(), resources.Counter()))
    return got and got[0].entries + got[1]


def test_the_spell_goes_out_paid_by_creatures_and_its_x_is_that_of_the_payment(row):
    p = _pilot()
    d = p.decide(_request(row))
    plan = d.params["mana_plan"].split(",")
    assert d.params["choice"] == ROW["decision"]["choice"] and len(plan) == 5
    assert [e.count(":") for e in plan] == [2, 2, 2, 1, 1] and all(e.endswith(":G") for e in plan[:3])             # the coloured ones first
    ids = {e.split(":")[1] for e in plan}
    up = {str(q["id"]): q["name"] for q in _me(row)["battlefield"] if not q.get("tapped")}
    assert len(ids) == 5 and {up[i] for i in ids} <= {"Squirrel Token", "Insect Token"}
    ask = _request(row)
    ask.action_type, ask.message, ask.legal = "GAME_GET_AMOUNT", f"Announce the value for {{X}} (source: {CHORD})", LegalSpec(response_type="amount", min=0, max=60)
    assert p.decide(ask).params == {"amount": 2}


def test_an_engine_without_the_patch_gets_no_such_plan(row):
    d = _pilot(False).decide(_request(row))
    assert not convoke.named(d.params.get("mana_plan"))
    ctx = _ctx(_pilot(False), row)
    card = ctx.catalogue.get(CHORD)
    assert convoke.sources(ctx, card, COST, 2) == [] and convoke.cast_plan(ctx, {"choice": ROW["decision"]["choice"]}) is None
    assert rogthras.read_board(ctx, 0).convoke is None and _split(row, 2, on=False) is None


def test_mana_first_and_the_fewest_creatures(row):
    _only(row, SQUIRREL, SQUIRREL, SQUIRREL, SQUIRREL, lands=[FOREST, dict(FOREST, id="p991")])
    assert _split(row, 0) == ["p990", "p991", "convoke:c0:G"]
    assert _split(row, 2) == ["p990", "p991", "convoke:c0:G", "convoke:c1", "convoke:c2"]
    assert _split(row, 4) is None                                                                  # seven mana, six sources


def test_a_creature_pays_its_own_colour_or_generic(row):
    assert _split(_only(row, BLUE, BLUE, BLUE, SQUIRREL), 1) is None                                # one green creature for {G}{G}{G}
    assert _split(_only(row, BLUE, SQUIRREL, SQUIRREL, SQUIRREL), 1)[-1] == "convoke:c0"
    ctx = _ctx(_pilot(), _only(row, BLUE, SQUIRREL, dict(name="Rograkh, Son of Rohgahh"), dict(name="Unheard Token", token=True)))
    assert [sorted(convoke.colours(ctx, q)) for q in ctx.view.me.battlefield] == [["U"], ["G"], ["R"], []]


def test_a_creature_that_makes_the_mana_is_tapped_for_it(row):
    elf = dict(FOREST, id="c9", name="Birds of Paradise", types=["Creature"], subtypes=["Bird"], power="0", toughness="1", summoning_sick=False,
               rules=["Flying", "{T}: Add one mana of any color."])
    got = _split(_only(row, SQUIRREL, SQUIRREL, lands=[elf]), 0)
    assert sorted(e.split(":")[0] for e in got) == ["c9", "convoke", "convoke"] and not any("c9" in e for e in got if convoke.named(e))


def test_blockers_and_a_lethal_attack_stay_untapped(row):
    _only(row, *[SQUIRREL] * 5)
    sisay = next(b for b in row["observation"]["board"] if b["name"] == "Sisay")
    sisay["battlefield"] = [dict(id=f"s{i}", name="Bear Token", token=True, tapped=False, power="3", toughness="3") for i in range(3)]
    _me(row)["life"] = 4
    assert _split(row, 0) == ["convoke:c0:G", "convoke:c1:G", "convoke:c2:G"]                       # two blockers left, three damage
    assert _split(row, 1) is None                                                                  # one would let six through
    _me(row)["life"] = 40
    assert len(_split(row, 2)) == 5
    sisay.update(battlefield=[], life=5)                                                            # five ready attackers: lethal in our own turn
    row["active_player"] = "RogThras"
    for b in row["observation"]["board"]:
        b["is_active"] = b["name"] == "RogThras"
    for q in _me(row)["battlefield"]:
        q["summoning_sick"] = False
    assert _split(row, 0) is None
    row["step"] = "POSTCOMBAT_MAIN"
    assert len(_split(row, 0)) == 3


def test_the_planners_x_counts_them(row):
    ctx = _ctx(_pilot(), _only(row, *[SQUIRREL] * 6))
    x, p = rogthras.safe_x(rogthras.read_board(ctx, 0), CHORD)
    assert x == 3 and p.plan.count("convoke:") == 6 and len(p.used) == 6
    ctx.memory.__dict__[convoke.KEY] = False
    assert rogthras.safe_x(rogthras.read_board(ctx, 0), CHORD) is None


def test_what_the_table_adds_to_the_cost_is_paid_as_well(row):
    """Damping Sphere after one spell of ours this turn: one creature more; one cast the engine undid does not count."""
    sisay = next(b for b in row["observation"]["board"] if b["name"] == "Sisay")
    sisay["battlefield"].append(dict(id="s99", name="Damping Sphere", tapped=False, types=["Artifact"], rules=[
        "Each spell a player casts costs {1} more to cast for each other spell that player has cast this turn."]))
    def plan(casts, undone=0):
        p = _pilot()
        p.memory.__dict__["csi_casts"] = (row["turn"], casts)
        if undone:
            p.memory.__dict__["csi_rolled_back"] = {CHORD: {"turn": row["turn"], "n": undone, "at": {}}}
        return p.decide(_request(row)).params["mana_plan"].count("convoke:")
    assert plan(0) == 5 and plan(1) == 6 and plan(1, undone=1) == 5


def test_a_spell_without_convoke_is_no_business_of_theirs(row):
    ctx = _ctx(_pilot(), row)
    gsz = ctx.catalogue.get("Green Sun's Zenith")
    assert not convoke.has(gsz) and convoke.has(ctx.catalogue.get(CHORD))
    assert convoke.split(ctx, gsz, "{X}{G}", 1, lambda c: None) is None and convoke.sources(ctx, gsz, "{X}{G}", 1) == []


@pytest.mark.parametrize("schema, told", [("[\"p1\",\"convoke:p7\"]", True), ("[\"p1\"]", False)])
def test_the_seat_asks_the_bridge_once_and_tells_the_pilot(schema, told, monkeypatch):
    bridge = BridgeClient.__new__(BridgeClient)
    bridge._tools, asked = None, []
    monkeypatch.setattr(BridgeClient, "_rpc", lambda self, *a, **k: asked.append(a) or {"tools": [
        {"name": "choose_action", "inputSchema": {"properties": {"mana_plan": {"description": schema}}}}, {"name": "skip"}]})
    seat = SeatController.__new__(SeatController)
    seat.bridge, seat.player = bridge, _pilot(not told)
    seat._tell_abilities()
    assert seat.player.memory.__dict__[convoke.KEY] is told
    assert bridge.offers("skip") and not bridge.names("nothing", "convoke:") and len(asked) == 1


def test_a_bridge_that_does_not_answer_leaves_it_off():
    class Deaf:
        def names(self, *a):
            raise BridgeError("tools/list: gone")
    seat = SeatController.__new__(SeatController)
    seat.bridge, seat.player, events = Deaf(), _pilot(False), []
    seat.rec, seat.info = type("R", (), {"event": lambda self, *a, **k: events.append(a)})(), type("I", (), {"seat": 0})()
    seat._tell_abilities()
    assert seat.player.memory.__dict__[convoke.KEY] is False and events
