"""RogSi's rows of round 23 (tr-r23): what a spell is aimed at, and the turbo plan's first turns."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import turbo
from commander_lab.agents.csi.model import AState, Src, _Same, replace
from tests.rogsi_rows import agent, decide
from tests.test_turbo import CAT, ROG, st

ROWS = json.loads((Path(__file__).parent / "fixtures" / "rogsi-r23.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None, casts=0, memory=None):
    """(the card or answer our pilot gives, why)."""
    row = json.loads(json.dumps(ROWS[key]))
    if change:
        change(row)
    a = agent(row)
    if casts:
        a.memory.__dict__["csi_cmd_tax"] = {ROG: casts}
    a.memory.__dict__.update(memory or {})
    d = decide(a, row)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), str(d.params.get("choice"))), d.rationale or ""


def me(row):
    return next(q for q in row["observation"]["board"] if q.get("is_you"))


# ---- what the spell was cast for reaches its target prompt ---------------------------------------------------------------
def test_jeskas_will_counts_the_fullest_hand():
    """ia-fresh-14 row 205: a verified win, and Kinnan, the greatest threat, had no card in hand."""
    assert ask("jeska at a hand")[0] == "BlueFarm"

    def fuller(row):
        next(q for q in row["observation"]["board"] if q["name"] == "RogThras")["hand_size"] = 7
    assert ask("jeska at a hand", fuller)[0] == "RogThras"


def test_flashback_goes_to_the_card_it_was_cast_for():
    pend = {"csi_pending": {"Flashback": (ROWS["flashback's card"]["turn"], "Strike It Rich", ())}}
    assert ask("flashback's card", memory=pend)[0] == "Strike It Rich"


def test_flashback_is_not_cast_for_a_card_that_cannot_follow_this_turn():
    """ia-fresh-16 row 91: Strike It Rich is a sorcery and it was Sisay's turn. Flashback is over at the end of the turn."""
    assert ask("flashback on their turn")[0] != "Flashback"


def test_flashback_needs_the_cost_of_its_card_too():
    s = AState(hand=("Flashback",), graveyard=frozenset({"Dark Ritual", "Windfall"}), sources=(Src("Volcanic Island", "UR", land=True), Src("Badlands", "BR", land=True)),
               sorcery=True, my_turn=True, main=True, kit="rogsi", cards=_Same(CAT), library=frozenset({"Swamp"}), library_size=60)

    def to(x):
        return {a.target for a in turbo._options(x, "Flashback", CAT)}
    assert to(s) == {"Dark Ritual"}
    assert to(replace(s, sources=s.sources + (Src("Sol Ring", "C", 2), Src("Lotus Petal", "WUBRG", one_shot=True)))) == {"Dark Ritual", "Windfall"}
    assert to(replace(s, battlefield=frozenset({"Lion's Eye Diamond"}))) == {"Dark Ritual", "Windfall"}      # its mana comes once the hand is cast
    assert to(replace(s, sorcery=False)) == {"Dark Ritual"}


def test_an_escape_leaves_four_types_counting_cards_without_an_entry():
    """gf-fresh-08 row 53: two lands are exiled; beside Lim-Dul's Vault, which the planner does not know, Dark Ritual can go and The One Ring cannot."""
    assert ask("exile for Demonic Counsel")[0] in ("Dark Ritual", "Lim-Dul's Vault")


def test_a_search_that_counts_card_types_is_not_escaped_when_its_price_takes_them():
    """gf-fresh-08 row 62: three of the five cards beside Demonic Counsel pay for it, the two that stay are no four types."""
    assert ask("Counsel without types")[0] != "Demonic Counsel"
    assert ask("Counsel with types")[0] == "Demonic Counsel"


# ---- life and cards kept for a turn that does not come -------------------------------------------------------------------
def clock(monkeypatch, turns):
    from commander_lab.agents.csi.interact import Interaction
    monkeypatch.setattr(Interaction, "read_clock", lambda self, ctx: [{"seat": n, "turns": t, "line": "", "missing": [], "pressure": 0.0, "rank": 0.0, "why": ""}
                                                                      for n, t in turns.items()])


