"""Mistakes of round 23 that had been called fixed: the cause lay in a place that every deck shares (runs/handover-20261226/REOPENED.md). The rows
are asked again as they were recorded; beside each, a near board where the old answer stays, and the same cause at another deck's table."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-shared.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def card(name, **more):
    e = CAT.get(name) or {}
    return {**{k: e[k] for k in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value") if k in e}, "name": name, **more}


def swap(cards, old, new):
    """One card of a list for another, with its id."""
    i = next(i for i, c in enumerate(cards) if c["name"] == old)
    cards[i] = card(new, **{k: cards[i][k] for k in ("id", "tapped", "is_land", "playable") if k in cards[i]})


# ---- F: the lists of what protects a win ------------------------------------------------------------------------------------------------------

def test_orims_chant_goes_before_the_win_that_can_pay_for_both():
    """F-264, tr-r23 ia-fresh-10 Hashaton: Lion's Eye Diamond went first, and Pact of Negation met it."""
    assert ask("Orim's Chant beside a win")[0] == "Orim's Chant"


def test_without_white_mana_the_win_goes_first():
    def blue(_row, me):
        swap(me["battlefield"], "Sea of Clouds", "Tolaria West")
        swap(me["battlefield"], "Mox Amber", "Island")
    assert ask("Orim's Chant beside a win", blue)[0] == "Lion's Eye Diamond"


def test_a_win_in_our_upkeep_goes_behind_silence_above_a_trigger_that_waits():
    """F-264, tr-r23 ia-fresh-07 Hashaton: Entomb over Mana Vault's own trigger, Silence and its mana in hand."""
    pick, why = ask("Silence in our upkeep")
    assert pick == "Silence" and why.count("cast Orim's Chant") == 0, (pick, why)


def test_silence_goes_only_where_it_leaves_the_win_its_mana():
    def one_white_less(_row, me):
        for c in me["battlefield"]:
            if c["name"] in ("Vault of Champions", "Chrome Mox"):
                c["tapped"] = True
    assert ask("Silence in our upkeep", one_white_less)[0] != "Silence"


@pytest.mark.parametrize("ours, names", [("BlueFarm", ("Hashaton", "Kinnan")), ("Hashaton", ("RogSi", "Sisay"))])
def test_the_chant_of_any_deck_names_the_opponent_who_can_answer(ours, names):
    from commander_lab.agents.csi import hush_one
    land = SimpleNamespace(name="Island", tapped=False, rules=["{T}: Add {U}."])
    foes = [SimpleNamespace(name=names[0], alive=True, hand_size=6, battlefield=[], commanders=[]), SimpleNamespace(name=names[1], alive=True, hand_size=4, battlefield=[land] * 3, commanders=[])]
    me = SimpleNamespace(name=ours)
    ctx = SimpleNamespace(kind="target", catalogue=CAT, memory=SimpleNamespace(), choices=[{"id": n, "name": n} for n in (ours, *names)],
                          view=SimpleNamespace(turn=4, my_turn=True, me=me, opponents=foes, stack=[{"name": "Orim's Chant", "owner": ours}]))
    spec = SimpleNamespace(rec=lambda a, *_x, **k: k["target"])
    assert hush_one.prompt(spec, ctx) == [names[1]]
    ctx.view.stack = [{"name": "Silence", "owner": ours}]
    assert hush_one.prompt(spec, ctx) == []


# ---- the one-line gaps --------------------------------------------------------------------------------------------------------------------------

def test_a_shock_land_enters_tapped_where_only_the_colour_is_missing():
    """F-275, tr-r23 ia-seen-09 RogSi: two life for Steam Vents beside Dark Ritual and no black mana."""
    assert ask("Steam Vents and a black ritual")[0] == "no"


@pytest.mark.parametrize("hand", ["Chain of Vapor", "Ragavan, Nimble Pilferer"])
def test_the_land_enters_untapped_for_a_card_of_its_colour(hand):
    def other(_row, me):
        swap(me["hand"], "Dark Ritual", hand)
    assert ask("Steam Vents and a black ritual", other)[0] == "yes"


def test_a_storm_card_that_waits_for_their_spell_counts_nothing_of_ours():
    """F-093, tr-r23 gf-seen-24 RogSi: Lotus Petal into our own Vexing Bauble, Flusterstorm in hand."""
    assert ask("Lotus Petal under our own Bauble")[0] != "Lotus Petal"


