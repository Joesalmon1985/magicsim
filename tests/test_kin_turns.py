"""Round 15's failed game and the audit's rows: a loop that turns without coming nearer its end is left, a colour asked for over an
opponent's ability is the plan's, a loop that waits for a spell draws before it digs, and mana a filter costs is not counted twice.
Each recorded prompt is replayed."""
from __future__ import annotations

import copy
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-turns.json").read_text(encoding="utf-8"))
HORROR, THRASIOS, VAULT, RING = "Hullbreaker Horror", "Thrasios, Triton Hero", "Mana Vault", "Sol Ring"


def replayed(rows: list) -> list:
    """[(what was chosen by name, the decision)] for the prompts, one pilot for all of them."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    out = []
    for r in rows:
        q = _replay(r)
        q.player_name = "Kinnan"
        d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        out.append((names.get(str(d.params.get("choice")), d.params.get("choice")), d))
    return out


# ---- the colour of our own mana, over an opponent's ability ------------------------------------------------------------

def test_the_plans_colour_is_named_while_an_opponents_ability_waits_under_it():
    (_c, first), _t, (choice, d) = replayed(ROWS["over-theirs"])
    assert "committed: " in first.rationale and choice == "0" and "colour blue" in d.rationale     # the hand asked for green


def tap_act(colour="U"):
    return E.Act({}, "engine", W.Step("loop", "Mox Amber", act=SimpleNamespace(kind="tap", colour=colour)))


def asked(message, choices=("Blue", "Green")):
    return SimpleNamespace(req=SimpleNamespace(message=message), choices=[{"index": i, "description": c} for i, c in enumerate(choices)])


def test_only_a_colour_of_mana_is_the_plans():
    assert E.mana_colour(asked("Pick a mana color"), tap_act(), [])[0]["choice"] == "0"
    assert E.mana_colour(asked("Pick a mana color"), tap_act("G"), [])[0]["choice"] == "1"
    assert E.mana_colour(asked("Select a color of mana to add 1 of it"), E.Act({}, "cast"), ["G"])[0]["choice"] == "1"
    assert E.mana_colour(asked("Choose a color"), tap_act(), []) is None                        # an effect's own question
    assert E.mana_colour(asked("Pick a mana color", ("Red", "Green")), tap_act(), []) is None     # what we want is not offered
    assert E.mana_colour(asked("Pick a mana color"), E.Act({}, "cast"), []) is None                # the plan names none
    assert E.mana_colour(asked("Pick a mana color"), None, []) is None


# ---- a loop that waits for a spell --------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["one-draw", "many-draws"])
def test_a_draw_comes_before_a_dig_when_any_spell_starts_the_loop(key):
    (_c, d), = replayed(ROWS[key])
    assert "draw Thrasios, Triton Hero" in d.rationale and "dig Kinnan" not in d.rationale


def waiting(hand=(), bf=(), lib=("Arcane Signet", "Forest", "Island", "Lotus Petal")):
    return board([KINNAN, THRASIOS, HORROR, VAULT, RING, "Forest", "Breeding Pool", *bf], hand, lib=lib)


def test_what_starts_a_waiting_loop():
    p = waiting()
    assert W.waits_for_a_spell(p) and W.starts_loop(p, "Lotus Petal") and W.starts_loop(p, "Elvish Mystic")
    for n in ("Forest", "Force of Will", "Swan Song", "Finale of Devastation"):     # no spell, or one that asks for more than mana
        assert not W.starts_loop(p, n)
    assert not W.waits_for_a_spell(waiting(hand=("Lotus Petal",)))                    # it is here
    assert not W.waits_for_a_spell(board([KINNAN, THRASIOS, HORROR, VAULT], ()))   # one rock is no loop
    assert not W.waits_for_a_spell(board([KINNAN, THRASIOS, VAULT, RING], ())) # nothing returns them


def test_without_a_waiting_loop_a_draw_is_worth_what_it_was():
    p = board([KINNAN, THRASIOS, VAULT, RING, "Forest", "Breeding Pool"], (), lib=("Lotus Petal", "Forest"))
    got = [q.looked for st, q in K._look_moves(p) if st.kind == "draw"]
    assert got and all(v == pytest.approx(K.DRAW) for v in got)
    p.starts = 0.5
    more = [q.looked for st, q in K._look_moves(p) if st.kind == "draw"]
    assert all(v == pytest.approx(K.DRAW + K.OUTS / 2) for v in more)
    assert all(getattr(q, "miss", 1.0) == 1.0 for st, q in K._look_moves(p) if st.kind == "dig")


def test_a_scry_buries_what_does_not_start_the_loop():
    act = E.Act({}, "draw", W.Step("draw", THRASIOS))
    ctx = SimpleNamespace(req=SimpleNamespace(message="Select up to one card to PUT on the BOTTOM of your library", legal=None), kind="target")
    for name, p, kept in (("Forest", waiting(), False), ("Lotus Petal", waiting(), True), ("Forest", waiting(hand=("Lotus Petal",)), True)):
        ctx.choices = [{"id": "p1", "name": name}]
        got, _why = E.answer(ctx, act, p, [])
        assert (got["choice"] == "no") == kept, name


def test_a_tutor_cast_for_its_cast_finds_nothing():
    _first, (choice, d) = replayed(ROWS["finds-nothing"])
    assert choice == "no" and "only starts the loop" in d.rationale


# ---- Treasure Vault as the one artifact -----------------------------------------------------------------------------------

def test_the_only_artifact_is_given_up_for_the_engine():
    (name, d), = replayed(ROWS["vault"])
    assert name == "Reshape" and "X=3 -> Basalt Monolith" in d.rationale


def test_treasure_vault_goes_last():
    p = board([KINNAN, "Treasure Vault", "Arcane Signet", "Forest"], ("Reshape",))
    ids = {str(b.id): b.name for b in p.bf}
    assert [ids[i] for i in W._sacrifices(p, "artifact")] == ["Arcane Signet"]
    p = board([KINNAN, "Treasure Vault", "Forest"], ("Reshape",))
    ids = {str(b.id): b.name for b in p.bf}
    assert [ids[i] for i in W._sacrifices(p, "artifact")] == ["Treasure Vault"]
    p = board([KINNAN, BASALT, "Forest"], ("Reshape",))
    assert not W._sacrifices(p, "artifact")                                         # the engine itself never


# ---- mana that a filter costs ---------------------------------------------------------------------------------------------

def test_a_win_is_not_promised_on_mana_counted_twice():
    """Simic Signet's own {1} was left out of what floats after Dramatic Reversal: the win was one mana short, and ended as a set-up."""
    (_n, d), = replayed(ROWS["signet"])
    assert "committed win" not in d.rationale


@pytest.mark.parametrize("keep", [[], ["{G}"], ["{G}{G}"], ["{U}"], ["{1}{G}"], ["{U}", "{G}"]])
def test_what_floats_is_what_was_made_less_the_cost(keep):
    g, u = frozenset("G"), frozenset("U")
    src = [R.Source("b", "Boseiju", "b", (g,), land=True), R.Source("o", "Otawara", "o", (u,), land=True),
           R.Source("s", "Signet", "s", (g, u), cost=R.Cost((), 1), extra=True, artifact=True)]
    p = R.pay("{1}{U}", src, keep=keep)
    if p is not None:
        assert sum(p.left.values()) == sum(s.amount - s.cost.total for s, _c in p.taps) - 2
        assert not any(s.cost.total for s, _c in p.taps) or p.order
    assert p is not None or keep == ["{1}{G}"] or len(keep) == 2
