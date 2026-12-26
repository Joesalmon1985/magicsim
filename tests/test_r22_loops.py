"""Round 22's loops and digs that a pilot did not see, did not start or did not finish, asked again as they were recorded."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_loops, win_search
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-lines.json").read_text(encoding="utf-8"))
IORETH, MARVIN, SELVALA = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Selvala, Heart of the Wilds"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seen(key, change=None):
    """(the answer, why, the last position the win search was asked about)."""
    got, real = [], win_search.position
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(win_search, "position", lambda *a, **k: got.append(real(*a, **k)) or got[-1])
        pick, why = ask(key, change)
    win_loops._ROLES.pop(("chain", got[-1].name), None)
    return pick, why, got[-1]


# ---- Sisay: mana without end ---------------------------------------------------------------------------------------------------------

def test_the_land_for_the_turn_is_the_outlet_when_nothing_else_kills():
    """F-027: Verdant Catacombs was played, Selvala, Ioreth and Marvin made mana without end that same turn, and Mount Doom stayed in hand."""
    pick, why = ask("the last outlet")
    assert pick == "Mount Doom" and "[win] committed" in why, why


def test_another_land_first_when_the_search_still_finds_the_outlet():
    def found(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Mount Doom"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Mount Doom"]
    pick, why = ask("the last outlet", found)
    assert pick != "Mount Doom" and "[win] committed" in why, why


def _spent(*names):
    def change(row, me):
        for p in me["battlefield"]:
            if p["name"] in names:
                p["tapped"] = True
        gone = {p["id"] for p in me["battlefield"] if p["name"] in names}
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("id") not in gone]
    return change


def test_an_engine_starts_with_a_land_already_spent():
    """F-027: every land was tapped, and Ioreth, who untaps one, was used for nothing."""
    pick, why, pos = seen("every land is spent")
    assert pick == IORETH and "mana without end" in why, why
    acts = win_loops.stock(pos).acts
    lands = {str(p.id) for p in pos.bf if p.is_land}
    assert acts[0].kind == "twiddle" and set(acts[0].targets) <= lands and acts[1].kind == "twiddle" and acts[1].pid != acts[0].pid


def test_no_engine_starts_when_one_of_the_two_is_spent():
    assert "mana without end" not in ask("every land is spent", _spent(IORETH))[1]
    assert "mana without end" not in ask("every land is spent", _spent(MARVIN))[1]


def test_no_engine_starts_from_a_land_of_the_wrong_colour():
    def blue(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] in (IORETH, MARVIN, SELVALA, "Sisay, Weatherlight Captain", "Samut, Hazoret's Champion")] + [
            {"name": "Island", "id": "p901", "tapped": True, "types": ["Land"], "rules": ["{T}: Add {U}."]}]
    assert "mana without end" not in ask("every land is spent", blue)[1]


def test_with_no_legend_left_to_find_cards_are_drawn_towards_the_outlet():
    """Mount Doom is in hand with the land drop used, and Gleaming Splendor no legend: Emiel returns Tataru Taru until it comes."""
    _pick, _why, pos = seen("every land is spent")
    names = []
    for _ in range(20):
        plan = win_loops.stock(pos)
        name = str((plan.acts[-1].picks or [""])[0])
        if plan.acts[-1].kind != "search":
            break
        names.append(name)
        lib, pos = pos.lib, win_loops.enter(pos, name)
        pos.lib = frozenset(lib) - {name}
    assert {"Emiel the Blessed", "Tataru Taru"} <= set(names)
    last = plan.acts[-1]
    assert last.kind == "blink" and next(p.name for p in pos.bf if str(p.id) == last.target) == "Tataru Taru"
    assert win_loops.solve(pos) is None
    drawn = pos.copy()
    drawn.hand, drawn.lib = (*pos.hand, "Gleaming Splendor"), frozenset(pos.lib) - {"Gleaming Splendor"}
    assert "two draws" in win_loops.solve(drawn).why
    pos.lib = frozenset(pos.lib) - {"Gleaming Splendor"}                 # it is in exile: the draws would lead to nothing
    assert win_loops.stock(pos) is None


# ---- RogThras: steps towards its engines ---------------------------------------------------------------------------------------------

def test_an_untap_goes_where_its_own_step_says():
    """The plan went on with "cast Rograkh, Son of Rohgahh", RogSi had one too, and Formidable Speaker untapped that one instead of Gaea's Cradle:
    the engine that was to run the turn after ran two turns later."""
    pick, why = ask("the untap for the land")
    assert pick == "Gaea's Cradle", why


def _without(*names):
    def change(row, me):
        gone = {p["id"] for p in me["battlefield"] if p["name"] in names} | {c["id"] for c in me["hand"] if c["name"] in names}
        me["battlefield"] = [p for p in me["battlefield"] if p["id"] not in gone]
        me["hand"] = [c for c in me["hand"] if c["id"] not in gone]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("id") not in gone]
    return change


def test_a_fetch_land_finds_the_basic_that_earthcraft_untaps():
    """Earthcraft in play, The Unbeatable Squirrel Girl, Spellseeker and Misty Rainforest in hand, and no basic Forest in play: a win that turn, but the
    search of the turn only ever fetched the two lands with the most colours."""
    _pick, why = ask("the basic for Earthcraft")
    assert "set-up for squirrel_vitality_shangchi" in why and "Misty Rainforest -> Forest" in why and "engine that runs this turn" in why, why


def test_without_earthcraft_or_with_the_basic_in_play_the_land_keeps_its_colours():
    assert "-> Forest" not in ask("the basic for Earthcraft", _without("Earthcraft"))[1]

    def basic(row, me):
        me["battlefield"].append({"name": "Forest", "id": "p901", "types": ["Land"], "supertypes": ["Basic"], "subtypes": ["Forest"], "rules": ["{T}: Add {G}."]})
    assert "-> Forest" not in ask("the basic for Earthcraft", basic)[1]


def test_a_search_for_nothing_brings_the_land_that_is_a_creature():
    """F-208: two lands from turn 2 to turn 7, a hand of three-drops, no land among them, and Nature's Rhythm was held."""
    pick, why = ask("two lands and a search")
    assert pick == "Nature's Rhythm" and "Dryad Arbor (X=0)" in why, why


def test_the_search_is_kept_with_a_land_in_hand_or_enough_in_play():
    def drawn(row, me):
        me["hand"].append({"name": "Island", "id": "p901", "rules": ["{T}: Add {U}."]})
        row["observation"]["land_drops_used"] = 1

    def lands(row, me):
        me["battlefield"] += [{"name": "Island", "id": f"p90{i}", "rules": ["{T}: Add {U}."], "tapped": True} for i in (1, 2)]
    assert "X=0" not in ask("two lands and a search", drawn)[1]
    assert "X=0" not in ask("two lands and a search", lands)[1]