def test_a_storm_card_we_can_cast_counts_the_countered_spell_too():
    def freeze(_row, me):
        swap(me["hand"], "Flusterstorm", "Brain Freeze")
        for c in me["battlefield"]:
            c["tapped"] = False
    from commander_lab.agents.csi.specialist import CsiSpecialist
    seen = []
    plain = CsiSpecialist._nothing_spent
    CsiSpecialist._nothing_spent = staticmethod(lambda ctx, c: seen.append((c["name"], plain(ctx, c))) or seen[-1][1])
    try:
        ask("Lotus Petal under our own Bauble", freeze)
        assert ("Lotus Petal", False) in seen
        seen.clear()
        ask("Lotus Petal under our own Bauble")
        assert ("Lotus Petal", True) in seen
    finally:
        CsiSpecialist._nothing_spent = staticmethod(plain)


def test_no_loop_of_sisays_is_built_on_a_search_that_opposition_agent_takes():
    """F-295, tr-r23 ia-fresh-05 Sisay: "Sisay finds Emiel the Blessed", and Blue Farm took the card."""
    pick, why = ask("Sisay under Opposition Agent")
    assert "finds" not in why, (pick, why)


def test_without_the_agent_the_loop_is_found():
    def free(row, _me):
        bf = seat(row, "BlueFarm")
        bf["battlefield"] = [c for c in bf["battlefield"] if c["name"] != "Opposition Agent"]
    pick, why = ask("Sisay under Opposition Agent", free)
    assert "finds" in why or "committed" in why, (pick, why)


# ---- A: a payment that a planner wrote is read against what is to stay payable --------------------------------------------------------------------

def paid(monkeypatch, key, change=None):
    """(the names of the sources that pay for the play chosen, the request's line, the card chosen)."""
    from commander_lab.agents.csi import ledger
    got, plain = [], ledger.pay

    def pay(ctx, request, book=None, given=None):
        out = plain(ctx, request, book, given)
        names = {str(p.id): p.name for p in ctx.view.me.battlefield} | {str(h.id): h.name for h in ctx.view.hand}
        got.append(([names.get(e.partition(":")[0], e) for e in (out.plan or "").split(",") if e], request.line))
        return out
    monkeypatch.setattr(ledger, "pay", pay)
    pick, _why = ask(key, change)
    return (*got[-1], pick) if got else ([], "", pick)


def test_a_line_leaves_an_answer_the_source_whose_colour_nobody_planned(monkeypatch):
    """F-132, tr-r23 ia-seen-09 Sisay: Tyvar took Bayou and Savannah beside Tundra; Abrupt Decay needs {B}{G}."""
    taps, line, pick = paid(monkeypatch, "Tyvar before Abrupt Decay")
    assert (pick, line) == ("Tyvar, Jubilant Brawler", "line") and "Tundra" in taps and "Bayou" not in taps, taps


def test_an_answer_that_the_lines_payment_leaves_changes_nothing(monkeypatch):
    def song(row, me):
        swap(me["hand"], "Abrupt Decay", "Swan Song")
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Abrupt Decay"]
    taps, _line, pick = paid(monkeypatch, "Tyvar before Abrupt Decay", song)
    assert pick == "Tyvar, Jubilant Brawler" and "Tundra" not in taps, taps


def test_a_payment_noted_for_progress_is_no_wins_payment(monkeypatch):
    """F-152, tr-r23 ia-seen-10 Blue Farm: Tymna's payment was called a win's, and what the hand needs was not read. With a rock that untaps it pays."""
    def ring(_row, me):
        swap(me["battlefield"], "Mana Vault", "Sol Ring")
    taps, line, pick = paid(monkeypatch, "Tymna for progress", ring)
    assert line == "" and "Sol Ring" in taps, (taps, line, pick)


def test_mana_vault_is_not_tapped_to_keep_a_card(monkeypatch):
    """Whether a Vault that stays tapped is worth an open answer is a judgement (Type 2): the payment stands."""
    assert "Mana Vault" not in paid(monkeypatch, "Tymna for progress")[0]


def test_a_win_of_this_turn_keeps_its_own_payment(monkeypatch):
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import payment
    ctx = N(memory=N(csi_payment=((), {"p1": (("Island", "U"),)})), choices=[{"id": "p1", "action": "cast", "name": "Brainstorm", "mana_cost": "{U}"}], catalogue=CAT,
            p=lambda _k, d=0: d, view=N(turn=3, me=N(battlefield=[], commanders=[]), hand=[]), csi=N(base=N(win_now=N(won="oracle"))))
    monkeypatch.setattr(payment, "activated", lambda *_a: None)
    monkeypatch.setattr(payment, "asked_of_mana", lambda _c, cost: cost)
    assert payment.request(ctx, {"choice": "p1"}).line == "win"
    ctx.csi.base.win_now.won = None
    monkeypatch.setattr("commander_lab.agents.csi.ledger.serves", lambda *_a: ())
    assert payment.request(ctx, {"choice": "p1"}).line == ""


