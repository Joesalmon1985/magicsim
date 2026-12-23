"""The threat clock (csi/interact/lines.py, clock.py): who is close to winning, from what everyone can see."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact import clock
from commander_lab.agents.csi.interact.lines import lines, read
from commander_lab.agents.generalist.view import build_view
from commander_lab.catalogue import Catalogue

CAT = Catalogue.load("data/catalogue/lab-decks-v1.json")
SISAY, KINNAN, DEREVI, EMIEL = "Sisay, Weatherlight Captain", "Kinnan, Bonder Prodigy", "Derevi, Empyrial Tactician", "Emiel the Blessed"
LANDS = ["Command Tower"] * 5


def card(name, n, power=None):
    c = CAT.get(name) or {}
    d = {"id": f"p{n}", "name": name, "rules": list(c.get("rules") or [])}
    if "Creature" in (c.get("types") or []):
        d.update(power=str(c.get("power") if power is None else power), toughness=str(c.get("toughness")))
    return d


def view(seats, me=()):
    """seats: {name: (commanders in the command zone, battlefield, hand size)} or a dict with more keys."""
    board, n = [{"name": "Us", "is_you": True, "life": 40, "battlefield": [card(x, 900 + i) for i, x in enumerate(me)], "commanders": [],
                 "hand": [{"id": "p1", "name": "Thassa's Oracle"}]}], 10
    for name, (zone, bf, hand, *more) in seats.items():
        cards = []
        for x in bf:
            n += 1
            cards.append(card(*((x[0], n, x[1]) if isinstance(x, tuple) else (x, n))))
        board.append({"name": name, "life": 40, "commanders": list(zone), "battlefield": cards, "hand_size": hand, "library_size": 80,
                      "graveyard": [{"name": g} for g in (more[0] if more else [])]})
    return build_view(NS(observation={"board": board}, player_name="Us", turn=4, step="", active_player="Us"), CAT)


def read_one(zone, bf, hand=4, gy=(), commanders=(KINNAN,)):
    return clock.clocks(view({"A": (zone, bf, hand, gy)}), CAT, {"A": commanders})[0]


@pytest.mark.parametrize("name, job", [
    (EMIEL, "blink"), (DEREVI, "untaps on entering"), ("Bloom Tender", "taps for many"), ("Gaea's Cradle", "taps for many"),
    ("Selvala, Heart of the Wilds", "taps for many"), ("Tyvar, Jubilant Brawler", "abilities at once"), (KINNAN, "multiplies mana"),
    ("Basalt Monolith", "untaps itself for 3"), ("Enduring Vitality", "creatures make mana"), ("Cryptolith Rite", "creatures make mana")])
def test_a_card_is_read_by_what_it_does(name, job):
    assert job in read(tuple(CAT.get(name)["rules"])).jobs


@pytest.mark.parametrize("name", ["Springleaf Drum", "Birds of Paradise", "Command Tower", "Lotus Petal", "Rhystic Study", "Mox Diamond"])
def test_ordinary_cards_have_no_job_in_a_line(name):
    c = read(tuple(CAT.get(name)["rules"]))
    assert not c.jobs and c.fetch is None and c.dig is None


def test_a_card_no_catalogue_knows_is_read_the_same_way():
    c = read(("{2}, {T}: Search your library for an artifact card, put that card onto the battlefield, then shuffle.",))
    assert c.fetch and c.fetch.mana == 2 and c.fetch.finds(CAT.get("Basalt Monolith")) and not c.fetch.finds(CAT.get(EMIEL))
    assert read(("{1}, {T}, Sacrifice {this}: Search your library for a basic land card, put that card onto the battlefield tapped.",)).fetch is None
    assert read(("{1}, {T}, Sacrifice {this}: Search your library for an artifact card, put it onto the battlefield.",)).fetch is None   # once


def test_every_line_has_its_pieces_and_no_piece_stands_for_two():
    by = {ln.id: ln for ln in lines(CAT)}
    assert {"oracle_consultation", "kinnan_basalt", "derevi_emiel_bloomtender", "selvala_tyvar_emiel", "squirrel_girl_earthcraft"} <= set(by)
    assert not any(s.fits("Gaea's Cradle", read(tuple(CAT.get("Gaea's Cradle")["rules"]))) for s in by["kinnan_basalt"].slots)


def test_a_commander_that_fetches_the_pieces_is_a_threat_before_any_piece_shows():
    sisay = read_one([], [(SISAY, 5), *LANDS, "Sol Ring", "Birds of Paradise", "Bloom Tender"], commanders=(SISAY,))
    other = read_one([], ["Tymna the Weaver", *LANDS, "Sol Ring", "Birds of Paradise", "Bloom Tender"], commanders=("Tymna the Weaver",))
    assert sisay.turns < clock.NEAR < other.turns


def test_the_same_commander_without_mana_is_not():
    assert read_one([], [(SISAY, 2), "Command Tower", "Forest"], commanders=(SISAY,)).turns > 2 * clock.NEAR
    assert read_one([SISAY], LANDS[:3]).turns > 2 * clock.NEAR


def test_a_line_in_play_is_past_waiting_and_an_artifact_lock_holds_it():
    v = {"A": ([], [KINNAN, "Basalt Monolith", *LANDS], 3)}
    assert clock.clocks(view(v), CAT, {"A": (KINNAN,)})[0].turns < 0
    assert clock.clocks(view(v, me=["Collector Ouphe"]), CAT, {"A": (KINNAN,)})[0].turns > 0


def test_the_commander_in_the_command_zone_is_a_piece_and_costs_its_mana():
    zone = read_one([KINNAN], ["Basalt Monolith", *LANDS])
    none = read_one(["Tymna the Weaver"], ["Basalt Monolith", *LANDS], commanders=())
    assert zone.turns < clock.NEAR < none.turns and "command zone" in zone.why


def test_more_cards_in_hand_and_more_mana_bring_the_win_nearer():
    a = [read_one([], [KINNAN, *LANDS], hand=h).turns for h in (0, 3, 7)]
    assert a[0] > a[1] > a[2]
    assert read_one([], [KINNAN, *LANDS[:1]]).turns > read_one([], [KINNAN, *LANDS]).turns


def test_only_what_everyone_sees_is_read():
    """The opponents' hands are a number; our own hand and a board without rules text change nothing."""
    v = view({"A": ([], [KINNAN, *LANDS], 4)})
    was = [c.record() for c in clock.clocks(v, CAT, {"A": (KINNAN,)})]
    v.hand = []
    v.me.graveyard = [{"name": "Basalt Monolith"}]
    assert [c.record() for c in clock.clocks(v, CAT, {"A": (KINNAN,)})] == was


