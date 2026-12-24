"""Which spell on the stack is worth an answer (csi/interact/resolve.py, counters.py), and the reviewed mistakes with their near misses."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import coordinator
from commander_lab.agents.csi.interact.answers import payable_tax, price, still_to_come, tax_share
from commander_lab.agents.csi.interact.resolve import read_spell, worth
from commander_lab.agents.csi.stackread import handled
from commander_lab.agents.generalist.core import Recommendation
from tests.test_aim import CAT, DEREVI, DRAKE, EMIEL, KINNAN, LANDS, OPP, PING, ROG, SISAY, TYMNA, aimed, position
from tests.test_one_answer import item


def gain(seat, board, spell):
    _part, ctx = position({seat: board}, kind="priority")
    return worth(ctx.view.opponents[0], spell, CAT, tuple(OPP[seat].split(" + "))).gain


KIN = [KINNAN, *LANDS[:3], "Birds of Paradise"]


# ---- what a spell brings its caster ---------------------------------------------------------------------------------------
def test_the_words_say_what_a_spell_does():
    def read(n):
        c = CAT.get(n)
        return read_spell(tuple(c["rules"]), not {"Instant", "Sorcery"} & set(c["types"]))
    assert read("Demonic Tutor").found[0][0].finds(CAT.get("Thassa's Oracle"))
    green = read("Green Sun's Zenith").found[0]
    assert green[1] and green[0].finds(CAT.get(KINNAN)) and not green[0].finds(CAT.get("Thassa's Oracle"))
    assert not read("Crop Rotation").found and not read("Scalding Tarn").found       # lands
    assert read("Necropotence").cards > read("Rhystic Study").cards > 0 and read("Wheel of Fortune").refill
    assert read("Consecrated Sphinx").cards == 6 > read("Rhystic Study").cards       # two for each draw step of the others
    assert not read("Dispel").found and read("Dispel").cards == 0
    finale = read("Finale of Devastation").found[0]                                  # "your library and/or graveyard"
    assert finale[1] and finale[0].finds(CAT.get(KINNAN)) and not finale[0].finds(CAT.get("Basalt Monolith"))


def test_the_piece_that_makes_a_line_outweighs_mana_and_bodies():
    win, vault, body = (gain("Kinnan", KIN, n) for n in ("Basalt Monolith", "Mana Vault", "Llanowar Elves"))
    assert win > 1.0 and win > 2 * max(vault, body)
    assert gain("Kinnan", KIN, "Fabricate") > 0.75                                   # it finds the Monolith
    assert gain("Kinnan", KIN, "Crop Rotation") == 0 and gain("Kinnan", KIN, "Dispel") == 0


def test_the_same_search_is_worth_less_far_from_a_win():
    assert gain("BlueFarm", LANDS[:1], "Vampiric Tutor") < 0.5 < gain("BlueFarm", [TYMNA, *LANDS, "Sol Ring", "Underworld Breach"], "Vampiric Tutor")


# ---- what an answer costs -------------------------------------------------------------------------------------------------
def rules(n):
    return " ".join(CAT.get(n)["rules"]).lower()


def test_the_price_of_an_answer():
    p = {n: price(n, h, rules(n)) for n, h in [("Force of Will", "pitch"), ("Fierce Guardianship", "commander"), ("Commandeer", "pitch"),
                                               ("Mental Misstep", "free"), ("An Offer You Can't Refuse", "mana"), ("Pact of Negation", "pact"),
                                               ("Dispel", "mana")]}
    assert p["Mental Misstep"] < p["Dispel"] < p["Fierce Guardianship"] < p["Force of Will"] < p["Commandeer"]
    assert p["An Offer You Can't Refuse"] > p["Fierce Guardianship"] and p["Pact of Negation"] > p["Force of Will"]
    assert price("Force of Will", "mana", rules("Force of Will")) == p["Fierce Guardianship"]            # no second card


@pytest.mark.parametrize("lands, stack, paid", [(5, 1, True), (2, 1, True), (1, 1, False), (2, 2, False), (0, 1, False)])
def test_a_tax_the_caster_can_pay_stops_nothing(lands, stack, paid):
    """Flusterstorm at a Vampiric Tutor with five lands open; once more for each spell before it."""
    _p, ctx = position({"Sisay": ["Command Tower"] * lands}, kind="priority")
    ctx.view.stack = [item("Sisay", "Vampiric Tutor")] * stack
    assert payable_tax(ctx, "Flusterstorm", ctx.view.stack[0]) is paid
    assert not payable_tax(ctx, "Dispel", ctx.view.stack[0])


def test_a_tax_that_is_paid_still_takes_that_mana():
    """tr-r14 seen-03: RogThras paid Blue Farm's Flusterstorm for Nature's Rhythm with its last mana, and Sisay's stopped it."""
    def share(name, lands, stack=1):
        _p, ctx = position({"Sisay": ["Command Tower"] * lands}, kind="priority")
        ctx.view.stack = [item("Sisay", "Vampiric Tutor")] * stack
        return tax_share(ctx, name, ctx.view.stack[0])
    assert share("Flusterstorm", 1) == share("Dispel", 9) == 1.0
    assert 1.0 > share("Flusterstorm", 2) > share("Flusterstorm", 5) > share("Flusterstorm", 12) > 0
    assert share("Flusterstorm", 5, stack=2) > share("Flusterstorm", 5)


