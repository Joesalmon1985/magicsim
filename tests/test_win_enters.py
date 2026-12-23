"""A win by what our creatures do as they enter (csi/win_enters.py): roles from text, the lines that win, and the positions that
look like them and do not."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import hashaton_dev as D
from commander_lab.agents.csi import trigger_order
from commander_lab.agents.csi import win_enters as E
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.generalist.view import PlayerView, build_perm
from commander_lab.catalogue import Catalogue

ROOT = Path(__file__).resolve().parents[1]
CAT = Catalogue.load(ROOT / "data" / "catalogue" / "lab-decks-v1.json")
for _k, _c in json.loads((ROOT / "tests/fixtures/dack-fayden-helping-hand.json").read_text(encoding="utf-8")).items():
    CAT.cards.setdefault(_k, _c)            # the engine's own record; the catalogue has him once patch 0020 is installed
DECK = [x[2:].strip() for x in (ROOT / "decks/benchmark/cedh-six-v1/hashaton.txt").read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
HASH, DACK, LEVELER, ORACLE = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand", "Leveler", "Thassa's Oracle"
LED, BOOK, STUDY, ABOLISHER = "Lion's Eye Diamond", "The Underworld Cookbook", "Careful Study", "Grand Abolisher"
CONSULT, PACT, ENTOMB, REANIMATE, GRAVE = "Demonic Consultation", "Tainted Pact", "Entomb", "Reanimate", "Shallow Grave"
SEA, TUNDRA, SCRUB, GRAVELAND = "Underground Sea", "Tundra", "Scrubland", "Watery Grave"


def perms(names, who, tapped=(), start=1):
    tapped, out = list(tapped), []
    for i, n in enumerate(names):
        c = CAT.get(n) or {}
        raw = {"id": f"p{start + i}", "name": n, "rules": c.get("rules") or [], "tapped": n in tapped}
        if n in tapped:
            tapped.remove(n)
        if "Creature" in (c.get("types") or []):
            raw.update(power=c.get("power") or 0, toughness=c.get("toughness") or 0)
        out.append(build_perm(raw, who, CAT, []))
    return out


def table(bf=(), hand=(), tapped=(), gy=(), exile=(), opps=3, main=True, land_drop=False, stack=(), life=40, pool=None, theirs=(), top=None):
    p = W.Pos()
    p.cat, p.name, p.goldfish, p.life, p.land_drop, p.main = CAT, "Hashaton", True, life, land_drop, main
    p.bf, p.hand, p.gy = perms(bf, "Hashaton", tapped), tuple(hand), frozenset(gy)
    seen = set(bf) | set(hand) | set(gy) | set(exile)
    if HASH not in seen:
        p.command = {HASH: "{W}{B}"}
    p.lib = frozenset(n for n in DECK if n not in seen and n != HASH)
    p.lib_size, p.casts_now, p.pool = len(p.lib), 0, Counter(pool or {})
    p.opps = tuple(PlayerView(name=f"o{i}", life=40, is_you=False, is_active=False, hand_size=7, library_size=90, commanders=[],
                              battlefield=perms(theirs, f"o{i}", (), 100) if not i else [], graveyard=[]) for i in range(opps))
    p.hate = W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=p.bf), opponents=p.opps))
    t = E.from_pos(p)
    t.stack, t.top_creature = tuple(stack), top
    return t


def line(t, **kw):
    r = E.solve(t, **kw)
    return None if r is None else [f"{s.kind}:{s.name}" + (f">{s.picks[0]}" if s.picks else "") for s in r.steps]


def kinds(t):
    r = E.solve(t)
    return None if r is None else [(s.kind, s.name) for s in r.steps]


# ---- roles ----------------------------------------------------------------------------------------------------------

def test_only_this_deck_holds_the_shape():
    assert E.deck_can(DECK, CAT)
    for d in ("bluefarm", "kinnan", "sisay", "rogthras"):
        names = [x[2:].strip() for x in (ROOT / f"decks/benchmark/cedh-pod-v1/{d}.txt").read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
        assert not E.deck_can(names, CAT)


def test_roles_are_read_from_the_text():
    assert [E.role(CAT.get(n)).enters for n in (DACK, LEVELER, ORACLE, ABOLISHER, HASH)] == ["reveal", "empty", "check", "", ""]
    kinds_ = {n: E.role(CAT.get(n)).kind for n in DECK}
    assert {n for n, k in kinds_.items() if k == "exiler"} == {CONSULT, PACT}
    assert [kinds_[n] for n in (HASH, LED, BOOK, ENTOMB, REANIMATE, GRAVE)] == ["tokens", "diamond", "outlet", "bury", "raise", "raise_top"]


# ---- the principal line -----------------------------------------------------------------------------------------------

def test_diamond_discards_dack_and_pays_for_the_token():
    r = E.solve(table([HASH, LED], [DACK]))
    assert [(s.kind, s.text) for s in r.steps] == [("diamond", ""), ("resolve", "token"), ("resolve", "reveal"), ("resolve", "empty"), ("resolve", "check")]
    assert r.steps[0].give == "U"


def test_the_whole_line_from_the_hand():
    got = line(table([SCRUB, SEA], [LED, DACK]))
    assert got[-5:] == [f"diamond:{LED}", f"resolve:{DACK}", "resolve:", "resolve:", "resolve:"] and f"cast:{HASH}" in got


def test_cookbook_discards_at_instant_speed_on_another_players_turn():
    assert line(table([HASH, BOOK, SEA, TUNDRA, SCRUB], [DACK], main=False))[0] == f"activate:{BOOK}>{DACK}"
    assert E.solve(table([HASH, BOOK, SEA, SCRUB], [DACK], main=False)) is None                     # one mana short
    assert E.solve(table([HASH, BOOK, SCRUB, "Godless Shrine", "Ancient Tomb"], [DACK], main=False)) is None      # no blue


def test_careful_study_needs_our_main_phase_and_four_mana():
    lands = [SEA, TUNDRA, SCRUB, GRAVELAND]
    r = E.solve(table([HASH, *lands], [STUDY, DACK]))
    assert r is not None and "unseen" in r.why
    assert E.solve(table([HASH, *lands], [STUDY, DACK], main=False)) is None
    assert E.solve(table([HASH, *lands[:3]], [STUDY, DACK])) is None


def test_reanimation_needs_no_commander():
    assert line(table([SEA, SCRUB], [ENTOMB, REANIMATE]))[0] == f"cast:{ENTOMB}>{DACK}"
    assert E.solve(table([SEA, SCRUB], [ENTOMB, REANIMATE], main=False)) is None                    # a sorcery
    assert E.solve(table([SEA, SCRUB, GRAVELAND], [ENTOMB, GRAVE], main=False)) is not None         # both instants
    assert E.solve(table([SEA, SCRUB], [ENTOMB, REANIMATE], life=6)) is None                         # six life for Dack
    assert E.solve(table([SEA, SCRUB], [GRAVE], gy=[DACK])) is not None
    assert E.solve(table([SEA, SCRUB], [GRAVE], gy=[DACK, ABOLISHER], top=ABOLISHER)) is None       # the top creature is another
    assert E.solve(table([SEA, SCRUB], [GRAVE], gy=[DACK, ABOLISHER], top=DACK)) is not None


def test_diamond_under_shallow_grave():
    """Shallow Grave waits on the stack while the Diamond puts Dack into the graveyard: no Hashaton needed."""
    got = kinds(table([SEA, SCRUB, LED], [GRAVE, DACK]))
    assert got[:2] == [("cast", GRAVE), ("diamond", LED)]


def test_dack_cast_from_the_hand():
    lands = [SCRUB, TUNDRA, "Godless Shrine", "Hallowed Fountain", "Ancient Tomb"]
    assert kinds(table(lands, [DACK]))[0] == ("cast", DACK)
    assert E.solve(table(lands[:4], [DACK])) is None


def test_oracle_with_consultation_or_pact():
    assert E.solve(table([SEA, TUNDRA, GRAVELAND], [ORACLE, CONSULT])) is not None
    assert E.solve(table([SEA, TUNDRA], [ORACLE, CONSULT])) is None
    assert E.solve(table([SEA, TUNDRA, GRAVELAND, SCRUB], [ORACLE, PACT])) is not None
    assert E.solve(table([SEA, TUNDRA, GRAVELAND], [ORACLE, PACT])) is None


def test_oracle_token_at_instant_speed_with_consultation_over_its_trigger():
    lands = [SEA, TUNDRA, SCRUB, GRAVELAND]
    got = kinds(table([HASH, BOOK, *lands], [ORACLE, CONSULT], main=False))
    assert got is not None and got.index(("cast", CONSULT)) > 0 and got[-1][0] == "resolve"
    assert E.solve(table([BOOK, *lands], [ORACLE, CONSULT], main=False)) is None                    # nobody makes the token


def test_leveler_discarded_then_oracle_cast():
    lands = [SEA, TUNDRA, "Hallowed Fountain", GRAVELAND, "Morphic Pool"]
    assert E.solve(table([HASH, BOOK, *lands], [LEVELER, ORACLE])) is not None
    assert E.solve(table([HASH, BOOK, *lands[:4]], [LEVELER, ORACLE])) is None


# ---- positions that look like wins -------------------------------------------------------------------------------------

@pytest.mark.parametrize("gone", [LEVELER, ORACLE])
def test_dack_cannot_find_what_left_the_library(gone):
    assert E.solve(table([HASH, LED], [DACK], exile=[gone])) is None
    assert E.solve(table([HASH, LED], [DACK, gone])) is None                    # discarded with him, and three mana pay for one token


def test_oracle_in_hand_is_cast_after_dack_finds_leveler():
    lands = [SEA, TUNDRA, SCRUB, GRAVELAND, "Hallowed Fountain"]
    assert E.solve(table([HASH, BOOK, *lands], [DACK, ORACLE])) is not None
    assert E.solve(table([HASH, BOOK, *lands[:4]], [DACK, ORACLE])) is None


def test_two_opponents_find_two_of_three_creatures():
    assert E.solve(table([HASH, LED], [DACK], opps=2)) is None
    assert E.solve(table([HASH, LED, ABOLISHER], [DACK], opps=2)) is not None   # two are left, and he finds both
    assert E.solve(table([HASH, LED, ABOLISHER], [DACK], opps=1)) is None


def test_the_diamonds_mana_pays_or_nothing_does():
    assert E.solve(table([HASH], [LED, DACK], pool={})) is not None
    assert E.solve(table([], [LED, DACK])) is None                              # Hashaton is not there, and nothing casts him
    assert E.solve(table([HASH, LED], [])) is None


@pytest.mark.parametrize("card", ["Collector Ouphe", "Grafdigger's Cage"])
def test_opposing_locks(card):
    if CAT.get(card) is None:
        pytest.skip("not in the catalogue")
    assert E.solve(table([HASH, LED], [DACK], theirs=[card])) is None


def test_our_own_cursed_totem_is_not_in_the_way():
    assert E.solve(table([HASH, LED, "Cursed Totem"], [DACK])) is not None
    assert E.solve(table([HASH, BOOK, SEA, TUNDRA, SCRUB, "Cursed Totem"], [DACK])) is not None


def test_our_own_damping_sphere_taxes_the_second_spell():
    tomb = [HASH, "Damping Sphere", BOOK, "Ancient Tomb", SEA]
    assert E.solve(table([HASH, BOOK, "Ancient Tomb", SEA], [DACK])) is not None
    assert E.solve(table(tomb, [DACK])) is None                                 # Ancient Tomb makes one
    assert E.solve(table(["Damping Sphere", SEA, SCRUB], [ENTOMB, REANIMATE])) is None
    assert E.solve(table(["Damping Sphere", SEA, SCRUB, GRAVELAND], [ENTOMB, REANIMATE])) is not None


# ---- a line under way ----------------------------------------------------------------------------------------------------

def test_the_line_goes_on_from_any_point():
    t = table([HASH], [], gy=[DACK, LED], stack=[("token", DACK)], pool={"U": 3}, main=False)
    assert kinds(t)[0] == ("resolve", DACK)
    assert E.solve(table([HASH], [], gy=[DACK, LED], stack=[("token", DACK)], pool={"U": 2}, main=False)) is None
    assert E.solve(table([HASH, SEA, TUNDRA], [], gy=[DACK], stack=[("token", DACK)], pool={"U": 1}, main=False)) is not None
    done = [LEVELER, ORACLE, ABOLISHER]
    assert E.solve(table([HASH], [], gy=[DACK], exile=done, stack=[("check",), ("empty",)], main=False)) is not None
    assert E.solve(table([HASH], [], gy=[DACK], exile=done, stack=[("empty",), ("check",)], main=False)) is None      # the wrong order


def test_after_a_countered_trigger_the_rest_is_judged_afresh():
    """Dack's trigger was countered: he is a body, the pieces are still in the library."""
    assert E.solve(table([HASH, LED, SEA, SCRUB], [], gy=[DACK])) is None
    assert E.solve(table([HASH, LED, SEA, SCRUB], [REANIMATE], gy=[DACK])) is not None


