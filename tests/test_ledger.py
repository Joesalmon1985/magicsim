"""What is held back and the one payment request (csi/ledger.py, part ``pay_request``): plays of training round 22 from the seats' own decision records
(tests/fixtures/ledger.json), with the switch off and on, and the same positions with another colour, another holder or a source more."""
import copy
import json
import re

import pytest

from commander_lab.agents.csi import ledger, pact, parts, payment, resources
from commander_lab.agents.csi.interact import Interaction
from commander_lab.config import SeatConfig
from commander_lab.factory import make_player
from commander_lab.players.base import SeatInfo
from tests.test_pact_debt import ROOT, _ctx, _me

ROWS = json.loads((ROOT / "tests/fixtures/ledger.json").read_text(encoding="utf-8"))
LANDS = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setitem(parts.ON, "pay_request", True)


@pytest.fixture
def off(monkeypatch):
    monkeypatch.setitem(parts.ON, "pay_request", False)


def _pilot(name):
    deck = ROOT / f"decks/benchmark/{'cedh-six-v1' if name in ('RogSi', 'Hashaton') else 'cedh-pod-v1'}/{name.lower()}.txt"
    cards = [x[2:].strip() for x in deck.read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
    commander = {"RogThras": "Rograkh, Son of Rohgahh + Thrasios, Triton Hero", "BlueFarm": "Kraum, Ludevic's Opus + Tymna the Weaver",
                 "RogSi": "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept"}.get(name) or next(c for c in cards if c.startswith(name))
    p = make_player(None, SeatConfig(name=name, type="competitive", deck=deck, agent_config=ROOT / "configs/agents/csi-001-basic.toml"), 0, ROOT, None)
    p.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=commander, decklist=cards, deck_name=name,
                             opponents=[{"name": n, "commander": None} for n in ("One", "Two", "Three")]))
    return p


def _row(k, change=None):
    row = copy.deepcopy(ROWS[k])
    if change:
        change(row)
    return row


def _land(c, i=0, **kw):
    return {"id": f"p9{i}{ord(c)}", "name": LANDS[c], "tapped": False, "types": ["Land"], "subtypes": [LANDS[c]], "rules": [f"{{T}}: Add {{{c}}}."], **kw}


def _add(*things):
    return lambda row: _me(row)["battlefield"].extend(things)


def _gone(*names):
    def go(row):
        _me(row)["battlefield"][:] = [p for p in _me(row)["battlefield"] if p["name"] not in names]
    return go


def _hand(row, name):
    return next(c for c in _me(row)["hand"] if c["name"] == name)


def _asked(row, deck="RogSi", mana_plan=None):
    """(the names of the sources of the payment, what the ledger said) for the recorded play, on its position alone."""
    p = _pilot(deck)
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    ctx.memory.__dict__["csi_spec"] = p.csi
    plan = payment.repair(ctx, None, {"choice": row["decision"]["choice"]}, mana_plan)
    names = {str(q["id"]): q["name"] for q in _me(row)["battlefield"]}
    return sorted(names.get(e.partition(":")[0], e) for e in plan.split(",")) if plan else None, getattr(ctx, "csi_paid", None)


# ---- a ritual and what it is cast for (F-251) -------------------------------------------------------------------------------------------------------

def test_a_ritual_leaves_the_colours_of_the_card_it_is_cast_for(on):
    """Dark Ritual for Force of Will with two blue lands and Badlands: a second blue land would be the end of it."""
    got, paid = _asked(_row("ritual"))
    assert got == ["Badlands"]
    assert [h.who for h in paid.kept] == ["ritual"] and [h.why for h in paid.given_up] == ["Final Fortune"]


def test_with_the_switch_off_the_ritual_takes_a_blue_land(off):
    assert _asked(_row("ritual"))[0] == ["Underground Sea"]


def test_a_ritual_serves_only_what_nothing_else_pays(on):
    row = _row("ritual")
    ctx = _ctx(_pilot("RogSi"), row)
    assert payment.request(ctx, {"choice": row["decision"]["choice"]}).serves == (("Force of Will", "{3}{U}{U}"),)

    def blue_card(row):
        _hand(row, "Final Fortune").update(name="Brain Freeze", mana_cost="{1}{U}")
    row = _row("ritual", blue_card)
    ctx = _ctx(_pilot("RogSi"), row)
    assert not ledger.serves(ctx, "Dark Ritual"), "another blue card pays for Force of Will"
    row = _row("ritual", _add(_land("U"), _land("U", 1), _land("B")))
    assert not ledger.serves(_ctx(_pilot("RogSi"), row), "Dark Ritual"), "our lands pay for it"


