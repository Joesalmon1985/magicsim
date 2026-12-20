"""RogThras Squirrel army (F-120, tr-r07): the goal test the planner and the executor share, tokens that enter
tapped, payments that tap attackers, and the tap-cost target.

Rows are real decisions cut from runs/tr-r07-gf-fresh-dup-RogThras+Sisay 77b9 (seat RogThras1, rows 304/306/330: an
opposing Spider-Woman, Stunning Savior made every Squirrel Girl token enter tapped; the pilot activated 14 times
to 500 tapped Squirrels, tapped three attackers for the last payment and never attacked) and Kinnan+RogThras e90e
(RogThras2 rows 346-349), in tests/fixtures/rogthras-squirrel.json.
"""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import GOLDFISH, _agent, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-squirrel.json").read_text(encoding="utf-8"))


def _run(row):
    a = _agent(row, GOLDFISH)
    d = a.decide(_req(row))
    ch = next((c for c in row["legal"].get("choices", []) if str(c.get("id")) == str(d.params.get("choice"))), None)
    return (ch or {}).get("name"), d, (json.loads(d.plan or "{}").get("rog_lines") or {})


def _variant(key, spider=True, untapped=None):
    row = copy.deepcopy(ROWS[key])
    for o in row["observation"]["board"]:
        for c in o.get("battlefield") or []:
            if not spider and c["name"].startswith("Spider-Woman"):
                c["rules"] = ["Flying"]
            if o.get("is_you") and c["name"] == "Squirrel Token" and untapped is not None:
                c["tapped"] = untapped <= 0
                untapped -= 1
    return row


def test_77b9_tokens_that_enter_tapped_are_not_a_squirrel_army_win():
    """The planner said '43 hasty power' on every row, the executor's test never became true (the new Squirrels
    were all tapped by Spider-Woman) and it activated 14 times. Now no win is announced and Squirrel Girl is not
    activated for it."""
    for key in ("77b9-304", "77b9-306", "77b9-330"):
        name, d, plan = _run(ROWS[key])
        assert not plan["plan"].startswith("wins this turn"), (key, plan)
        assert "samut_squirrel_army" not in plan["plan"], (key, plan)
        assert name != "The Unbeatable Squirrel Girl", (key, d.rationale)


def test_77b9_without_the_tap_effect_untapped_squirrels_go_to_combat_not_more_activations():
    row = _variant("77b9-330", spider=False, untapped=60)
    name, d, plan = _run(row)
    assert d.params == {"choice": "no"} and name is None, d.rationale
    assert plan["plan"].startswith("wins this turn: attack"), plan


def test_77b9_the_tap_effect_is_read_from_the_opposing_board():
    row = ROWS["77b9-306"]
    a = _agent(row, GOLDFISH)
    seen = {}
    orig = rog.read_board

    def spy(ctx, budget):
        b = orig(ctx, budget)
        seen["b"] = b
        return b

    rog.read_board = spy
    try:
        a.decide(_req(row))
    finally:
        rog.read_board = orig
    assert seen["b"].locks["enter_tapped"] == "Sisay2" and rog.tokens_enter_tapped(seen["b"])


def test_e90e_a_second_activation_that_cannot_be_paid_is_not_announced_as_a_win():
    """Row 346 announced 2 activations, paid the first with three sources and at row 348 could not pay {G}{G}{G}
    again: the plan was dropped with Squirrel Girl's mana spent. Now the colours of every activation are checked.
    M1 (csi/resources.py): Chrome Mox (Veil of Summer imprinted) makes {G}, which the old tap model missed; row 346's
    first activation is paid with it, Taiga, Tropical Island and Emergence Zone, and Shang-Chi's two plus Springleaf
    Drum (Squirrel Girl or a new Squirrel taps for it) pay the second: the win is announced only on that payment."""
    _name, d, plan = _run(ROWS["e90e-346"])
    if plan["plan"].startswith("wins this turn"):
        first = str(d.params.get("mana_plan") or "").split(",")
        assert "p70" in first and "p139" not in first and "p37" not in first, d.params
    _name, _d, plan = _run(ROWS["e90e-348"])
    assert not plan["plan"].startswith("wins this turn"), plan


def test_e90e_the_tap_cost_creature_is_not_squirrel_girl():
    """Row 349: 'Select an untapped creature you control' (Springleaf Drum's cost for Thrasios) took Squirrel Girl."""
    row = ROWS["e90e-349"]
    a = _agent(row, GOLDFISH)
    d = a.decide(_req(row))
    chosen = next(c for c in row["legal"]["choices"] if str(c["id"]) == str(d.params["choice"]))
    assert chosen["name"] not in {rog.GIRL, rog.SAMUT, rog.SHANGCHI, rog.THRASIOS}, d.rationale


# ---- the shared goal test ------------------------------------------------------------------------------------------------

class _P:
    def __init__(self, power, tapped=False, sick=False):
        self.power, self.tapped, self.summoning_sick = power, tapped, sick
        self.is_creature = True

    def has(self, kw):
        return False


def _board(powers, lives, tapped=()):
    perms = [_P(p, tapped=i in tapped) for i, p in enumerate(powers)]
    opps = [SimpleNamespace(name=f"O{i}", life=l, creatures=[], alive=True) for i, l in enumerate(lives)]
    return rog.Board(bf={"x": perms}, hand={}, gy=set(), command=set(), library=set(), library_size=50, creatures=len(perms),
                     squirrels=0, pool={}, taps={}, perms={}, lives=list(lives), blockers=[0] * len(lives),
                     land_drop=False, haste_all=True, ability_haste=False, budget=99, choices=[], opps=opps)


def test_lethal_now_needs_an_assignment_that_kills_every_opponent_not_a_sum_of_lives():
    assert rog.attack_power(_board([19, 1], [10, 10]), True) >= 20          # the old sum test said yes
    assert not rog.lethal_now(_board([19, 1], [10, 10]), True)              # 19 cannot be split: one opponent survives
    assert rog.lethal_now(_board([10, 10], [10, 10]), True)
    assert rog.lethal_now(_board([1] * 20, [10, 10]), True)
    assert not rog.lethal_now(_board([1] * 20, [10, 10], tapped=range(3)), True)    # tapped Squirrels do not attack


def test_tapped_power_counts_only_the_attackers_a_payment_taps():
    b = _board([3, 1], [5])
    b.perms = {"a": b.bf["x"][0], "b": b.bf["x"][1]}
    assert rog.tapped_power(b, SimpleNamespace(used={"a", "zz"})) == 3