def test_an_unnamed_trigger_order_closes_the_line_that_needs_it():
    t = table([HASH, LED], [DACK])
    t.ordered = False
    assert E.solve(t) is None


def test_tutors_find_the_missing_piece():
    lands = [SEA, TUNDRA, SCRUB, GRAVELAND]
    assert line(table([HASH, *lands], ["Demonic Tutor", DACK]))[0] == f"cast:Demonic Tutor>{LED}"
    assert E.solve(table([HASH, SEA], ["Demonic Tutor", DACK])) is None


def test_a_shield_goes_first_when_the_mana_reaches():
    """Angel's Grace has split second: the Diamond is a mana ability, so nothing answers the line under it."""
    def steps(bf, hand):
        t = table(bf, hand)
        got = E.shielded(t, E.solve(t))
        return got and [(s.kind, s.name) for s in got.steps]
    assert steps([HASH, LED, SCRUB], [DACK, "Angel's Grace"])[:2] == [("cast", "Angel's Grace"), ("diamond", LED)]
    assert steps([HASH, LED, SEA], [DACK, "Angel's Grace"]) is None                                  # no white mana
    assert steps([HASH, BOOK, SEA, TUNDRA, SCRUB, GRAVELAND], [DACK, "Angel's Grace"]) is None       # the Cookbook waits for it to resolve
    assert steps([HASH, BOOK, SEA, TUNDRA, SCRUB, GRAVELAND], [DACK, "Silence"])[:2] == [("cast", "Silence"), ("resolve", "Silence")]
    assert steps([HASH, BOOK, SEA, TUNDRA, SCRUB], [DACK, "Silence"]) is None                        # its mana is the trigger's


