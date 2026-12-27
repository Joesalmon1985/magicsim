"""The pieces of a win of ours that is near are not given up for something smaller (csi/own_pieces.py), and the seven cards chosen
together at cleanup are the ones that stay (specialist._keep_seven, bf_keep)."""

import copy
import json
from dataclasses import replace

import pytest

from commander_lab.agents.csi import bf_keep, own_pieces
from commander_lab.agents.csi.model import AState
from tests import rogsi_rows, test_answer_mode as mode
from tests.rogsi_rows import ROOT, me

ROWS = json.loads((ROOT / "tests/fixtures/own-pieces.json").read_text(encoding="utf-8"))
FORCE, ORACLE, PACT, NECRO = "Force of Will", "Thassa's Oracle", "Tainted Pact", "Necropotence"
SEVEN = {"Force of Will", "Gamble", "Simian Spirit Guide", "Tainted Pact", "Thassa's Oracle", "Underground Sea", "Underworld Breach"}


def cards(names, tag="h"):
    return [{"name": n, "id": f"{tag}{i}", "rules": []} for i, n in enumerate(names)]


def ask(row, change=lambda row: None, deck="rogsi"):
    row = copy.deepcopy(row)
    change(row)
    if deck != "rogsi":
        return mode.ask(mode.pilot(deck), row)
    d = rogsi_rows.decide(rogsi_rows.agent(row), row)
    pick = str(d.params.get("choice"))
    return next((str(c.get("name")) for i, c in enumerate(row["legal"]["choices"]) if pick in (str(c.get("id")), str(c.get("index", i)))), "pass")


def hand(row, names):
    """Another hand; a card the row's own hand has keeps its id."""
    ids = {h["name"]: h for h in me(row)["hand"]}
    me(row)["hand"] = [ids.get(n) or {"name": n, "id": f"x{i}", "rules": []} for i, n in enumerate(names)]


# ---- the pitch -------------------------------------------------------------------------------------------------------
def test_a_ready_win_is_not_exiled_for_force_of_will():
    """tr-r17 ia-fresh-02 seat 1 row 170: Oracle and Pact with their mana for the next turn, and Force of Will at Nature's Rhythm."""
    assert ask(ROWS["pitch"]) == "pass"


@pytest.mark.parametrize("names", [
    [FORCE, PACT, ORACLE, "Underground Sea", "Gitaxian Probe"],         # another blue card pays
    [FORCE, ORACLE, "Rite of Flame", "Simian Spirit Guide"],            # no win is near with it
])
def test_the_spell_is_answered_where_no_near_win_pays_for_it(names, monkeypatch):
    from commander_lab.agents.csi.interact.counters import Countering
    monkeypatch.setattr(Countering, "_sure_next", staticmethod(lambda ctx: 0.0))
    assert ask(ROWS["pitch"], lambda row: hand(row, names)) == FORCE


def test_it_is_let_through_where_we_win_first_and_the_answer_guards_that():
    """The first of these hands wins on our next turn, and the search does not win on its caster's next, which is later: Force of Will and the blue card
    it exiles are the two guards of our own win (tr-v9 ia-fresh-09 RogSi row 190)."""
    assert ask(ROWS["pitch"], lambda row: hand(row, [FORCE, PACT, ORACLE, "Underground Sea", "Gitaxian Probe"])) == "pass"


def test_the_piece_goes_when_they_win_now():
    """The same hand against Thassa's Oracle over an empty library: there is no next turn to keep the piece for."""
    def change(row):
        opp = next(p for p in row["observation"]["board"] if p["name"] == "RogThras")
        opp["library_size"] = 0
        row["observation"]["stack"] = [{"name": ORACLE, "controller": "RogThras", "owner": "RogThras", "id": "s1", "mana_cost": "{U}{U}", "rules": []}]
    assert ask(ROWS["pitch"], change) == FORCE


