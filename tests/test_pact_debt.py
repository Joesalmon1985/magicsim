"""A debt that loses the game (csi/pact.py): Pact of Negation in training round 16, from the seats' own decision records
(tests/fixtures/pact-debt.json: Hashaton in ia-seen-04, Kinnan in ia-seen-01), each with its near miss."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import pact, trigger_order
from commander_lab.agents.csi.player import build_view, classify_request
from commander_lab.agents.generalist.core import Context, Recommendation
from commander_lab.config import SeatConfig
from commander_lab.factory import make_player
from commander_lab.players.base import SeatInfo
from commander_lab.decisions import DecisionRequest, LegalSpec

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/pact-debt.json").read_text(encoding="utf-8"))
PACT = "Pact of Negation"
FIVE = "{3}{U}{U}"


def _row(deck, n):
    return copy.deepcopy(ROWS[deck][str(n)])


def _pilot(name):
    deck = ROOT / f"decks/benchmark/{'cedh-pod-v1' if name == 'Kinnan' else 'cedh-six-v1'}/{name.lower()}.txt"
    cards = [x[2:].strip() for x in deck.read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
    p = make_player(None, SeatConfig(name=name, type="competitive", deck=deck, agent_config=ROOT / "configs/agents/csi-001-basic.toml"), 0, ROOT, None)
    p.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=cards[0], decklist=cards, deck_name=name,
                             opponents=[{"name": n, "commander": None} for n in ("BlueFarm", "Sisay", "RogSi")]))
    return p


def _request(row):
    return DecisionRequest(game_id="t", seat=0, player_name=row["player"], seq=1, action_type=row["decision_type"], message=row["message"], context="",
                           turn=row["turn"], step=row["step"], active_player=row["active_player"], observation=row["observation"],
                           legal=LegalSpec(**{"response_type": "select", **{k: v for k, v in row["legal"].items() if k in ("response_type", "choices")}}))


def _ctx(p, row):
    req = _request(row)
    view = build_view(req, p.catalogue)
    view.stack = list(reversed(view.stack or []))
    p.memory.__dict__["csi_spec"] = p.csi              # as every decision does (specialist.py): the interaction part is asked through the port
    return Context(req=req, view=view, kind=classify_request(req), catalogue=p.catalogue, valuer=p.valuer, profile=p.profile, config=p.config,
                   memory=p.memory, seat_name=req.player_name)


def _me(row):
    return next(b for b in row["observation"]["board"] if b.get("is_you"))


def _when(row, step, active):
    row["step"], row["active_player"] = step, active
    for b in row["observation"]["board"]:
        b["is_active"] = b["name"] == active
    return row


def _named(row, choice):
    return next((c["name"] for c in row["legal"]["choices"] if str(c.get("id")) == str(choice)), choice)


def _answer(p, row):
    d = p.decide(_request(row)).params
    return _named(row, d["choice"]), d


def test_the_words_are_read_and_not_the_name():
    assert pact.price("At the beginning of your next upkeep, pay {4}{R}. If you don't, you lose the game.") == "{4}{R}"
    assert pact.price(": At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game.") == FIVE
    assert pact.price("At the beginning of your upkeep, sacrifice this unless you pay {1}.") == ""


# ---- while the trigger waits -------------------------------------------------------------------------------------------------

def test_nothing_is_cast_that_leaves_the_debt_unpaid():
    row = _row("hashaton", 285)
    assert _answer(_pilot("Hashaton"), row)[0] == "no"                  # Deadly Rollick took four of six sources
    p = _pilot("Hashaton")
    out = {v.action["choice"]: v.reason for v in pact.vetoes(p.csi, _ctx(p, row))}
    names = {_named(row, k) for k in out}
    assert "Deadly Rollick" in names and "Lim-Dul's Vault" in names


def _more_lands(row, n):
    mine = _me(row)["battlefield"]
    isle = next(x for x in mine if x["name"] == "Underground Sea")
    mine += [dict(copy.deepcopy(isle), id=f"p9{i}0") for i in range(n)]
    return row


def test_with_mana_for_both_the_spell_is_cast_and_its_payment_leaves_the_price():
    from commander_lab.agents.csi import payment, resources
    row = _more_lands(_row("hashaton", 285), 6)
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    assert pact.vetoes(p.csi, ctx) == []
    vault = next(c for c in row["legal"]["choices"] if c["name"] == "Lim-Dul's Vault")
    plan = pact.spare(ctx, {"choice": str(vault["id"])}, None)
    taken = {e.partition(":")[0] for e in plan.split(",")}
    assert resources.pay(FIVE, [s for s in resources.read(ctx) if s.id not in taken]) is not None
    assert payment.spell_sent(ctx, {"choice": str(vault["id"])})[0] == "Lim-Dul's Vault"


def test_a_debt_that_cannot_be_paid_holds_nothing():
    row = _row("hashaton", 285)
    for x in _me(row)["battlefield"]:
        x["tapped"] = x["name"] not in ("Underground Sea", "Morphic Pool")
    p = _pilot("Hashaton")
    assert pact.vetoes(p.csi, _ctx(p, row)) == []


def test_an_optional_price_over_the_debt_is_declined_unless_both_are_paid():
    row = _row("hashaton", 296)                                         # Mystic Remora's {1} over the Pact's trigger
    lands = _row("hashaton", 285)
    _me(row)["battlefield"] = _me(lands)["battlefield"]
    p = _pilot("Hashaton")
    said = pact.optional(p.csi, _ctx(p, row))
    assert said == []                                                   # six sources, four of them blue: any one of them may go
    next(x for x in _me(row)["battlefield"] if x["name"] == "Urza's Saga")["tapped"] = True
    said = pact.optional(p.csi, _ctx(p, row))
    assert said and said[0].action == {"choice": "no"}


def test_the_debt_itself_is_paid():
    row = _row("hashaton", 296)
    row["observation"]["stack"] = [x for x in row["observation"]["stack"] if x["name"] == PACT]
    row["message"] = "Pay {3}{U}{U}?"
    _me(row)["battlefield"] = _me(_row("hashaton", 285))["battlefield"]
    assert _pilot("Hashaton").decide(_request(row)).params["choice"] == "yes"


def test_its_trigger_resolves_before_the_others():
    row = _row("hashaton", 284)
    p = _pilot("Hashaton")
    d = p.decide(_request(row)).params["choice"]
    first = next(c for c in row["legal"]["choices"] if str(c.get("id")) == str(d))
    assert not pact.price(trigger_order._text(first))
    row["legal"]["choices"] = [first, first]
    assert trigger_order.answer(_ctx(p, row)) is None                   # no debt among them: no reason to choose


# ---- the cast ----------------------------------------------------------------------------------------------------------------

def test_a_set_up_is_no_reason_for_a_debt_we_cannot_pay():
    row = _row("kinnan", 82)                                            # Basalt Monolith under Fierce Guardianship; one blue source
    p = _pilot("Kinnan")
    assert _answer(p, row)[0] == "no"
    v = pact.vetoes(p.csi, _ctx(p, row))
    assert [_named(row, x.action["choice"]) for x in v] == [PACT] and v[0].features["csi_level"] == 2


def test_the_debt_we_can_pay_and_the_win_of_this_turn_are_cast():
    row = _row("kinnan", 82)
    tower = next(x for x in _me(row)["battlefield"] if x["name"] == "Command Tower")
    rich = copy.deepcopy(row)
    _me(rich)["battlefield"] += [dict(copy.deepcopy(tower), id=f"p9{i}0") for i in range(4)]        # tapped now, untapped by then
    p = _pilot("Kinnan")
    assert tower["tapped"] and pact.vetoes(p.csi, _ctx(p, rich)) == []
    row["observation"]["stack"].append({"owner": "Kinnan", "name": "Thassa's Oracle", "ability_text": "When this enters, look at the top X cards"})
    _me(row)["library_size"] = 0
    assert pact.vetoes(p.csi, _ctx(p, row)) == []


# ---- between the two ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lands,held", [(3, True), (5, False)])
def test_what_is_used_up_for_good_is_held_where_the_price_needs_it(lands, held):
    row = _row("hashaton", 285)
    row["observation"]["stack"] = []
    _when(row, "END_TURN", "RogSi")
    isle = next(x for x in _me(row)["battlefield"] if x["name"] == "Underground Sea")
    gold = {"id": "p980", "name": "Treasure", "tapped": False, "types": ["Artifact"], "rules": ["{T}, Sacrifice this token: Add one mana of any color."]}
    _me(row)["battlefield"] = [dict(copy.deepcopy(isle), id=f"p9{i}0", tapped=True) for i in range(lands)] + [dict(gold, id=f"p98{i}") for i in range(2)]
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    ctx.memory.__dict__[pact.MEM] = ((row["turn"], "Kinnan"), [FIVE])
    names = {_named(row, v.action["choice"]) for v in pact.vetoes(p.csi, ctx)}
    assert ("Lim-Dul's Vault" in names) is held


def test_the_debt_is_remembered_until_our_upkeep_is_over():
    row = _row("hashaton", 285)
    _when(row, "PRECOMBAT_MAIN", "Kinnan")
    row["observation"]["stack"] = [{"owner": "Hashaton", "name": PACT}]
    p = _pilot("Hashaton")
    assert pact.note(_ctx(p, row)) == [FIVE] == pact.note(_ctx(p, row))
    row["observation"]["stack"] = []
    _when(row, "PRECOMBAT_MAIN", "RogSi")
    assert pact.note(_ctx(p, row)) == [FIVE]
    _when(row, "UPKEEP", "Hashaton")
    assert pact.note(_ctx(p, row)) == [FIVE]
    assert pact.note(_ctx(p, _when(row, "PRECOMBAT_MAIN", "Hashaton"))) == []


# ---- a ritual pays too ---------------------------------------------------------------------------------------------------------

def _over_the_trigger(row):
    """Our upkeep after the Pact of tr-r14 ia-fresh-04 row 93: the trigger on the stack, three lands and Tymna untapped."""
    row = _when(row, "UPKEEP", row["player"])
    row["observation"]["stack"] = [{"owner": row["player"], "name": PACT, "source_card": PACT,
                                    "ability_text": f": At the beginning of your next upkeep, pay {FIVE}. If you don't, you lose the game."}]
    row["legal"]["choices"] = [{"id": "p186", "name": "Culling the Weak", "action": "cast", "mana_cost": "{B}", "index": 0},
                               {"id": "p68", "name": "Deflecting Swat", "action": "cast", "mana_cost": "{2}{R}", "index": 1}]
    for x in _me(row)["battlefield"]:
        x["tapped"] = False
    return row


def test_a_ritual_in_hand_lets_the_debt_be_made():
    p = _pilot("Hashaton")
    row = _row("BlueFarm", 93)                                          # three lands, Culling the Weak, Tymna to sacrifice
    assert pact.vetoes(p.csi, _ctx(p, row)) == [] and pact.payable(_ctx(p, row), PACT)
    bare = _row("BlueFarm", 93)
    _me(bare)["battlefield"] = [x for x in _me(bare)["battlefield"] if x["name"] != "Tymna the Weaver"]
    assert [v.action["choice"] for v in pact.vetoes(p.csi, _ctx(p, bare))], "no creature, no ritual"


def test_the_ritual_is_cast_over_the_trigger_and_leaves_both_blues():
    from commander_lab.agents.csi import resources
    p = _pilot("Hashaton")
    ctx = _ctx(p, _over_the_trigger(_row("BlueFarm", 93)))
    got = pact.ritual(p.csi, ctx)
    assert [r.action["choice"] for r in got] == ["p186"]
    taken = {e.partition(":")[0] for e in got[0].action["mana_plan"].split(",")}
    left = [s for s in resources.read(ctx) if s.id not in taken]
    assert resources.pay(FIVE, left, {"B": 4}) is not None
    assert _pilot("Hashaton").decide(_request(_over_the_trigger(_row("BlueFarm", 93)))).params["choice"] == "p186"


def test_no_ritual_where_the_sources_pay():
    p = _pilot("Hashaton")
    row = _over_the_trigger(_row("BlueFarm", 93))
    isle = next(x for x in _me(row)["battlefield"] if x["name"] == "Underground Sea")
    _me(row)["battlefield"] += [dict(copy.deepcopy(isle), id=f"p9{i}0") for i in range(3)]
    assert pact.ritual(p.csi, _ctx(p, row)) == []


def test_the_ritual_is_held_for_the_debt_before_the_upkeep():
    p = _pilot("Hashaton")
    row = _over_the_trigger(_row("BlueFarm", 93))
    row["step"], row["active_player"], row["observation"]["stack"] = "PRECOMBAT_MAIN", "Kinnan", []
    ctx = _ctx(p, row)
    ctx.memory.__dict__[pact.MEM] = ((ctx.view.turn, "Kinnan"), [FIVE])
    assert "p186" in [v.action["choice"] for v in pact.vetoes(p.csi, ctx)]


def test_the_staple_advisers_count_gives_way_to_the_exact_payer():
    """The staple counts no ritual and refuses the Pact at its highest band (tr-r14 ia-fresh-04 row 93); without a creature to sacrifice it is right."""
    from commander_lab.agents.csi.arbiter import level_of
    p = _pilot("Hashaton")
    row = _row("BlueFarm", 93)
    row["observation"]["stack"] = [x for x in row["observation"]["stack"] if x["name"] == "Basalt Monolith"]
    act = {"choice": next(c["id"] for c in row["legal"]["choices"] if c["name"] == PACT)}
    said = Recommendation(act, -150.0, "Pact of Negation: could not pay {3}{U}{U} next upkeep: casting it loses the game at our next upkeep", "staple",
                          {"band": "victory"})
    other = Recommendation(act, -12.0, "Pact of Negation: cannot counter Subtlety (any only)", "staple")
    assert level_of(said) == 2 and pact.misread(_ctx(p, row), [said, other]) == [said]
    _me(row)["battlefield"] = [x for x in _me(row)["battlefield"] if x["name"] != "Tymna the Weaver"]
    assert pact.misread(_ctx(p, row), [said, other]) == []
