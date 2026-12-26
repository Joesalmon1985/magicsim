"""Tests for scripts/win_audit.py and scripts/combo_reader.py (the independent win audit).

Run: .venv\\Scripts\\python.exe -m pytest tests/test_win_audit.py
No XMage game is started. Fixture files whose names contain SPOILERS hold real hands and libraries.
"""
import ast
import json
import pathlib
import sys
import tomllib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import combo_reader as cr  # noqa: E402
import win_audit as wa  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
DECK = {"k": "kinnan", "s": "sisay", "r": "rogthras", "b": "bluefarm"}
_cats = {}


def cat(deck):
    return _cats.setdefault(deck, cr.load(deck))


# ------------------------------------------------------------------ independence

@pytest.mark.parametrize("name", ["win_audit.py", "combo_reader.py"])
def test_imports_nothing_from_the_pilot(name):
    tree = ast.parse((ROOT / "scripts" / name).read_text(encoding="utf8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    bad = [m for m in mods if m.split(".")[0] in ("commander_lab", "agents")]
    assert not bad, bad


def test_never_reads_the_pilots_own_win_check_or_privileged_files():
    tree = ast.parse((ROOT / "scripts" / "win_audit.py").read_text(encoding="utf8"))
    strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 60}
    assert "win_found" not in strings
    assert not any("key.json" in s or s.strip("/\\") == "privileged" for s in strings)


# ------------------------------------------------------------------ reader: scenarios

SCEN = sorted((FIX / "combo-scenarios-SPOILERS").glob("*.toml"))


@pytest.mark.parametrize("f", SCEN, ids=[f.stem for f in SCEN])
def test_scenario(f):
    t = tomllib.loads(f.read_text(encoding="utf8"))
    deck = DECK[f.name[0]]
    r = cr.solve(cat(deck), *cr.from_toml(f, deck))
    assert r["win_this_turn"] == (t.get("expect") == "win")


def test_negative_scenarios_exist():
    assert any(tomllib.loads(f.read_text(encoding="utf8")).get("expect") != "win" for f in SCEN)


# ------------------------------------------------------------------ reader: real rows

def _rows(path):
    return json.load(open(path, encoding="utf8"))


@pytest.mark.parametrize("fixture", ["hg3-kinnan.json", "hg3-game1-sisay.json"])
def test_hand_verified_hg3_positions_are_wins(fixture):
    p = ROOT / "tests" / "fixtures" / fixture
    if not p.exists():
        p = ROOT.parents[2] / "tests" / "fixtures" / fixture    # staged under runs/combo-audit/repo
    if not p.exists():
        pytest.skip(fixture + " not present")
    cats = {d: cat(d) for d in DECK.values()}
    rows = _rows(p)
    assert rows
    for k, row in rows.items():
        r = wa.evaluate_row(row, cats)
        assert r["win_this_turn"] and r["certain"], k


def test_tr_r09m4_rows_match_the_hand_checks():
    rows = _rows(FIX / "win-audit-rows-SPOILERS.json")
    want = _rows(FIX / "win-audit-rows-expect-SPOILERS.json")
    cats = {d: cat(d) for d in DECK.values()}
    wrong = {k: wa.evaluate_row(rows[k], cats)["win_this_turn"] for k in rows if wa.evaluate_row(rows[k], cats)["win_this_turn"] != want[k]}
    assert not wrong, wrong
    assert any(not v for v in want.values())     # negatives (Caverns colour, tapped-out board) are included


# ------------------------------------------------------------------ classification

def row(i, rnd=3, mine=True, text="", notes=(), chosen=None, err=None, acc=True, passed=False, stack=0, sig="a", level=(6, "general"), dt="GAME_SELECT", inv=0):
    return dict(i=i, turn=rnd, mine=mine, r=text, notes=list(notes), chosen=chosen, err=err, acc=acc, passed=passed, inv=inv, stack=stack, sig=sig, level=level, dt=dt)


WIN = row(10, text="[x] develop")


def test_recognition_when_pilot_never_planned_a_win():
    rows = [WIN, row(11, text="L6 general: [develop] hold")]
    kind, _ = wa.classify(rows, 3, WIN, False)
    assert kind == "recognition"


def test_execution_when_pilot_planned_a_win_and_did_not_finish():
    rows = [WIN, row(11, text="L2 victory: [win] verified win (Kinnan loop)", level=(2, "victory"))]
    kind, d = wa.classify(rows, 3, WIN, False)
    assert kind == "execution" and d["sub"] == "planned_win"


def test_not_a_verified_win_is_not_a_plan():
    rows = [WIN, row(11, text="L2 victory: [win] rog lines: digs (not a verified win)", level=(2, "victory"))]
    kind, _ = wa.classify(rows, 3, WIN, False)
    assert kind == "execution" and True    # a dig is a loop step, but never `planned_win`
    assert wa.classify(rows, 3, WIN, False)[1]["sub"] == "engine_only"


def test_engine_when_step_not_offered_while_planning():
    rows = [WIN, row(11, text="L2 victory: [win] verified win; the step was not offered", level=(2, "victory"))]
    kind, _ = wa.classify(rows, 3, WIN, False)
    assert kind == "engine"


def test_engine_when_an_accepted_cast_does_nothing_on_the_line():
    ch = dict(action="cast", name="Basalt Monolith")
    a = row(11, text="L6 general", chosen=ch, sig="s1")
    b = row(12, text="L6 general", sig="s1")
    kind, _ = wa.classify([WIN, a, b], 3, WIN, False, ["cast Basalt Monolith"])
    assert kind == "engine"


def test_off_line_noop_is_not_blamed_when_no_plan_ran():
    ch = dict(action="cast", name="Birds of Paradise")
    a = row(11, text="L6 general", chosen=ch, sig="s1")
    b = row(12, text="L6 general", sig="s1")
    kind, _ = wa.classify([WIN, a, b], 3, WIN, False, ["cast Basalt Monolith"])
    assert kind == "recognition"


def test_game_error_is_an_engine_failure():
    assert wa.classify([WIN], 3, WIN, True)[0] == "engine"


# ------------------------------------------------------------------ outputs

def test_public_summary_names_no_hands_games_or_cards():
    results = [dict(game="runs/x/2026-g01-f001", seats=[dict(seat=0, deck="kinnan", won=False, won_round=None, own_rounds=3, rows=9, evaluated=2, seconds=0.1,
               records=[dict(round=3, own_turn=True, evaluated=1, engine=["INF_ANY"], outlets=["Thrasios"], win=True, certain=True, weak=False, near=False, capped=False,
                             instant_only=False, taken=False, won_round=None, failure="recognition",
                             first_win=dict(i=5, line=["cast Secret Card"], win=True, certain=True, mine=True, turn=3))])])]
    S = wa.build_summary(results)
    blob = json.dumps(S)
    assert "Secret Card" not in blob and "g01" not in blob and "hand" not in blob.lower()
    assert S["kinnan"]["certain_available"] == 1 and S["kinnan"]["failures"]["recognition"]["certain"] == 1


def test_a_land_whose_text_says_it_enters_tapped_gives_no_mana_this_turn():
    """tr-r09m4 fresh-04 round 3 was first checked by hand as a win; its second blue came from Hedge Maze, played that turn.
    The card reads "enters tapped", so after Basalt Monolith one coloured mana is left and no line in the hand costs only one."""
    from commander_lab.catalogue import Catalogue
    rules = Catalogue.load(ROOT / "data" / "catalogue" / "lab-decks-v1.json").get("Hedge Maze")["rules"]
    assert "{this} enters tapped." in rules
    assert cat("kinnan")["cards"]["Hedge Maze"]["etb_tapped_after_turn"] == 0


def _kinnan_board(tapped=("Grim Monolith",), without=()):
    field = ["Badgermole Cub", "Birds of Paradise", "Grim Monolith", "Kinnan, Bonder Prodigy", "Mox Opal", "Springleaf Drum",
             "Thrasios, Triton Hero", "Tropical Island", "Waterlogged Grove", "Shifting Woodland", "Forest", "Wild Growth"]
    me = dict(name="Kinnan", life=30, hand=["Green Sun's Zenith", "Lotus Petal"], graveyard=[], exile=[], pool={}, library=70,
              battlefield=[dict(name=n, tapped=n in tapped, sick=False) for n in field if n not in without])
    opp = [dict(name=f"O{i}", life=40, hand=[], graveyard=[], exile=[], pool={}, library=80, battlefield=[]) for i in range(3)]
    return me, opp, dict(mine=True, phase="main1", land_drop=False, round=6)


def test_a_tapped_monolith_is_an_engine_when_its_untap_can_be_paid_after_the_tutor():
    # Green Sun's Zenith for seven finds Nyxbloom, then {4} untaps the Monolith: the win the audit once missed
    cat = cr.load("kinnan")
    assert cr.solve(cat, *_kinnan_board())["win_this_turn"]
    assert not cr.solve(cat, *_kinnan_board(without=("Mox Opal", "Springleaf Drum", "Forest", "Birds of Paradise")))["win_this_turn"]


def test_extra_mana_of_the_cub_and_of_wild_growth_counts():
    cat = cr.load("kinnan")
    full, no_cub, no_growth = (len(cr.S(cat, *_kinnan_board(without=w)).pay_units) for w in ((), ("Badgermole Cub",), ("Wild Growth",)))
    assert no_cub == full - 1 and no_growth == full - 1


def test_a_game_the_runner_set_aside_is_not_read(tmp_path):
    for name in ("aborted-20260101-000000-g01-aaaa", "20260101-000100-g01-bbbb"):
        (tmp_path / name / "decisions").mkdir(parents=True)
        (tmp_path / name / "game.json").write_text("{}", encoding="utf-8")
    assert [g.name for g in wa.resolve([str(tmp_path)])] == ["20260101-000100-g01-bbbb"]


def _k(hand, field, tapped=(), lib_out=()):
    me = dict(name="Kinnan", life=30, hand=list(hand), graveyard=list(lib_out), exile=[], pool={}, library=80,
              battlefield=[dict(name=n, tapped=n in tapped, sick=False) for n in field])
    opp = [dict(name=f"O{i}", life=40, hand=[], graveyard=[], exile=[], pool={}, library=80, battlefield=[]) for i in range(3)]
    return me, opp, dict(mine=True, phase="main1", land_drop=False, round=4)


def test_mox_opal_needs_three_artifacts():
    field = ["Kinnan, Bonder Prodigy", "Mox Opal", "Island"]
    c = cat("kinnan")
    assert len(cr.S(c, *_k((), field)).pay_units) == 1
    assert len(cr.S(c, *_k((), field + ["Springleaf Drum", "Treasure Vault"])).pay_units) == 6      # Vault is a land: 1 + 2 + 2 + 1


def test_transmute_artifact_charges_the_mana_value_difference():
    # Mox Amber is given up for Basalt Monolith: {U}{U} and {3}
    c, rule = cat("kinnan"), next(r for r in cat("kinnan")["rules"] if r["id"] == "K-T11")
    basalt = lambda st: any("Basalt Monolith" in line for o in cr.S(c, *st).try_rule(rule)[0] for line in o.line)
    short = ["Kinnan, Bonder Prodigy", "Mox Amber", "Island", "Island"]
    assert not basalt(_k(("Transmute Artifact",), short))
    assert basalt(_k(("Transmute Artifact",), short + ["Island"]))


def test_a_source_that_paid_is_not_tapped_again():
    c = cat("kinnan")
    st = cr.S(c, *_k((), ["Kinnan, Bonder Prodigy", "Treasure Vault", "Island"]))
    rule = next(r for r in c["rules"] if r["id"] == "K-C2")
    assert st.clone().atom("untapped:Treasure Vault", rule)
    assert st.pay("{2}") and not st.atom("untapped:Treasure Vault", rule)


# ------------------------------------------------------------------ Chrome Mox makes its imprinted card's colours only

@pytest.mark.parametrize("rules,units", [
    (["[Imprinted card - Delney, Streetwise Lookout]"], ["W"]),      # tr-r11b fresh-05: Oracle and Consultation were never payable
    (["Imprint"], []),
    (None, ["*"]),
])
def test_chrome_mox_makes_only_its_imprinted_colours(rules, units):
    p = {"name": "Chrome Mox", "rules": rules}
    me = dict(name="Chrome Mox", tapped=False, sick=False, imprint=cr.imprint_of(p))
    st = cr.S.__new__(cr.S)
    st.cards, st.facts, st.tags, st.bf = cat("bluefarm")["cards"], set(), set(), [me]
    assert st.out(me) == units


def test_a_phased_out_creature_is_not_on_the_battlefield():
    """tr-r11b fresh-09: Rograkh, phased out by Talon Gates, is still listed; Gaea's Cradle counts one creature fewer."""
    row = json.loads((FIX / "rog-rows.json").read_text(encoding="utf8"))["r11b-fresh-09-101"][-1]
    perms = next(b for b in row["observation"]["board"] if b.get("is_you"))["battlefield"]
    names = [p["name"] for p in cr.present(perms)]
    assert len(names) == len(perms) - 1 and "Rograkh, Son of Rohgahh" not in names
    assert cr.present(names_only := [{"name": "Gaea's Cradle"}, {"name": "X", "power": "1"}]) == names_only


def test_the_one_ring_shields_until_its_controllers_next_turn():
    """tr-r11d fresh-12 round 3: Kinnan had just cast The One Ring; 36 Squirrels at it did nothing."""
    def row(turn, active, ring=True):
        return dict(turn=turn, active_player=active, observation=dict(board=[
            dict(name="Me", is_you=True, battlefield=[dict(id="r0", name="The One Ring")]),
            dict(name="K", life=30, battlefield=[dict(id="r1", name="The One Ring")] if ring else [])]))
    before, after = wa.Shields(["K", "Me"]), wa.Shields(["Me", "K"])
    assert before.see(row(1, "K", ring=False)) == [] and after.see(row(1, "Me", ring=False)) == []
    assert before.see(row(3, "Me")) == ["K"]                # cast on K's turn of this round, just before ours
    assert before.see(row(4, "K")) == before.see(row(4, "Me")) == []
    assert after.see(row(3, "K")) == ["K"]
    assert after.see(row(4, "Me")) == ["K"]                 # K's next turn is still to come
    assert after.see(row(4, "K")) == []


def test_the_turn_passes_to_the_seat_before():
    s = wa.Shields(["RogThras", "Sisay", "BlueFarm", "Kinnan"])
    s.see(dict(turn=1, active_player="Sisay", observation={}))
    assert s.order == ["Sisay", "RogThras", "Kinnan", "BlueFarm"]


def test_every_damage_finisher_is_a_rule_of_the_catalogue():
    ids = {r["id"] for d in DECK.values() for r in cat(d)["rules"]}
    assert set(wa.DAMAGE) <= ids


# ------------------------------------------------------------------ round 13: mana counted once

def position(deck, hand, board, graveyard=(), opp=(), tapped=(), sick=(), active="me"):
    perm = lambda n: dict(name=n, tapped=n in tapped, sick=n in sick)
    me = dict(name="me", life=40, hand=list(hand), battlefield=[perm(n) for n in board], graveyard=list(graveyard), exile=[], pool={}, library=80)
    other = dict(name="them", life=40, hand=[], battlefield=[dict(name=n, tapped=False, sick=False) for n in opp], graveyard=[], exile=[])
    return cat(deck), me, [other], dict(mine=active == "me", active=active, phase="main1", land_drop=False, round=5)


ENGINE = ["Gaea's Cradle", "Rograkh, Son of Rohgahh", "Shang-Chi, Master of Kung Fu", "Pia, Aether Ascetic", "Training Grounds"]
ENGINE_HAND = ["Enduring Vitality", "The Unbeatable Squirrel Girl"]


def test_a_tapped_cradle_gives_nothing_for_a_creature_that_arrives_later():
    st = cr.S(*position("rogthras", ENGINE_HAND, ENGINE, sick=["Pia, Aether Ascetic"]))
    assert len(st.pay_units) == 3 and st.cast("Enduring Vitality")
    assert st.pay_units == ["*", "*"]                       # Rograkh and Pia; the fourth Cradle mana was never there


def test_a_cradle_still_untapped_grows_with_the_new_creature():
    st = cr.S(*position("rogthras", ENGINE_HAND, ENGINE + ["Forest", "Island", "Taiga"], sick=["Pia, Aether Ascetic"]))
    assert len(st.pay_units) == 6 and st.cast("Enduring Vitality")
    assert len(st.pay_units) == 3 + 2 + 1                   # left over, the two creatures, the Cradle's extra


def test_squirrel_girls_own_mana_is_counted_once():
    assert not cr.solve(*position("rogthras", ENGINE_HAND, ENGINE, sick=["Pia, Aether Ascetic"]))["win_this_turn"]


def test_squirrel_girl_with_two_more_lands_does_win():
    r = cr.solve(*position("rogthras", ENGINE_HAND, ENGINE + ["Forest", "Taiga"], sick=["Pia, Aether Ascetic"]))
    assert r["win_this_turn"]


# ------------------------------------------------------------------ round 17: a finisher in the graveyard

def _row383():
    """tr-r17 ia-seen-01 seat 2 row 383: RogThras passed the turn with this in play, against one opponent at 28 life."""
    d = json.loads((ROOT / "tests" / "fixtures" / "rog-round17.json").read_text(encoding="utf-8"))["squirrels383"]
    return d, next(b for b in d["observation"]["board"] if b.get("is_you"))


def test_shifting_woodland_as_samut_is_the_haste_of_the_squirrels():
    d, me = _row383()
    me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Thrasios, Triton Hero"]          # no draws
    r = cr.solve(cr.load("rogthras"), *cr.from_row(d))
    assert r["win_this_turn"] and r["certain"] and {"R-E1", "R-H3", "R-F2"} <= set(r["used"])
    me["graveyard"] = [c for c in me["graveyard"] if (c if isinstance(c, str) else c["name"]) not in ("Finale of Devastation", "Gamble")]
    me["exile"] = ["Finale of Devastation", "Gamble", "Eternal Witness"]
    assert not cr.solve(cr.load("rogthras"), *cr.from_row(d))["win_this_turn"]          # three card types: no delirium


def test_eternal_witness_drawn_with_the_library_returns_finale():
    cat = cr.load("rogthras")
    d, me = _row383()
    me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Shifting Woodland"]
    r = cr.solve(cat, *cr.from_row(d))
    assert r["win_this_turn"] and {"R-R1", "R-R2"} & set(r["used"])
    me["graveyard"] = [c for c in me["graveyard"] if (c if isinstance(c, str) else c["name"]) not in ("Finale of Devastation", "Samut, Hazoret's Champion")]
    me["exile"] = ["Finale of Devastation", "Samut, Hazoret's Champion"]
    assert not cr.solve(cat, *cr.from_row(d))["win_this_turn"]


def test_untapped_squirrels_pay_through_earthcraft_and_tapped_ones_do_not():
    d, me = _row383()
    assert cr.S(cr.load("rogthras"), *cr.from_row(d)).num("sg_runs_basic") == 1
    for c in me["battlefield"]:
        if "Squirrel" in c["name"]:
            c["tapped"] = True
    assert cr.S(cr.load("rogthras"), *cr.from_row(d)).num("sg_runs_basic") == 0


# ------------------------------------------------------------------ round 13: opposing pieces that limit casting

BREACH = dict(hand=["Brain Freeze", "Lion's Eye Diamond"], board=["City of Brass", "Scrubland", "Volcanic Island", "Underworld Breach"],
              graveyard=["Thassa's Oracle", "Gifts Ungiven", "Diabolic Intent", "Enlightened Tutor", "Misty Rainforest", "Scalding Tarn",
                         "Windswept Heath", "Sevinne's Reclamation"])


def test_deafening_silence_stops_a_breach_loop():
    assert not cr.solve(*position("bluefarm", **BREACH, opp=["Deafening Silence"]))["win_this_turn"]


def test_the_same_breach_loop_wins_past_a_creature_that_limits_nothing():
    assert cr.solve(*position("bluefarm", **BREACH, opp=["Esper Sentinel"]))["win_this_turn"]


@pytest.mark.parametrize("piece,card,active,allowed", [
    ("Grand Abolisher", "Demonic Consultation", "them", False), ("Grand Abolisher", "Demonic Consultation", "me", True),
    ("Lavinia, Azorius Renegade", "Lion's Eye Diamond", "me", False), ("Lavinia, Azorius Renegade", "Thassa's Oracle", "me", True),
    ("Teferi, Time Raveler", "Demonic Consultation", "them", False), ("Teferi, Time Raveler", "Demonic Consultation", "me", True)])
def test_what_an_opposing_piece_lets_us_cast(piece, card, active, allowed):
    assert cr.S(*position("bluefarm", [card], ["Underground Sea"], opp=[piece], active=active)).may_cast(card) == allowed


# ------------------------------------------------------------------ round 13: attempted and stopped

def logged(i, stack=(), board=()):
    """A raw decision row: only what Stops reads."""
    return dict(turn=3, active_player="me", observation=dict(stack=list(stack), board=[
        dict(name="me", is_you=True, battlefield=[dict(name=n) for n in board])]))


OURS = dict(owner="me", name="Basalt Monolith")


def counter(target):
    return dict(owner="them", name="Swan Song", targets=[dict(name=target)])


def stops(*rows):
    s = wa.Stops("me")
    for i, r in enumerate(rows):
        s.see(r, i)
    return s.all()


def test_a_countered_piece_is_a_stopped_win_not_a_missed_one():
    found = stops(logged(0, [OURS]), logged(1, [counter("Basalt Monolith"), OURS]), logged(2))
    assert [(e["card"], e["stopper"]) for e in found] == [("Basalt Monolith", "Swan Song")]
    cast = dict(WIN, i=0, r="[win] committed: cast Basalt Monolith", level=None)
    kind, d = wa.classify([cast, dict(cast, i=1, r="pass")], 3, cast, False, ["cast Basalt Monolith"], found)
    assert (kind, d["stopper"]) == ("stopped", "Swan Song")


def test_a_counter_that_was_itself_answered_stopped_nothing():
    assert stops(logged(0, [counter("Basalt Monolith"), OURS]), logged(1, [OURS]), logged(2, board=["Basalt Monolith"])) == []


def test_removal_of_a_card_outside_the_line_leaves_the_miss():
    found = stops(logged(0, [counter("Birds of Paradise (0/1) (me's)")], ["Birds of Paradise"]), logged(1))
    cast = dict(WIN, i=0, r="[win] committed: cast Basalt Monolith", level=None)
    assert len(found) == 1 and wa.classify([cast], 3, cast, False, ["cast Basalt Monolith"], found)[0] != "stopped"


def test_a_countered_ability_is_a_stop_although_the_engine_does_not_name_it():
    """tr-r16-ia-seen-02, round 5: Trickbind on Sisay's search, target "Ability"."""
    search = dict(owner="me", name="Sisay, Weatherlight Captain", ability_text="{W}{U}{B}{R}{G}: Search your library for a legend")
    bind = dict(owner="them", name="Trickbind", targets=[dict(name="Ability", id="p416")])
    on = ["Sisay, Weatherlight Captain"]
    assert [(e["card"], e["stopper"]) for e in stops(logged(0, [search], on), logged(1, [bind, search], on), logged(2, board=on))] == [
        ("Sisay, Weatherlight Captain", "Trickbind")]
    assert stops(logged(0, [bind, search], on), logged(1, [search], on), logged(2, board=on)) == []          # the Trickbind was stopped
    assert stops(logged(0, [bind, OURS], on), logged(1, [OURS], on), logged(2, board=on)) == []              # it was aimed at no spell of ours
    theirs = dict(search, owner="other")
    assert stops(logged(0, [bind, theirs, search], on), logged(1, board=on)) == []                           # whose ability it met is not known


def test_removal_stops_the_permanent_it_removes_and_not_a_trigger_of_that_name():
    """tr-r16-ia-seen-04, round 6: Snuff Out on Hullbreaker Horror was countered while a trigger of the Horror resolved."""
    trigger = dict(owner="me", name="Hullbreaker Horror", ability_text="Whenever you cast a spell, choose up to one")
    snuff = dict(owner="them", name="Snuff Out", targets=[dict(name="Hullbreaker Horror (7/8) [tapped] (yours)")])
    on = ["Hullbreaker Horror"]
    assert stops(logged(0, [trigger, snuff], on), logged(1, [snuff], on), logged(2, board=on)) == []
    assert [(e["card"], e["kind"]) for e in stops(logged(0, [trigger, snuff], on), logged(1, [trigger]))] == [("Hullbreaker Horror", "permanent")]
    rift = dict(owner="them", name="Cyclonic Rift", targets=[dict(name="Sol Ring [tapped] (yours)")])
    assert [e["card"] for e in stops(logged(0, [rift], ["Sol Ring"]), logged(1))] == ["Sol Ring"]


def test_silence_stops_only_on_our_own_turn():
    silence = dict(owner="them", name="Silence", targets=[])
    assert [e["kind"] for e in stops(logged(0, [silence]), logged(1))] == ["lock"]
    assert stops(dict(logged(0, [silence]), active_player="them"), logged(1)) == []


def test_a_stopped_win_does_not_lower_conversion():
    rec = lambda failure: dict(own_turn=False, near=False, win=True, capped=False, certain=True, weak=False, taken=False,
                               instant_only=False, failure=failure)
    d = wa.build_summary([dict(seats=[dict(deck="kinnan", won=False, records=[rec("stopped"), rec("recognition")])])])["kinnan"]
    assert (d["certain_available"], d["failures"]["stopped"]["certain"], d["failures"]["recognition"]["certain"]) == (1, 1, 1)


@pytest.mark.parametrize("deck", ["rogsi", "bluefarm", "sisay", "kinnan", "rogthras", "hashaton"])
def test_gemstone_caverns_makes_colours_only_with_its_luck_counter(deck):
    """tr-r16-gf-seen-04, RogSi round 3: a win was called certain on a Caverns played from the hand for blue."""
    seat = lambda **kw: dict(dict(name="me", life=40, hand=[], battlefield=[], graveyard=[], exile=[], pool={}, library=90), **kw)
    turn = dict(mine=True, phase="main1", land_drop=True)
    cave = lambda **kw: dict(name="Gemstone Caverns", tapped=False, sick=False, **kw)
    units = lambda **kw: cr.S(cat(deck), seat(**kw), [], turn).pay_units
    assert units(hand=["Gemstone Caverns"]) == ["C"]
    assert units(battlefield=[cave(counters=None)]) == ["C"]
    assert units(battlefield=[cave(counters={"luck": 1})]) == ["*"]
    assert units(hand=["Gemstone Caverns", "Command Tower"])[0] != "C"          # the better land is played


def _choices(*cards, pick="no", **kw):
    return dict(legal=dict(choices=[dict(id=n, name=n, action="cast") for n in cards] + kw.pop("more", [])), decision=dict(choice=pick), is_pass=pick == "no", **kw)


def test_a_loyalty_ability_is_there_once_a_turn():
    """tr-r18 gf-fresh-06: Tezzeret had fetched Basalt Monolith this turn, and the reader let him search again."""
    walker = "Tezzeret the Seeker"
    act = dict(id=walker, name=walker, action="activate", playable_abilities=["+1: Untap up to two target artifacts.", "-X: Search your library ..."])
    base = dict(player="Me", active_player="Me", turn=3, commander="Kinnan, Bonder Prodigy", decision_type="GAME_SELECT", observation=dict(
        board=[dict(name="Me", is_you=True, hand=["Sol Ring"], battlefield=[dict(id=walker, name=walker), dict(id="k", name="Forest")])]))
    a = wa.SeatAudit({"kinnan": cat("kinnan")}, me="Me")
    names = lambda r: [p["name"] for p in wa.own_view(a.as_it_is(r))["battlefield"]]        # noqa: E731
    assert names(base | _choices(more=[act], pick=walker)) == [walker, "Forest"]
    assert names(base | _choices()) == ["Forest"]
    assert names(base | _choices() | dict(turn=4)) == [walker, "Forest"]


def test_under_a_resolved_silence_only_the_board_can_win():
    """tr-r17 ia-seen-06: Orim's Chant had resolved, and a hand of spells was still called a win."""
    a = wa.SeatAudit({"rogsi": cat("rogsi")}, me="Me")
    base = dict(player="Me", active_player="Me", turn=2, commander="Silas Renn, Seeker Adept", decision_type="GAME_SELECT", observation=dict(
        board=[dict(name="Me", is_you=True, hand=["Underworld Breach", "Badlands"], graveyard=["Brain Freeze"], battlefield=[])]))
    row = base | _choices()
    assert a.as_it_is(row) is row
    a.stops.found.append(dict(kind="lock", round=2, i=1, card="Orim's Chant", by="Foe", stopper="Orim's Chant"))
    seen = wa.own_view(a.as_it_is(row))
    assert (seen["hand"], seen["graveyard"]) == (["Badlands"], [])
    castable = base | _choices("Underworld Breach")
    assert a.as_it_is(castable) is castable                                  # the engine still offers a spell: it was answered
    later = row | dict(turn=3)
    assert a.as_it_is(later) is later


def _diamond(hand=("Lion's Eye Diamond", "Demonic Tutor", "Brain Freeze", "Beseech the Mirror", "Arcane Signet", "Into the Flood Maw", "Starting Town"), board=("Scrubland", "Underground Sea"), **kw):
    return cr.solve(*position("bluefarm", list(hand), list(board), **{**dict(graveyard=["Scalding Tarn", "Verdant Catacombs"]), **kw}))


def test_the_diamond_is_cracked_under_our_own_tutor():
    """tr-r18 gf-seen-06 row 14: two lands, Demonic Tutor and the Diamond; {R}{R}{R} waits for Underworld Breach."""
    r = _diamond()
    assert r["win_this_turn"] and any("cracked under it" in x for x in r["line"]), r["line"]
    assert not _diamond(board=("Scrubland",))["win_this_turn"]                                # the tutor cannot be paid
    assert not _diamond(hand=("Lion's Eye Diamond", "Gamble", "Brain Freeze", "Beseech the Mirror", "Arcane Signet", "Into the Flood Maw", "Starting Town"))["win_this_turn"]     # it discards at random
    assert not _diamond(hand=("Lion's Eye Diamond", "Demonic Tutor", "Brain Freeze"), graveyard=[])["win_this_turn"]                     # nothing to escape with


def test_one_brain_freeze_empties_a_library_of_five():
    """tr-r18 gf-fresh-01 row 303: Breach in play, the Oracle among the last five cards."""
    def small(library, cast, board=("Underworld Breach", "Volcanic Island", "Underground Sea", "Tundra", "Tropical Island"), hand=("Brain Freeze",)):
        me = dict(name="me", life=20, hand=list(hand), graveyard=["Island"], exile=[], pool={}, library=library,
                  battlefield=[dict(name=n, tapped=False, sick=False) for n in board])
        turn = dict(mine=True, active="me", phase="main1", land_drop=False, round=5, cast=cast)
        return cr.solve(cat("rogsi"), me, [dict(name="o", life=40, hand=[], graveyard=[], exile=[], battlefield=[], library=80)], turn)
    assert small(5, 1)["win_this_turn"] and not small(7, 1)["win_this_turn"] and not small(5, 0)["win_this_turn"]
    assert not small(5, 1, board=("Underworld Breach", "Volcanic Island", "Underground Sea", "Tundra"))["win_this_turn"]       # {1}{U}, then {U}{U}


def test_own_spells_of_the_turn_are_counted_from_the_stack():
    a = wa.SeatAudit({}, me="Me")
    row = lambda turn, *stack: dict(player="Me", active_player="Me", turn=turn, commander="x", observation=dict(board=[], stack=list(stack)))   # noqa: E731
    ours = lambda k: dict(id=k, name=k, owner="Me")      # noqa: E731
    got = [a.as_it_is(row(*r)).get("own_spells") for r in ((1, ours("a")), (1, ours("a")), (1, dict(ours("b"), ability_text="x")), (1, ours("c")), (1,), (2,))]
    assert got == [1, 1, 1, 2, 2, None]


VAULT_HAND = ["Basalt Monolith", "Chord of Calling", "Pact of Negation", "Rhystic Study", "Thrasios, Triton Hero"]


def test_a_land_tapped_for_the_engine_is_no_outlet_later():
    """tr-r19 ia-fresh-01 row 100: three mana in all, Treasure Vault's among them, pay for Basalt Monolith. Its own mana comes too late to
    leave the Vault untapped."""
    def won(board, hand=VAULT_HAND, tapped=()):
        return cr.solve(*position("kinnan", hand, board, tapped=tapped))["win_this_turn"]
    board = ["Chrome Mox", "Kinnan, Bonder Prodigy", "Rograkh, Son of Rohgahh"]
    assert not won(board + ["Treasure Vault"])
    assert won(board + ["Treasure Vault", "Island"])                                              # the Island pays in its place
    assert won(["Kinnan, Bonder Prodigy", "Basalt Monolith", "Treasure Vault"])                   # nothing had to be paid
    assert not won(["Kinnan, Bonder Prodigy", "Basalt Monolith", "Treasure Vault"], tapped=["Treasure Vault"])
    # the same with the Vault still in hand: this turn's land pays or converts, not both
    turn = dict(mine=True, active="me", phase="main1", land_drop=True, round=5)
    def from_hand(board):
        c, me, opp, _ = position("kinnan", VAULT_HAND + ["Treasure Vault"], board)
        return cr.solve(c, me, opp, turn)["win_this_turn"]
    assert not from_hand(board) and from_hand(board + ["Island"])


def test_a_commander_an_opponent_controls_is_not_cast():
    """tr-r19 ia-fresh-02 row 208: Gilded Drake took Hashaton; the row's command zone names nobody."""
    def won(**kw):
        nm = lambda *names: [dict(name=n) for n in names]       # noqa: E731
        me = dict(name="me", is_you=True, life=23, hand=nm("Dack Fayden, Helping Hand", "Lion's Eye Diamond", "Chrome Mox", "Twincast"), graveyard=[], exile=[],
                  library_size=78, battlefield=nm("Tundra", "Watery Grave"), **kw)
        them = [dict(name=f"o{k}", life=36, battlefield=nm("Hashaton, Scarab's Fist") if not k else [], library_size=80) for k in range(3)]
        row = dict(player="me", active_player="me", step="PRECOMBAT_MAIN", turn=5, observation=dict(board=[me, *them]))
        return cr.solve(cat("hashaton"), *cr.from_row(row))["win_this_turn"]
    assert not won() and won(commanders=["Hashaton, Scarab's Fist"])


def test_the_claims_of_round_19():
    """The rows themselves: two wins that were none, and one that rests on the order of the library."""
    rows = json.loads((pathlib.Path(__file__).parent / "fixtures" / "win-audit-rows.json").read_text(encoding="utf-8"))
    got = {k: cr.solve(cat(wa.deck_of(r["commander"])), *cr.from_row(r)) for k, r in rows.items()}
    assert {k: (v["win_this_turn"], v["certain"]) for k, v in got.items()} == {
        "tr-r19 ia-fresh-01 s0 row 100": (False, False), "tr-r19 ia-fresh-02 s2 row 208": (False, False), "tr-r19 ia-seen-04 s3 row 66": (True, False)}


def test_mox_amber_has_the_colours_of_our_legends():
    """tr-r16 ia-fresh-04 row 61: Hashaton is white and black, so Morphic Pool is the only blue source of Careful Study's {U}{2}{U}."""
    c, me, opp, turn = position("hashaton", [], ["Hashaton, Scarab's Fist", "Mox Amber"])
    assert cr.S(c, me, opp, turn).pay_units == ["BW"] and not cr.S(c, dict(me, battlefield=me["battlefield"][1:]), opp, turn).pay_units
    three = [dict(name=f"o{k}", life=40, hand=[], graveyard=[], exile=[], battlefield=[]) for k in range(3)]
    c, me, _, turn = position("hashaton", ["Careful Study", "Dack Fayden, Helping Hand"], ["Hashaton, Scarab's Fist", "Mox Amber", "Morphic Pool", "Vault of Champions"])
    assert not cr.solve(c, me, three, turn)["win_this_turn"]
    assert cr.solve(c, dict(me, battlefield=me["battlefield"] + [dict(name="Island", tapped=False, sick=False)]), three, turn)["win_this_turn"]
    # a second legend adds a colour, not a mana
    s = cr.S(*position("rogsi", ["Swamp"], ["Rograkh, Son of Rohgahh", "Mox Amber"]))
    s.enter("Silas Renn, Seeker Adept")
    assert s.pay_units == ["BRU"]
    drum = lambda *board, tapped=(): cr.S(*position("rogsi", [], ["Springleaf Drum", *board], tapped=tapped)).pay_units      # noqa: E731
    rog = "Rograkh, Son of Rohgahh"
    assert drum(rog) == ["*"] and not drum() and not drum(rog, tapped=[rog])


def test_hullbreakers_loop_needs_a_first_spell():
    """tr-r16 ia-seen-04 row 167: every rock in play and Dispel alone in hand, nothing to counter."""
    board = ["Hullbreaker Horror", "Kinnan, Bonder Prodigy", "Sol Ring", "Simic Signet", "Forest", "Hedge Maze", "Tropical Island"]
    live = lambda *hand, board=board: "INF_C" in cr.solve(*position("kinnan", list(hand), board))["unbounded_engine"]      # noqa: E731
    assert not live("Dispel") and not live() and not live("Force of Negation", "Forest")
    assert live("Sink into Stupor") and live("Delighted Halfling")
    assert live("Sol Ring", board=[b for b in board if b != "Sol Ring"])


# ------------------------------------------------------------------ round 22: bans, redirections and the first pass of a loop

def test_an_ability_can_forbid_the_noncreature_spells_too():
    """tr-r22 ia-fresh-08 s0 row 151: Ranger-Captain of Eos had been sacrificed, and Snap in hand was still called a win."""
    text = "Sacrifice Ranger-Captain of Eos: Your opponents can't cast noncreature spells this turn."
    a = wa.SeatAudit({"rogthras": cat("rogthras")}, me="Me")
    row = dict(player="Me", active_player="Me", turn=5, commander="Thrasios, Triton Hero", decision_type="GAME_SELECT", step="PRECOMBAT_MAIN", message="",
               observation=dict(stack=[], board=[dict(name="Me", is_you=True, hand=["Snap", "Eternal Witness", "Taiga"], graveyard=["Snap"], battlefield=[])])) | _choices(
                   "Eternal Witness")
    held = lambda r: wa.own_view(a.as_it_is(r))["hand"]        # noqa: E731
    assert held(row) == ["Snap", "Eternal Witness", "Taiga"]
    ban = dict(owner="Foe", name="Ranger-Captain of Eos", ability_text=text)
    a.stops.see(dict(row, observation=dict(row["observation"], stack=[ban])), 1)
    a.stops.see(row, 2)
    assert held(row) == ["Eternal Witness", "Taiga"]
    assert held(row | _choices("Snap")) == ["Snap", "Eternal Witness", "Taiga"]            # the engine offers it: the ban was answered
    assert held(row | dict(turn=6)) == ["Snap", "Eternal Witness", "Taiga"]


def test_a_ban_stopped_nothing_when_a_win_was_still_there_after_it():
    ban = [dict(kind="lock", round=3, i=11, card="Silence", by="Foe", stopper="Silence")]
    rows = [WIN, row(12, text="L6 general: [develop] hold")]
    assert wa.classify(rows, 3, WIN, False, (), ban, 10)[0] == "stopped"
    assert wa.classify(rows, 3, WIN, False, (), ban, 12)[0] == "recognition"


def test_an_ability_given_another_target_was_stopped():
    """tr-r22 ia-fresh-14 s0 rows 124 to 126: Deflecting Swat turned Oboro Breezecaller's untap to a land of Kinnan's."""
    on = ["Oboro Breezecaller", "Gaea's Cradle"]
    untap = lambda t: dict(owner="me", name=on[0], ability_text="{2}, Return a land you control to its owner's hand: Untap target land.", targets=[dict(name=t, id=t)])        # noqa: E731
    swat = dict(owner="them", name="Deflecting Swat", targets=[dict(name="Ability", id="p388")])
    before = [logged(0, [untap("Cradle")], on), logged(1, [swat, untap("Cradle")], on)]
    assert [(e["card"], e["stopper"]) for e in stops(*before, logged(2, [untap("Shifting Woodland")], on))] == [("Oboro Breezecaller", "Deflecting Swat")]
    assert stops(*before, logged(2, [untap("Cradle")], on), logged(3, board=on)) == []


def _witness(others, hand=("Snap",), graveyard=(), **kw):
    board = ["Gaea's Cradle", "Volcanic Island", *others]
    return cr.solve(*position("rogthras", ["Eternal Witness", *hand], board, graveyard=list(graveyard), **kw))


def test_the_witness_loop_needs_three_mana_beside_cradle_at_five_creatures():
    """tr-r22 gf-fresh-01 s3 row 61: Gaea's Cradle paid for Eternal Witness on every pass, which left nothing, for ever."""
    four = ["Thrasios, Triton Hero", "Rograkh, Son of Rohgahh", "Spellseeker", "Collector Ouphe"]
    engine = lambda r: "R-E4" in " ".join(r["line"])        # noqa: E731
    assert not engine(_witness(four))
    assert engine(_witness(four + ["Taiga", "Sokenzan, Crucible of Defiance", "Command Tower"]))
    assert engine(_witness(four + ["Sowing Mycospawn"]))                                    # six creatures: a gain on every pass
    assert engine(_witness(four[:3] + ["Taiga"], graveyard=["Cloud of Faeries"]))           # she returns it, and both lands untap
    assert not engine(_witness(four[:3] + ["Taiga"]))
