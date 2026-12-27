"""What we cannot pay for is not cast (csi/unpayable.py): casts the engine undid in training round 16, from the seats' own decision
records (tests/fixtures/unpayable.json), and casts it paid for that a coarser count would refuse."""
import copy
import json
from dataclasses import replace

import pytest

from commander_lab.agents.csi import unpayable
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/unpayable.json").read_text(encoding="utf-8"))
SWAMP = {"id": "p990", "name": "Swamp", "tapped": False, "types": ["Land"], "subtypes": ["Swamp"], "rules": ["{T}: Add {B}."]}
PLAINS = {"id": "p991", "name": "Plains", "tapped": False, "types": ["Land"], "subtypes": ["Plains"], "rules": ["{T}: Add {W}."]}


def _row(k):
    return copy.deepcopy(ROWS[k])


def _why(row, casts=0, undone=0):
    ctx = _ctx(_pilot("Hashaton"), row)
    mem = ctx.memory.__dict__
    mem["csi_casts"] = (row["turn"], casts)
    if undone:
        mem["csi_rolled_back"] = {"X": {"turn": row["turn"], "n": undone, "at": {}}}
    return unpayable.reason(ctx, next(c for c in row["legal"]["choices"] if str(c.get("id")) == str(row["decision"]["choice"])))


def test_a_diamond_pays_for_nothing_from_the_hand():
    row = _row("diamond")
    assert "{W}{W}" in _why(row)
    assert _pilot("Hashaton").decide(_request(row)).params["choice"] != row["decision"]["choice"]
    _me(row)["battlefield"] += [PLAINS, dict(PLAINS, id="p992")]
    assert not _why(row)


def test_the_commander_needs_both_its_colours():
    """Chrome Mox (Force of Will: blue) and Mana Confluence for {W}{B}. An opponent's Gran-Gran makes their spells cheaper, not ours."""
    row = _row("commander")
    assert any(p["name"] == "Gran-Gran" for b in row["observation"]["board"] if not b.get("is_you") for p in b["battlefield"])
    assert _why(row)
    _me(row)["battlefield"].append(SWAMP)
    assert not _why(row)


def test_damping_sphere_makes_the_next_spell_dearer():
    row = _row("sphere")
    assert "{2}" in _why(row, casts=2)
    assert not _why(row, casts=0)
    assert not _why(row, casts=2, undone=2), "undone casts are none"


def test_a_cast_undone_while_nothing_can_be_played_is_none():
    """The bridge's word comes with a prompt that no decision sees; the next decision must not count the cast."""
    row = _row("sphere")
    p, key = _pilot("Hashaton"), str(row["decision"]["choice"])
    c = next(c for c in row["legal"]["choices"] if str(c.get("id")) == key)
    p.memory.__dict__.update(csi_casts=(row["turn"], 2), csi_casts_in=(row["turn"], row["active_player"]), csi_cast_try=(c["name"], (), "", key))
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    assert "{2}" in unpayable.reason(ctx, c), "two spells cast before it"
    idle = _row("sphere")
    idle["legal"] = {"response_type": "boolean"}
    idle["observation"]["cancelled"] = {"reason": "no mana source left", "id": key}
    p.on_prompt(_request(idle))
    p.on_prompt(_request(idle))
    assert not unpayable.reason(ctx, c) and p.memory.__dict__["csi_undone"][1] == 1
    idle["observation"]["cancelled"] = {"reason": "no mana source left", "id": "another"}
    p.memory.__dict__.update(csi_undone=None)
    p.on_prompt(_request(idle))
    assert unpayable.reason(ctx, c), "an ability that was undone was no spell"


def test_defense_grid_only_outside_our_turn():
    ctx = _ctx(_pilot("Hashaton"), _row("diamond"))
    ctx.view.me.battlefield[0].rules = ["Each spell costs {3} more to cast except during its controller's turn."]
    assert ctx.view.my_turn and unpayable.tax(ctx, {}) == 0
    ctx.view.active_player = "Kinnan"
    assert unpayable.tax(ctx, {}) == (0 if ctx.view.my_turn else 3)


