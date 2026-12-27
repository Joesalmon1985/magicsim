"""Round 24: what a search takes and what it costs, what goes and what stays, and when the life for another pile is paid. The rows are asked again as they were
recorded; siblings are made from them."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import choice, creature_price, for_us, textswap, validate
from commander_lab.agents.csi.interact import spare
from commander_lab.players.base import SeatInfo
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT
from tests.test_r23_shared import card
from tests.test_r24_given_up import become

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-search2.json").read_text(encoding="utf-8"))
OLDER = ("modes one", "modes two", "burst", "copy", "sacrifice")


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None):
    with pytest.MonkeyPatch.context() as m:
        m.delenv(choice.VARIABLE, raising=False)
        if key not in OLDER:
            m.setenv(choice.VARIABLE, "explore")
        m.setattr(planning, "SeatInfo", lambda **k: SeatInfo(**k, choice_seed=ROWS[key]["seed"]))
        return planning.ask(key, change)


def named(key, pick):
    row = ROWS[key]["rows"][-1]
    ids = {f"mana:{p['id']}": p["name"] for q in row["observation"]["board"] if q.get("is_you") for p in q["battlefield"]}
    return ids.get(pick, pick)


# ---- the artifact that a search gives up ---------------------------------------------------------------------------------------------------------
def test_the_rock_that_stays_tapped_is_floated_and_given_up():
    """F-103, gf-seen-06 s2 row 24: Transmute Artifact took Mox Amber, two green a turn beside Kinnan, and the tapped Mana Vault stayed."""
    pick, why = ask("Transmute announced")
    assert named("Transmute announced", pick) == "Mana Vault", why


def test_the_deck_model_gives_up_the_tapped_vault_before_a_rock_that_untaps():
    from commander_lab.agents.csi import kinnan as kn
    from commander_lab.agents.csi.model import AState, Src
    vault, amber = Src("Mana Vault", 3, "C"), Src("Mox Amber", 1, "G")
    out = lambda tapped, up=(): kn.sacrifice_artifact(AState(hand=(), battlefield=frozenset({"Mana Vault", "Mox Amber"}), sources=up, tapped=tapped, artifacts=2))[0]
    assert out((vault, amber)) == "Mana Vault"
    assert out((amber,), (vault,)) == "Mox Amber"            # untapped, its three mana are still to come


# ---- the card a search finds must be paid for ------------------------------------------------------------------------------------------------------
def test_no_card_whose_difference_nothing_pays():
    """ia-fresh-03 s1 row 102: Transmute Artifact found Basalt Monolith with every source tapped, and it went to the graveyard."""
    assert ask("Transmute finds")[0] != "Basalt Monolith"


def test_the_same_where_another_artifact_lies_in_the_graveyard():
    def older(row, me):
        me["graveyard"] = [*(me.get("graveyard") or []), {"name": "Lotus Petal"}, {"name": "Chrome Mox"}]
    assert ask("Transmute finds", older)[0] != "Basalt Monolith"


def test_with_the_mana_for_it_any_card_may_come():
    from commander_lab.agents.csi import optional_pay
    spec = SimpleNamespace(rec=lambda a, s, w, csi_level=0: (a["choice"], s))
    ctx = SimpleNamespace(kind="target", choices=[{"id": "a", "name": "Mox Amber"}, {"id": "b", "name": "Basalt Monolith"}], catalogue=CAT, memory=SimpleNamespace(),
                          req=SimpleNamespace(message="Select an artifact card"), view=SimpleNamespace(turn=3, me=SimpleNamespace(graveyard=[])))
    with pytest.MonkeyPatch.context() as m:
        m.setattr(optional_pay, "_transmute_on_stack", lambda ctx: True)
        for mana, refused in ((2, ["b"]), (3, [])):
            m.setattr(optional_pay, "untapped_total", lambda ctx: mana)
            assert [k for k, _s in optional_pay.unpaid_finds(spec, ctx)] == refused


# ---- a permanent is known by its text, however that is written -----------------------------------------------------------------------------------------

def test_an_ability_word_in_italics_does_not_change_a_name():
    """F-075, ia-fresh-02 s0 rows 570, 590: the catalogue writes "<i>...</i>", the board does not; Squirrel Girl was read as a token beside Enduring Vitality."""
    import re
    cat = {"Beast": {"rules": ["<i>Landfall</i> &mdash; Whenever a land you control enters, draw a card."]}, "Token": {"rules": ["{T}: Add {G}."]}}
    now = [*(re.sub(r"<[^>]+>", "", r) for r in cat["Beast"]["rules"]), "{T}: Add {G}."]
    view = lambda rules: SimpleNamespace(me=SimpleNamespace(battlefield=[SimpleNamespace(name="Beast", rules=rules), SimpleNamespace(name="Token", rules=["{T}: Add {G}."])]), opponents=[])
    assert textswap.as_read(view(now), cat).me.battlefield[0].name == "Beast"


# ---- the life for the next pile --------------------------------------------------------------------------------------------------------------------------
def test_a_lone_gamble_on_top_is_no_reason_to_stop():
    """F-118, ia-fresh-07 s3 row 224: no other card in hand, nine mana, 19 life; Gamble would discard what it finds."""
    assert ask("vault pile")[0] == "yes"


def test_a_pile_that_refills_the_hand_stays():
    def ring(row, me):
        row["message"] = row["message"].replace("Gamble", "Timetwister")
        for k in ("top_cards", "revealed", "looked_at"):
            for c in row["observation"].get(k) or []:
                if isinstance(c, dict) and c.get("name") == "Gamble":
                    c["name"] = "Timetwister"
    from commander_lab.agents.csi import vault
    with pytest.MonkeyPatch.context() as m:
        was = vault.looked_at
        m.setattr(vault, "looked_at", lambda ctx: ["Timetwister" if n == "Gamble" else n for n in was(ctx) or []])
        assert ask("vault pile", ring)[0] == "no"


def test_with_another_card_in_hand_a_random_search_keeps_its_worth():
    from commander_lab.agents.csi import vault
    s = SimpleNamespace(hand=("Dark Ritual",))
    assert vault.alone(SimpleNamespace(catalogue=CAT), s, None, "Gamble", 5.5) == 5.5


# ---- the search that finds next turn's win goes first --------------------------------------------------------------------------------------------------------
def test_a_creature_does_not_take_the_mana_of_the_search_for_the_win():
    """F-150, gf-seen-10 s2 row 30: Hexing Squelcher took the last black source of Lim-Dul's Vault; Tainted Pact was in hand and Thassa's Oracle in the library."""
    assert ask("vault first")[0].startswith("Lim-D")


def test_the_same_for_another_creature():
    assert ask("vault first", lambda row, me: become(row, me, "Hexing Squelcher", "Orcish Bowmasters"))[0].startswith("Lim-D")


def test_without_the_other_half_the_general_order_stands():
    from commander_lab.agents.csi import vault
    asked = []
    was = vault.wins_with
    with pytest.MonkeyPatch.context() as m:
        m.setattr(vault, "wins_with", lambda ctx, n: asked.append(was(ctx, n)) or asked[-1])
        ask("vault first", lambda row, me: become(row, me, "Tainted Pact", "Pyroblast"))
    assert not any(asked)


# ---- what the cleanup discards ---------------------------------------------------------------------------------------------------------------------------
def test_a_silence_has_a_worth_at_the_cleanup():
    """F-130, ia-fresh-21 s3 row 123: with every other answer priced, Silence was "most expendable" of eight."""
    assert ask("cleanup")[0] != "Silence"


def test_the_same_for_a_silence_at_one_player():
    assert ask("cleanup", lambda row, me: become(row, me, "Silence", "Orim's Chant"))[0] != "Orim's Chant"


def test_only_an_instant_silences():
    assert spare.silences("Silence", CAT) and not spare.silences("Grand Abolisher", CAT) and not spare.silences("Ranger-Captain of Eos", CAT)


# ---- the modes of a spell that is cast already --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["modes one", "modes two"])
def test_a_mode_that_does_nothing_is_not_the_only_one(key):
    """F-382, gf-fresh-14 s3 rows 37 and 38: the flashback of an empty graveyard alone; the new hand resolves first, and what it discards has flashback."""
    assert ask(key)[0] == "0"


def test_with_a_spell_in_the_graveyard_the_flashback_comes_first():
    def spell(row, me):
        me["graveyard"] = [{"name": "Dark Ritual"}]
    assert ask("modes one", spell)[0] == "1"


# ---- a ritual before the rock its mana also pays for ------------------------------------------------------------------------------------------------------------
def test_the_ritual_that_shows_cards_goes_before_the_slow_rock():
    """F-373, gf-fresh-01 s0 row 59 (holds since burst.py and turn_order._burst_first)."""
    assert ask("burst")[0] == "Jeska's Will"


# ---- a copy that does nothing for us -------------------------------------------------------------------------------------------------------------------------------
def test_the_copy_that_does_nothing_leaves_the_mana_for_the_search():
    """F-393, ia-seen-13 s3 row 67."""
    assert ask("copy")[0] != "Copy Enchantment"


def test_a_second_copy_of_our_own_legend_is_none():
    legend = "Our Legend"
    cat = {legend: {"types": ["Enchantment"], "supertypes": ["Legendary"], "rules": ["Whenever you cast a spell, draw a card."]}, **{n: CAT.get(n) for n in ("Rhystic Study", "Copy Enchantment")}}
    ench = lambda n: SimpleNamespace(name=n, rules=list(cat[n]["rules"]), card=cat[n], is_creature=False, is_land=False)
    said = lambda *mine, theirs=(): validate.blank(SimpleNamespace(catalogue=cat, view=SimpleNamespace(
        hand=[], me=SimpleNamespace(name="A", battlefield=[ench(n) for n in mine], graveyard=[], commanders=[]), opponents=[SimpleNamespace(battlefield=[ench(n) for n in theirs])]),
        csi_deck=([], []), memory=SimpleNamespace()), {"id": "x", "name": "Copy Enchantment", "action": "cast"})
    with pytest.MonkeyPatch.context() as m:
        m.setattr(for_us, "wants_basics", lambda ctx, p: False)
        assert "legend" in said(legend)
        assert said(legend, theirs=("Rhystic Study",)) == "" and said(theirs=(legend,)) == ""


# ---- the creature a cost was decided for ------------------------------------------------------------------------------------------------------------------------------
def test_the_free_commander_is_the_one_given_up():
    """F-348, ia-fresh-15 s0 rows 225, 226."""
    assert ask("sacrifice")[0] == "Rograkh, Son of Rohgahh"


def test_the_prompt_takes_the_creature_the_spell_was_cast_for():
    a, b = (SimpleNamespace(name=n, id=i, is_token=False) for n, i in (("Orcish Bowmasters", "1"), ("Esper Sentinel", "2")))
    spec = SimpleNamespace(rec=lambda act, s, w, csi_level=0: act["choice"])

    def goes(turn, spell="Flare of Denial"):
        ctx = SimpleNamespace(kind="target", req=SimpleNamespace(message="Select a creature (to sacrifice)"), choices=[{"id": "1"}, {"id": "2"}], catalogue=CAT, csi_deck=([], []), memory=SimpleNamespace(),
                              view=SimpleNamespace(turn=4, me=SimpleNamespace(name="A", battlefield=[a, b]), stack=[{"name": "Flare of Denial", "controller": "A", "owner": "A"}]))
        ctx.memory.__dict__[creature_price.GIVEN] = {spell: (turn, "1")}
        return creature_price.answer(spec, ctx)
    assert goes(4) == ["1"]
    assert goes(3) == ["2"] and goes(4, "Louisoix's Sacrifice") == ["2"]        # an old note, or another spell's: the cheapest goes