# ---- trigger order (shared) -----------------------------------------------------------------------------------------------

def ask(*cards, message="Pick triggered ability (goes to the stack first)"):
    ch = [{"id": f"a{i}", "name": "Ability", "source_card": n, "ability_text": CAT.get(n)["rules"][0]} if n else {"id": f"a{i}", "name": "Ability"}
          for i, n in enumerate(cards)]
    return SimpleNamespace(req=SimpleNamespace(message=message), choices=ch)


def test_the_win_check_goes_under_what_empties_the_library():
    assert trigger_order.answer(ask(LEVELER, ORACLE))[0] == {"choice": "a1"}
    assert trigger_order.answer(ask(ORACLE, LEVELER))[0] == {"choice": "a0"}
    assert trigger_order.answer(ask(ORACLE, "Mystic Remora")) is None           # no known reason: the callers' own answer
    assert trigger_order.answer(ask("", "")) is None and trigger_order.unknown(ask("", ""))
    assert trigger_order.answer(ask(LEVELER, ORACLE, message="Select a card")) is None


def test_a_cards_role_follows_its_text_not_its_name():
    text = ["Discard your hand, Sacrifice {this}: Add three mana of any one color."]
    assert E.role({"name": "Same", "types": ["Artifact"], "rules": text}).kind == "diamond"
    assert E.role({"name": "Same", "types": ["Artifact"], "rules": []}).kind == ""