def test_a_permanents_danger_is_what_goes_with_it():
    v = view({"A": ([], [(SISAY, 5), "Ioreth of the Healing House", *LANDS, "Sol Ring", "Bloom Tender"], 4),
              "B": ([], ["Tymna the Weaver", *LANDS[:3]], 4)})
    d = clock.dangers(v, CAT, commanders={"A": (SISAY,), "B": ("Tymna the Weaver",)})
    name = {p.id: p.name for o in v.opponents for p in o.battlefield}
    order = [name[i] for i in sorted(d, key=lambda k: -d[k])]
    assert order[0] == SISAY and d[next(i for i in d if name[i] == "Tymna the Weaver")] < 0.1 < max(d.values())


def test_a_land_that_is_one_of_many_is_worth_less_than_a_piece():
    v = view({"A": ([], [KINNAN, "Basalt Monolith", *LANDS], 4)})
    name = {p.id: p.name for p in v.opponents[0].battlefield}
    d = clock.dangers(v, CAT, commanders={"A": (KINNAN,)})
    assert min(x for i, x in d.items() if name[i] in (KINNAN, "Basalt Monolith")) > max(x for i, x in d.items() if name[i] in LANDS)


def test_goldfish_reads_no_clock():
    from commander_lab.agents.csi.interact import Interaction
    v = view({"A": ([], [KINNAN, "Basalt Monolith"], 3)})
    ctx = NS(view=v, catalogue=CAT)
    assert Interaction(NS(goldfish=True)).read_clock(ctx) == []
    assert Interaction(NS(goldfish=False, info=None)).read_clock(ctx)[0]["seat"] == "A"


def test_what_is_read_from_a_catalogue_goes_with_it():
    """A pooled process plays many games, each with its own catalogue: none may see another's lines."""
    import gc
    import weakref
    from dataclasses import replace
    small = replace(CAT, cards={k: v for k, v in CAT.cards.items() if v["name"] != EMIEL})
    slot = next(s for ln in lines(CAT) for s in ln.slots if s.name == EMIEL)
    five = frozenset("WUBRG")
    from commander_lab.agents.csi.interact.lines import fillers
    assert EMIEL in {n for n, _c in fillers(CAT, slot, five)} and EMIEL not in {n for n, _c in fillers(small, slot, five)}
    gone = weakref.ref(small)
    del small
    gc.collect()
    assert gone() is None


# ---- a commander another player holds ---------------------------------------------------------------------------------------
def test_a_stolen_commander_is_not_castable_and_a_copy_of_the_card_changes_nothing():
    """tr-r15 ia-seen-04 RogThras 110: Kinnan under RogThras's Gilded Drake still counted in Kinnan's command zone."""
    from commander_lab.agents.csi.interact import clock
    from tests.test_aim import CAT, position
    kinnan, lands = "Kinnan, Bonder Prodigy", ["Command Tower", "Forest", "Island", "Birds of Paradise"]

    def turns(played, zone):
        _p, ctx = position({"Kinnan": lands, "RogThras": [*lands, kinnan]}, kind="priority")
        k, r = ctx.view.opponents
        k.commanders = [kinnan] if zone else []
        held = next(p for p in r.battlefield if p.name == kinnan)
        held.rules = [*held.rules, *(["Commander 1 time played from the command zone."] if played else [])]
        return next(c.turns for c in clock.clocks(ctx.view, CAT, {"Kinnan": (kinnan,)}) if c.opponent == "Kinnan")
    assert turns(True, False) > turns(False, False) + 0.5          # held by RogThras
    assert turns(False, False) == turns(True, True)                # RogThras's own card of that name; theirs is in the command zone