def test_ad_nauseam_goes_before_an_opponent_wins(monkeypatch):
    """ia-fresh-15 row 513 (our turn, BBBB floating, Kinnan's engine complete) and ia-fresh-17 row 130 (the end step before Sisay's turn)."""
    assert ask("Nauseam before Kinnan wins")[0] == "Ad Nauseam"
    assert ask("Nauseam before Sisay wins")[0] == "Ad Nauseam"
    assert ask("Nauseam too early")[0] != "Ad Nauseam"                 # their main phase: the mana may still be wanted
    clock(monkeypatch, {"Kinnan": 1.0})
    assert ask("Nauseam before Kinnan wins")[0] != "Ad Nauseam"        # a turn is left: the life is kept for it
    clock(monkeypatch, {"Sisay": 1.0})
    assert ask("Nauseam before Sisay wins")[0] != "Ad Nauseam"


def test_a_player_who_had_the_turn_wins_after_our_next_one(monkeypatch):
    clock(monkeypatch, {"BlueFarm": 0.0})
    assert ask("Nauseam before Sisay wins")[0] != "Ad Nauseam"         # it is BlueFarm's end step


def test_the_mana_of_ad_nauseam_does_not_untap_mana_vault():
    assert ask("Vault or Nauseam")[0] == "no"

    assert "casts Ad Nauseam" in ask("Vault or Nauseam")[1]

    def low(row):                                                       # it would draw two cards
        me(row)["life"] = 13
    assert "casts Ad Nauseam" not in ask("Vault or Nauseam", low)[1]


def test_the_mana_of_a_win_does_not_untap_mana_vault():
    """gf-fresh-21 row 46: Thassa's Oracle and Tainted Pact are payable in the main phase with the land drop, and not after {4}."""
    assert ask("Vault or the Oracle")[0] == "no"

    def without(row):
        me(row)["hand"] = [h for h in me(row)["hand"] if h["name"] != "Thassa's Oracle"]
    assert "main phase" not in ask("Vault or the Oracle", without)[1]


# ---- what a permanent gives only while it is there -------------------------------------------------------------------------
def test_birgi_sees_no_spell_that_she_was_given_up_for():
    """gf-seen-03 rows 116 to 135: Diabolic Intent sacrificed her, and the 'verified win' ended one {R} short of Brain Freeze."""
    from commander_lab.agents.csi.bf_model import apply
    from commander_lab.agents.csi.model import Act
    birgi, intent = turbo.BIRGI, Act("cast", "Diabolic Intent", "Brain Freeze")
    s = AState(sources=(), kit="rogsi", hand=("Diabolic Intent",), library=frozenset({"Brain Freeze", "Island"}), library_size=2, sorcery=True, main=True, my_turn=True,
               pool=(("B", 1), ("R", 1)), bodies=(birgi,), creatures=1, battlefield=frozenset({birgi}), cards=_Same(CAT))
    assert not apply(s, intent, CAT).pool
    two = replace(s, bodies=(birgi, ROG), creatures=2, battlefield=s.battlefield | {ROG})
    assert apply(two, intent, CAT).pool == (("R", 1),)                 # Rograkh goes, and she sees the spell
    name, why = ask("Birgi given up")
    assert "petal" not in why, why


# ---- Lim-Dul's Vault: what a card on top is worth ----------------------------------------------------------------------------
def test_a_pile_that_wins_with_the_draw_on_the_stack_stays():
    """gf-seen-03 row 53: The One Ring's draw waits under the Vault, and Demonic Tutor in hand is a verified win this turn."""
    assert ask("a winning pile")[0] == "no"

    def no_draw(row):
        o = row["observation"]
        for z in (o, o.get("key_objects") or {}):
            if z.get("stack"):
                z["stack"] = [x for x in z["stack"] if x.get("name") != "The One Ring"]
    assert ask("a winning pile", no_draw)[0] == "yes"