def test_the_land_goes_down_before_a_spirit_guide_pays():
    """F-225, tr-r23 ia-seen-09 RogSi: Demonic Tutor with Simian Spirit Guide, Steam Vents still in hand."""
    assert ask("Demonic Tutor before the land")[0] == "Steam Vents"


def test_a_treasure_waits_for_the_land_as_well():
    def treasure(_row, me):
        swap(me["hand"], "Simian Spirit Guide", "Force of Will")
        me["battlefield"].append(card("Treasure Token", id="p990", tapped=False, types=["Artifact"], rules=["{T}, Sacrifice {this}: Add one mana of any color."]))
    assert ask("Demonic Tutor before the land", treasure)[0] == "Steam Vents"


def test_a_land_that_enters_tapped_pays_for_nothing_now():
    def slow(row, me):
        swap(me["hand"], "Steam Vents", "Tolaria West")
        swap(me["hand"], "Otawara, Soaring City", "Force of Will")
        row["legal"]["choices"] = [dict(c, name="Tolaria West") if c.get("name") == "Steam Vents" else c for c in row["legal"]["choices"] if "Otawara" not in str(c.get("name"))]
    assert ask("Demonic Tutor before the land", slow)[0] == "Demonic Tutor"


def test_a_spell_that_brings_its_own_mana_is_paid_as_the_looks_were_counted(monkeypatch):
    """F-016, tr-r23 ia-fresh-20 Kinnan: Clever Impersonator "with its mana the turn has as many looks", and both green lands paid for it."""
    taps, _line, pick = paid(monkeypatch, "Clever Impersonator before a look")
    assert pick == "Clever Impersonator" and "Grim Monolith" in taps and not {"Breeding Pool", "Tropical Island"} & set(taps), taps


# ---- E: mana is made for what will be cast, not for what could be paid ------------------------------------------------------------------------

def test_a_ritual_waits_for_a_wheel_that_would_be_refused():
    """F-091, tr-r23 ia-fresh-03 Blue Farm: Dark Ritual "enables Wheel of Fortune", and the Wheel was refused at the next prompt."""
    assert ask("Dark Ritual for a Wheel")[0] in (None, "no")


def test_a_ritual_waits_for_a_card_that_its_deck_refuses():
    """The same at another deck's table: tr-r23 gf-fresh-24 Hashaton, Cursed Totem."""
    assert ask("Dark Ritual for Cursed Totem")[0] in (None, "no")


def test_a_ritual_goes_out_for_a_card_that_is_then_cast():
    assert ask("Dark Ritual for Wishclaw Talisman")[0] == "Dark Ritual"


def test_a_ritual_goes_out_where_the_refused_card_is_another_one():
    def talisman(_row, me):
        swap(me["hand"], "Cursed Totem", "Wishclaw Talisman")
    assert ask("Dark Ritual for Cursed Totem", talisman)[0] == "Dark Ritual"


@pytest.mark.parametrize("name, grave, made", [("Dark Ritual", 0, "BBB"), ("Cabal Ritual", 6, "BBB"), ("Cabal Ritual", 7, "BBBBB"), ("Rite of Flame", 0, "RR"),
                                               ("Culling the Weak", 0, "BBBB"), ("Demonic Tutor", 0, ""), ("Lotus Petal", 0, "")])
def test_what_a_ritual_adds_is_read_from_its_text(name, grave, made):
    from commander_lab.agents.csi import foresee
    ctx = SimpleNamespace(catalogue=CAT, view=SimpleNamespace(me=SimpleNamespace(graveyard=[{"name": "Swamp"}] * grave), opponents=[]))
    assert "".join(foresee.brings(ctx, name)[0]) == made


def test_a_mox_is_not_cast_where_its_imprint_would_be_declined():
    """F-094, tr-r23 gf-fresh-19 Blue Farm: eight cards with Chrome Mox and a land still to be played, and the imprint was declined."""
    assert ask("Chrome Mox with a land to play")[0] == "Ancient Tomb"


def test_a_mox_saves_a_card_from_the_discard():
    def more(_row, me):
        me["hand"] += [card("Force of Will", id=f"p99{i}") for i in range(3)]
    assert ask("Chrome Mox with a land to play", more)[0] == "Chrome Mox"


# ---- D: what a play is for reaches the prompts it asks ----------------------------------------------------------------------------------------

def test_a_draw_for_target_players_is_ours_first():
    """F-001, tr-r23 ia-seen-21 Sisay: Gleaming Splendor "we draw, they draw, we net a Treasure", and two opponents drew."""
    assert ask("Gleaming Splendor draws")[0] == "Sisay"


