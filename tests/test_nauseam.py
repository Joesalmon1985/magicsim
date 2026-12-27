"""Ad Nauseam for its cards when no win follows this turn: cast when it refills the hand, stopped before the damage that can still come
(tr-r17 ia-seen-01 seat 3: payable and passed from row 336 on, then cast in an opponent's upkeep and paid down to 2 life)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import nauseam, skips
from tests.rogsi_rows import agent, decide, me

ROWS = json.loads((Path(__file__).parent / "fixtures" / "nauseam-rows.json").read_text(encoding="utf-8"))


def _others(row):
    return [p for p in row["observation"]["board"] if not p.get("is_you") and int(p.get("life") or 0) > 0 and "battlefield" in p]


def _asked(key, before=None, change=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    a = agent(row)
    if before:
        a.memory.__dict__[skips.MEM] = {"before_us": before, "last": row["active_player"]}
    d = decide(a, row)
    names = {c["id"]: c["name"] for c in row["legal"].get("choices") or []}
    return names.get(d.params["choice"], d.params["choice"]), d.rationale


def test_it_is_cast_after_the_combat_of_the_player_before_us():
    got, why = _asked("336", before=ROWS["336"]["active_player"])
    assert got == "Ad Nauseam" and "for our own turn" in why, why


def test_it_waits_while_another_opponent_has_the_turn():
    got, why = _asked("336", before=next(p["name"] for p in _others(ROWS["336"]) if p["name"] != ROWS["336"]["active_player"]))
    assert got == "no", why


def test_it_is_cast_in_our_own_turn_for_the_seven_we_keep():
    got, why = _asked("350")
    assert got == "Ad Nauseam" and "kept" in why, why


def test_the_one_ring_comes_first_when_both_can_be_paid():
    def no_rain(row):
        me(row)["hand"] = [h for h in me(row)["hand"] if h["name"] != "Rain of Filth"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Rain of Filth"]
    got, why = _asked("267", change=no_rain)
    assert got == "The One Ring", why
    got, why = _asked("267")                    # with it Ad Nauseam wins this turn two times in three
    assert got == "Rain of Filth" and "ad_nauseam this turn" in why


def test_the_last_mana_for_the_second_spell_may_come_from_casting_the_first():
    """Birgi: nine mana are needed, eight lie on the table, and she adds one for The One Ring. Without her Ad Nauseam goes at once."""
    from commander_lab.agents.csi.model import mana_per_spell
    assert mana_per_spell(["Whenever you cast a spell, add {R}. Until end of turn, you don't lose this mana."]) == (("R", 1),)
    assert mana_per_spell(["{T}: Add {R}."]) == ()

    def no_birgi(row):
        mine = me(row)
        mine["battlefield"] = [p for p in mine["battlefield"] if not p["name"].startswith("Birgi")]
    assert _asked("267", change=no_birgi)[0] == "Ad Nauseam"


def test_a_full_hand_gains_too_little():
    def seven(row):
        me(row)["hand"] += [{"name": "Dark Ritual", "id": f"x{i}", "mana_cost": "{B}"} for i in range(5)]
    got, why = _asked("350", change=seven)
    assert got != "Ad Nauseam", why


def test_it_is_not_cast_in_an_opponents_upkeep():
    got, why = _asked("386")
    assert got != "Ad Nauseam", why


def test_the_reveals_stop_before_the_damage_that_can_come():
    assert _asked("391")[0] == "yes"                       # 23 life
    got, why = _asked("395")                               # 15 life, 12 damage can come, and the next card may cost three
    assert got == "no", why
    got, why = _asked("396")                               # 12 life, an opponent's combat still to come
    assert got == "no", why


def test_a_search_for_an_answer_goes_on_past_that_stop():
    row = copy.deepcopy(ROWS["396"])
    a = agent(row)
    a.memory.__dict__[nauseam.RESCUE] = (row["turn"], "Ad Nauseam", ())
    d = decide(a, row)                                     # the opponent wins this turn: life left over is worth nothing
    assert d.params == {"choice": "yes"} and "for an answer" in d.rationale, d.rationale


@pytest.mark.parametrize("creatures,expected", [(0, "yes"), (4, "no")])
def test_the_stop_follows_the_board(creatures, expected):
    def board(row):
        for p in row["observation"]["board"]:
            p["battlefield"] = [c for c in p.get("battlefield") or [] if not c.get("power")]
            if p.get("is_you"):
                p["life"] = 20
        _others(row)[0]["battlefield"] += [{"name": "Birgi, God of Storytelling", "id": f"y{i}", "power": "5", "toughness": "5", "tapped": False, "rules": []} for i in range(creatures)]
    got, why = _asked("391", change=board)
    assert got == expected, why