def test_another_players_answer_is_an_answer():
    zenith, theirs = item("RogThras", "Green Sun's Zenith"), item("Sisay", "Fierce Guardianship", ("Green Sun's Zenith", "p1"))
    assert not handled(0, [zenith]) and handled(0, [zenith, theirs])
    back = item("RogThras", "Dispel", ("Fierce Guardianship", "p2"))
    assert not handled(0, [zenith, theirs, back])
    assert handled(0, [zenith, theirs, back, item("Kinnan", "Swan Song", ("Dispel", "p3"))])


# ---- the choice -----------------------------------------------------------------------------------------------------------
def choice(boards, stack, hand, mine=(), goldfish=False, monkey=None):
    part, ctx = position(boards, kind="priority", hand=[(h, "cast") for h in hand], mine=mine, goldfish=goldfish)
    ctx.view.stack = list(stack)
    ctx.view.hand = [NS(name=h, is_land=False, mana_cost=(CAT.get(h) or {}).get("mana_cost"), card=CAT.get(h)) for h in hand]
    monkey.setattr("commander_lab.agents.csi.interact.counters.answer_options",
                   lambda ctx, it, win, pieces=False: [(c, c["name"], "mana") for c in ctx.choices if CAT.get(c["name"])])
    out = part.counter_by_clock(ctx)
    names = {c["id"]: c["name"] for c in ctx.choices}
    return [names[r.action["choice"]] for r in out if r.score > 0], [names[r.action["choice"]] for r in out if r.score < 0], out


def test_the_line_is_countered_and_the_elf_is_not(monkeypatch):
    table = {"Kinnan": KIN, "Sisay": LANDS[:1]}
    yes, no, _ = choice(table, [item("Kinnan", "Basalt Monolith")], ["Swan Song", "Fierce Guardianship"], monkey=monkeypatch)
    assert yes == ["Swan Song"] or yes == ["Fierce Guardianship"]
    yes, no, _ = choice(table, [item("Kinnan", "Llanowar Elves")], ["Fierce Guardianship"], monkey=monkeypatch)
    assert yes == [] and no == ["Fierce Guardianship"]


def test_an_answered_spell_gets_no_second_answer(monkeypatch):
    stack = [item("Kinnan", "Basalt Monolith"), item("Sisay", "Swan Song", ("Basalt Monolith", "p1"))]
    yes, no, _ = choice({"Kinnan": KIN, "Sisay": LANDS[:1]}, stack, ["Fierce Guardianship"], monkey=monkeypatch)
    assert yes == [] and no == ["Fierce Guardianship"]