def test_another_colour_another_card(on):
    """The card that waits is red and the ritual is paid with the blue land."""
    def red(row):
        _me(row)["battlefield"][:] = [p for p in _me(row)["battlefield"] if p["name"] not in ("Badlands", "Volcanic Island")] + [_land("R"), _land("R", 1)]
        _hand(row, "Force of Will").update(name="Deflecting Swat", mana_cost="{2}{R}")
        _hand(row, "Final Fortune").update(name="Pyroblast", mana_cost="{R}")
    row = _row("ritual", red)
    assert _asked(row)[0] == ["Underground Sea"]


# ---- a card from the graveyard (F-273) --------------------------------------------------------------------------------------------------------------

def test_flashback_is_paid_with_the_rock_and_not_the_treasure(on):
    row = _row("flashback")
    assert _asked(row)[0] == ["Arcane Signet", "Badlands", "Volcanic Island"]


def test_with_the_switch_off_flashback_has_no_payment(off):
    assert _asked(_row("flashback"))[0] is None


def test_flashback_with_nothing_else_takes_the_treasure(on):
    assert _asked(_row("flashback", _gone("Arcane Signet")))[0] == ["Badlands", "Treasure Token", "Volcanic Island"]


def test_flashback_keeps_an_answers_colour(on, monkeypatch):
    """Another holder: the interaction part keeps a blue answer; a Mountain more, and the only blue land stays up."""
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: ("Pyroblast",))
    row = _row("flashback", _add(_land("R")))
    _hand(row, "Demonic Consultation").update(name="Pyroblast", mana_cost="{R}")
    got, paid = _asked(row)
    assert got and "Treasure Token" not in got
    assert "Pyroblast" in [h.why for h in paid.kept] and next(h for h in paid.kept if h.why == "Pyroblast").rank == ledger.ANSWER


@pytest.mark.parametrize("text, cost", [("Flashback {2}{R}", "{2}{R}"), ("Escape&mdash;{U}{U}, Exile five other cards from your graveyard.", "{U}{U}"),
                                        ("Harmonize {X}{G}{G}{G}{G}", None), ("Flashback {0}", None), ("Equip {1}", None)])
def test_what_the_graveyard_asks(text, cost):
    row = _row("flashback")
    next(c for c in row["legal"]["choices"] if c["name"] == "Strike It Rich")["playable_abilities"] = [text]
    ctx = _ctx(_pilot("RogSi"), row)
    got = payment.request(ctx, {"choice": row["decision"]["choice"]})
    assert (got and got.cost) == cost


# ---- nothing is sacrificed where something else pays ----------------------------------------------------------------------------------------------------

def test_a_rock_pays_before_the_petal(on, monkeypatch):
    """Kraum with Mana Vault and Otawara: Mox Opal has the red as well as Lotus Petal has."""
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: ())
    row = _row("opal")
    ids = {q["name"]: q["id"] for q in _me(row)["battlefield"]}
    given = f"{ids['Otawara, Soaring City']},{ids['Mana Vault']},{ids['Lotus Petal']}"
    got, paid = _asked(row, "BlueFarm", given)
    assert "Lotus Petal" not in got
    assert paid.given and paid.plan != paid.given


# ---- a debt and the last life stay above everything -----------------------------------------------------------------------------------------------------

def test_the_debt_comes_first_and_a_payment_that_leaves_it_stands(on):
    from tests.test_pact_debt import _more_lands, _row as debt_row
    row = _more_lands(debt_row("hashaton", 285), 6)
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    vault = next(c for c in row["legal"]["choices"] if c["name"] == "Lim-Dul's Vault")
    ask = payment.request(ctx, {"choice": str(vault["id"])})
    debt = [h for h in ledger.holds(ctx, ask) if h.who == "pact"]
    assert [h.rank for h in debt] == [ledger.DEBT] * len(debt) and debt
    plan = ledger.pay(ctx, ask).plan
    taken = {e.partition(":")[0] for e in plan.split(",")}
    assert resources.pay(debt[0].cost, [s for s in resources.read(ctx) if s.id not in taken]) is not None
    assert ledger.pay(ctx, ask, given=plan).plan == plan, "it leaves the debt already"


def test_a_hold_nothing_can_keep_is_named(on):
    from tests.test_pact_debt import _row as debt_row
    row = debt_row("hashaton", 285)
    ctx = _ctx(_pilot("Hashaton"), row)
    if pact.hold(ctx) is None:
        pytest.skip("no debt on this row")
    rollick = next(c for c in row["legal"]["choices"] if c["name"] == "Deadly Rollick")
    paid = ledger.pay(ctx, payment.request(ctx, {"choice": str(rollick["id"])}))
    assert paid.plan is None and any(h.who == "pact" for h in paid.given_up) and "debt" in paid.why