@pytest.mark.parametrize("key", ["borrowed_paid", "filter"])
def test_what_the_engine_paid_for_stays_allowed(key):
    """A card that is not ours, paid with any type of mana; blue from Stonework Packbeast's {2}, used again and again."""
    assert not _why(_row(key))


def test_a_borrowed_card_still_needs_the_mana():
    assert _why(_row("borrowed"))


def test_a_source_we_cannot_read_leaves_the_cast_allowed():
    row = _row("diamond")
    _me(row)["battlefield"].append({"id": "p993", "name": "Phyrexian Altar", "tapped": False, "types": ["Artifact"],
                                    "rules": ["Sacrifice a creature: Add one mana of any color."]})
    assert not _why(row)


@pytest.mark.parametrize("name", ["Colossal Skyturtle", "Subtlety", "Cloud of Faeries", "Touch the Spirit Realm"])
def test_a_card_with_a_use_from_the_hand_stays_allowed(name):
    """Channel, evoke and cycling come under the same choice as the spell: 28 such uses in training rounds 13 to 15."""
    row = _row("diamond")
    ctx = _ctx(_pilot("Hashaton"), row)
    e = ctx.catalogue.get(name)
    c = {"id": "p980", "name": name, "action": "cast", "mana_cost": e["mana_cost"], "index": 0}
    ctx.view.hand[0].name = name
    ctx.view.hand[1].name = "Brainstorm"            # a blue card for Subtlety's evoke: without one it is no way to pay (tr-r23 ia-seen-16 s3 row 136)
    ctx.req.legal.choices.append(c)
    assert not unpayable.reason(ctx, next(x for x in ctx.choices if x.get("name") == name))


def test_creatures_that_may_help_count_once_the_bridge_can_tap_them():
    """RogThras's Chord of Calling with its lands tapped and fifteen Insects untapped (tr-r16 ia-seen-03 row 1887, undone there)."""
    row = json.loads((ROOT / "tests/fixtures/convoke.json").read_text(encoding="utf-8"))["chord"]
    c = next(c for c in row["legal"]["choices"] if str(c.get("id")) == row["decision"]["choice"])
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    p.on_engine(convoke=False)
    assert unpayable.reason(ctx, c)
    p.on_engine(convoke=True)
    assert not unpayable.reason(ctx, c)


def test_no_card_is_given_up_for_a_spell_nobody_asked_for():
    """RogSi's Snapback under Collector Ouphe was cast by habit (tr-r17 ia-seen-01 row 166): its mana cannot be paid, so the normal choice
    undoes the cast and nothing is lost; the other cost would exile Misdirection for it."""
    row = _row("snapback")
    assert _pilot("RogSi").decide(_request(row)).params["choice"] == row["decision"]["choice"] == "1"


def _costs(row, name="Snapback", hand=None, ours=True):
    """``name`` put in the place of the Snapback of tr-r17 ia-seen-01 row 165 (Collector Ouphe out, no mana for {1}{U})."""
    if not ours:
        row["active_player"] = "BlueFarm"
        for b in row["observation"]["board"]:
            b["is_active"] = b.get("name") == "BlueFarm"
    ctx = _ctx(_pilot("RogSi"), row)
    assert ctx.view.my_turn == ours
    c = next(c for c in ctx.choices if c.get("name") == "Snapback" or c.get("name") == name)
    c["name"] = name
    names = [name] + (["Ad Nauseam", "Misdirection", "The One Ring"] if hand is None else hand)
    ctx.view.hand[:] = [replace(ctx.view.hand[0], name=n) for n in names]
    return unpayable.costs_a_card(ctx, c)