def reading(row, names, field=None, yard=(), deck="hashaton"):
    from commander_lab.agents.generalist.core import Context
    from commander_lab.agents.generalist.view import build_view
    row = copy.deepcopy(row)
    hand(row, names)
    me(row)["graveyard"] = cards(yard, "g")
    if field is not None:
        me(row)["battlefield"] = [{"name": n, "id": f"b{i}", "rules": list(r)} for i, (n, r) in enumerate(field)]
    p = mode.pilot(deck) if deck != "rogsi" else rogsi_rows.agent(row)
    req = mode._replay(row)
    req.player_name = row["player"]
    ctx = Context(req=req, view=build_view(req, p.catalogue), kind="target", catalogue=p.catalogue, valuer=p.valuer, profile=p.profile, config=p.config,
                  memory=p.memory, seat_name=req.player_name)
    ctx.csi_deck = (p.deck_cards, p.commander_names)
    ctx.cedh = p._cedh_state(ctx.view, {})
    return ctx, own_pieces.Reading(ctx)


LANDS = [("Underground Sea", ["{T}: Add {U}.", "{T}: Add {B}."]), ("Tundra", ["{T}: Add {W}.", "{T}: Add {U}."]), ("Scrubland", ["{T}: Add {W}.", "{T}: Add {B}."])]
DACK, STUDY = "Dack Fayden, Helping Hand", "Careful Study"


def test_hashaton_keeps_the_outlet_of_its_win():
    """Careful Study is the only other blue card: it is Hashaton's way to discard Dack."""
    field = [*LANDS, ("Hashaton, Scarab's Fist", []), ("Command Tower", ["{T}: Add one mana of any color in your commander's color identity."])]
    ctx, now = reading(ROWS["mox"], [FORCE, DACK, STUDY], field)
    assert now.turns <= 2 and now.keeps(STUDY) and own_pieces.pitch_takes_a_piece(ctx, FORCE)
    ctx, _ = reading(ROWS["mox"], [FORCE, DACK, STUDY, "Brainstorm"], field)
    assert not own_pieces.pitch_takes_a_piece(ctx, FORCE)


def test_hashaton_imprints_the_card_its_win_does_not_need():
    """tr-r16 ia-seen-03 row 242: Entomb with Reanimate's kind of win two turns away, Copy Enchantment beside it."""
    assert ask(ROWS["mox"], deck="hashaton") == "Copy Enchantment"


def test_a_creature_for_the_graveyard_is_no_loss_there():
    """Dack in the graveyard is what Reanimate wants: discarded he brings the win nearer, exiled he is gone."""
    ctx, now = reading(ROWS["mox"], [DACK, "Reanimate", "Brainstorm"], LANDS[:1])
    assert now.without(DACK, to="graveyard") == 1.0 and now.without(DACK, to="graveyard") < now.turns
    assert not now.keeps(DACK, to="graveyard")


def test_a_replaceable_piece_and_a_lost_win_are_free():
    _, now = reading(ROWS["pitch"], [PACT, "Demonic Consultation", ORACLE, "Underground Sea"], deck="rogsi")
    assert now.turns == 1 and not now.keeps(PACT) and not now.keeps("Demonic Consultation") and now.keeps(ORACLE)
    assert now.keeps(PACT, "Demonic Consultation")
    _, now = reading(ROWS["pitch"], [PACT, "Underground Sea"], yard=[ORACLE], deck="rogsi")
    assert not now.keeps(PACT)


def test_the_four_older_decks_are_read_from_their_own_lines():
    row = json.loads((ROOT / "tests/fixtures/pitched-piece.json").read_text(encoding="utf-8"))["chord"]
    p = mode.pilot()
    assert p.deck == "bluefarm"
    ctx, _ = reading(row, [ORACLE], deck="bluefarm")
    assert {"oracle_pact", "breach_led_brainfreeze"} <= {ln.id for ln in own_pieces.lines(ctx)}


