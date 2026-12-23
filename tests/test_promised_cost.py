"""A committed win casts each spell for the cost its plan counted. tr-r13 ia-seen-05, Sisay row 110: Ragavan's {R} was floated for him,
the prompt for Dash was answered with {1}{R}, and the green it spent was missing for Sisay's next activation."""

from types import SimpleNamespace as NS

from commander_lab.agents.csi import payment
from commander_lab.agents.csi.coordinator import WIN

RAGAVAN = "Ragavan, Nimble Pilferer"


def _asked(step, source=RAGAVAN, other="Cast with Dash alternative cost: {1}{R}", normal="{R}", turn=3):
    me = NS(name="Sisay", life=40, battlefield=[], hand=[])
    board = [{"name": "Sisay", "is_you": True, "mana_pool": {"R": 1, "B": 1, "U": 1, "G": 2, "W": 1}}]
    ctx = NS(kind="choose_choice", catalogue=None, cedh=None, view=NS(me=me, opponents=[], turn=3, stack=[]),
             req=NS(message="You may choose an alternative cost", observation={"board": board}),
             memory=NS(**{WIN: NS(turn=turn, act=NS(step=NS(name=step)))} if step else {}),
             choices=[{"index": 0, "id": "0", "description": f"{other} (source: {source})"},
                      {"index": 1, "id": "1", "description": f"Cast with no alternative cost: {normal}"}])
    spec = NS(rec=lambda action, score, why, **kw: NS(action=action, why=why))
    return [r.action["choice"] for r in payment.alternative_cost(spec, ctx)]


def test_a_step_of_the_promised_win_is_cast_for_its_normal_cost():
    assert _asked(RAGAVAN) == ["1"]


def test_without_a_promised_win_a_payable_dash_is_the_advisers_call():
    assert _asked(None) == []
    assert _asked(RAGAVAN, turn=2) == []            # last turn's plan promises nothing now


def test_another_spell_during_the_promised_win_keeps_its_free_cost():
    assert _asked(RAGAVAN, "Fierce Guardianship", "Cast without paying its mana cost", "{2}{U}") == ["0"]