def test_a_spell_whose_mana_cannot_be_paid_costs_a_second_card():
    assert "a blue card" in _costs(_row("snapback_cast"))
    assert not unpayable.reason(_ctx(_pilot("RogSi"), _row("snapback_cast")), {"id": "p18"}), "it can be cast: the other way pays"


def test_it_costs_none_when_mana_pays():
    row = _row("snapback_cast")
    _me(row)["battlefield"] += [{"id": f"p97{n}", "name": "Island", "tapped": False, "types": ["Land"], "subtypes": ["Island"],
                                 "rules": ["{T}: Add {U}."]} for n in (1, 2)]
    assert not _costs(row)


@pytest.mark.parametrize("hand", [[], ["Ad Nauseam", "The One Ring"], ["Snapback"]])
def test_the_card_it_would_exile_must_be_there(hand):
    """Without a blue card beside it nothing is lost; a second Snapback is one."""
    assert bool(_costs(_row("snapback_cast"), hand=hand)) == (hand == ["Snapback"])


def test_two_blue_cards_for_commandeer():
    assert not _costs(_row("snapback_cast"), "Commandeer")
    assert "two blue cards" in _costs(_row("snapback_cast"), "Commandeer", ["Misdirection", "Snapback"])


def test_force_of_negation_only_outside_our_turn():
    assert not _costs(_row("snapback_cast"), "Force of Negation")
    assert _costs(_row("snapback_cast"), "Force of Negation", ours=False)


@pytest.mark.parametrize("name", ["Fierce Guardianship", "Snuff Out", "Mindbreak Trap", "Daze", "Subtlety", "Mystic Remora"])
def test_a_spell_with_a_way_that_takes_no_card_of_the_hand(name):
    """Free with a commander, life, a condition, a land to the hand, evoke, or no other way at all."""
    assert not _costs(_row("snapback_cast"), name)


def test_kinnans_extra_mana_is_of_any_type_the_source_made():
    """Tropical Island for Simic Signet, {G}{U} and one {U} more: {1}{U}{U} (tr-r17 ia-fresh-04 row 71, paid there). Without Kinnan not."""
    row = _row("signet")
    c = next(c for c in row["legal"]["choices"] if c.get("name") == "Force of Negation")
    row["active_player"] = "RogThras"
    assert not unpayable.costs_a_card(_ctx(_pilot("Kinnan"), row), c)
    _me(row)["battlefield"][:] = [p for p in _me(row)["battlefield"] if not p["name"].startswith("Kinnan")]
    assert "a blue card" in unpayable.costs_a_card(_ctx(_pilot("Kinnan"), row), c)


def test_a_source_we_cannot_read_leaves_the_second_card_unknown():
    row = _row("snapback_cast")
    _me(row)["battlefield"].append({"id": "p993", "name": "Phyrexian Altar", "tapped": False, "types": ["Creature"],
                                    "rules": ["Sacrifice a creature: Add one mana of any color."]})
    assert not _costs(row)


