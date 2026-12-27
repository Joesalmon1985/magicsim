"""The blink engine of the committed win (``csi/win_loops.py``): Emiel with Derevi or haste, a permanent that taps for several
mana, and Mount Doom or Gleaming Splendor. Positions come from the scenario files; nothing here starts XMage."""
from __future__ import annotations

import json
import tomllib
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_win_exec as T
from commander_lab import decisions
from commander_lab.agents.csi import coordinator
from commander_lab.agents.csi import modules as M
from commander_lab.agents.csi import win_loops as L
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.view import PlayerView
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
SISAY = "Sisay, Weatherlight Captain"
DECK = T.deck("sisay")
SEATS = ("BlueFarm", "Kinnan", "RogThras")
FIXTURES = sorted(T.BOARDS.glob("s[pn]*.toml"))
WINS = [p for p in FIXTURES if p.stem.startswith("sp")] + sorted((ROOT / "scenarios" / "sisay-win").glob("*.toml")) \
    + [p for p in sorted((ROOT / "scenarios" / "sisay").glob("*.toml")) if p.stem not in ("search-cauldron-pay", "endless-mana-search")]
NOT = [p for p in FIXTURES if p.stem.startswith("sn")]


def position(path: Path, **change) -> W.Pos:
    t = tomllib.loads(path.read_text(encoding="utf-8"))["position"]
    k = dict(t["Sisay"], **change)
    bf = k.get("battlefield", [])
    p = W.Pos()
    p.cat, p.name, p.goldfish, p.life, p.land_drop, p.loops = T.CAT, "Sisay", True, k.get("life", 40), True, True
    p.bf, p.hand, p.gy = T.perms(bf, "Sisay", k.get("tapped", []), 1), tuple(k.get("hand", [])), frozenset(k.get("graveyard", []))
    seen = set(bf) | set(p.hand) | p.gy | set(k.get("exile", []))
    p.lib = frozenset(d for d in DECK if d not in seen and d != SISAY)
    if SISAY not in bf:
        p.command, p.casts_now = {SISAY: T.CAT.get(SISAY)["mana_cost"]}, 0         # our turn begins: the second spell is still to come (Lotho)
    p.lib_size, p.ids = len(p.lib), {n: f"h{i}" for i, n in enumerate(p.hand)}
    p.opps = tuple(PlayerView(name=o, life=t.get(o, {}).get("life", 40), is_you=False, is_active=False, hand_size=7, library_size=92,
                              commanders=[], graveyard=[{"name": n} for n in t.get(o, {}).get("graveyard", [])],
                              battlefield=T.perms(t.get(o, {}).get("battlefield", []), o, t.get(o, {}).get("tapped", []),
                                                  1000 * (i + 1))) for i, o in enumerate(SEATS))
    p.graves = tuple(c["name"] for o in p.opps for c in o.graveyard) + tuple(p.gy)
    colours = {c for q in p.bf if L._legend(q.card) and q.name != SISAY for c in M.card_colours(q.card)}
    p.bf = [replace(q, summoning_sick=False, **({"power": 2 + len(colours), "toughness": 2 + len(colours)} if q.name == SISAY else {}))
            for q in p.bf]
    p.hate = W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=p.bf), opponents=p.opps))
    return p


@pytest.mark.parametrize("path", WINS, ids=lambda p: p.stem)
def test_the_win_is_found_and_deals_enough(path):
    pos = position(path)
    route = W.prove(pos)
    assert route is not None and route.x >= max(o.life for o in pos.opps if o.name not in pos.shield)
    # a plan that first takes a lock away carries no such lines: the seat proves the win again when the lock has gone
    unlocks = route.steps[0].act is None
    assert (not route.sigs if unlocks else len(route.sigs) == len(route.steps)) and route.steps[-1].act.kind == "outlet"
    assert unlocks == (path.stem == "totem-abrupt-decay")
    # a pool is never spent below nothing, and every activation of the damage outlet is one the plan counted
    assert all(n > 0 for pool, _ in route.sigs for _, n in pool)
    assert sum(s.act is not None and s.act.kind == "outlet" for s in route.steps) >= route.x


@pytest.mark.parametrize("path", NOT, ids=lambda p: p.stem)
def test_no_win_is_claimed_where_there_is_none(path):
    assert W.prove(position(path)) is None


def test_the_deck_is_known_by_its_cards():
    assert L.deck_can(DECK, T.CAT) and W.deck_can(DECK, T.CAT)
    for other in ("kinnan", "bluefarm", "rogthras"):
        assert not L.deck_can(T.deck(other), T.CAT)
    assert not L.deck_can([d for d in DECK if d not in ("Mount Doom", "Gleaming Splendor")], T.CAT)


