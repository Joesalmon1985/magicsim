"""Silence and the like as an answer: in the turn an opponent wins on, while a spell it needs is still to be cast (csi/interact/moment.py)."""

import pytest

from commander_lab.agents.csi.cardfacts import hushes
from tests.test_aim import CAT
from tests.test_helps_target import names
from tests.test_last_moment import turn_of
from tests.test_one_answer import item

SHANG, VITALITY = "Shang-Chi, Master of Kung Fu", "Enduring Vitality"
LANDS = ["Command Tower", "Island", "Forest", "Breeding Pool", "City of Brass", "Mana Confluence", "Ancient Tomb", "Taiga", "Tropical Island", "Volcanic Island",
         "Sol Ring", "Mana Vault", "Grim Monolith"]
TABLE = [SHANG, VITALITY, *LANDS]                    # The Unbeatable Squirrel Girl is all it lacks
TOWN = item("RogThras", "Otawara, Soaring City", ability=True)


def said(hand=("Silence",), board=TABLE, stack=(TOWN,), step="PRECOMBAT_MAIN", active="RogThras", tapped=(), goldfish=False, action="cast"):
    part, ctx = turn_of("RogThras", {"RogThras": board, "Kinnan": LANDS[:2]}, stack, hand, tapped=tapped, action=action)
    part.player.goldfish, ctx.view.step, ctx.view.active_player = goldfish, step, active
    ctx.view.opponents[0].hand_size = 7
    return [(next(c["name"] for c in ctx.choices if c["id"] == r.action["choice"]), r.features["csi_level"]) for r in part.hush(ctx)], part, ctx


def test_the_cards_of_the_lists_that_say_it():
    got = {n for n in names() if hushes(CAT.get(n)["rules"])}
    assert got == {"Silence", "Orim's Chant", "Ranger-Captain of Eos"}              # Voice of Victory, Grand Abolisher: only in their owner's turn


def test_silence_while_the_last_piece_is_still_to_come():
    """tr-r15b ia-seen-06 Sisay 206: held through Chord of Calling and Finale of Devastation."""
    assert said()[0] == [("Silence", 2)]
    assert said(["Ranger-Captain of Eos"], action="activate")[0] == [("Ranger-Captain of Eos", 2)]


@pytest.mark.parametrize("more", [
    dict(step="UPKEEP"), dict(active="Kinnan"), dict(active="Us"), dict(goldfish=True),
    dict(board=LANDS), dict(board=[*TABLE, "The Unbeatable Squirrel Girl", "Samut, Hazoret's Champion"]),        # far from a win; every piece in play, and haste
    dict(tapped=(*LANDS, SHANG, VITALITY)),                                         # no mana for it this turn
    dict(stack=(item("RogThras", "The Unbeatable Squirrel Girl"),)),                # too late: that spell stays
    dict(stack=(item("Us", "Silence"), TOWN)),                                      # one is enough
    dict(hand=["Ranger-Captain of Eos"]), dict(hand=["Deafening Silence"])])        # cast as a creature it silences nobody
def test_near_misses(more):
    assert said(**more)[0] == []


def test_orims_chant_names_the_player_whose_turn_it_is():
    out, part, ctx = said(["Orim's Chant"])
    assert out == [("Orim's Chant", 2)]
    ctx.view.stack.append(item("Us", "Orim's Chant"))
    ctx.kind, ctx.choices = "target", [{"id": n, "name": n} for n in ("Kinnan", "RogThras", "Us")]
    assert [r.action["choice"] for r in part.stop_target(ctx)] == ["RogThras"]
    ctx.view.stack[-1]["targets"] = [{"name": "RogThras", "id": "x"}]
    assert part.hush_target(ctx) == []


def test_silence_while_the_army_has_no_haste():
    """tr-r23 ia-fresh-18 Sisay 213 to 223: Shang-Chi's word is for abilities, no squirrel attacks on the turn it is made; Thrasios dug for Samut."""
    assert said(board=[*TABLE, "The Unbeatable Squirrel Girl"])[0] == [("Silence", 2)]


DIGS = ["Kinnan, Bonder Prodigy", "Basalt Monolith", "Thrasios, Triton Hero", "Command Tower", "Island", "Forest"]
UNTAP = item("RogThras", "Basalt Monolith", ability=True)


def test_silence_while_endless_mana_only_draws():
    """tr-r13 ia-fresh-05 Sisay 212 to 316: Kinnan drew 27 cards through Thrasios before Finale of Devastation was cast."""
    assert said(board=DIGS, stack=(UNTAP,))[0] == [("Silence", 2)]
    assert said(board=[n for n in DIGS if "Thrasios" not in n], stack=(UNTAP,))[0] == [("Silence", 2)]     # the commander is still to be cast


def test_silence_while_the_untap_of_a_tapped_monolith_is_on_the_stack():
    """tr-r23 ia-seen-14 Sisay 57: it resolves, and the engine goes on."""
    assert said(board=DIGS, stack=(UNTAP,), tapped=("Basalt Monolith",))[0] == [("Silence", 2)]


@pytest.mark.parametrize("more", [
    dict(board=[n for n in DIGS if "Thrasios" not in n], tapped=DIGS[3:]),          # nothing to spend it on, and no colours for the commander
    dict(board=[n for n in DIGS if "Basalt" not in n]),
    dict(stack=(item("RogThras", "Finale of Devastation"),)),                       # too late: that is the card it wins with
    dict(tapped=("Basalt Monolith", *DIGS[3:]), stack=(TOWN,)),                     # it cannot take its next step
    dict(board=[*DIGS, "Hullbreaker Horror", "Mana Vault"], tapped=("Basalt Monolith", "Mana Vault", *DIGS[3:]), stack=(TOWN,))])
def test_near_misses_of_the_endless_mana(more):
    assert said(**{"board": DIGS, "stack": (UNTAP,), **more})[0] == []