def test_the_card_that_pays_for_ad_nauseam_lies_on_top():
    """ia-seen-06 row 186: Ad Nauseam in hand one mana short at 24 life; Phyrexian Tower pays for it, Beseech the Mirror does not."""
    assert ask("the mana of Nauseam on top", casts=1)[0] == "Beseech the Mirror"          # (the first named lies under the next)

    def without(row):
        me(row)["hand"] = [h for h in me(row)["hand"] if h["name"] != "Ad Nauseam"]
    assert ask("the mana of Nauseam on top", without, casts=1)[0] == "Phyrexian Tower"


# ---- the seven that stay at cleanup ------------------------------------------------------------------------------------------
def test_what_cleanup_discards_feeds_breach_in_a_race_too():
    """gf-fresh-22 rows 52 to 74 (a goldfish race), with 21 of the thirty cards."""
    from commander_lab.agents.csi import bf_keep
    from commander_lab.agents.csi.planner import Params, Valuer
    hand = ("Underworld Breach", "Rite of Flame", "Strike It Rich", "Cabal Ritual", "Mana Confluence", "Tainted Pact", "Thassa's Oracle",
            "Timetwister", "Dramatic Reversal", "Flusterstorm", "Daze", "Marsh Flats", "Chain of Vapor", "Command Tower", "Fierce Guardianship",
            "Final Fortune", "Mnemonic Betrayal", "Steam Vents", "Wooded Foothills", "Orcish Bowmasters", "Starting Town")
    s = st(hand=list(hand), sources=[Src("Badlands", "BR", land=True)], play=["Badlands"], gy=["Ad Nauseam", "Arid Mesa", "Culling the Weak"], life=5)
    kept = hand[:7]
    assert set(hand[7:]) <= bf_keep._turn(s, kept).graveyard
    assert not set(hand[7:]) & bf_keep._turn(replace(s, battlefield=s.battlefield | {"Necropotence"}), kept).graveyard
    V = Valuer(CAT, Params(goldfish=True))
    got = bf_keep.keep(V, s, hand, 7)
    assert "Underworld Breach" in got and bf_keep.winning(V, s, got) > 0.9, got


# ---- a card of the hand is no mana for later -----------------------------------------------------------------------------------
def test_spirit_guide_does_not_pay_for_an_equip():
    """ia-seen-06 row 91: both lands tapped, the engine offers Paradise Mantle's equip through Simian Spirit Guide."""
    assert ask("Guide for equip")[0] == "no"

    def untap(row):
        next(p for p in me(row)["battlefield"] if p["name"] == "Badlands")["tapped"] = False
    assert ask("Guide for equip", untap)[0] == "Paradise Mantle"


def test_will_of_the_jeskai_is_not_cast_for_an_empty_graveyard():
    """gf-fresh-14 rows 36 to 38: the general rule cast it as card advantage, and of its modes only the flashback was played."""
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi import exchange
    spec = NS(rec=lambda action, score, why, csi_level: (action["choice"], score))

    def refused(graveyard, memory=None):
        ctx = NS(catalogue=CAT, memory=NS(**(memory or {})), view=NS(turn=2, me=NS(graveyard=graveyard)),
                 choices=[{"name": n, "id": n, "action": "cast"} for n in ("Dark Ritual", "Jeska's Will", "Will of the Jeskai")])
        return [c for c, score in turbo.nothing_back(spec, ctx) if score < 0]
    assert refused([{"name": "Wooded Foothills"}]) == ["Will of the Jeskai"]
    assert not refused([{"name": "Wooded Foothills"}, {"name": "Gamble"}])
    assert not refused([{"name": "Wooded Foothills"}], {exchange.MEM: (2, "Will of the Jeskai")})      # its new hand was dealt out and chosen


def test_no_rock_goes_first_where_one_spell_a_turn_is_allowed():
    """ia-fresh-05 row 227: Chrome Mox "pays for Grim Monolith" under Deafening Silence."""
    assert ask("one spell a turn")[0] == "Grim Monolith"

    def gone(row):
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q.get("battlefield") or [] if p["name"] != "Deafening Silence"]
    assert ask("one spell a turn", gone)[0] == "Chrome Mox"