def test_the_kill_follows_the_life_totals():
    path = ROOT / "scenarios" / "sisay" / "selvala-l1.toml"
    few, many = position(path), position(path)
    few.opps = tuple(replace(o, life=3) for o in few.opps)
    many.opps = tuple(replace(o, life=120) for o in many.opps)
    a, b = W.prove(few), W.prove(many)
    assert (a.x, b.x) == (3, 120) and len(a.steps) < len(b.steps)


def test_a_protected_opponent_ends_the_damage_line():
    pos = position(ROOT / "scenarios" / "sisay" / "selvala-l1.toml")
    pos.shield = ("Kinnan",)
    route = W.prove(pos)
    assert route is None or "Mount Doom" not in {s.act.name for s in route.steps if s.act.kind == "outlet"}


def test_abilities_alone_win_outside_the_main_phase():
    # everything on the board: no spell or land is needed, so the kill also works in our draw step or on another player's turn
    pos = position(ROOT / "scenarios" / "sisay" / "selvala-l1.toml")
    pos.main, pos.land_drop = False, False
    assert W.prove(pos) is not None
    # the engine's half still in hand: a creature spell waits for the main phase
    pos = position(ROOT / "scenarios" / "sisay-win" / "sw05-emiel-in-hand.toml")
    pos.main, pos.land_drop = False, False
    route = W.prove(pos)
    assert route is None or not any(s.act.kind in ("cast", "land") for s in route.steps)


def test_the_pool_is_kept_in_the_order_it_was_made():
    first = L.track(None, Counter(G=1))
    then = L.track(first, Counter(G=1, B=3))
    assert then == [Counter(G=1), Counter(B=3)]
    assert L.track(then, Counter(B=2)) == [Counter(B=2)]


def test_a_plan_is_followed_only_while_the_board_agrees():
    route = W.prove(position(ROOT / "scenarios" / "sisay" / "selvala-l1.toml"))
    pool, tapped = route.sigs[1]
    view = SimpleNamespace(me=SimpleNamespace(battlefield=[SimpleNamespace(id=i, tapped=True) for i in tapped]))
    assert coordinator._as_planned(view, dict(pool), route)
    assert not coordinator._as_planned(view, dict(pool, G=dict(pool).get("G", 0) + 1), route)
    assert not coordinator._as_planned(SimpleNamespace(me=SimpleNamespace(battlefield=[])), dict(pool), route) or not tapped


def test_a_mana_source_may_be_named_at_priority_only():
    ask = decisions.LegalSpec(decisions.SELECT, [{"id": "p1"}], can_cancel=True)
    assert decisions.validate({"choice": "p9"}, ask) and decisions.validate({"choice": "mana:p9"}, ask) is None
    assert decisions.validate({"choice": "mana:p9"}, decisions.LegalSpec(decisions.INDEX, [{"id": "p1"}], required=True))


# ---- recorded decisions: the executor holds every kill the older converter plans ------------------------------------

ROWS = {f"{f.stem}:{k}": r for f in sorted((ROOT / "tests" / "fixtures").glob("sisay-*.json"))
        for k, r in json.loads(f.read_text(encoding="utf-8")).items()
        if isinstance(r, dict) and r.get("decision_type") == "GAME_SELECT" and not (r.get("observation") or {}).get("stack")
        and r.get("step") == "PRECOMBAT_MAIN" and r.get("active_player") == r.get("player")}


def _ask(row: dict, executor: int):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs" / "agents" / "csi-001-basic-goldfish.toml"))
    a.config.params["csi_win_exec"] = executor
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=decklist))
    req = _replay(row)
    req.player_name = row["player"]
    return a.decide(req).rationale


@pytest.mark.parametrize("key", sorted(ROWS))
def test_a_kill_the_converter_plans_is_the_executors(key):
    old, new = _ask(ROWS[key], 0), _ask(ROWS[key], 1)
    if "kills every opponent" in old:
        assert "[win] committed" in new, (old, new)


# ---- before the main phase, and with nothing listed ------------------------------------------------------------------

def _row(match) -> dict:
    return next(r for k, r in sorted(ROWS.items()) if match(k, r))


def _player(row: dict):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs" / "agents" / "csi-001-basic-goldfish.toml"))
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=decklist))
    return a


