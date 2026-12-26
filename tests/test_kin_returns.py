"""Round 14's reviews: a finisher that comes back, a loop that keeps what its next turn costs, creatures before the land that counts
them, a commander somebody else controls, and mana kept while a land's own trigger resolves. Each recorded prompt is replayed."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-returns.json").read_text(encoding="utf-8"))
THRASIOS, FINALE, ENDURANCE, STUDY = "Thrasios, Triton Hero", "Finale of Devastation", "Endurance", "Rhystic Study"


def replayed(key: str, cfg: str = "csi-001") -> list:
    """[(what was chosen by name, the decision)] for the recorded prompts, one pilot for all of them."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=ROWS[key][0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    out = []
    for r in ROWS[key]:
        q = _replay(r)
        q.player_name = "Kinnan"
        d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        out.append((names.get(str(d.params.get("choice")), d.params.get("choice")), d))
    return out


# ---- the finisher comes back ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["returns", "returns-2"])
def test_a_used_finisher_is_put_back_and_drawn_again(key):
    (name, d), = replayed(key, "csi-001-basic-goldfish")
    assert name == BASALT and "cast Finale of Devastation X=2" in d.rationale
    # by Endurance and a draw, or by Colossal Skyturtle's channel (played in the engine: tr-r21 ia-fresh-03, F-205)
    assert "cast Endurance -> Kinnan" in d.rationale or "transmute Colossal Skyturtle -> Finale of Devastation" in d.rationale
    assert "finish Finale of Devastation" in d.rationale


def test_what_gives_a_card_back_is_read_from_its_text():
    assert W.gives_back(CAT.get(ENDURANCE)) == "library"
    assert W.gives_back({"rules": ["When {this} enters, return target card from your graveyard to your hand."]}) == "hand"
    for text in ("When {this} enters, exile target player's graveyard.",
                 "When {this} enters, return target creature card from your graveyard to your hand.",
                 "When {this} dies, return target card from your graveyard to your hand.",
                 "When {this} enters, target opponent shuffles their graveyard into their library."):
        assert W.gives_back({"rules": [text]}) == ""


def rich(hand=(ENDURANCE,), bf=(), gy=(FINALE,), lib=("Island", "Lotus Petal"), pool=None):
    p = board([KINNAN, BASALT, THRASIOS, "Forest", "Breeding Pool", *bf], hand, gy=gy, lib=lib, pool=pool or {"G": 6, "U": 2, "C": 8})
    p.inf = True
    return p


def test_the_graveyard_goes_back_to_our_own_library():
    p = rich()
    (st, q), *_ = W._again(p)
    assert st.name == ENDURANCE and st.picks == ("Kinnan",)
    assert FINALE in q.lib and not q.gy and q.lib_size == p.lib_size + 1 and q.again


@pytest.mark.parametrize("change", [
    {"gy": ()},                                                 # nothing has been used
    {"gy": (), "lib": (FINALE, "Island")},                      # it is still to be drawn
    {"hand": (ENDURANCE, FINALE), "gy": ()},                    # it is in hand
    {"hand": ("Stonework Packbeast",)},                         # nothing gives it back
    {"gy": ("Fabricate", "Lotus Petal")},                       # what is in the graveyard ends nothing
])
def test_nothing_is_put_back_without_need(change):
    assert W._again(rich(**change)) == []


def test_only_our_own_graveyard_counts():
    p = rich(gy=())
    p.graves = (FINALE,)
    assert W._again(p) == []


def test_it_needs_its_green_and_something_that_draws():
    p = board([KINNAN, BASALT, THRASIOS, "Island"], [ENDURANCE], gy=[FINALE], lib=["Island"], pool={"C": 20})
    p.inf = True
    assert W._again(p) == []
    q = rich()
    q.bf = [x for x in q.bf if x.name not in (THRASIOS, KINNAN)]
    q._src = None
    assert W._again(q) == []


# ---- a loop keeps what its next turn costs -------------------------------------------------------------------------------

def test_a_draw_does_not_take_what_the_loop_casts_next():
    (name, d), = replayed("draw-or-cast")
    assert name == "Fellwar Stone" and d.params["mana_plan"] == "GREEN,GREEN"


def test_the_engine_untaps_before_a_spell_that_is_taxed_and_the_tax_leaves_the_untap():
    got = replayed("tax-asked")
    assert got[0][0] == BASALT                      # the untap, not Phyrexian Metamorph with nothing left over
    assert got[-1][0] == "no"                       # {1} for Rhystic Study would leave two of the untap's three


def test_the_tax_is_read_from_the_card():
    p = board([KINNAN, BASALT], ["Phyrexian Metamorph", "Sol Ring"], theirs=[STUDY], goldfish=False)
    assert W.cast_asks(p, "Sol Ring") == 1
    assert W.cast_asks(board([KINNAN, BASALT], ["Sol Ring"], goldfish=False), "Sol Ring") == 0
    p.hate.cast_asks = ((4, True),)                 # a tax on noncreature spells alone
    assert W.cast_asks(p, "Sol Ring") == 4 and W.cast_asks(p, KINNAN) == 0


@pytest.mark.parametrize("pool,tapped,goldfish,want", [
    (4, True, False, "yes"), (3, True, False, "no"), (1, False, False, "yes"), (0, False, False, "no"), (9, True, True, "no")])