def test_the_holder_of_a_stolen_commander_stays_the_deck_it_is():
    """RogThras with Kinnan's commander read as a Kinnan deck, and a removed one went to RogThras's command zone."""
    from commander_lab.agents.csi.interact import clock
    from tests.test_aim import CAT, OPP, position
    kinnan = "Kinnan, Bonder Prodigy"
    _p, ctx = position({"RogThras": ["Forest", kinnan]}, kind="priority")
    held = next(p for p in ctx.view.opponents[0].battlefield if p.name == kinnan)
    held.is_commander = True
    seat = clock.seat_of(ctx.view.opponents[0], CAT, tuple(OPP["RogThras"].split(" + ")))
    assert seat.deck == "rogthras" and kinnan not in {p.name for p in clock.without(seat, str(held.id)).command}


def test_a_new_deck_is_not_read_as_the_old_one_with_its_commander():
    """Rograkh with Silas Renn is RogSi, not RogThras."""
    from commander_lab.agents.csi.interact import clock
    from tests.test_aim import CAT
    rog = "Rograkh, Son of Rohgahh"
    assert clock._deck({rog, "Thrasios, Triton Hero"}, CAT) == "rogthras"
    assert clock._deck({rog, "Silas Renn, Seeker Adept"}, CAT) == "rogsi" and clock._deck({HASHATON}, CAT) == "hashaton"


# ---- the lines of RogSi and Hashaton (data/csi/six-lines.toml) ----------------------------------------------------------------
HASHATON, DACK = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand"
ROGSI = ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept")


def six(seat, board, yard=(), hand=7, monkeypatch=None):
    from commander_lab.agents.csi.interact import clock
    from tests import test_aim
    monkeypatch.setitem(test_aim.OPP, "RogSi", " + ".join(ROGSI))
    monkeypatch.setitem(test_aim.OPP, "Hashaton", HASHATON)
    _p, ctx = test_aim.position({seat: board}, kind="priority")
    o = ctx.view.opponents[0]
    o.graveyard, o.hand_size = [{"name": n} for n in yard], hand
    return o, clock.clocks(ctx.view, test_aim.CAT, {seat: tuple(test_aim.OPP[seat].split(" + "))})[0]


def test_hashaton_is_near_once_the_outlet_or_dack_is_there(monkeypatch):
    lands = ["Underground Sea", "Watery Grave"]

    def turns(*more, yard=()):
        return six("Hashaton", [*lands, *more], yard, monkeypatch=monkeypatch)[1].turns
    plain = turns(HASHATON)
    assert turns(HASHATON, "Lion's Eye Diamond") < 1.0 < plain and turns(HASHATON, "The Underworld Cookbook", "Command Tower") < 1.0
    assert turns(yard=(DACK,)) < 1.0 and turns(yard=("Grand Abolisher",)) == turns()       # only Dack in the graveyard counts


def test_a_discarded_piece_is_nothing_a_counterspell_waits_for(monkeypatch):
    _o, c = six("Hashaton", [HASHATON, "Lion's Eye Diamond", "Underground Sea"], monkeypatch=monkeypatch)
    assert c.line == "hashaton_diamond" and c.missing == ()


def test_rogsi_wins_from_one_card_and_the_spell_itself_is_the_win(monkeypatch):
    from commander_lab.agents.csi.interact import clock
    from commander_lab.agents.csi.interact.resolve import worth
    from tests.test_aim import CAT
    o, c = six("RogSi", ["Underground Sea", "Watery Grave", "Command Tower", "Mana Vault"], monkeypatch=monkeypatch)
    assert c.line == "ad_nauseam" and c.turns < 1.0
    o.life = 18                                              # too little life for enough cards
    assert clock.read_seat(clock.seat_of(o, CAT, ROGSI), CAT).line != "ad_nauseam"
    o.life = 40
    assert worth(o, "Ad Nauseam", CAT, ROGSI).turns < 0 < worth(o, "Night's Whisper", CAT, ROGSI).turns


def test_the_new_lines_belong_to_their_decks_alone(monkeypatch):
    """Blue Farm has every colour of them and none of the cards."""
    from commander_lab.agents.csi.interact import clock, lines
    from tests.test_aim import CAT, OPP, position
    _p, ctx = position({"BlueFarm": ["Underground Sea", "Command Tower"]}, kind="priority")
    seat = clock.seat_of(ctx.view.opponents[0], CAT, tuple(OPP["BlueFarm"].split(" + ")))
    new = [ln for ln in lines.lines(CAT) if ln.only]
    assert len(new) >= 8 and all(clock._line(seat, ln, 5.0, CAT, False) is None for ln in new)
    assert lines.hand_mana(CAT, "bluefarm") == 0.0 < lines.hand_mana(CAT, "rogsi")
