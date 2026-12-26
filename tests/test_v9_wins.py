"""What round tr-v9's games showed about our own wins: what a failed attempt costs, searches the opponents take, forbid or limit, conditions a
cost undoes, and tutors that stayed in hand."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import attempt, bf_model, elsewhere, planner, searching, turbo
from commander_lab.agents.csi.model import Act, AState, Src, replace
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-wins.json").read_text(encoding="utf-8"))
ORACLE, CONSULT = "Thassa's Oracle", "Demonic Consultation"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- a failed attempt spends what a later win is made of
def test_an_attempt_that_spends_the_deck_waits(monkeypatch):
    assert ask("pact spends the deck")[0] != "Tainted Pact"                        # ia-fresh-11 s3 row 50: 82% to fail, no win left after it
    monkeypatch.setattr(turbo.Table, "read", lambda self: (0.9, 0.0, 1.0))
    assert ask("pact spends the deck")[0] == "Tainted Pact"                        # an opponent wins first: waiting surely loses


def test_a_step_towards_a_long_shot_counts_the_win_it_gives_up():
    name, why = ask("mox for a long shot")                                         # ia-fresh-18 s1 row 24: Chrome Mox, then Gamble for a ritual
    # Consultation is in hand, and Ad Nauseam is next turn's: the Oracle now (0.38) or nothing (0.33, and more the turn after) are about alike
    assert name in ("Gamble", "no") and (name == "no" or ORACLE in why), why
    assert "sooner on average" not in ask("gamble for a long shot")[1]


def test_what_a_failure_leaves():
    lib = frozenset({ORACLE, CONSULT, "Island", "Swamp"})
    s = AState(hand=("Tainted Pact", "Ponder"), library=lib, library_size=4, sources=())
    assert attempt.open_route(s) and attempt.open_route(replace(s, library=lib - {CONSULT}))
    assert not attempt.open_route(replace(s, library=lib - {ORACLE}, exile=frozenset({ORACLE})))
    assert not attempt.open_route(replace(s, library=frozenset(), library_size=0))            # the next draw loses
    grave = replace(s, library=lib - {ORACLE}, graveyard=frozenset({ORACLE}))
    assert not attempt.open_route(grave)
    assert attempt.open_route(replace(grave, library=grave.library | {"Underworld Breach", "Brain Freeze"}))


def test_against_opponents_a_lost_library_is_no_slower_win(monkeypatch):
    s = AState(hand=("Tainted Pact",), library=frozenset({ORACLE, "Island"}), library_size=2, sources=())
    w = planner.SearchResult(won="breach_grinding_station", risk=0.6, acts=(Act("cast", "Ponder"),))
    for routes, goldfish, holds in ((1.0, False, False), (0.0, False, True), (0.0, True, False)):
        V = planner.Valuer(CAT, planner.Params(goldfish=goldfish))
        monkeypatch.setattr(V, "p_next", lambda _s: (0.1, {}))
        monkeypatch.setattr(attempt, "left", lambda *a: (routes, 1.0))
        assert V._better_later(s, w) is holds


def test_the_hand_and_the_mana_a_failure_costs():
    t = turbo.Table(NS(view=NS(opponents=[]), memory=NS()))
    even = (40, 0.85, 0.1, 0.1, False)
    assert not t.waits(*even) and t.waits(*even, left=0.0)


# ---- searches that opponents take, forbid or limit
@pytest.mark.parametrize("row", [216, 240, 245])
def test_no_win_by_a_search_that_an_opponent_takes(row):
    assert "[win]" not in ask(f"win under an Agent {row}")[1]                      # ia-seen-11 s2: Gamble under Opposition Agent, "verified"


def without_agent(row, me):
    for q in row["observation"]["board"]:
        q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Opposition Agent"]


def test_the_same_search_wins_once_the_agent_is_gone():
    assert "[win]" in ask("win under an Agent 216", without_agent)[1]


BANS = {"Opposition Agent": "You control your opponents while they're searching their libraries.",
        "Aven Mindcensor": "If an opponent would search a library, that player searches the top four cards of that library instead.",
        "Ashiok, Dream Render": "Spells and abilities your opponents control can't cause their controller to search their library.",
        "Stranglehold": "Your opponents can't search libraries.", "Mindlock Orb": "Players can't search libraries."}


@pytest.mark.parametrize("name", BANS)
def test_what_keeps_a_search_from_finding(name):
    p = NS(name=name, rules=[BANS[name]], card={})
    here, there = (NS(me=NS(name="us", battlefield=[p] * a), opponents=[NS(name="them", battlefield=[p] * b)]) for a, b in ((1, 0), (0, 1)))
    assert searching.stopped(there) == (name, "them")
    assert searching.stopped(here)[0] == (name if name == "Mindlock Orb" else "")               # ours binds the others


def test_every_search_of_the_model_stops():
    s = AState(hand=("Demonic Tutor", "Gamble", "Polluted Delta", "Tainted Pact", "Dark Ritual"), sources=(Src("Swamp", "B"), Src("Badlands", "BR"), Src("Swamp", "B")),
               library=frozenset({ORACLE, "Underground Sea", "Demonic Consultation"}), library_size=60)
    free, bound = ({a.card for a in bf_model.actions(replace(s, no_search=x), CAT) if a.target} for x in (False, True))
    assert {"Demonic Tutor", "Gamble", "Polluted Delta"} <= free and not {"Demonic Tutor", "Gamble", "Polluted Delta"} & bound
    assert any(a.card == "Dark Ritual" for a in bf_model.actions(replace(s, no_search=True), CAT))


# ---- our cards in other hands
LOST = "our Oracle in other hands"          # ia-seen-15 s1: exiled by Opposition Agent as we searched, cast by Blue Farm, on its board at row 229


def test_no_win_with_our_card_on_another_side_of_the_table():
    name, why = ask(LOST)
    assert "[win]" not in why and "Leveler" not in why, why                        # "97%" by the Oracle in our library: Leveler emptied it, and she was not there


def test_their_own_copy_leaves_ours_in_the_library(monkeypatch):
    case = {**ROWS[LOST], "rows": ROWS[LOST]["rows"][-1:]}                          # we never held the one on Blue Farm's board
    monkeypatch.setitem(ROWS, "their own Oracle", case)
    assert "[win]" in ask("their own Oracle")[1]


def test_our_card_shuffled_back_is_in_the_library():
    def back(row, me):
        if row is not rows[-1] and row["turn"] < 7:
            return
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q["battlefield"] if p["name"] != ORACLE]
    rows = ROWS[LOST]["rows"]
    assert "[win]" in ask(LOST, back)[1]


def test_what_is_ours_is_known_by_the_card_not_its_name():
    def look(mine=(), theirs=(), stack=()):
        zones = lambda cs: {"battlefield": [{"id": i, "name": n, **more} for i, n, more in cs]}
        elsewhere.note(memory, NS(player_name="us", observation={"board": [{"name": "us", "is_you": True, **zones(mine)}, {"name": "them", **zones(theirs)}],
                                                                 "stack": [{"name": n, "owner": "them"} for n in stack]}), ["Gilded Drake", ORACLE])
        return elsewhere.away(NS(memory=memory))
    memory = NS()
    assert look(mine=[("p1", "Gilded Drake", {})]) == frozenset()
    assert look(mine=[("p7", "Tymna the Weaver", {})], theirs=[("p1", "Gilded Drake", {})]) == {"Gilded Drake"}      # exchanged
    assert look(theirs=[("p1", "Gilded Drake", {}), ("p2", ORACLE, {})]) == {"Gilded Drake"}                          # an Oracle of their own
    assert look(mine=[("p1", "Gilded Drake", {})]) == frozenset()                                                    # back with us
    assert look(stack=["Gilded Drake"]) == {"Gilded Drake"} and look() == frozenset()                                # cast by them; then nowhere: shuffled
    assert look(mine=[("p9", ORACLE, {"token": True})]) == look(theirs=[("p9", ORACLE, {"token": True})]) == frozenset()


# ---- a condition on the graveyard, read after the costs that take cards from it (ia-fresh-06 s0)
def yard(*names, **kw):
    return AState(hand=(), battlefield=frozenset({"Underworld Breach"}), graveyard=frozenset(names), library=frozenset({"Brain Freeze", "Ad Nauseam"}),
                  library_size=60, sources=(), pool=(("B", 4),), breach=True, main=True, sorcery=True, kit="RogSi", **kw)


COUNSEL = "Demonic Counsel"
FOUR = ("Lion's Eye Diamond", "Rograkh, Son of Rohgahh", "Daze", "Phyrexian Tower")     # artifact, creature, instant, land


def escaped(*names):
    from commander_lab.agents.csi.bf_model import apply
    return apply(yard(COUNSEL, *names), Act("escape", COUNSEL, "Brain Freeze"), CAT)


def test_the_counsel_counts_what_its_escape_leaves():
    assert escaped(*FOUR, "Vampiric Tutor") is None                              # row 181: three of these five pay for it
    end = escaped(*FOUR, "Vampiric Tutor", "Brainstorm", "Mental Misstep")
    assert end is not None and "Brain Freeze" in end.hand
    assert turbo.four_types(end.graveyard - {COUNSEL}, CAT) and len(end.exile) in (3, 4), sorted(end.graveyard)


def test_the_counsel_itself_is_no_card_type_in_the_graveyard():
    assert not turbo.four_types(["Daze", "Lion's Eye Diamond", "Rograkh, Son of Rohgahh"], CAT) and turbo.four_types(FOUR, CAT)
    assert turbo.asks_types(COUNSEL, CAT) and not turbo.asks_types("Demonic Tutor", CAT)


def test_no_win_by_a_counsel_that_finds_a_demon(monkeypatch):
    lines, plain = [], planner.Valuer.win

    def win(self, s, *a, **k):
        r = plain(self, s, *a, **k)
        if r.won and not a:
            lines.append({(x.card, x.target) for x in r.acts})
        return r
    monkeypatch.setattr(planner.Valuer, "win", win)
    assert "[win]" in ask("Counsel without its types")[1]                         # row 163: the Counsel's "verified" win took all its steps for nothing;
    assert ("Diabolic Intent", "Brain Freeze") in lines[0] and (COUNSEL, "Brain Freeze") not in lines[0]     # the Intent asks no types (the rest: next turn's draws)


def test_a_counsel_that_finds_nothing_does_not_hide_the_other_tutor():
    from commander_lab.agents.csi.model import actions
    def tutors(*names):
        return {a.card for a in actions(yard(*names), CAT) if a.kind == "escape" and a.target == "Brain Freeze"}
    # one escaped tutor is tried a position; both cost {1}{B}, and the alphabet chose (test_r21_older_turbo, "talisman-find": a win of this turn missed)
    assert tutors(COUNSEL, "Demonic Tutor", *FOUR) == {"Demonic Tutor"}
    assert tutors(COUNSEL, "Demonic Tutor", *FOUR, "Brainstorm", "Mental Misstep") == {"Demonic Tutor"}
    assert tutors(COUNSEL, *FOUR, "Vampiric Tutor", "Brainstorm", "Mental Misstep") == {COUNSEL} and tutors(COUNSEL, *FOUR) == set()


def test_the_escape_exiles_beside_the_four_types():
    offered = [*FOUR, "Vampiric Tutor", "Brainstorm", "Mental Misstep"]
    ctx = NS(req=NS(message="Select card to exile (selected 1 of 3, min 3)"), catalogue=CAT,
             view=NS(me=NS(name="us"), stack=[{"name": COUNSEL, "owner": "us"}]))
    out = turbo.escape_beside(ctx, offered)
    assert len(out) == 2 and turbo.four_types([n for n in offered if n not in out], CAT)
    ctx.view.stack = [{"name": "Dark Ritual", "owner": "us"}]
    assert turbo.escape_beside(ctx, offered) == ()


# ---- a pick the engine refused is not named again
def test_what_the_engine_refused_is_not_named_again():
    assert ask("Counsel's refused pick")[0] == "no"                               # rows 186 to 194: Pact of Negation seven times


# ---- a deck drawn to protect the win
SCRY = "scry while the deck is drawn"


def scry(card, **kw):
    def put(row, me):
        for c in (row["legal"].get("choices") or []) if "(Scry)" in row["message"] else []:
            c["name"] = card
    return ask(SCRY, put, **kw)[0]


def test_the_scry_keeps_what_protects_the_win():
    assert scry("Swan Song") == scry("Flare of Denial") == scry("Veil of Summer") == "no"        # ia-seen-05 s1 rows 302, 406: to the bottom
    assert scry("Finale of Devastation") == "no" and scry("Tropical Island") == "Tropical Island"


def test_rogthras_reads_every_stop_to_its_searches():
    from commander_lab.agents.csi import rogthras
    view = NS(turn=3, my_turn=True, me=NS(name="us", battlefield=[]), opponents=[NS(name="them", alive=True, battlefield=[NS(name="Aven Mindcensor", id="p1", controller="them",
              is_land=False, is_creature=True, tapped=False, rules=["If an opponent would search a library, that player searches the top four cards of that library instead."])])])
    assert rogthras.read_locks(NS(view=view, memory=NS(), p=lambda k, d=0: d))["agent"] == "them"


# ---- a tutor that brings no line nearer takes the cards for one
CARDS, TUTOR = "tutor for cards", "Enlightened Tutor"            # ia-fresh-18 s3: Thassa's Oracle and Dack Fayden in exile, seven mana unused each turn


def test_a_tutor_with_no_line_in_reach_takes_a_draw_engine(monkeypatch):
    name, why = ask(CARDS)
    assert name == TUTOR and "for Necropotence" in why, why

    def weak(row, me):
        me["life"] = 9
    assert "for Rhystic Study" in ask(CARDS, weak)[1]                             # its cards cost life
    rows = copy.deepcopy(ROWS[CARDS])
    asks = copy.deepcopy(rows["rows"][-1])
    asks.update(message="Select an artifact card or enchantment card", decision_type="GAME_TARGET")
    asks["observation"]["stack"] = [{"name": TUTOR, "owner": "Hashaton"}]
    me = next(p for p in asks["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != TUTOR]
    names = ["Damping Sphere", "Lion's Eye Diamond", "Necropotence", "Rhystic Study", "Sol Ring"]
    asks["legal"] = {"response_type": "index", "required": False, "can_cancel": True,
                     "choices": [{"name": n, "target_type": "card", "index": i, "id": f"p9{i}"} for i, n in enumerate(names)]}
    rows["rows"].append(asks)
    monkeypatch.setitem(ROWS, "tutor resolves", rows)
    assert ask("tutor resolves")[0] == "Necropotence"


def test_in_our_upkeep_only_for_an_engine_this_turn_casts():
    def upkeep(row, me):
        row.update(step="UPKEEP", active_player=row["player"], context=f"T7 Beginning/Upkeep ({row['player']})")
        for b in row["observation"]["board"]:
            b["is_active"] = b is me
        for p in me["battlefield"]:
            p["tapped"] = False

    def three(row, me):
        upkeep(row, me)
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] in ("Tundra", "Scrubland", "Arcane Signet", "Hashaton, Scarab's Fist")]
    assert ask(CARDS, upkeep)[0] == TUTOR
    assert ask(CARDS, three)[0] == "no"                                            # one of three mana goes: the end of the turn before our next is as soon


def test_no_second_draw_engine_and_none_we_cannot_cast():
    def study(row, me):
        me["battlefield"].append({"name": "Rhystic Study", "id": "p900", "tapped": False, "rules": ["Whenever an opponent casts a spell, you may draw a card unless that player pays {1}."]})

    def poor(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] in ("Tundra", "Hashaton, Scarab's Fist")]
    assert ask(CARDS, study)[0] == "no"
    assert "Necropotence" not in ask(CARDS, poor)[1] and "Rhystic Study" not in ask(CARDS, poor)[1]


# ---- failures seen again
def test_a_free_card_is_taken_with_ten_in_hand():
    def thin(row, me):
        me["library_size"] = 15
    assert ask("offer at ten cards")[0] == "yes"                                   # F-107, ia-seen-11 s2 row 198: 74 cards in the library
    assert ask("offer at ten cards", thin)[0] == "no"


def test_mana_waits_for_our_permanent_on_the_stack():
    assert ask("mox on the stack")[0] == "no"                                      # F-163, ia-fresh-16 s2 row 131: Sisay's ability over Chrome Mox


# ---- the library's top is set up at the last moment before our draw
def test_the_vault_waits_for_the_last_moment_before_our_draw(monkeypatch):
    assert ask("vault in our main phase")[0] != "Lim-Dul's Vault"                 # (Diabolic Intent for Ad Nauseam, which next turn's six mana cast)
    for key in ("vault in our combat", "vault in their turn"):
        assert ask(key)[0] == "no", key                                           # ia-fresh-06 s0 row 72, ia-fresh-09 s1 row 92, ia-seen-13 s1 row 235

    from commander_lab.agents.csi import skips
    monkeypatch.setattr(skips, "_last_turn_before_ours", lambda memory, req: True)

    def end(row, me):
        row.update(step="END_TURN", active_player="Sisay", context="T3 End Turn/End Turn (Sisay)")
        for q in row["observation"]["board"]:
            q["is_active"] = q["name"] == "Sisay"
    assert ask("vault in our main phase", end)[0] == "Lim-Dul's Vault"


def test_what_sets_the_top_is_read_from_the_card():
    from commander_lab.agents.csi import upkeep_tutor as U
    tops = {n for n in ("Lim-Dul's Vault", "Vampiric Tutor", "Mystical Tutor", "Brainstorm", "Demonic Tutor", "Impulse", "Poison the Cup")
            if U.sets_top((CAT.get(n) or {}).get("rules"))}
    assert tops == {"Lim-Dul's Vault", "Vampiric Tutor", "Mystical Tutor"}


def test_the_walker_finds_the_colours_for_the_monolith():
    assert "[win]" in ask("monolith and the walker")[1]          # the audit, ia-fresh-09 s0 row 123: it was "a set-up, the next turn wins"


def test_a_pact_for_the_loop_wins_without_the_oracle_too():
    lib = frozenset({ORACLE, "Lion's Eye Diamond", "Brain Freeze", *map(str, range(82))})
    s = AState(hand=("Tainted Pact",), library=lib, library_size=len(lib), sources=(), kit="rogsi")
    x = turbo.dug_for(s, s, "Lion's Eye Diamond")
    both = 1 - turbo.dug_for(x, x, "Brain Freeze").risk                            # a third of the orders have her last; 95% where 30 cards are left
    assert abs(both - 0.50) < 0.02                                                 # 200000 dealt orders of 84 cards: 0.497
    small = turbo.dug_for(replace(s, library_size=30), s, "Lion's Eye Diamond")
    assert abs(1 - turbo.dug_for(small, small, "Brain Freeze").risk - 1 / 3) < 0.05


def test_the_same_gamble_next_turn_leaves_as_little():
    t = turbo.Table(NS(view=NS(opponents=[]), memory=NS()))
    gamble = (36, 0.533, 0.0, 0.462, False)
    assert t.waits(*gamble, left=0.0) and not t.waits(*gamble, left=0.0, again=0.0)
    assert t.waits(36, 0.82, 0.0, 0.18, False, left=0.0, again=0.0)                # and no gamble at all may still be the best
    long_shot = (37, 0.917, 0.183, 0.333, True)                                    # after a failure next turn's gamble leaves as little
    assert t.waits(*long_shot) and t.waits(*long_shot, again=0.75)


def test_protection_over_their_trigger_does_not_wait_for_our_permanent():
    assert ask("veil over a trigger")[0] == "Veil of Summer"                       # tr-r22 ia-seen-04 row 191: our Magus lies below Bowmasters' trigger