# ---- the lines of 23 December, second part --------------------------------------------------------------------------

LANDS = [SEA, TUNDRA, SCRUB, GRAVELAND, "Hallowed Fountain", "Morphic Pool", "Godless Shrine"]


def given_all(t, route):
    """After every gift the opponent can make the search still wins."""
    st, trio = route.steps[0], route.steps[0].picks
    q = t.copy()
    q.paid(st.pay)
    q.drop(st.name)
    return all(E.solve(E.given(q, st.name, c, [n for n in trio if n != c])) is not None for c in trio)


def test_intuition_wins_whichever_card_is_given():
    for hand, bf in ((["Intuition", REANIMATE], [HASH, LED, *LANDS[:4]]), (["Intuition", DACK], [HASH, SEA, TUNDRA, GRAVELAND, "Morphic Pool", "Otawara, Soaring City", "Ancient Tomb"])):
        t = table(bf, hand)
        r = E.solve(t)
        assert r.steps[0].name == "Intuition" and len(set(r.steps[0].picks)) == 3 and given_all(t, r)


def test_intuition_is_no_line_when_one_gift_leaves_nothing():
    assert E.solve(table([HASH, *LANDS[:6]], ["Intuition"])) is None


def test_twincast_over_a_tutor_finds_both_pieces():
    r = kinds(table([HASH, *LANDS[:4]], ["Twincast", "Demonic Tutor"]))
    assert r[:3] == [("cast", "Demonic Tutor"), ("cast", "Twincast"), ("resolve", "Twincast")]
    assert kinds(table([HASH, *LANDS[:3]], ["Twincast", "Demonic Tutor"])) is None


