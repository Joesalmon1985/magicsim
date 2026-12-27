"""Turns of round 20 that a pilot planned badly, asked again as they were recorded: lands, mana, tutors, searches for a win."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_loops
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-planning.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """(the card or answer chosen at the case's last row, why). ``change`` edits each row, given our own part of the board too."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            change(row, next(q for q in row["observation"]["board"] if q.get("is_you")))
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""


def plans(monkeypatch):
    """The win searches' plans, as they are found."""
    got, plain = [], win_loops.solve

    def watch(pos, *a, **k):
        out = plain(pos, *a, **k)
        got.append(out)
        return out
    monkeypatch.setattr(win_loops, "solve", watch)
    return got


def test_a_land_card_in_a_graveyard_pays_deathrite_shaman_once(monkeypatch):
    got = plans(monkeypatch)
    ask("one land card")
    assert got[-1] is not None and sum(a.kind == "grave" for a in got[-1].acts) <= 1       # F-172


def test_with_a_second_land_card_the_untapped_shaman_pays_again():
    pos = []
    plain = win_loops.solve

    def keep(p, *a, **k):
        pos.append(p.copy())
        return plain(p, *a, **k)
    win_loops.solve = keep
    try:
        ask("one land card")
    finally:
        win_loops.solve = plain
    for lands in (1, 2):
        p = pos[-1].copy()
        p.graves = ("Verdant Catacombs",) * lands
        s = win_loops.Sim(p)
        shaman = s.b.grave[0]
        s.sick.clear()
        for n in range(1, 3):
            src = next((x for x in s.ones() if x.group == shaman), None)
            assert (src is not None) == (n <= lands)
            if src is not None:
                s.one(src, "G")
                s.tapped.discard(shaman)


def test_ioreth_then_marvin_wins_from_one_fetch(monkeypatch):
    """F-173: Shang-Chi's two green pay {G} of Sisay's search and Selvala, the lands the rest."""
    got = plans(monkeypatch)
    name, why = ask("Ioreth")
    assert name == "Shang-Chi, Master of Kung Fu" and "win" in why
    acts = [a for a in got[-1].acts]
    assert any("Ioreth of the Healing House" in a.picks for a in acts)
    assert not any(a.kind == "loyalty" for a in acts)           # Tyvar was used this turn: the engine offers it no more


# ---- F-111: the land a search brings ----------------------------------------------------------------------------------------

def hand(*names, gone=()):
    """Our hand without ``gone`` and with ``names``."""
    def change(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in gone] + [{"name": n, "id": f"p99{i}"} for i, n in enumerate(names)]
    return change


def test_a_fetched_land_casts_the_card_that_brings_its_mana_back():
    """RogSi with black from Chrome Mox and Strike It Rich in hand."""
    assert ask("Badlands")[0] == "Badlands"
    assert ask("Badlands", hand(gone=("Strike It Rich",)))[0] == "Underground Sea"


def test_a_fetched_land_casts_this_turns_creature():
    """Sisay's Marsh Flats was cracked for Tataru Taru and brought Underground Sea; blue and the rest are for later."""
    assert ask("Savannah")[0] in ("Savannah", "Plateau")
    assert ask("Savannah", hand(gone=("Tataru Taru", "Gleaming Splendor")))[0] in ("Underground Sea", "Bayou")     # nothing to cast now: her search's black


def test_a_fetched_land_is_no_second_white_and_blue():
    assert ask("black")[0] in ("Underground Sea", "Watery Grave")
    assert ask("black", hand("Scrubland", gone=("Grim Tutor",)))[0] == "Tundra"        # black is in hand already, and no card asks for it twice


# ---- turn_order.py: the right play at its time ------------------------------------------------------------------------------

def test_a_land_that_enters_tapped_goes_down_on_the_turn_without_a_use_for_its_mana():
    """F-112, Kinnan's first turn: Into the Flood Maw has nothing to return yet. With a mana creature in hand the untapped land comes first."""
    assert ask("Woodland")[0] == "Shifting Woodland"
    assert ask("Woodland", hand("Birds of Paradise"))[0] == "Yavimaya Coast"


def test_a_land_goes_down_before_gaeas_cradle_with_no_creature():
    assert ask("Cradle")[0] == "Shifting Woodland"

    def creature(_row, me):
        me["battlefield"].append({"name": "Birds of Paradise", "id": "p998", "tapped": True, "types": ["Creature"], "power": 0, "toughness": 1, "rules": ["Flying", "{T}: Add one mana of any color."]})
    assert "enters tapped" not in ask("Cradle", creature)[1]


def no_attack(_row, me):
    for p in me["battlefield"]:
        if p["name"] in ("Tymna the Weaver", "Kraum, Ludevic's Opus"):
            p["tapped"] = True


def test_the_land_waits_for_what_tymna_draws():
    """F-099: nothing to cast with it before combat, three different lands in hand."""
    assert ask("Tymna, land")[0] == "no"
    assert ask("Tymna, land", no_attack)[0] != "no"


def test_the_mana_waits_for_what_tymna_draws():
    assert ask("Tymna, spell")[0] == "no"
    assert ask("Tymna, spell", no_attack)[0] == "Valley Floodcaller"


def test_a_draw_for_no_mana_comes_before_the_commander():
    """F-124."""
    assert ask("free draw")[0] in ("Gitaxian Probe", "The One Ring")


def test_the_land_goes_down_before_birgi_and_the_one_ring_takes_the_mana():
    """F-128."""
    assert ask("land first")[0] in ("Wooded Foothills", "Watery Grave")

    def played(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Watery Grave"]
        me["battlefield"].append({"name": "Watery Grave", "id": "p25", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {U} or {B}."]})
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"] + \
            [{"id": "p24", "name": "The One Ring", "action": "cast", "mana_cost": "{4}"}]
    assert ask("land first", played)[0] == "The One Ring"


def test_the_commander_waits_for_necropotence_where_opponents_answer():
    """F-164: one of the two is paid for this turn. With a source more, or little life, the commander comes first as ever."""
    assert ask("engine first")[0] == "Necropotence"

    def richer(_row, me):
        for i, n in enumerate(("Tundra", "Swamp")):
            me["battlefield"].append({"name": n, "id": f"p99{i}", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W} or {U}." if i == 0 else "{T}: Add {B}."]})
    assert "its mana is for Necropotence" not in ask("engine first", richer)[1]


def test_a_rock_that_untaps_pays_for_the_one_that_does_not():
    """F-182."""
    assert ask("rocks")[0] == "Sol Ring"

    def alone(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Sol Ring"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Sol Ring"]
    assert ask("rocks", alone)[0] == "Mana Vault"


# ---- validate.py: nothing for it to do ---------------------------------------------------------------------------------------

def test_a_ritual_for_a_copy_of_no_spell_is_not_cast():
    """F-091."""
    assert ask("copies")[0] not in ("Rite of Flame", "Infernal Plunge")


def test_a_ritual_in_combat_is_gone_before_the_main_phase():
    """F-091: Dark Ritual for Tainted Pact while attackers are declared."""
    assert ask("combat ritual")[0] != "Dark Ritual"


def test_a_copy_enchantment_waits_for_an_enchantment():
    """F-192."""
    assert ask("copy enchantment")[0] != "Copy Enchantment"

    def study(row, _me):
        q = next(q for q in row["observation"]["board"] if not q.get("is_you"))
        q["battlefield"].append({"name": "Rhystic Study", "id": "p997", "tapped": False, "types": ["Enchantment"], "rules": []})
    assert "nothing in play for it to copy" not in ask("copy enchantment", study)[1]
    assert ask("copy enchantment", study)[0] == "Copy Enchantment"


def test_the_cards_we_put_on_top_are_not_exiled_by_our_own_spell():
    """F-179: Jeska's Will after Lim-Dul's Vault."""
    assert ask("arranged")[0] != "Jeska's Will"


# ---- searches ----------------------------------------------------------------------------------------------------------------

def test_lim_duls_vault_stops_at_a_pile_with_a_win_and_passes_a_poor_one():
    """F-118."""
    choice, why = ask("pile kept")
    assert choice == "no" and "Demonic Counsel" in why
    assert ask("pile passed")[0] == "yes"

    def low(_row, me):
        me["life"] = 10
    assert ask("pile passed", low)[0] == "no"


def test_a_search_in_the_upkeep_leaves_the_mana_of_the_engine_in_hand():
    """F-194: Black Market Connections with Watery Grave and the Ancient Tomb still in hand."""
    assert ask("upkeep search")[0] == "no"

    def without(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Black Market Connections"]
    assert "draws from this turn on" not in ask("upkeep search", without)[1]


def test_a_search_with_mana_and_no_cards_takes_the_draw_engine():
    """F-122: Grim Monolith and City of Traitors in hand, Imperial Seal took Thassa's Oracle."""
    assert ask("seal")[0] == "Ad Nauseam"


def test_a_ritual_and_necropotence_are_one_play():
    """F-035: Vampiric Tutor took the {B} of Culling the Weak into Necropotence on turn 2."""
    assert ask("culling")[0] == "Culling the Weak"
    assert ask("culling", lambda _r, me: me.update(hand=[c for c in me["hand"] if c["name"] != "Necropotence"]))[0] != "Culling the Weak"


def test_another_spells_colour_is_not_the_searchs():
    """Spider-Woman's {W/U} was given the green Sisay's search had asked for, and her cast was undone."""
    assert ask("colour")[0] in ("White", "Blue", "0", "1")


def test_a_card_given_up_for_a_spells_cost_does_not_pay_defense_grid():
    def no_grid(row, _me):
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Defense Grid"]

    from commander_lab.agents.csi import unpayable
    assert ask("pitch")[0] == "no"
    seen = []
    plain = unpayable.reason

    def watch(ctx, c):
        out = plain(ctx, c)
        if c.get("name") == "Force of Negation":
            seen.append(out)
        return out
    with pytest.MonkeyPatch.context() as m:
        m.setattr(unpayable, "reason", watch)
        ask("pitch")
        assert seen and all("{3}" in x for x in seen)
        seen.clear()
        ask("pitch", no_grid)
        assert seen and not any(seen)


def test_a_filter_is_fed_by_the_payments_own_words():
    """Talon Gates alone was named for Samut's {1}{R}; the engine had nothing for its {1}."""
    case, sent = ROWS["filter"], []
    plain = CsiPlayer.decide

    def keep(self, req):
        sent.append(plain(self, req))
        return sent[-1]
    with pytest.MonkeyPatch.context() as m:
        m.setattr(CsiPlayer, "decide", keep)
        assert ask("filter")[0] == "Samut, Hazoret's Champion"
    assert len(str(sent[-1].params["mana_plan"]).split(",")) >= 3 and case["rows"]


def test_mana_for_our_upkeep_is_not_spent_over_it():
    def two_lands(_row, me):
        land = next(p for p in me["battlefield"] if p["name"] == "Underground Sea")
        me["battlefield"].append(dict(land, id="p990"))
    assert ask("remora")[0] == "no"
    assert ask("remora", two_lands)[0] == "Brainstorm"


def test_no_loop_of_creatures_abilities_under_cursed_totem():
    def gone(row, _me):
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Cursed Totem"]
            for p in q["battlefield"]:
                p["rules"] = [r for r in p.get("rules") or [] if "Cursed Totem" not in r]
    assert "oboro" not in ask("totem")[1]
    assert "oboro" in ask("totem", gone)[1]


def test_ad_nauseam_from_a_ritual_in_our_upkeep_has_the_whole_turn_before_it():
    def no_pool(_row, me):
        me["mana_pool"] = {}
        for p in me["battlefield"]:
            p["tapped"] = False
    assert ask("nauseam")[0] == "Ad Nauseam"
    assert ask("nauseam", no_pool)[0] != "Ad Nauseam"                    # without floating mana it waits for the main phase


def test_mana_vault_is_not_untapped_with_the_mana_of_ad_nauseam():
    """{4} in the upkeep took both black sources; Ad Nauseam at 28 life was payable in the main phase."""
    def untapped(row, me):
        for p in me["battlefield"]:
            p["tapped"] = p["name"] == "Mana Vault"
        have = {c["name"]: c["id"] for c in me["hand"]}
        row["legal"]["choices"] += [dict(row["legal"]["choices"][0], id=have[n], name=n, mana_cost=k)
                                    for n, k in (("Ad Nauseam", "{3}{B}{B}"), ("Diabolic Intent", "{1}{B}"))]
    assert ask("vault paid")[0] == "no"
    assert ask("vault left", untapped)[0] in ("Ad Nauseam", "Diabolic Intent")


def test_the_land_goes_down_before_a_win_that_does_not_need_it():
    """Lion's Eye Diamond discarded City of Traitors, whose two mana would have paid for a counter."""
    assert ask("city")[0] == "City of Traitors"

    def dropped(row, _me):
        row["observation"]["land_drops_used"] = 1
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["action"] != "land"]
    pick, why = ask("city", dropped)
    assert pick == "Culling the Weak" and "verified win" in why


def test_a_free_loyalty_ability_is_used_after_combat():
    def before(row, _me):
        row["step"] = "PRECOMBAT_MAIN"
    assert ask("tyvar")[0] == "Tyvar, Jubilant Brawler"
    assert ask("tyvar", before)[0] == "no"                              # until then a plan may still want it


def test_an_engine_leaves_the_blue_source_for_the_tutor_we_hold():
    """Basalt Monolith took Breeding Pool, Forest and Island; Fabricate stayed in hand, and once Shifting Woodland too."""
    assert ask("basalt")[0] == "Shifting Woodland"
    case, sent, plain = ROWS["basalt paid"], [], CsiPlayer.decide
    me = next(q for q in case["rows"][0]["observation"]["board"] if q.get("is_you"))
    blue = {p["id"] for p in me["battlefield"] if p["name"] in ("Island", "Breeding Pool")}

    def keep(self, req):
        sent.append(plain(self, req))
        return sent[-1]
    with pytest.MonkeyPatch.context() as m:
        m.setattr(CsiPlayer, "decide", keep)
        assert ask("basalt paid")[0] == "Basalt Monolith"
    used = {e.split(":")[0] for e in str(sent[-1].params["mana_plan"]).split(",")}
    assert blue - used
    assert ask("basalt", hand(gone=("Fabricate", "Reshape")))[0] == "Basalt Monolith"       # nothing to keep blue for


def test_dramatic_reversal_pays_for_the_big_permanent_we_hold():
    """Two lands for Dramatic Reversal, then Mox Opal and Grim Monolith under Kinnan make Consecrated Sphinx's six."""
    pick, why = ask("reversal")
    assert pick == "Dramatic Reversal" and "Consecrated Sphinx" in why
    pick, why = ask("reversal", hand(gone=("Consecrated Sphinx",)))         # without her the same mana is a look (tr-r23 ia-fresh-14 s2 row 50)
    assert pick == "Dramatic Reversal" and "the turn has a look" in why


def test_the_first_land_counts_what_the_second_makes():
    """Ancient Tomb is worth its two mana next turn as well: Command Tower and the second elf come first."""
    assert ask("two elves")[0] == "Command Tower"
    assert ask("two elves", hand(gone=("Llanowar Elves",)))[0] == "Ancient Tomb"


def test_a_mana_rock_comes_before_a_search_that_brings_the_win_no_nearer():
    assert ask("vault first")[0] == "Mana Vault"
    assert ask("vault first", hand(gone=("Mana Vault",)))[0] != "Mana Vault"


def test_a_ritual_pays_for_the_permanent_that_draws_every_turn():
    pick, why = ask("connections")
    assert pick == "Cabal Ritual" and "Black Market Connections" in why
    assert ask("connections", hand(gone=("Black Market Connections",)))[0] != "Cabal Ritual"


def test_brainstorm_does_not_put_back_what_this_turn_casts():
    """Mox Opal pays for the drawn Mana Vault, its mana and a Treasure for The One Ring."""
    assert ask("put back")[0] not in ("The One Ring", "Mana Vault")

    def no_treasure(_row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in ("Treasure Token", "Mox Opal")]
    assert "stays in hand" not in ask("put back", no_treasure)[1]


def test_final_fortunes_mana_is_kept_while_an_opponent_wins_before_our_next_turn(monkeypatch):
    """Necropotence's cards come at our end step; the turn Final Fortune gives is the only one left to use them."""
    from commander_lab.agents.csi.interact import Interaction
    from commander_lab.agents.csi.specialist import CsiSpecialist
    seen, plain = [], CsiSpecialist._keep_fortune
    monkeypatch.setattr(CsiSpecialist, "_keep_fortune", lambda self, ctx, s: seen.append(plain(self, ctx, s)) or seen[-1])

    def red(row, me):
        row["step"] = "POSTCOMBAT_MAIN"
        for p in me["battlefield"]:
            p["tapped"] = p["tapped"] and p["name"] != "Plateau" or p["name"] == "Otawara, Soaring City"
    pick, why = ask("fortune spent", red)
    assert pick == "Necropotence" and "Final Fortune open" in why
    assert any("Grinding Station" in r.reason for r in seen[-1])
    monkeypatch.setattr(Interaction, "read_clock", lambda self, ctx: [])
    ask("fortune spent", red)
    assert not seen[-1]                                                 # nobody is about to win: the mana is free


def test_final_fortune_follows_necropotences_cards():
    def red(row, me):
        for p in me["battlefield"]:
            p["tapped"] = p["tapped"] and p["name"] != "Plateau"
        have = next(c for c in me["hand"] if c["name"] == "Final Fortune")
        row["legal"]["choices"].append(dict(row["legal"]["choices"][0], id=have["id"], name="Final Fortune", mana_cost="{R}{R}", action="cast"))
    assert ask("fortune end", red)[0] == "Final Fortune"


def test_the_ritual_is_kept_where_the_land_drop_pays_for_the_engine():
    """Godless Shrine is the third mana for Necropotence; without a land the ritual is what pays (the case beside it)."""
    assert ask("shrine pays")[0] == "Godless Shrine"

    def dry(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Godless Shrine"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Godless Shrine"]
    assert ask("shrine pays", dry)[0] == "Cabal Ritual"


def test_a_tutor_that_opens_the_win_goes_before_the_land(monkeypatch):
    """The land still goes down before Lion's Eye Diamond discards the hand, and no life is paid for it (tests/test_r20_turns.py, Birgi)."""
    from commander_lab.agents.csi import player
    from tests import test_r20_turns as birgi
    seen, plain = [], player.land_ahead
    monkeypatch.setattr(player, "land_ahead", lambda s, *a: seen.append((s, plain(s, *a))) or seen[-1][1])
    assert birgi.ask("birgi")[0] == "Diabolic Intent"
    s, line = seen[-1]
    kinds = [a.kind for a in line]
    assert line[0].card == "Diabolic Intent" and kinds.index("land") < kinds.index("crack")
    assert line[kinds.index("land")].card == "Volcanic Island"          # Steam Vents would cost two life


def test_the_tutor_waits_for_tymnas_cards_where_opponents_answer():
    """F-099 beside the goldfish rule (tests/test_m1_r09_payments.py): Demonic Tutor after combat knows what the attack drew."""
    assert ask("Tymna, tutor")[0] != "Demonic Tutor"

    def after(row, _me):
        row["step"] = "POSTCOMBAT_MAIN"
    assert ask("Tymna, tutor", after)[0] == "Demonic Tutor"


def test_mana_that_floats_already_does_not_wait_for_combat():
    """{C} was in the pool: it is gone when the attack begins, so Gifts Ungiven is cast now."""
    assert ask("Tymna, floating")[0] == "Gifts Ungiven"

    def dry(_row, me):
        me["mana_pool"] = {}
    assert ask("Tymna, floating", dry)[0] != "Gifts Ungiven"
