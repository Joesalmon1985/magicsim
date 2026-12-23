"""What each copy card of the deck may copy, on either side of the table and by its own text; tutors that find a tutor; the rock
loop with Springleaf Drum as its cheap spell; Mana Vault's upkeep offer."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import modules as M
from commander_lab.agents.csi import win_search as W
from tests.test_kin_setup import decided
from tests.test_win_exec import BASALT, CAT, DECK, GRIM, KINNAN, NYX, board, rules

SELVALA, MECH, RITE = "Selvala, Heart of the Wilds", "Imposter Mech", "Cryptolith Rite"
OURS, THEIRS = [KINNAN, NYX, BASALT, "Mystic Remora", "Island"], [SELVALA, "Sol Ring", RITE, KINNAN, "Forest"]


@pytest.mark.parametrize("name,ours,theirs", [
    # Nyxbloom Ancient is an enchantment too; a second legend of ours is never made: their Kinnan is out of reach for all while ours is in play
    ("Clever Impersonator", {NYX, BASALT, "Mystic Remora"}, {SELVALA, "Sol Ring", RITE}),
    ("Phyrexian Metamorph", {NYX, BASALT}, {SELVALA, "Sol Ring"}),
    ("Copy Enchantment", {NYX, "Mystic Remora"}, {RITE}),
    ("Mirrormade", {NYX, BASALT, "Mystic Remora"}, {"Sol Ring", RITE}),
    (MECH, set(), {SELVALA}),
    ("Mirage Mirror", {NYX, BASALT, "Mystic Remora", "Island"}, {SELVALA, "Sol Ring", RITE, "Forest"}),
])
def test_what_each_card_may_copy(name, ours, theirs):
    p = board(OURS, [name], theirs=THEIRS)
    got = {t.name for t in W.copy_targets(p, M.clone(rules(name)))}
    assert got - {"Blocker"} == ours | theirs


def test_the_table_covers_every_copy_card_of_the_deck():
    assert {n for n in DECK if M.clone((CAT.get(n) or {}).get("rules"))} == {
        "Clever Impersonator", "Phyrexian Metamorph", "Copy Enchantment", "Mirrormade", MECH, "Mirage Mirror"}


def test_a_vehicle_taps_at_once_and_a_creature_copy_does_not():
    p = board([KINNAN, "Island", "Forest"], [], theirs=[SELVALA])
    t = W.copy_targets(p, M.clone(rules(MECH)))[0]
    q, r = p.copy(), p.copy()
    mech, clone = W.add_copy(q, rules(MECH), t), W.add_copy(r, rules("Clever Impersonator"), t)
    assert not mech.is_creature and clone.is_creature
    assert [len(s.units) for s in q.sources() if s.key == str(mech.id)] == [2]      # Kinnan's power, not Selvala's owner's board
    assert not [s for s in r.sources() if s.key == str(clone.id)]
    assert "Artifact" in W.add_copy(p.copy(), rules("Phyrexian Metamorph"), t).card["types"]


def test_a_copy_pays_for_one_more_dig_only_when_it_makes_more_than_it_costs():
    dig = next(d for d in [M.digger(rules(KINNAN))])
    short = board([KINNAN, BASALT, NYX, "Breeding Pool"], [MECH], theirs=[SELVALA])
    assert W.more_digs(W._live(short)[0][1], dig) is None      # its own {G}: the only coloured source cast the Mech
    big = board([KINNAN, BASALT, NYX, "Breeding Pool", "Forest"], [MECH], theirs=[SELVALA])
    q = W._live(big)[0][1]
    assert W.more_digs(q, dig).picks == (SELVALA,)
    small = board([KINNAN, BASALT, "Breeding Pool", "Island"], [MECH], theirs=["Llanowar Elves"])
    assert W.more_digs(W._live(small)[0][1], dig) is None
    assert not W.colour_copies(board([KINNAN, BASALT, "Breeding Pool", "Island"], [MECH], theirs=["Blocker"]))


def test_a_found_clone_is_the_best_there_is_or_nothing():
    p = board([KINNAN, NYX, "Island", "Forest"], [], theirs=[SELVALA])
    assert W._entered(p.copy(), "Clever Impersonator").name == NYX
    assert W._entered(board(["Island", "Forest"], [], theirs=()), "Clever Impersonator") is None      # a 0/0 dies


CREATURE_TUTORS = {"Chord of Calling": True, "Nature's Rhythm": True, "Finale of Devastation": True,
                   "Green Sun's Zenith": False, "Invasion of Ikoria": False}       # Trophy Mage is blue and a Human


@pytest.mark.parametrize("name,reaches", CREATURE_TUTORS.items())
def test_a_tutor_that_finds_a_tutor(name, reaches):
    p = board([KINNAN, "Forest", "Breeding Pool", "Tropical Island", "Yavimaya Coast", "City of Brass", "Mana Confluence", "Ancient Tomb"], [name])
    chains = [(st, q) for st, q in W._tutor_moves(p, {"rock"}) if st.picks == ("Trophy Mage", BASALT)]
    assert bool(chains) == reaches
    for st, q in chains:
        assert st.x == 3 and BASALT in q.hand and "Trophy Mage" in {b.name for b in q.bf} and not {BASALT, "Trophy Mage"} & q.lib


def test_every_tutor_chain_of_the_deck_is_in_the_table():
    chained = {n for n in DECK if any(len(a) > 1 for t in M.tutors(CAT.get(n)) for a in W._aims(board([]), t, n, {"rock"}))}
    assert chained == {n for n, ok in CREATURE_TUTORS.items() if ok}


def test_the_chain_needs_what_it_finds():
    lib = [n for n in DECK if n != BASALT]
    p = board([KINNAN, "Forest", "Breeding Pool", "Tropical Island", "Yavimaya Coast", "City of Brass", "Mana Confluence"], ["Chord of Calling"], lib=lib)
    assert not [1 for st, _q in W._tutor_moves(p, {"rock"}) if st.picks[:1] == ("Trophy Mage",) and BASALT in st.picks]


def test_the_drum_is_a_cheap_spell_and_no_more():
    bf = [KINNAN, NYX, "Hullbreaker Horror", "Arcane Signet", "Springleaf Drum"]
    assert W.rock_loop(board(bf))[:2] == ("Arcane Signet", "Springleaf Drum")
    assert W.rock_loop(board([b for b in bf if b not in (NYX, KINNAN)])) is None      # one mana for three


def test_the_vault_is_paid_when_it_makes_more():
    rich = board([KINNAN, NYX, "Mana Vault", "Island", "Forest"], tapped=["Mana Vault"])
    assert {p.name: p.tapped for p in K.vault_paid(rich).bf}["Mana Vault"] is False
    assert K.vault_paid(board([KINNAN, "Mana Vault", "Island", "Forest"], tapped=["Mana Vault"])) is None    # two mana, not four
    assert GRIM not in {p.name for p in rich.bf}


def test_mana_of_any_colours_is_split_for_this_dig_and_the_next():
    _got, d, _perm = decided("their-selvala-splits")
    assert d.params["amounts"] == [0, 1, 0, 0, 2]           # W U B R G; it was three blue, and no second dig


def test_a_dig_leaves_the_rock_that_stays_tapped():
    bf = [KINNAN, "Boseiju, Who Endures", "Breeding Pool", "Sol Ring", GRIM, "Forest", "Island"]
    grim = next(str(b.id) for b in board(bf).bf if b.name == GRIM)
    digs = [st for st, _q in K._look_moves(board(bf, land_drop=False)) if st.kind == "dig"]
    assert any(grim not in st.pay.used for st in digs)
    poor = [st for st, _q in K._look_moves(board(bf[:5], land_drop=False)) if st.kind == "dig"]
    assert poor and all(grim in st.pay.used for st in poor)     # seven mana only with it


@pytest.mark.parametrize("name,theirs,held", [
    ("Copy Enchantment", [], True), ("Copy Enchantment", [RITE], False), ("Copy Enchantment", ["Rhystic Study"], False),
    ("Phyrexian Metamorph", ["Rograkh, Son of Rohgahh"], True), ("Phyrexian Metamorph", ["Rograkh, Son of Rohgahh", "Sol Ring"], False),
    ("Imposter Mech", ["Noble Hierarch"], False), ("Imposter Mech", ["Rograkh, Son of Rohgahh"], True),
])
def test_a_copy_card_waits_for_something_worth_copying(name, theirs, held, monkeypatch):
    p = board(["Island"], [name], theirs=theirs)
    monkeypatch.setattr(K, "_pos", lambda ctx: p)
    spec = SimpleNamespace(rec=lambda action, value, why, **k: (action, value))
    ctx = SimpleNamespace(choices=[{"id": "h1", "name": name, "action": "cast"}, {"id": "h2", "name": "Sol Ring", "action": "cast"}])
    assert K._nothing_to_copy(spec, ctx) == ([({"choice": "h1"}, -1000.0)] if held else [])
    p.goldfish = False                              # with opponents who fight back a body may be worth it
    assert bool(K._nothing_to_copy(spec, ctx)) == (held and not theirs)


def test_a_clone_found_by_no_plan_copies_the_best_there_is(monkeypatch):
    p = board([KINNAN, "Island"], [], theirs=["Rograkh, Son of Rohgahh", "Sol Ring"])
    monkeypatch.setattr(K, "_pos", lambda ctx: p)
    memory: dict = {}
    monkeypatch.setattr(K, "_mem", lambda ctx: memory)
    spec = SimpleNamespace(rec=lambda action, value, why, **k: (action, value))
    offered = [{"id": "t1", "name": "Rograkh, Son of Rohgahh"}, {"id": "t2", "name": "Sol Ring"}]
    stack = [{"name": KINNAN, "ability_text": "{5}{G}{U}: Look at the top five cards of your library.", "owner": "Kinnan"}]

    def asked(kind, message, turn=3):
        return K._what_to_copy(spec, SimpleNamespace(kind=kind, req=SimpleNamespace(message=message), choices=offered, catalogue=CAT,
                                                     view=SimpleNamespace(turn=turn, stack=stack, me=SimpleNamespace(name="Kinnan"))))
    assert asked("target", "Select a nonland permanent") == []                  # nobody said a clone asks: another card's target
    assert asked("ask", "Use effect of Clever Impersonator?") == []
    assert asked("target", "Select a nonland permanent") == [({"choice": "t2"}, 900.0)]
    assert asked("target", "Select a nonland permanent") == []                  # answered once
