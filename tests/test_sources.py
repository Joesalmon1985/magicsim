"""One reading of our mana (part ``sources``): the card model, the shared payer and rogthras' board on the same permanents.

The rows are positions of recorded games in which docs/cedh/architecture/review-2026-12 (B-mana.md, C-planners.md) proved that two models
said different things; what they say now stands beside what the engine did. Then every card of the catalogue that makes mana."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [p for p in (str(ROOT / "scripts"),) if p not in sys.path]

from arch_payers import Seen, ask  # noqa: E402
from commander_lab.agents.csi import model, parts, resources as R, rogthras as rog, state, work  # noqa: E402
from commander_lab.agents.csi.player import CsiPlayer  # noqa: E402
from commander_lab.agents.generalist.view import Perm  # noqa: E402
from commander_lab.catalogue import Catalogue  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402

DATA = json.loads((ROOT / "tests/fixtures/sources.json").read_text(encoding="utf-8"))
CAT = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
CARDS = {c["name"]: c for c in CAT.cards.values()}


@pytest.fixture
def switch(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")

    def to(on):
        monkeypatch.setitem(parts.ON, "sources", on)
    to(False)
    return to


def seen(key, monkeypatch, edit=None):
    """(the pilot, its position) at a recorded row, before anything is planned on it."""
    from agent_replay import request_from_row
    from commander_lab.config import SeatConfig
    from commander_lab.factory import make_player
    d = json.loads(json.dumps(DATA["rows"][key]))
    s, row = d["seat"], d["row"]
    if edit is not None:
        edit(next(b for b in row["observation"]["board"] if b.get("is_you")))
    p = make_player(None, SeatConfig(name=s["name"], type=s["type"], deck=Path("x"), agent_config=ROOT / f"configs/agents/{s['agent']}.toml"), s["seat"], ROOT, None)
    p.on_game_start(SeatInfo(game_id=row["game_id"], seat=s["seat"], name=s["name"], commander=s["commander"], decklist=DATA["decks"][s["decklist"]],
                             deck_name=s["deck_name"], opponents=d["opponents"]))

    def stop(self, ctx, *a, **k):
        raise Seen(ctx)
    monkeypatch.setattr(CsiPlayer, "_committed_win", stop)
    req = request_from_row(row)
    p.on_prompt(req)
    p.memory.__dict__["csi_grown"] = dict(d["grown"])            # what the earlier prompts of the game showed
    with pytest.raises(Seen) as e:
        p.decide(req)
    ctx = e.value.args[0]
    work.begin(ctx.view)
    return p, ctx


def said(key, card, monkeypatch, edit=None):
    p, ctx = seen(key, monkeypatch, edit)
    c = next(c for c in ctx.choices if c.get("name") == card and c.get("action") == "cast")
    got = ask(p, ctx, c, {})
    return got["shared"], got["card"], got["search"]


YES, NO = (True, True, True), (False, False, False)
# (the row, the card): the shared payer, the card model and the win search, with the switch off and on
PROVEN = {
    ("ia-fresh-06 Kinnan 27", "Badgermole Cub"): ((True, False, True), YES),            # paid: Command Tower makes {G} for Kinnan
    ("ia-fresh-06 Kinnan 87", "Crop Rotation"): ((True, False, True), YES),             # paid: the same
    ("gf-fresh-04 Kinnan 11", "Elvish Mystic"): ((True, False, True), YES),             # paid: the same
    ("ia-seen-08 Kinnan 20", "Grim Monolith"): ((True, False, True), YES),              # paid with Elvish Spirit Guide
    ("ia-fresh-13 Sisay 6", "Shang-Chi, Master of Kung Fu"): ((True, False, True), YES),        # paid: Mana Vault and the Guide
    ("ia-seen-10 RogThras 11", "Samut, Tyrant of Naktamun"): ((True, False, True), YES),        # paid: the Guide and Springleaf Drum
    ("gf-seen-05 RogThras 5", "Crop Rotation"): ((True, False, True), YES),             # the Guide pays
    ("ia-seen-18 RogThras 80", "Thrasios, Triton Hero"): ((True, False, True), YES),    # paid: mana given to creatures by Enduring Vitality
    ("gf-seen-04 RogSi 26", "Windfall"): ((True, False, True), YES),                    # Paradise Mantle on Rograkh, in a goldfish game
    ("ia-seen-10 BlueFarm 89", "Professional Face-Breaker"): (YES, YES),                # paid: Simian Spirit Guide was known to all
    ("ia-seen-16 BlueFarm 133", "Tainted Pact"): ((False, True, False), YES),           # paid: a land sacrificed to Rain of Filth's ability
    ("ia-seen-10 BlueFarm 162", "Lotho, Corrupt Shirriff"): ((False, True, False), YES),        # the same
    ("ia-fresh-05 BlueFarm 3", "Mental Misstep"): ((False, True, True), YES),           # paid with 2 life
    ("ia-fresh-09 Sisay 33", "Dismember"): ((False, True, True), YES),                  # paid with 4 life and one mana
    ("ia-fresh-03 RogThras 74", "Valley Floodcaller"): (NO, YES),                       # paid: Wild Growth on our only land of that turn
    ("ia-fresh-05 RogThras 151", "Flesh Duplicate"): ((False, True, False), NO),        # one creature taps for Springleaf Drum or by Cryptolith Rite
    # wanted differences
    ("ia-fresh-05 BlueFarm 105", "Thassa's Oracle"): ((True, False, False), (True, False, False)),      # Cavern of Souls names Wizard: model.pay_typed asks that
    ("ia-seen-09 BlueFarm 297", "Ad Nauseam"): ((True, False, False), (True, False, False)),    # City of Brass would take our last life: a plan never does that
    ("ia-fresh-17 Kinnan 158", "Crop Rotation"): (NO, NO),                              # paid: Stonework Packbeast's {2} filter without {T}, left to the engine
}


@pytest.mark.parametrize("key,card", PROVEN)
def test_recorded_differences(key, card, switch, monkeypatch):
    before, after = PROVEN[key, card]
    assert said(key, card, monkeypatch) == before
    switch(True)
    assert said(key, card, monkeypatch) == after


def test_the_planners_board_counts_the_guide_in_hand(switch, monkeypatch):
    """gf-seen-05: rogthras.pay did not know the Guide, which pays only where nothing else does, once, and not for itself."""
    def board():
        _p, ctx = seen("gf-seen-05 RogThras 5", monkeypatch)
        b = rog.read_board(ctx, 0)
        return b, b.hand["Elvish Spirit Guide"]
    b, guide = board()
    assert rog.pay(b, "{G}") is None and guide not in b.taps
    switch(True)
    b, guide = board()
    assert rog.pay(b, "{G}").entries == [guide]
    assert rog.pay(b, rog._cost_of(b, "Elvish Spirit Guide").replace("{2}", "")) is not None       # the same cost, asked for another card
    alone = rog.Price("{G}")
    alone.of = "Elvish Spirit Guide"
    assert rog.pay(b, alone) is None
    assert rog.mana_per_turn(b) == 0


def test_a_tap_goes_before_a_card_of_the_hand_and_that_before_a_land(switch):
    switch(True)
    land = Perm(id="c", name="City of Brass", controller="Me", rules=["{T}: Add one mana of any color."], is_land=True)
    rows = [R.Source(id="g", name="Elvish Spirit Guide", entry="g", units=(frozenset("G"),), group="g", sac=True, rank=R.GUIDE),
            R.Source(id="c", name="City of Brass", entry="c", units=(R.ANY,), group="c", life=1, land=True, prompt=True),
            R.Source(id="t", name="Swamp", entry="t", units=(frozenset("B"),), group="t", sac=True, rank=R.LAST)]
    assert land.is_land and R.pay("{G}", rows).entries == ["c"]
    assert set(R.pay("{G}{G}", rows).entries) == {"c", "g"}
    assert R.pay("{1}{G}", rows).entries and "t" not in R.pay("{1}{G}", rows).entries


def test_life_pays_a_phyrexian_symbol_only_where_our_life_is_told_and_enough(switch):
    assert R.pay("{U/P}", [], life=40) is None
    switch(True)
    assert R.pay("{U/P}", []) is None
    assert R.pay("{U/P}", [], life=40).life == 2 and R.pay("{U/P}", [], life=2) is None
    blue = [R.Source(id="i", name="Island", entry="i", units=(frozenset("U"),), group="i", land=True)]
    assert R.pay("{U/P}", blue, life=40).entries == ["i"] and not R.pay("{U/P}", blue, life=40).life
    assert R.pay("{1}{B/P}{B/P}", blue, life=40).life == 4 and R.pay("{1}{B/P}{B/P}", blue, life=4) is None


# ---- every card that makes mana ---------------------------------------------------------------------------------------------------------------
DECKS = {d["name"]: d for d in json.loads((ROOT / "data/catalogue/lab-decks-v1.json").read_text(encoding="utf-8"))["decks"]}
SPENT_ON = "its colours pay for some spells only, and the model asks no payment what it is for: {C}, or nothing"
TWO_KINDS = "different mana from one tap: the model's source has one colour, so it counts one mana of either"
WANTED = {
    "Bloom Tender": TWO_KINDS, "Dimir Aqueduct": TWO_KINDS, "Golgari Rot Farm": TWO_KINDS,
    **dict.fromkeys(("Cavern of Souls", "Delighted Halfling", "Ixalli's Lorekeeper", "Secluded Courtyard", "Shang-Chi, Master of Kung Fu", "Unclaimed Territory"), SPENT_ON),
    "Phyrexian Tower": "its {B}{B} costs a creature: turbo.py plays that ability",
    "Talon Gates of Madara": "its {1} for one mana of any colour adds none, and which source feeds it is not the model's to say",
}


def perm(i, name):
    c = CARDS[name]
    return Perm(id=i, name=name, controller="Me", rules=list(c["rules"]), card=c, is_land="Land" in c["types"], is_creature="Creature" in c["types"])


def board(name, deck):
    """`name` with a creature and an Island of ours; the opponents have two lands."""
    ours = [perm("x", name), perm("d", "Ragavan, Nimble Pilferer"), perm("i", "Island")]
    opp = NS(name="O", battlefield=[perm("o", "Underground Sea"), perm("p", "Bayou")], alive=True)
    d = DECKS[deck]
    return NS(view=NS(me=NS(name="Me", battlefield=ours, hand=[], graveyard=[], life=40), opponents=[opp], stack=[], my_turn=True, turn=5), catalogue=CAT, memory=NS(),
              req=NS(observation={"board": [{"is_you": True, "name": "Me", "mana_pool": {}}]}), csi_deck=(tuple(n for _k, n in d["cards"]), d["commanders"]))


def both(name, deck="rogsi"):
    """(colours, amount) by the shared reading, by the model; None: no mana."""
    ctx = board(name, deck)
    rows = [s for s in R.read(ctx) if s.id == "x"]
    src = next((s for s in state.own_sources(ctx)[0] if s.name == name), None)
    cols = set().union(*(s.colours for s in rows)) if rows else set()
    return (cols - ({"C"} if len(cols) > 1 else set()), max(s.amount - s.cost.total for s in rows)) if rows else None, src and (set(src.colours), src.amount)


def test_the_model_and_the_shared_reading_agree_on_every_card(switch):
    switch(True)
    got = {n: both(n) for n in CARDS}
    assert sum(a is not None for a, _b in got.values()) > 120
    assert {n for n, (a, b) in got.items() if a != b} == set(WANTED)


# What the search plays itself it still finds in the model's own table (land_source, rock_source); RogSi and Blue Farm alone plan with it.
TABLE = {
    "bluefarm": {},
    "rogsi": {"Mox Amber": "turbo.amber gives it the colours of our legends", "Phyrexian Tower": "turbo.py plays both abilities",
              "Paradise Mantle": "turbo.fill leaves it out: the mana is the creature's"},
}


@pytest.mark.parametrize("deck", TABLE)
def test_the_table_the_search_plays_from(deck, switch):
    switch(True)
    differ = set()
    s = model.AState(hand=(), sources=(), tax=tuple((n, "{0}") for n in DECKS[deck]["commanders"]) if deck == "rogsi" else ())
    for name in {n for _k, n in DECKS[deck]["cards"]} & set(CARDS):
        if not {"Land", "Artifact"} & set(CARDS[name]["types"]) or name == "Mox Opal":      # metalcraft: model.metalcraft
            continue
        new = both(name, deck)[1]
        old = model.ours(s, model.source_for_permanent(name, CARDS[name], "UBG", CAT), CAT)
        cols = old and set("UBG" if old.colours == "opponents" else old.colours)
        if (old and (cols, old.amount)) != new:
            differ.add(name)
    assert differ == set(TABLE[deck])


@pytest.mark.parametrize("on, cols", [(False, "WUBR"), (True, "UBR")])
def test_what_the_search_plays_makes_our_commanders_colours(switch, on, cols):
    """Command Tower and Arcane Signet in RogSi make no {W}: the position the search foresees is the one that is then read."""
    switch(on)
    s = model.AState(hand=("Command Tower", "Arcane Signet"), sources=(model.Src("Sol Ring", "C", 2),), tax=tuple((n, "{0}") for n in DECKS["rogsi"]["commanders"]))
    s = model.apply(s, model.Act("land", "Command Tower"), CAT)
    s = model.apply(s, model.Act("cast", "Arcane Signet"), CAT)
    got = {x.name: x for x in s.sources}
    assert got["Command Tower"].colours == got["Arcane Signet"].colours == cols
    if on:
        for name in ("Command Tower", "Arcane Signet"):
            assert got[name] in state.own_sources(board(name, "rogsi"))[0]


def test_a_land_foreseen_is_the_land_that_comes(switch):
    """The search's own memory of a position holds only where the source it played and the one then read are one and the same."""
    switch(True)
    for name in ("Exotic Orchard", "Starting Town", "Underground Sea", "Fellwar Stone", "Mana Vault"):
        src = next(s for s in state.own_sources(board(name, "bluefarm"), "UBG")[0] if s.name == name)
        assert src == model.source_for_permanent(name, CARDS[name], "UBG", CAT)


def test_the_guide_never_pays_for_itself(switch, monkeypatch):
    from tests.test_rog_unpaid import chosen
    switch(True)
    assert chosen("r13b-fresh-01-16", monkeypatch) != "Elvish Spirit Guide"          # {2}{G} from Sol Ring and its own green: the engine undoes it
    assert chosen("r13b-fresh-01-16", monkeypatch, ("Tropical Island",)) == "Elvish Spirit Guide"