def test_the_second_draw_goes_where_it_pays_us():
    def named(row, _me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Sisay"]
    assert ask("Gleaming Splendor draws again", named)[0] == "RogSi"            # whose turn it is: the second card of the turn makes our Treasure


def test_a_player_who_is_to_lose_something_is_still_the_greatest_threat():
    def harm(row, _me):
        row["observation"]["stack"][-1]["ability_text"] = "Target player discards a card."
    assert ask("Gleaming Splendor draws", harm)[0] != "Sisay"


def test_a_copy_is_of_the_creature_that_does_something():
    """F-216, tr-r23 ia-fresh-15 Kinnan: Imposter Mech became Rograkh, a 0/1, beside Orcish Bowmasters."""
    assert ask("Imposter Mech beside Bowmasters")[0] == "Orcish Bowmasters"


def test_a_copy_of_any_deck_reads_what_the_creature_does():
    from commander_lab.agents.csi import for_us
    ctx = SimpleNamespace(catalogue=CAT, view=SimpleNamespace(me=SimpleNamespace(battlefield=[])))
    ranked = sorted(("Rograkh, Son of Rohgahh", "Orcish Bowmasters", "Esper Sentinel"), key=lambda n: for_us.use_of(ctx, n))
    assert ranked[0] == "Rograkh, Son of Rohgahh"


def test_a_second_copy_of_what_we_have_adds_nothing():
    """tr-r23 ia-fresh-12 RogThras row 119: Flesh Duplicate beside our own Enduring Vitality."""
    from commander_lab.agents.csi import for_us
    of = lambda *ours: for_us.use_of(SimpleNamespace(catalogue=CAT, view=SimpleNamespace(me=SimpleNamespace(battlefield=[SimpleNamespace(name=n) for n in ours]))), "Enduring Vitality")
    assert of("Enduring Vitality") < for_us.use_of(SimpleNamespace(catalogue=CAT, view=SimpleNamespace(me=SimpleNamespace(battlefield=[]))), "Rograkh, Son of Rohgahh") < of()


def test_an_exile_of_graveyards_is_no_board_wipe():
    """F-047, tr-r23 ia-fresh-02 RogSi: Mnemonic Betrayal "wipe: theirs 28.8 vs ours 5.7"."""
    assert ask("Mnemonic Betrayal as a wipe")[0] in (None, "no")


def test_a_real_wipe_is_still_one():
    def deluge(row, me):
        swap(me["hand"], "Mnemonic Betrayal", "Toxic Deluge")
        row["legal"]["choices"] = [dict(c, name="Toxic Deluge", mana_cost="{2}{B}") if c.get("name") == "Mnemonic Betrayal" else c for c in row["legal"]["choices"]]
    assert "wipe Toxic Deluge" in ask("Mnemonic Betrayal as a wipe", deluge)[1]


def test_a_second_search_waits_for_the_card_on_top():
    """F-055, tr-r23 ia-fresh-03 Sisay: Worldly Tutor for Selvala, then Vampiric Tutor shuffled her away at the same end step."""
    assert ask("Vampiric Tutor above Selvala")[0] in (None, "no")


def test_a_search_goes_out_where_nothing_lies_on_top():
    def drawn(_row, me):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Worldly Tutor"]
    assert ask("Vampiric Tutor above Selvala", drawn)[0] == "Vampiric Tutor"


@pytest.mark.parametrize("stack, colour", [([], "1"), ([{"name": "Ad Nauseam", "controller": "RogSi", "owner": "RogSi"}], "2")])
def test_the_colour_chosen_for_ad_nauseam_ends_with_it(monkeypatch, stack, colour):
    """F-204, tr-r23 ia-seen-16 RogSi: the loop cracked Lion's Eye Diamond for blue, and 14 times black "for what Ad Nauseam draws" was the answer."""
    start = planning.CsiPlayer.on_game_start

    def began(self, info):
        start(self, info)
        self.memory.__dict__["csi_dig_colour"] = (3, "B")
    monkeypatch.setattr(planning.CsiPlayer, "on_game_start", began)
    assert ask("Diamond colour in the loop", lambda row, _me: row["observation"].update(stack=stack))[0] == colour


def test_a_fetch_land_is_cracked_once_the_creature_is_there():
    """tr-r23 ia-fresh-01, RogThras: Misty Rainforest waits for Rograkh to resolve, not for the next turn."""
    def there(row, me):
        row["observation"]["stack"] = []
        me["battlefield"].append(card("Rograkh, Son of Rohgahh", id="p991", tapped=False, power="0", toughness="1"))
    assert ask("fetch below a creature")[0] in (None, "no")
    assert ask("fetch below a creature", there)[0] == "Misty Rainforest"