def test_our_own_line_is_defended(monkeypatch):
    stack = [item("Us", "Basalt Monolith"), item("Sisay", "Swan Song", ("Basalt Monolith", "p1"))]
    yes, _no, out = choice({"Sisay": LANDS[:2]}, stack, ["Dispel"], mine=KIN, monkey=monkeypatch)
    assert yes == ["Dispel"] and out[0].features["csi_level"] == 3
    stack = [item("Us", "Dispel"), item("Sisay", "Swan Song", ("Dispel", "p1"))]
    assert choice({"Sisay": LANDS[:2]}, stack, ["Dispel"], mine=KIN, monkey=monkeypatch)[0] == []


def test_nothing_of_it_in_a_goldfish_game(monkeypatch):
    assert choice({"Kinnan": KIN}, [item("Kinnan", "Basalt Monolith")], ["Swan Song"], goldfish=True, monkey=monkeypatch)[2] == []


# ---- the review of 23 December ----------------------------------------------------------------------------------------------
def test_a_coming_attack_is_not_answered_with_a_counterspell(monkeypatch):
    """Force of Will and Pact of Negation at an Elvish Spirit Guide because an attack was coming."""
    part, ctx = position({"Kinnan": KIN}, kind="priority", hand=[("Force of Will", "cast"), ("Chain of Vapor", "cast")])
    ctx.view.stack = [item("Kinnan", "Elvish Spirit Guide")]
    attack = NS(opponent="Kinnan", score=0.9, why="combat lethal", target="Nyxbloom Ancient", on_stack=False)
    ctx.csi_strategy = NS(name="disrupt", expert="none", threats=[attack])
    ctx.view.active_player = ctx.view.me.name
    assert not any("Force of Will" in r.reason for r in part.stop_win(ctx))
    attack.on_stack, attack.target, attack.score = True, "Elvish Spirit Guide", 1.0
    assert any("Force of Will" in r.reason for r in part.stop_win(ctx))              # a spell on the stack that is the threat


def test_damage_starts_again_with_every_turn():
    """Three pings at Emiel in one player's turn and one in the next, in the same round."""
    part, ctx = position({"Sisay": [(EMIEL, 4, 4), SISAY, *LANDS]}, [("Orcish Bowmasters", PING)])
    ctx.view.active_player = "Kinnan"
    part.aim(ctx)
    before = dict(ctx.memory.csi_damage[1])
    ctx.view.active_player, ctx.req = "Sisay", NS(seq=99)
    part.aim(ctx)
    assert sum(before.values()) == 1 and sum(ctx.memory.csi_damage[1].values()) == 1
    ctx.req = NS(seq=100)
    part.aim(ctx)
    assert sum(ctx.memory.csi_damage[1].values()) == 2                              # the same turn adds up


@pytest.mark.parametrize("spell, by, held", [("Legolas's Quick Reflexes", "removal", True), ("Legolas's Quick Reflexes", "staple", False),
                                             ("Pongify", "removal", False)])
def test_a_card_that_protects_its_target_is_no_removal(spell, by, held):
    part, ctx = position({"Sisay": [(SISAY, 5, 5), DEREVI, *LANDS]}, kind="priority", hand=[(spell, "cast")])
    asks = [Recommendation({"choice": "p90"}, 9.0, "x", by)]
    assert bool(part.small_target_vetoes(ctx, asks, "priority")) is held


@pytest.mark.parametrize("picks, clear, took", [((), "", SISAY), (("Birds of Paradise",), "", "Birds of Paradise"), ((), "p99", "Birds of Paradise")])
def test_the_set_up_leaves_a_target_it_does_not_need_to_aim(picks, clear, took):
    part, ctx = position({"Sisay": [(SISAY, 5, 5), "Ioreth of the Healing House", *LANDS, "Sol Ring", "Birds of Paradise"]}, [("Gilded Drake", DRAKE)])
    ids = {c["name"]: c["id"] for c in ctx.choices}
    ctx.memory.__dict__[coordinator.WIN] = NS(act=NS(step=NS(clear=clear, picks=picks)))
    got, why = coordinator.free_target(NS(csi=NS(interact=part)), ctx, {"choice": ids["Birds of Paradise"]}, "committed set-up: x")
    assert got["choice"] == ids[took] and why.startswith("committed set-up")
    assert aimed(part, ctx) == SISAY


