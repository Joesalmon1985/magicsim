"""What round 22's games showed about mana, reserves and development."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import own_draws, unpayable, validate
from commander_lab.agents.csi.interact.keep import Keeping
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-develop.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def more(me, name, n, **over):
    """`n` more copies of a permanent of ours."""
    p = next(x for x in me["battlefield"] if x["name"] == name)
    me["battlefield"] = me["battlefield"] + [{**p, "id": f"{p['id']}x{i}", "tapped": False, **over} for i in range(n)]


def test_no_tax_is_paid_with_the_mana_of_a_verified_win():
    assert ask("tax and Breach")[0] == "no"                 # F-004, ia-seen-09 row 252: City of Brass paid it, not the floating mana
    assert ask("tax and Consultation")[0] == "no"           # F-004, ia-seen-16 row 135: Tainted Pact resolved without the Oracle it was cast for
    assert ask("taxes in a fight")[0] == "no"               # F-004, ia-fresh-13 row 132: answers of both sides on the stack

    def rich(row, me):
        more(me, "Badlands", 1)
        more(me, "City of Brass", 2)
    assert ask("tax and Breach", rich)[0] == "yes"          # the win is whole whichever source pays


def test_the_commander_still_to_be_cast_is_a_play_the_tax_waits_for():
    assert ask("tax before Kinnan")[0] == "no"              # F-004, ia-seen-18 row 163

    def late(row, me):
        more(me, "Ancient Tomb", 2)
    assert ask("tax before Kinnan", late)[0] == "yes"


def test_what_the_mana_does_not_pay_is_not_chosen():
    assert "Exile a blue card" in ROWS["Snapback under Ouphe"]["rows"][-1]["legal"]["choices"][0]["description"]
    assert ask("Snapback under Ouphe")[0] == "0"                                    # F-011: Chrome Mox was counted under Collector Ouphe
    assert ask("ritual without its colour")[0] != "Culling the Weak"                # F-011: "Add {B}{B}{B}{B}." was read as another way to pay
    assert "Beseech" not in ask("Treasure pays or is given up")[0]                  # F-011: the Treasure was both a payment and the bargain

    def unlocked(row, me):
        for seat in row["observation"]["board"]:
            seat["battlefield"] = [p for p in seat["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in me["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "RESTRICT" not in str(r)]
            if p["name"] == "Tundra":
                p["tapped"] = False
    assert ask("Snapback under Ouphe", unlocked)[0] == "1"                          # with the mana there no card is given up

    assert unpayable.KEYWORD.match("Evoke {1}{W}") and unpayable.KEYWORD.match("Overload {6}{U}")

    def second(row, me):
        more(me, "Treasure Token", 1)
    assert "Beseech" in ask("Treasure pays or is given up", second)[0]              # one pays, the other is the bargain


def test_no_mana_untaps_a_vault_that_may_not_be_used():
    assert ask("Vault under Ouphe")[0] == "no"                                      # F-242

    def free(row, me):
        for seat in row["observation"]["board"]:
            seat["battlefield"] = [p for p in seat["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in me["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "RESTRICT" not in str(r)]
    assert "cannot be activated" not in ask("Vault under Ouphe", free)[1]           # then it is a question of what the mana is for


def test_a_commander_that_costs_only_its_tax_leaves_the_mana_to_better_cards(monkeypatch):
    held, plain = [], Keeping.keep_mana

    def watch(self, ctx, recs):
        out = plain(self, ctx, recs)
        held.extend(r.reason for r in out)
        return out
    monkeypatch.setattr(Keeping, "keep_mana", watch)
    assert "Rograkh" not in ask("taxed Rograkh")[0]
    assert any("Springheart Nantuko and Snap need that mana" in x for x in held)    # F-074: they are both paid without him
    held.clear()

    def rich(row, me):
        if any(p["name"] == "Island" for p in me["battlefield"]):
            more(me, "Island", 4)
    ask("taxed Rograkh", rich)
    assert not any("tax alone" in x for x in held)                                  # enough for all three

    assert "Rograkh" not in ask("Rograkh countered")[0]                             # F-074: his second cast costs {2}, it is not free


def test_a_rising_upkeep_does_not_take_the_turn():
    assert ask("Remora at two")[0] == "no"                                          # F-218: eight cards in hand, and nothing could be cast
    assert ask("Remora at three")[0] == "no"

    def rich(row, me):
        for name in ("Tropical Island", "Tundra"):
            if any(p["name"] == name for p in me["battlefield"]):
                more(me, name, 5)
    assert ask("Remora at two", rich)[0] == "yes"                                   # every play stays payable
    assert ask("Remora at three", rich)[0] == "yes"


def test_nothing_more_is_spent_under_an_oracle_that_wins():
    assert ask("Oracle on the stack")[0] == "no"                                    # F-046: Mystical Tutor escaped twice for nothing

    def gone(row, me):
        row["observation"]["stack"] = []
    assert ask("Oracle on the stack", gone)[0] == "Mystical Tutor"                  # no Oracle waits: something has to be found


ON_STACK = {"name": own_draws.ORACLE, "controller": "Us"}
ENDURANCE = {"name": "Endurance", "controller": "Them", "ability_text": "When Endurance enters, up to one target player puts all the cards from their "
             "graveyard on the bottom of their library in a random order."}


@pytest.mark.parametrize("stack, library, goldfish, waits", [
    ([ON_STACK], 0, 0, True),
    ([ON_STACK], 2, 0, True),                                                        # her own two blue symbols
    ([ON_STACK], 3, 0, False),
    ([ON_STACK], 0, 1, False),                                                       # goldfish stays as it was
    ([ON_STACK, {"name": "Swan Song", "controller": "Them", "targets": [{"name": own_draws.ORACLE}]}], 0, 0, False),
    ([ON_STACK, ENDURANCE], 0, 0, False),                                            # our graveyard would be our library again
    ([{**ON_STACK, "ability_text": "look at the top X cards of your library"}, ENDURANCE], 0, 0, False),
    ([ON_STACK, {"name": "Mystic Remora", "controller": "Them", "ability_text": "you may draw a card unless that player pays {4}"}], 0, 0, True),
])
def test_the_oracle_needs_nothing_more_unless_something_can_stop_her(stack, library, goldfish, waits):
    me = SimpleNamespace(name="Us", library_size=library, battlefield=[])
    ctx = SimpleNamespace(kind="priority", choices=[{"id": "p1", "name": "Mystical Tutor", "action": "cast"}], catalogue=planning.CAT,
                          view=SimpleNamespace(stack=stack, me=me))
    spec = SimpleNamespace(p=lambda key, default=None: goldfish if key == "csi_goldfish" else default, rec=lambda action, score, why, **more: score)
    assert bool(own_draws.won_already(spec, ctx)) is waits


def test_a_land_that_answers_stays_in_hand():
    assert ask("Otawara beside a fetch")[0] == "Flooded Strand"                     # F-080: the fetch pays for the same
    assert ask("Otawara on turn one")[0] == "Tolaria West"
    assert ask("Diamond asks for Otawara")[0] == "no"

    def spare(row, me):
        me["hand"] = [*me["hand"], {**next(h for h in me["hand"] if h["name"].startswith("Otawara")), "id": "p999", "name": "Forest"}]
    assert ask("Diamond asks for Otawara", spare)[0] == "Mox Diamond"               # a Forest is given up instead


def test_a_colourless_land_and_a_rock_spare_the_land_that_answers():
    assert ask("Drum makes the blue")[0] == "Emergence Zone"                        # F-080, ia-seen-10 row 6: it pays for Springleaf Drum, Rograkh taps for it

    def no_drum(row, me):
        me["hand"] = [h for h in me["hand"] if h["name"] != "Springleaf Drum"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Springleaf Drum"]
    assert ask("Drum makes the blue", no_drum)[0] == "Otawara, Soaring City"


@pytest.mark.parametrize("key", ["only blue land", "Swan Song held up"])
def test_a_land_that_answers_is_played_for_the_blue_nothing_else_makes(key):
    # ia-fresh-06 row 3: Thrasios came on turn three with it; ia-seen-15 row 35: Godless Shrine pays for nothing, Otawara for Swan Song
    assert ask(key)[0] == "Otawara, Soaring City"


def test_a_land_that_answers_waits_where_its_mana_is_for_nothing():
    def no_use(row, me):
        me["hand"] = [h for h in me["hand"] if h["name"] != "Mental Misstep"]
    assert ask("only blue land", no_use)[0] in ("Deserted Temple", "Sokenzan, Crucible of Defiance")


def test_a_borrowed_card_does_not_take_the_mana_of_the_next_turn(monkeypatch):
    assert ask("borrowed Splendor")[0] == "no"                                      # F-046, ia-fresh-09 row 133: that Treasure casts Ad Nauseam

    def rich(row, me):
        more(me, "Treasure Token", 1)
    free = ("Gleaming Splendor", "Lim-Dul's Vault")                                 # that mana is free: Mystic Remora's tax holds back neither
    assert ask("borrowed Splendor", rich)[0] in free                                # and one for each

    def land(row, me):
        me["hand"] = [*me["hand"], {**me["hand"][0], "id": "p999", "name": "Swamp"}]
    # the land of the next turn makes up for it, and the Vault takes that mana at the end of the turn before ours (validate.before_our_turn)
    assert ask("borrowed Splendor", land)[0] == "no"
    with monkeypatch.context() as m:
        m.setattr(validate, "before_our_turn", lambda *a, **k: "")
        assert ask("borrowed Splendor", land)[0] in free


def test_the_debt_of_a_pact_is_paid_with_life_left():
    # F-054: at 6 life the Pact was right (replayed with a pass, Sisay kills Blue Farm on that same turn)
    assert ask("Pact with City of Brass")[0] == "Pact of Negation"

    def low(row, me):
        me["life"] = 1
    assert ask("Pact with City of Brass", low)[0] == "no"                           # City of Brass is one of the five sources, and its damage kills

    def low_with_more(row, me):
        low(row, me)
        more(me, "Badlands", 1)
        more(me, "Arcane Signet", 1)
    assert ask("Pact with City of Brass", low_with_more)[0] == "Pact of Negation"   # paid without it