def test_necropotence_exiles_the_discard_but_not_the_token():
    assert kinds(table([HASH, BOOK, "Necropotence", *LANDS[:3]], [DACK]))
    assert kinds(table([HASH, BOOK, "Necropotence", SCRUB], [DACK, REANIMATE])) is None
    assert kinds(table([HASH, BOOK, SCRUB], [DACK, REANIMATE]))


def test_split_second_needs_something_to_aim_at():
    def shield(bf, hand, graves=()):
        t = table(bf, hand, gy=graves)
        t.graves = tuple(graves)
        got = E.shielded(t, E.solve(t))
        return got and [s.name for s in got.steps[:3]]
    assert shield([HASH, LED, SCRUB], [DACK, "Extirpate"], ["Swan Song"])[:2] == ["Extirpate", LED]
    assert shield([HASH, LED, SCRUB], [DACK, "Extirpate"]) is None
    assert shield([HASH, LED, SEA, TUNDRA, "Polluted Delta"], [DACK, "Trickbind"]) == ["Polluted Delta", "Trickbind", LED]
    assert shield([HASH, LED, SEA, TUNDRA], [DACK, "Trickbind"]) is None


def test_two_pieces_missing_the_tutor_takes_the_one_most_cards_complete():
    t = D.next_turn(table([HASH, *LANDS[:6]], ["Demonic Tutor", LED, REANIMATE], exile=[DACK]))
    got = D.ranked(t, t.lib, "Demonic Tutor")
    assert D.FAR < got[0][0] <= D.reach(t) and got[0][2] == ORACLE


def test_the_sagas_last_chapter_counts_for_the_next_turn():
    t = table([HASH, "Urza's Saga"], [DACK])
    assert D.distance(D.next_turn(t)) >= 1
    next(p for p in t.bf if p.name == "Urza's Saga").counters["lore"] = 2
    assert D.distance(D.next_turn(t)) < 0.5
