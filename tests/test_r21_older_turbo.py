"""Older mistakes of RogSi, Blue Farm and Hashaton, asked again as they were recorded (rounds 16 to 20)."""
import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model, model, planner, turbo, work
from commander_lab.agents.csi.model import Act, AState, Src
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-older-turbo.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """What the pilot answers at the last recorded row of a case: the name of its choice, the answer, its reason."""
    case = copy.deepcopy(ROWS[key])
    rows = case["rows"]
    if change:
        for r in rows:
            change(r, next(q for q in r["observation"]["board"] if q.get("is_you")))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=rows[0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((str(c.get("name")) for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d, d.rationale or ""


# ---- the search of a random discard ----------------------------------------------------------------------------------
UB, UB2, RED = Src("Underground Sea", "UB", land=True), Src("Watery Grave", "UB", land=True), Src("Mountain", "R", land=True)
ORACLE, CONSULT = "Thassa's Oracle", "Demonic Consultation"


def test_two_gambles_in_every_line_do_not_take_minutes():
    # 64000 positions were opened for one deal of Ad Nauseam's cards, and each was read again for every line: 300 seconds
    ask("slow")
    assert work.NOW.spent < 1.05 * work.LIMIT          # a search for a win this turn keeps its own nodes past the limit (work.py); 6650 of 6500 here


def test_the_rest_of_a_line_is_played_once_after_each_discard(monkeypatch):
    s = AState(hand=("Gamble", ORACLE, "Lotus Petal", "Force of Will"), sources=(RED, UB, UB2), library=frozenset({CONSULT, "Sol Ring"}),
               library_size=60, life=30)
    line = (Act("cast", "Gamble", CONSULT), Act("cast", "Lotus Petal"), Act("cast", ORACLE), Act("cast", CONSULT))
    ch = planner._Chances(CAT, planner.Params(), {CONSULT}, None, True)
    asked, plain = [0], planner._Chances.line

    def count(self, *a, **k):
        asked[0] += 1
        return plain(self, *a, **k)
    monkeypatch.setattr(planner._Chances, "line", count)
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 5          # the line, and its rest after four discards
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 6


# ---- a mana reserve, the Diamond in reply to a tutor, borrowed cards -------------------------------------------------
def test_no_reserve_keeps_the_draw_engine_in_hand():
    name, _d, why = ask("study")                                                   # F-026: four mana, and the turn was passed
    assert name == "Rhystic Study", why


def test_the_diamond_is_cracked_while_our_tutor_waits():
    name, d, why = ask("diamond")                                                  # F-031: Diabolic Intent on the stack
    assert name == "Lion's Eye Diamond" and "crack" in why and "verified win" in why
    assert "verified win" in ask("diamond-first")[2]                               # two lands, Demonic Tutor and the Diamond in hand


@pytest.mark.parametrize("key", ["betrayal", "betrayal-lands"])
def test_mnemonic_betrayal_waits_for_the_mana_of_what_it_brings(key):
    assert ask(key)[0] != "Mnemonic Betrayal"                                      # F-047


def test_breach_comes_before_the_random_discard():
    name, _d, why = ask("breach-first")                                            # F-149: Gamble first could discard the Breach
    assert name != "Gamble" and "verified win" in why


# ---- Wishclaw Talisman: once, and then an opponent has it --------------------------------------------------------------
def test_the_talisman_is_used_for_a_win_and_counted_once():
    assert ask("talisman")[0] == "Rite of Flame"                                   # F-043: its ritual first, the Talisman last
    assert ask("talisman-twice")[0] != "Wishclaw Talisman"
    _name, _d, why = ask("talisman-find")                                          # its search resolves: the win no longer has the Talisman
    assert "verified win" in why and "activate Wishclaw" not in why


def test_the_talisman_is_not_given_away_for_a_win_next_turn():
    assert ask("reanimate")[0] != "Wishclaw Talisman"                              # F-043: three opponents play before that turn


# ---- one Brain Freeze that empties our library -------------------------------------------------------------------------
def _seen(key):
    """The first position the pilot searched at a recorded row."""
    seen, plain = [], planner.Valuer.win

    def win(self, s, *a, **k):
        seen.append(s)
        return plain(self, s, *a, **k)
    planner.Valuer.win = win
    try:
        ask(key)
    finally:
        planner.Valuer.win = plain
    return seen[0]


def test_the_search_sees_the_last_brain_freeze_without_a_diamond():
    s = replace(_seen("freeze"), storm=5)                                          # F-148: five cards left, Thassa's Oracle among them
    r = planner.search_win(s, CAT, planner.Params())
    assert r.won and [a.card for a in r.acts][-1] == "Brain Freeze"
    assert not planner.search_win(replace(s, storm=0), CAT, planner.Params()).won  # one copy mills three


# ---- a land that its own trigger sacrifices ----------------------------------------------------------------------------
def test_city_of_traitors_is_tapped_while_its_trigger_waits():
    name, d, why = ask("traitors")                                                 # F-151: City of Brass went down, {C}{C} was lost
    assert name.startswith("mana:") and "City of Traitors" in why

    def tapped(row, me):
        for p in me["battlefield"]:
            if p["name"] == "City of Traitors":
                p["tapped"] = True
    assert not ask("traitors", tapped)[0].startswith("mana:")


# ---- Necropotence ------------------------------------------------------------------------------------------------------
def test_no_life_is_paid_over_necropotences_own_trigger():
    name, _d, why = ask("necro-trigger")                                           # F-099, F-163: nine life, "card 2 of 11"
    assert name == "no", why
    assert "verified win" in ask("necro-after")[2]                                 # the same hand, the trigger resolved

    def payment(row, me):                                                          # payments of our own do stack
        row["observation"]["stack"][0]["ability_text"] = "Pay 1 life: Exile the top card of your library face down."
    assert ask("necro-trigger", payment)[0] == "Necropotence"


def test_cleanup_keeps_the_blue_land():
    name, _d, why = ask("cleanup")                                                 # F-105
    assert name == "Arcane Signet" and "Underground Sea" in why.split("cleanup: keep ")[1]


# ---- lands and mana that is left -----------------------------------------------------------------------------------------
def test_a_fetch_brings_the_colour_that_no_land_of_the_hand_has():
    name, _d, why = ask("mesa")                                                    # F-111: Volcanic Island beside Steam Vents, no {B}
    assert name == "Arid Mesa" and "Badlands" in why

    def black(row, me):                                                            # with a black land in hand blue comes first, as before
        next(h for h in me["hand"] if h["name"] == "Steam Vents")["name"] = "Swamp"
    assert "Volcanic Island" in ask("mesa", black)[2]


def test_city_of_traitors_is_no_first_land_beside_others():
    s = AState(hand=("Watery Grave",), sources=(Src("City of Traitors", "C", 2, land=True),), battlefield=frozenset({"City of Traitors"}),
               land_drop=False, kit="RogSi", library_size=80, life=40)
    v = planner.Valuer(CAT, planner.Params())
    assert v.progress(s) < v.progress(replace(s, battlefield=frozenset()))


def test_the_bauble_is_cashed_for_mana_that_would_be_lost():
    assert ask("bauble")[0] == "Vexing Bauble"                                     # F-124

    def nothing_floats(row, me):
        me["mana_pool"] = {}
    assert ask("bauble", nothing_floats)[0] != "Vexing Bauble"


# ---- Tainted Pact as a search --------------------------------------------------------------------------------------------
LED, FREEZE, BREACH, PACT = "Lion's Eye Diamond", "Brain Freeze", "Underworld Breach", "Tainted Pact"


def put(card, memory, stack=(PACT,), hand=()):
    from types import SimpleNamespace as N
    view = N(turn=5, hand=[N(name=h) for h in hand], stack=[{"name": n, "owner": "me"} for n in stack],
             me=N(name="me", library_size=60, battlefield=[], graveyard=[]))
    ctx = N(kind="ask", req=N(message=f"Put {card} into your hand?"), view=view, memory=N(**memory))
    spec = N(rec=lambda act, score, why, csi_level: act["choice"])
    return next(iter(turbo.take(spec, ctx)), "")


def test_the_pact_finds_both_pieces_of_the_breach_loop():
    name, _d, why = ask("pact")                                                    # F-140: 1% next turn, a third of the libraries at once
    assert name == BREACH and "breach_led_brainfreeze" in why

    def no_diamond(row, me):                                                       # exiled: the loop has no first piece
        me.setdefault("exile", []).append({"id": "x1", "name": LED})
    assert ask("pact", no_diamond)[0] != BREACH


def test_either_piece_is_taken_and_the_other_after_it():
    cast = {"csi_pending": {PACT: (5, LED, ())}}
    assert put(LED, cast) == put(FREEZE, cast) == "yes"
    assert put("Mana Vault", cast) == "" == put(FREEZE, cast, hand=(FREEZE,))      # (left to the rule for a named card)
    assert put(FREEZE, {"csi_pending": {PACT: (4, LED, ())}}) == ""                # another turn's


def test_without_an_oracle_the_pact_is_a_search():
    name, _d, why = ask("pact-hold")                                               # F-145: held for ten turns
    assert name == PACT and "Ad Nauseam" in why

    def not_exiled(row, me):
        me["exile"] = [x for x in me["exile"] if x["name"] != "Thassa's Oracle"]
    assert ask("pact-hold", not_exiled)[0] != PACT                                 # it wins with her: kept, as before
    cast = {"csi_pact_for": (5, ("Ad Nauseam", "Demonic Counsel"))}
    assert put("Ad Nauseam", cast) == "yes" and put("Snap", cast) == "no" and put("Snap", cast, stack=()) == ""


# ---- combat first ------------------------------------------------------------------------------------------------------------
def test_the_mana_waits_for_what_an_attack_brings_back():
    name, d, _why = ask("silas")                                                   # F-038: Will of the Jeskai, and Ad Nauseam was a mana short
    assert name == "no"
    a, ctx, s = weighed("silas")
    held = turbo.after_combat(a, ctx, s, [])
    assert {r.action["choice"] for r in held} >= {str(c["id"]) for c in ctx.choices if c["name"] in ("Windfall", "Will of the Jeskai")}
    assert "Lotus Petal" in held[0].reason and "ad_nauseam" in held[0].reason

    def no_petal(row, me):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Lotus Petal"]
    a, ctx, s = weighed("silas", no_petal)
    assert not turbo.after_combat(a, ctx, s, [])


def weighed(key, change=None):
    """The specialist, its context and the position it weighs at the row."""
    seen, plain = [], turbo.mox_waits
    turbo.mox_waits = lambda *a: seen.append(a) or plain(*a)
    try:
        ask(key, change)
    finally:
        turbo.mox_waits = plain
    return [a for a in seen if not a[1].memory.__dict__.get("csi_ghost")][-1]          # not what a copy of the pilot weighs after a ritual (foresee.py)


# ---- the loop's last piece -----------------------------------------------------------------------------------------------------
def test_breach_goes_down_before_the_gamble_for_its_last_piece():
    name, _d, why = ask("gamble-late")                                             # F-149: Gamble first loses in 62%, after Breach in 37%
    assert name == "Infernal Plunge" and "p=0.63" in why


def test_a_brain_freeze_after_breach_starts_the_loop_that_mills_opponents():
    _a, _ctx, s = weighed("gamble-late")                                           # the Oracle is exiled, the Diamond in play
    for card in ("Infernal Plunge", BREACH):
        s = bf_model.apply(s, Act("cast", card), CAT)
    s = replace(s, hand=(FREEZE,), library=s.library - {FREEZE})
    assert bf_model.apply(s, Act("cast", FREEZE), CAT).won == "breach_mill_opponents"
    lives = replace(s, exile=s.exile - {"Thassa's Oracle"}, library=s.library | {"Thassa's Oracle"})
    assert bf_model.apply(lives, Act("cast", FREEZE), CAT).won != "breach_mill_opponents"


def test_a_tutor_is_worth_more_than_necropotence_off_the_diamond():
    assert ask("dt")[0] == "Demonic Tutor"                                         # F-031: the Diamond cracked in reply for {B}{B}{B} was asked for
    a, ctx, s = weighed("dt")
    v = planner.Valuer(CAT, ctx.csi_valuer.p)
    intent = v.value(bf_model.apply(s, Act("cast", "Demonic Tutor", "Diabolic Intent"), CAT))
    necro = bf_model.apply(bf_model.apply(s, Act("cast", "Demonic Tutor", "Necropotence", ("led", "B")), CAT), Act("cast", "Necropotence"), CAT)
    assert intent.p_next > 2 * v.necro_value(necro, v.value(necro)).p_next         # 30% to 11%


def test_a_search_shuffles_the_card_on_top_away():
    from commander_lab.agents.csi.specialist import _after_pick
    s = AState(hand=(PACT,), sources=(), top=("Diabolic Intent",), library=frozenset({"Badlands", "Snap"}), library_size=80)
    x = _after_pick(s, "Badlands", "direct")
    assert not x.top and "Diabolic Intent" in x.library
    assert _after_pick(s, "Snap", "top").top == ("Snap",)


def held(row, me):
    """Lion's Eye Diamond is in our hand already."""
    card = {"id": "x9", "name": LED}
    me["hand"].append(card)
    if row["legal"].get("choices"):
        row["legal"]["choices"].append({**card, "action": "cast", "mana_cost": "{0}"})


def test_the_loop_runs_in_our_end_step_with_flash():
    # F-146: Valley Floodcaller, Necropotence's cards in hand. With the whole loop in hand it runs at once
    name, _d, why = ask("endstep", held)
    assert name != "no" and "verified win (breach_mill_opponents)" in why

    def no_flash(row, me):
        held(row, me)
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Valley Floodcaller"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if "Instant" in CAT.get(c["name"])["types"] or c["action"] != "cast"]
    assert "verified win" not in ask("endstep", no_flash)[2]


def test_it_waits_for_our_turn_when_the_pact_would_have_to_find_the_diamond():
    # played in the engine: the Pact exiled 63 cards and the mill ran dry; a turn later the win needs no luck (branch-v12-endstep3 and 4)
    assert ask("endstep")[0] == "no"


def test_our_spell_on_the_stack_resolves_before_the_plan_goes_on():
    assert ask("endstep-stack")[0] == "no"                                         # Will of the Jeskai took the loop's mana


def test_the_pact_risks_a_library_too_small_for_the_mill():
    s = AState(hand=(PACT,), sources=(), exile=frozenset({"Thassa's Oracle"}), library=frozenset({LED, "Snap"}), library_size=69)
    x = turbo.dug_for(s, replace(s, hand=()), LED)
    assert x.risk == pytest.approx(model.MILLS / 68)
    assert turbo.dug_for(s, replace(s, hand=(), library_size=20), LED).risk <= 1.0
    assert turbo.dug_for(replace(s, library_size=25), replace(s, hand=()), LED).risk == 1.0
    both = replace(s, library=s.library | {FREEZE})
    assert turbo.dug_for(both, replace(both, hand=()), LED).risk < x.risk


def test_a_win_through_the_pact_puts_it_among_our_plays():
    s = AState(hand=(PACT, FREEZE), sources=(), breach=True, main=True, library=frozenset({LED}), library_size=60)
    assert turbo.by_pact(s, (Act("cast", "Dark Ritual"), Act("cast", PACT, LED)), CAT)
    assert not turbo.by_pact(s, (Act("cast", PACT, "Thassa's Oracle"),), CAT) and not turbo.by_pact(s, (), CAT)


def test_no_oracle_comes_in_our_end_step():
    s = weighed("endstep")[2]
    assert s.closing and s.main and not planner.next_turn(s).closing
    x = replace(s, breach=True, library_size=9, storm=5, hand=(FREEZE,), pool=(("U", 4),))
    assert not bf_model.last_freeze(x) and bf_model.last_freeze(replace(x, closing=False))


def test_the_mill_loop_takes_its_steps_there():
    def running(row, me):
        lib = {"id": "x1", "name": LED, "tapped": False, "types": ["Artifact"]}
        me["battlefield"] += [lib, {"id": "x2", "name": BREACH, "tapped": False, "types": ["Enchantment"]}]
        me["graveyard"].append({"id": "x3", "name": FREEZE})
        me["hand"] = [h for h in me["hand"] if h["name"] not in (FREEZE, BREACH)]
        row["observation"]["stack"] = []
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in (FREEZE, BREACH)] + [
            {"id": "x1", "name": LED, "action": "activate", "playable_abilities": ["{T}, Sacrifice Lion's Eye Diamond, Discard your hand: Add three mana of any one color."]}]
    name, _d, why = ask("endstep", running)
    assert name == LED and "mill loop" in why


# ---- what Chrome Mox exiles ----------------------------------------------------------------------------------------------------
def test_chrome_mox_keeps_the_tutor_that_wins_from_the_upkeep(monkeypatch):
    seen = []
    plain = turbo.fill
    monkeypatch.setattr(turbo, "fill", lambda s, ctx, commanders: seen.append((plain(s, ctx, commanders), ctx)) or seen[-1][0])
    assert ask("mox")[0] == "Final Fortune"                                        # F-103: Vampiric Tutor was exiled
    s, ctx = seen[-1]
    v = ctx.csi_valuer

    def after(name):
        return replace(s, hand=tuple(c for c in s.hand if c != name), exile=s.exile | {name},
                       sources=(*s.sources, Src(turbo.MOX, model.colours_of(name, CAT))))
    assert turbo.upkeep_win(v, after("Daze"), CAT) == 1.0                          # Oracle from the upkeep, Consultation with Demonic Tutor
    assert turbo.upkeep_win(v, after("Vampiric Tutor"), CAT) == 0.0

    class Spec:
        def rec(self, params, score, why, csi_level=None):
            return params["choice"], score, why
    got = turbo.imprint(Spec(), ctx, s, [str(c["name"]) for c in ctx.choices])
    from commander_lab.agents.csi import parts
    # Cursed Totem: Rograkh's Paradise Mantle makes no mana, which the part ``sources`` reads, so only a blue card pays for Oracle in that upkeep
    first = "Final Fortune" if parts.on("card_facts") and not parts.on("sources") else "Daze"      # the facts know Daze as an answer that needs no mana: last among equals
    assert first in got[0][2] and [g[1] for g in got] == sorted((g[1] for g in got), reverse=True) and len(got) == 4