def test_in_the_draw_step_a_win_is_played_or_kept():
    """Every recorded main-phase kill, asked in the draw step instead: the pilot starts it there, or passes to keep it. It
    casts nothing else (HG3 game 1, turn 9: Chord of Calling was cast in the draw step of a won position)."""
    n = 0
    for key, row in sorted(ROWS.items()):
        if "[win] committed" not in _ask(row, 1):
            continue
        n += 1
        why = _ask(dict(row, step="DRAW"), 1)
        assert "[win] committed" in why or "a win is on the board" in why, (key, why)
    assert n >= 5


def test_priority_with_nothing_listed_is_asked_when_the_outlet_is_in_play():
    row = _row(lambda k, r: any(c.get("name") == "Mount Doom" for p in r["observation"]["board"] if p.get("is_you")
                                for c in p["battlefield"]))
    empty = dict(row, legal={"response_type": "boolean"})
    a = _player(row)
    req = _replay(empty)
    req.player_name = row["player"]
    assert a.wants_empty(req)
    assert a.decide(req).params["choice"] == "no" or a.decide(req).params["choice"].startswith("mana:")
    for p in empty["observation"]["board"]:
        p["battlefield"] = [c for c in p["battlefield"] if c.get("name") not in ("Mount Doom", "Gleaming Splendor", "Kinnan, Bonder Prodigy")]
    assert not _player(row).wants_empty(req)


def test_the_splendor_engine_is_put_together_from_hand():
    """tr-r09si1 fresh-03 round 5: Splendor in play, Smothering Tithe and Green Sun's Zenith (for Kinnan) in hand, every
    opponent tapped out. The search knew the engine once it was in play, not how to assemble it."""
    why = _ask(ROWS["sisay-splendor-engine:si1-133"], 1)
    assert "[win] committed" in why and "two draws" in why, why


def test_a_split_inside_a_payment_makes_the_colour_the_cost_lacks():
    """The same turn, rows 147 and 148: Mystic Remora's {U}, Selvala tapped for four, all made green, the cast undone."""
    rows = json.loads((ROOT / "tests" / "fixtures" / "sisay-splendor-engine.json").read_text(encoding="utf-8"))
    a = _player(rows["si1-147"])
    a.config.params["csi_win_exec"] = 0
    for k in ("si1-147", "si1-148"):
        req = _replay(rows[k])
        req.player_name = rows[k]["player"]
        d = a.decide(req)
    assert d.params["amounts"][1] >= 1 and sum(d.params["amounts"]) == 4, d.rationale


def test_a_source_of_one_colour_at_a_time_makes_the_colour_that_is_missing():
    """tr-r09si2 seen-03 row 87: Gaea's Cradle nets green only, Sisay taps through Enduring Vitality for two of one colour
    (Kinnan). The colours for the search and the outlet are made one after another; before, green was picked on a tie."""
    why = _ask(ROWS["sisay-cradle-vitality:si2-087"], 1)
    assert "[win] committed" in why and "(33 times " in why, why


def test_colours_that_would_cost_the_last_life_come_from_a_legend_instead():
    """tr-r15b ia-fresh-02 rows 157 and 223: Gaea's Cradle, Emiel and Derevi made green without end, and the {B}{R} of every
    activation was to come from Starting Town, a life each: "does not kill"."""
    path = ROOT / "scenarios" / "sisay-win" / "sw17-cradle-and-a-painful-town.toml"
    route = W.prove(position(path))
    acts = [s.act for s in route.steps]
    assert {"Samut, Hazoret's Champion", "Selvala, Heart of the Wilds"} <= {a.name for a in acts} | {a.picks[0] for a in acts if a.picks}
    assert sum(a.kind == "tap" and a.name == "Starting Town" for a in acts) < 10
    # at instant speed Samut cannot be cast: the search finds haste too
    pos = position(path)
    pos.main = pos.land_drop = False
    assert W.prove(pos) is not None
    # near misses: no legend that taps for every colour is left, or no source of red at all to begin with
    pos = position(path)
    pos.lib -= {n for n in pos.lib if "several" in L.roles(pos.card(n))}
    assert W.prove(pos) is None
    pos = position(path)
    pos.bf = [p for p in pos.bf if p.name != "Starting Town"]
    assert W.prove(pos) is None
    # a life each is no trouble when the opponents have few: nothing more is looked for
    pos = position(path)
    pos.opps = tuple(replace(o, life=5) for o in pos.opps)
    assert not any(s.act.picks[:1] == ("Selvala, Heart of the Wilds",) for s in W.prove(pos).steps)