def test_an_ability_is_not_paid_with_the_mana_of_what_it_taps():
    """Urza's Saga's {2}, {T} with one Mox beside it (tr-r17 ia-fresh-03 row 37); with a second source it is paid."""
    row = _row("saga")
    c = next(c for c in row["legal"]["choices"] if c["name"] == "Urza's Saga")
    assert "for its ability" in unpayable.reason(_ctx(_pilot("Hashaton"), row), c)
    _me(row)["battlefield"].append({"id": "p970", "name": "Island", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {U}."]})
    assert not unpayable.reason(_ctx(_pilot("Hashaton"), row), c)


# ---- round 22: seven casts the engine undid and nobody refused (F-011) ------------------------------------------------------
R22 = json.loads((ROOT / "tests/fixtures/unpayable-r22.json").read_text(encoding="utf-8"))


def _r22(key, more=()):
    row = copy.deepcopy(R22[key])
    _me(row)["battlefield"] += [{"id": f"p96{i}", "name": n, "tapped": False, "types": ["Land"], "subtypes": [n], "rules": [f"{{T}}: Add {{{c}}}."]}
                                for i, (n, c) in enumerate(more)]
    c = next(c for c in row["legal"]["choices"] if str(c.get("id")) == str(row["decision"]["choice"]))
    return unpayable.reason(_ctx(_pilot("RogSi"), row), c)


@pytest.mark.parametrize("key, lands", [
    ("beseech", [("Swamp", "B")] * 4), ("beseech_2", [("Swamp", "B")] * 4),           # "without paying" is said of the card it finds
    ("betrayal", [("Swamp", "B"), ("Swamp", "B"), ("Island", "U")]), ("betrayal_2", [("Swamp", "B"), ("Swamp", "B"), ("Island", "U")]),      # "Exile {this}." as it resolves
    ("grove", [("Swamp", "B")])])                                                      # it taps itself, and nothing else makes mana
def test_a_cast_of_round_22_that_nothing_paid_is_refused(key, lands):
    assert "nothing of ours can pay" in _r22(key)
    assert not _r22(key, lands), "with the lands for it, it is paid"


def test_another_price_of_its_own_leaves_the_cast_allowed():
    """A card to exile pays for it: the offer is right, the choice of the price was wrong."""
    assert not _r22("snapback_ouphe")


def test_a_card_exiled_for_evoke_leaves_the_tax_to_pay():
    """Endurance in RogSi's turn under RogSi's Defense Grid: evoke was chosen, and the engine undid it for want of {3} (tr-r22 ia-seen-12 s0 row 114)."""
    assert "the {3} it costs more now" in _r22("endurance")
    assert not _r22("endurance", [("Forest", "G")] * 3)


@pytest.mark.parametrize("text, own", [
    ("If you control a commander, you may cast this spell without paying its mana cost.", True),
    ("You may exile a blue card from your hand rather than pay this spell's mana cost.", True),
    ("This spell costs {2} less to cast if it targets a creature you control.", True),
    ("If this spell was bargained, you may cast the exiled card without paying its mana cost if that spell's mana value is 4 or less.", False),
    ("You may cast a spell with mana value 5 or less from your hand without paying its mana cost.", False)])
def test_only_words_about_this_spell_are_another_way_to_pay(text, own):
    assert bool(unpayable.OTHERWISE.search(text)) == own


@pytest.mark.parametrize("text, own", [
    ("Exile {this} from your hand: Add {R}.", True), ("Channel - {1}{W}, Discard this card: Exile target artifact.", True),
    ("During your turn, you may pay {2} and exile this card from your hand face down.", True), ("Draw two cards. Exile {this}.", False)])
def test_a_use_from_the_hand_is_a_cost_and_not_what_a_spell_does(text, own):
    assert bool(unpayable.FROM_HAND.search(text)) == own


@pytest.mark.parametrize("where, rule, refused", [
    ("me", "Channel - {3}{U}, Discard this card: Return target creature. This ability costs {1} less to activate for each legendary creature you control.", True),
    ("me", "Activated abilities you activate cost {2} less to activate.", False),
    ("them", "Activated abilities of creatures you control cost {2} less to activate.", True)])
def test_what_makes_an_ability_cheaper(where, rule, refused):
    """Our Urza's Saga with one Mox beside it: a channel speaks of itself, and an opponent's Training Grounds is not ours."""
    row = _row("saga")
    c = next(c for c in row["legal"]["choices"] if c["name"] == "Urza's Saga")
    seat = _me(row) if where == "me" else next(b for b in row["observation"]["board"] if not b.get("is_you"))
    seat["battlefield"].append({"id": "p971", "name": "Test Grounds", "tapped": False, "types": ["Enchantment"], "rules": [rule]})
    assert bool(unpayable.reason(_ctx(_pilot("Hashaton"), row), c)) == refused