# ---- the discard to hand size ----------------------------------------------------------------------------------------
def test_the_cards_kept_together_stay_to_the_last_discard():
    """tr-r17 ia-fresh-02 seat 1 rows 132 to 139: Gamble, Infernal Plunge and Underworld Breach went although they were three of the seven. The win is as sure
    with Pyroblast in the Guide's place, and an opponent is near (bf_shields.traded)."""
    seven = SEVEN - {"Simian Spirit Guide"} | {"Pyroblast"}
    row = copy.deepcopy(ROWS["cleanup"])
    a, gone = rogsi_rows.agent(row), []
    while len(row["legal"]["choices"]) > 7:
        pick = rogsi_rows.decide(a, row).params["choice"]
        gone.append(next(c["name"] for c in row["legal"]["choices"] if c["id"] == pick))
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["id"] != pick]
    assert not seven & set(gone) and {c["name"] for c in row["legal"]["choices"]} == seven


def test_more_discards_than_cards_outside_the_seven():
    """A hand limit below seven: when only cards of the seven are left there is still an answer."""
    def change(row):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] in SEVEN]
    assert ask(ROWS["cleanup"], change) in SEVEN


def test_a_discard_for_an_effect_is_not_the_cleanup_choice():
    row = copy.deepcopy(ROWS["cleanup"])
    row["observation"]["stack"] = [{"name": "Windfall", "controller": "Sisay", "owner": "Sisay", "id": "s9", "rules": []}]
    a = rogsi_rows.agent(row)
    assert "cleanup: keep" not in (rogsi_rows.decide(a, row).rationale or "")


def test_a_second_copy_goes():
    def change(row):
        hand(row, [*sorted(SEVEN - {"Arcane Signet"}), "Island", "Island", "Island"])
        row["legal"]["choices"] = [{"name": h["name"], "id": h["id"], "index": i, "target_type": "card"} for i, h in enumerate(me(row)["hand"])]
        row["message"] = "Select card to discard (selected 0 of 2, min 2)"
    assert ask(ROWS["cleanup"], change) == "Island"


@pytest.mark.parametrize("necro", [False, True])
def test_the_discards_lie_in_the_graveyard_for_breach(necro):
    s = AState(hand=("Dark Ritual", "Underworld Breach"), sources=(), kit="rogsi", table=object(), battlefield=frozenset({NECRO} if necro else ()))
    assert ("Dark Ritual" in bf_keep._turn(s, ("Underworld Breach",)).graveyard) is not necro
    assert ("Dark Ritual" in bf_keep._turn(replace(s, table=None), ("Underworld Breach",)).graveyard) is not necro      # in a race as well (tr-r23 gf-fresh-22)


def test_the_better_of_two_ways_to_choose_the_seven(monkeypatch):
    """With and without what the discards do in the graveyard: the surer win next turn stands, the plain choice in a tie."""
    held = ("Underworld Breach", "Dark Ritual", ORACLE)
    s = AState(hand=held, sources=(), kit="rogsi", table=object())
    monkeypatch.setattr(bf_keep, "_kept", lambda V, s, hand, n, idle: hand[:2] if s.hand else hand[1:])
    for yard, plain, want in ((0.8, 0.6, held[:2]), (0.6, 0.6, held[1:]), (0.5, 0.6, held[1:])):
        monkeypatch.setattr(bf_keep, "winning", lambda V, s, hand, y=yard, p=plain: y if hand == held[:2] else p)
        assert bf_keep.keep(None, s, held, 2) == want
        assert bf_keep.keep(None, replace(s, table=None), held, 2) == want              # a race: Breach casts from there all the same
    assert bf_keep.keep(None, replace(s, hand=held[1:] + ("Snap",)), held[1:] + ("Snap",), 2) == (ORACLE, "Snap")       # nothing casts from there


# ---- the race ---------------------------------------------------------------------------------------------------------
def test_the_race_is_left_as_it_was():
    """tr-r16 gf-seen-05 seat 2 row 120, the fourth of thirteen discards: no word of this module. Demonic Counsel goes first: Necropotence exiles the discards, and no four card
    types will lie in the graveyard (card_worth.dead)."""
    assert ask(ROWS["race"]) == "Demonic Counsel"
    a = rogsi_rows.agent(ROWS["race"])
    assert a.goldfish and own_pieces.guard(a, None, "target") == []