def test_the_last_life_is_not_paid(on):
    def poor(row):
        _me(row)["life"] = 1
        _me(row)["battlefield"] += [{"id": "p970", "name": "City of Brass", "tapped": False, "types": ["Land"],
                                     "rules": ["Whenever {this} becomes tapped, it deals 1 damage to you.", "{T}: Add one mana of any color."]}, _land("B")]
    row = _row("ritual", poor)
    assert "City of Brass" not in _asked(row, mana_plan="p970")[0]


def test_a_payment_the_engine_undid_is_not_sent_again(on):
    row = _row("ritual")
    ctx = _ctx(_pilot("RogSi"), row)
    first = ledger.pay(ctx, payment.request(ctx, {"choice": row["decision"]["choice"]})).plan
    ctx.memory.__dict__["csi_rolled_back"] = {"Dark Ritual": {"turn": row["turn"], "n": 1, "at": {"here": [first or ""]}}}
    again = payment.request(ctx, {"choice": row["decision"]["choice"]})
    assert again.undone and not payment.same_payment(ledger.pay(ctx, again, given=first).plan, first)


# ---- the book ---------------------------------------------------------------------------------------------------------------------------------------------

def test_the_book_is_in_order_and_made_once(on, monkeypatch):
    calls = []
    monkeypatch.setattr(Interaction, "keeps", lambda self, ctx: calls.append(1) or ("Force of Will",))
    row = _row("flashback")
    p = _pilot("RogSi")
    ctx = _ctx(p, row)
    ctx.memory.__dict__["csi_spec"] = p.csi
    book = ledger.holds(ctx)
    assert book is ledger.holds(ctx) and len(calls) == 1
    assert [h.rank for h in book] == sorted(h.rank for h in book)
    assert {"life", "interact", "hand"} <= {h.who for h in book}
    assert len(json.dumps(ledger.Paid("p1", book[:2], book[2:4], why="it keeps more", given="p2").record())) < 500


def test_a_win_of_ours_is_paid_as_it_is(on, monkeypatch):
    monkeypatch.setattr(payment, "wins_now", lambda ctx: True)
    row = _row("ritual")
    sea = next(q["id"] for q in _me(row)["battlefield"] if q["name"] == "Underground Sea")
    assert _asked(row, mana_plan=f"{sea}:1")[0] == ["Underground Sea"]


# ---- what is still payable, asked of the exact payer ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key, deck, cost, card", [
    ("tower", "Kinnan", "{1}{G}", "Badgermole Cub"), ("guide", "Kinnan", "{2}", "Grim Monolith"), ("granted", "RogThras", "{G}{U}", "Thrasios, Triton Hero"),
    ("dismember", "Sisay", "{1}{B/P}{B/P}", "Dismember")])
def test_what_the_engine_paid_is_payable(key, deck, cost, card):
    """Command Tower's green, a Spirit Guide, creatures under Enduring Vitality, life for Phyrexian mana."""
    row = _row(key)
    mana = ledger.mana_of(_ctx(_pilot(deck), row))
    assert ledger.can_pay(mana, cost, card)
    assert not ledger.can_pay(ledger.Mana(mana.ctx, ()), "{1}" + cost, card)


def test_life_for_phyrexian_mana_ends_at_the_last():
    row = _row("dismember", lambda r: _me(r).update(life=2))
    ctx = _ctx(_pilot("Sisay"), row)
    one = resources.Source(id="x", name="Rock", entry="x", units=(frozenset("C"),), group="x")
    assert not ledger.can_pay(ledger.Mana(ctx, (one,)), "{1}{B/P}{B/P}", "Dismember")
    ctx.view.me.life = 5
    assert ledger.can_pay(ledger.Mana(ctx, (one,)), "{1}{B/P}{B/P}", "Dismember")


def test_a_cost_owed_is_paid_beside_the_next():
    ctx = _ctx(_pilot("RogSi"), _row("ritual"))
    mana = ledger.mana_of(ctx)
    after = mana.after("{U}{U}")
    assert after is not None and ledger.can_pay(after, "{B}") and not ledger.can_pay(after, "{U}") and not ledger.can_pay(after, "{B}{B}")
    assert mana.after("{U}{U}{U}") is None


def test_only_the_decks_whose_sources_the_card_model_lacks(on):
    assert [d for d in ("Kinnan", "Sisay", "RogThras", "RogSi", "Hashaton", "BlueFarm") if ledger.exact(_pilot(d))] == ["Kinnan", "Sisay", "RogThras"]


def test_off_nothing_is_asked_of_it(off):
    assert not any(ledger.exact(_pilot(d)) for d in ("Kinnan", "Sisay", "RogThras"))


def test_the_record_names_no_deal():
    text = (ROOT / "commander_lab/agents/csi/ledger.py").read_text(encoding="utf-8")
    code = re.sub(r'""".*?"""|#.*', "", text, flags=re.S)
    assert not re.search(r"\bturn\s*==\s*\d|seed", code)