def test_the_tax_is_paid_from_what_the_engine_does_not_need(pool, tapped, goldfish, want):
    p = board([KINNAN, BASALT, "Island"], [], tapped=[BASALT] if tapped else [], pool={"C": pool}, goldfish=goldfish, theirs=[STUDY])
    from commander_lab.agents.generalist.core import Memory
    asks = {"name": STUDY, "controller": "Sisay", "ability_text": "you may draw a card unless that player pays {1}."}
    ctx = SimpleNamespace(kind="ask", choices=[], memory=Memory(), p=lambda _k, d=0: d,
                          req=SimpleNamespace(message="Pay {1}?", observation={"board": [{"is_you": True, "mana_pool": {"C": pool}}]}),
                          view=SimpleNamespace(turn=1, my_turn=True, hand=[], stack=[asks], me=SimpleNamespace(name="Kinnan")))
    got = E.answer(ctx, E.Act({}, "", W.Step("cast", "Sol Ring")), p, [])
    assert got[0]["choice"] == want


def test_what_is_kept_has_a_colour_only_in_a_loop_of_rocks():
    p = board([KINNAN, BASALT], [], pool={"G": 4, "C": 0})
    p.rock = "bounce"
    assert E._pool_pay(p, 4, [], (), 2).need > 0                    # all four would go: the loop turns first
    assert E._pool_pay(p, 2, [], (), 2).need == 0
    p.rock = "x"
    assert E._pool_pay(p, 4, [], (), 2).need == 0                   # an untap of generic mana is counted in colourless as before


# ---- creatures before the land that counts them --------------------------------------------------------------------------

CRADLE, PROPHET = "Gaea's Cradle", "Prophet of Distortion"


def test_the_small_creature_comes_before_the_engine():
    name, d = replayed("bodies")[-1]
    assert name == PROPHET and d.params["mana_plan"] == "p18:1"             # its blue comes from Breeding Pool, and Cradle stays
    assert "cast Prophet of Distortion; cast Kinnan" in d.rationale and "finish" in d.rationale


def early(bf, hand):
    p = board(bf, hand)
    return {s.name for s, _q in W._moves_finite(p)}


def test_a_creature_is_early_only_for_a_reason():
    assert "Birds of Paradise" in early([CRADLE, "Forest"], ["Birds of Paradise"])                       # a mana creature, as ever
    assert "Spellskite" not in early([CRADLE, "Forest", "Island"], ["Spellskite"])                      # two mana
    assert PROPHET in early([BASALT, "Island"], [PROPHET])                                              # an outlet
    assert "Memnite" not in early([BASALT, "Island"], ["Memnite"])


def test_a_tapped_cradle_counts_nobody():
    assert W._counted(board([CRADLE])) and not W._counted(board([CRADLE], tapped=[CRADLE])) and not W._counted(board(["Forest"]))


def test_another_payment_is_offered_that_leaves_the_counting_land():
    p = board([CRADLE, "Forest", "Island", "Llanowar Elves"], ["Birds of Paradise"])
    land = next(iter(W._counted(p)))
    assert any(land not in s.pay.used for s, _q in W._permanent(p, "Birds of Paradise"))


# ---- a commander somebody else controls ----------------------------------------------------------------------------------

def test_no_win_begins_with_a_commander_an_opponent_controls():
    (_name, d), = replayed("stolen")
    assert "cast Kinnan" not in d.rationale and "[win]" not in d.rationale


def theirs(name=KINNAN, commander=True, token=False):
    return [SimpleNamespace(battlefield=[SimpleNamespace(name=name, is_commander=commander, is_token=token)])]


def test_the_command_zone_is_what_the_engine_lists():
    assert W._in_command_zone(KINNAN, {"commanders": [KINNAN]}, theirs())           # theirs is another player's own, or a copy
    assert not W._in_command_zone(KINNAN, {"commanders": [THRASIOS]}, [])
    assert not W._in_command_zone(KINNAN, {}, theirs())
    assert W._in_command_zone(KINNAN, {}, theirs(commander=False)) and W._in_command_zone(KINNAN, {}, theirs(token=True))
    assert W._in_command_zone(KINNAN, {}, theirs(THRASIOS)) and W._in_command_zone(KINNAN, {}, [])


# ---- the mana waits while a land's trigger resolves ----------------------------------------------------------------------

def test_nothing_is_cast_over_our_own_land_trigger():
    (land, _), (then, d) = replayed("trigger")
    assert land == "Hedge Maze" and then == "no" and "resolves first" in d.rationale


def test_without_a_plan_or_over_another_players_spell_the_prompt_is_weighed_as_before():
    from commander_lab.agents.csi import kinnan_dev as K
    said = SimpleNamespace(rec=lambda act, score, why, csi_level: act)

    def asked(after, stack, mine=True, hand=(BASALT,), bf=()):
        view = SimpleNamespace(turn=4, my_turn=mine, is_main_phase=True, stack=stack,
                               me=SimpleNamespace(name="Kinnan", battlefield=[SimpleNamespace(name=n) for n in bf]),
                               hand=[SimpleNamespace(name=n) for n in hand])
        ctx = SimpleNamespace(view=view, memory=SimpleNamespace(kinnan_dev={"turn": 4, **({"after": after} if after else {})}))
        return K._the_plan_comes_next(said, ctx)

    ours = [{"owner": "Kinnan", "name": "Hedge Maze", "ability_text": "When Hedge Maze enters, surveil 1."}]
    spell = [{"owner": "Sisay", "name": "Force of Will"}]
    assert asked(BASALT, ours) == [{"choice": "no"}] and asked(KINNAN, ours) == [{"choice": "no"}]
    assert asked(None, ours) == asked(BASALT, spell) == asked(BASALT, spell + ours) == asked(BASALT, []) == []
    assert asked(BASALT, ours, mine=False) == asked(BASALT, ours, hand=()) == asked(KINNAN, ours, bf=(KINNAN,)) == []