def test_a_spell_that_brings_its_caster_no_nearer_is_let_through():
    """tr-r14: Fabricate with a line already in play, and Grim Monolith with Kinnan 0.8 turns off, are mana to us, not the win."""
    assert gain("Kinnan", [*KIN, "Basalt Monolith"], "Fabricate") < 0.1
    assert gain("Kinnan", [KINNAN, *LANDS, "Sol Ring", "Birds of Paradise"], "Simic Signet") < 0.5
    assert gain("Kinnan", KIN, "Reshape") > 0.75


def test_a_search_may_bring_mana_instead_of_a_piece():
    early = gain("Sisay", ["Command Tower"], "Demonic Tutor")
    assert early > gain("Sisay", ["Command Tower"], "Dispel") and early < 0.5
    assert not read_spell(tuple(CAT.get("Spellseeker")["rules"]), True).found[0][0].brings_mana()


@pytest.mark.parametrize("card, how", [("Mindbreak Trap", ["free"]), ("Flare of Denial", [])])
def test_a_trap_offered_without_its_mana_is_free(card, how):
    """tr-r13b ia-seen-02 Sisay: the engine offers the Trap with every source tapped only when its caster's third spell is on the stack."""
    from commander_lab.agents.csi.interact.answers import answer_options
    _part, ctx = position({"RogThras": [ROG, *LANDS]}, kind="priority", hand=[(card, "cast")])
    spell = {"name": "Basalt Monolith", "controller": "RogThras", "id": "s1", "targets": []}
    ctx.view.stack = [spell]
    ctx.cedh = NS(mana=NS(can_pay=lambda cost: False), statuses=[])
    assert [h for _c, _n, h in answer_options(ctx, spell, False)] == how


# ---- what is still to come ------------------------------------------------------------------------------------------------
def test_an_answer_waits_for_a_better_spell():
    """tr-r15b ia-fresh-05 RogThras 41: the one free counterspell went to a Grim Monolith on turn 2 and none was left for the win. Over 74
    games a seat that asks for this much stops the spell that wins more than ten times as often."""
    def still(n, how="mana", wide=0):
        return still_to_come(n, how, rules(n), wide)
    assert still("Fierce Guardianship", "commander") == still("Flusterstorm") == 1.0 < still("Force of Will", "pitch")
    assert still("Mental Misstep", "free") == still("Dispel") == still("Trickbind") == 0.5 < still("Spell Snare") < 1.0
    assert still("Fierce Guardianship", "commander", wide=3) == 0.8                  # a hand full of them can afford more


def test_it_does_not_wait_with_a_win_or_with_our_own_spell(monkeypatch):
    """The Monolith that wins now, and the answer aimed at our line, are met at the old price; a tutor of the same size two turns off is not."""
    now = {"Kinnan": KIN, "Sisay": LANDS[:1]}
    assert choice(now, [item("Kinnan", "Basalt Monolith")], ["Fierce Guardianship"], monkey=monkeypatch)[0] == ["Fierce Guardianship"]
    far = {"BlueFarm": [TYMNA, *LANDS[:3]], "Sisay": LANDS[:1]}
    size = gain("BlueFarm", far["BlueFarm"], "Demonic Tutor")
    yes, no, _ = choice(far, [item("BlueFarm", "Demonic Tutor")], ["Fierce Guardianship"], monkey=monkeypatch)
    assert price("Fierce Guardianship", "commander", rules("Fierce Guardianship")) < size < 1.0 and yes == [] and no == ["Fierce Guardianship"]
    stack = [item("Us", "Basalt Monolith"), item("Sisay", "Swan Song", ("Basalt Monolith", "p1"))]
    assert choice({"Sisay": LANDS[:2]}, stack, ["Fierce Guardianship"], mine=KIN, monkey=monkeypatch)[0] == ["Fierce Guardianship"]
