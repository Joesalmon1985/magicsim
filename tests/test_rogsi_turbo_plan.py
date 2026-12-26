"""RogSi is a turbo deck: its first turns are for an attempt or a big draw, and a slow hand is changed for a new one."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import turbo, turbo_far
from commander_lab.agents.csi import specialist as SP
from commander_lab.agents.csi.model import AState, _draw, _Same, Src, apply, replace
from commander_lab.agents.csi.planner import Params, _Shuffler, search_win
from tests.rogsi_rows import agent, decide
from tests.test_turbo import CAT, DECK, ROG

ROWS = json.loads((Path(__file__).parent / "fixtures" / "rogsi-turbo.json").read_text(encoding="utf-8"))
NECRO_EXILES = "Whenever you discard a card, exile that card from your graveyard."


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None, casts=0, seen=None):
    """(the card our pilot plays, why); ``casts``: how often Rograkh was cast before this row."""
    row = json.loads(json.dumps(ROWS[key]))
    if change:
        change(row)
    a = agent(row)
    if casts:
        a.memory.__dict__["csi_cmd_tax"] = {ROG: casts}
    if seen is not None:
        old = SP.CsiSpecialist._priority

        def _priority(self, ctx, csi):
            seen.append(csi.state)
            return old(self, ctx, csi)
        with pytest.MonkeyPatch.context() as m:
            m.setattr(SP.CsiSpecialist, "_priority", _priority)
            d = decide(a, row)
    else:
        d = decide(a, row)
    names = {str(c.get("id")): c.get("name") for c in row["legal"]["choices"]}
    return names.get(str(d.params.get("choice")), str(d.params.get("choice"))), d.rationale or ""


def me(row):
    return next(q for q in row["observation"]["board"] if q.get("is_you"))


# ---- a hand that starts nothing, and a wheel: both ways with their numbers -----------------------------------------------
def test_a_wheel_kept_for_the_opponents_hands_is_on_record(monkeypatch):
    """Thassa's Oracle and The One Ring with three lands; the new hands win three times as often. Kinnan and Sisay gain as well: today's rule keeps the hand,
    and the decision says what the other way was worth."""
    from commander_lab.agents.csi import exchange
    kept, plain = [], exchange.play

    def play(spec, ctx, recs):
        out = plain(spec, ctx, recs)
        kept.extend(getattr(ctx, "csi_candidates", None) or [])
        return out
    monkeypatch.setattr(exchange, "play", play)
    key = "a hand that does nothing, and a wheel"
    assert ask(key)[0] != "Wheel of Fortune"
    line = next(why for _v, why in kept if "new cards by Wheel of Fortune" in why)
    new, old = (int(line.split("%")[i].split()[-1]) for i in (0, 1))
    assert new > 2 * old and "opponents' new hands count" in line, line

    def empty(row):                                                     # opponents who gain nothing: it is cast
        for q in row["observation"]["board"]:
            if not q.get("is_you"):
                q.update(battlefield=[], hand_size=7, graveyard=[])
    name, why = ask(key, empty)
    assert name == "Wheel of Fortune" and "of the hands win" in why, (name, why)


def test_an_answer_that_has_to_be_kept_keeps_the_hand():
    assert ask("a wheel beside an answer to keep")[0] != "Windfall"


# ---- cards we draw before the next turn ---------------------------------------------------------------------------------
def test_a_cantrip_is_one_more_look_for_the_missing_land():
    key = "no land, and a cantrip"                                      # Thassa's Oracle and Demonic Consultation, two lands: one source short
    assert ask(key, casts=1)[0] == "Borne Upon a Wind"                  # {2} for Rograkh once more brought nothing
    assert ask(key)[0] == ROG                                           # where he costs nothing he comes first


def test_an_unknown_card_drawn_counts_for_the_kit_alone():
    s = AState(hand=("Mountain",), sources=(), library=frozenset({"Island", "Swamp"}), library_size=2)
    assert _draw(s, 1).dug == 0
    k = AState(hand=("Mountain",), sources=(), library=frozenset({"Island", "Swamp"}), library_size=2, kit=turbo.kit_of([ROG, "Silas Renn, Seeker Adept"]), cards=_Same(CAT))
    assert _draw(k, 1).dug == 1
    assert _draw(AState(hand=(), sources=(), library=frozenset({"Island"}), library_size=1, top=("Island",), kit=k.kit, cards=k.cards), 1).dug == 0


# ---- tutors -------------------------------------------------------------------------------------------------------------
def test_a_tutor_takes_the_big_draw_that_next_turns_mana_casts():
    name, why = ask("a tutor, and mana for one big draw next turn")     # six mana next turn: Lim-Dul's Vault or a slow creature was cast
    assert name == "Diabolic Intent" and "Ad Nauseam" in why, (name, why)


def test_two_turns_of_tutors_are_seen():
    """Beseech the Mirror and Diabolic Intent win in two turns: that comparison ran out of nodes, and nothing past next turn was seen."""
    assert ask("tutors a turn away")[0] in ("Wooded Foothills", "Otawara, Soaring City")


# ---- an upkeep that takes the whole turn --------------------------------------------------------------------------------
def test_an_upkeep_does_not_take_the_mana_of_the_card_to_come():
    lands = tuple(Src(x, c) for x, c in (("Underground Sea", "UB"), ("Badlands", "BR"), ("Steam Vents", "UR")))
    s = AState(hand=(), library=frozenset({"Beseech the Mirror"}), library_size=1, sources=lands, kit=turbo.kit_of([ROG, "Silas Renn, Seeker Adept"]), cards=_Same(CAT))

    def costs(msg, s):
        ctx = NS(catalogue=CAT, csi=NS(state=s), view=NS(me=NS(commanders=[])))
        return SP.CsiSpecialist._upkeep_costs_a_play(NS(), ctx, msg)
    assert costs("pay {1}{1}{1}?", s) and costs("pay {1}{1}?", s)       # Mystic Remora, paid with every land from turn 4 to turn 9
    assert not costs("pay {1}?", s)                                     # one land of three, nothing in hand
    assert not costs("pay {1}{1}?", replace(s, kit=""))                 # (another deck's answer is not touched)


# ---- what the model reads -----------------------------------------------------------------------------------------------
def test_the_lands_of_the_list_make_mana():
    for n in ("Phyrexian Tower", "Wooded Foothills"):
        assert n in DECK and turbo.entry(n) is not None, n


def test_a_card_necropotence_is_about_to_exile_is_gone():
    def trigger(row):
        me(row)["graveyard"].append({"name": "Mystical Tutor", "id": "x1"})
        row["observation"]["stack"] = [{"name": "Necropotence", "source_card": "Necropotence", "owner": row["player"], "ability_text": NECRO_EXILES,
                                        "targets": [{"name": "Mystical Tutor", "id": "x1"}]}]

    def lies(row):
        trigger(row)
        row["observation"]["stack"] = []
    key, a, b = "no land, and a cantrip", [], []
    ask(key, trigger, casts=1, seen=a)
    ask(key, lies, casts=1, seen=b)
    assert a and "Mystical Tutor" not in a[0].graveyard and "Mystical Tutor" in a[0].exile
    assert b and "Mystical Tutor" in b[0].graveyard


# ---- a hand of twenty cards ---------------------------------------------------------------------------------------------
def _dealt(i, n):
    order = sorted(set(DECK) - {ROG, "Silas Renn, Seeker Adept"})
    _Shuffler(i + 1).shuffle(order)
    lands = tuple(Src(x, c) for x, c in (("Underground Sea", "UB"), ("Badlands", "BR"), ("Steam Vents", "UR")))
    order = [c for c in order if c not in {x.name for x in lands}]
    return AState(hand=tuple(order[:n]), library=frozenset(order[n:]), library_size=len(order) - n, sources=lands, battlefield=frozenset({ROG, *(x.name for x in lands)}),
                  creatures=1, bodies=(ROG,), land_drop=True, sorcery=True, main=True, my_turn=True, life=20, kit=turbo.kit_of([ROG, "Silas Renn, Seeker Adept"]), cards=_Same(CAT))


def test_one_goal_at_a_time_finds_wins_a_short_search_misses(monkeypatch):
    def wins():
        return {i for i in (3, 10, 23, 29) if search_win(_dealt(i, 20), CAT, Params(), 400).won}
    now = wins()
    monkeypatch.setattr(turbo, "directed", lambda *a: [])
    before = wins()
    assert before < now, (before, now)


def test_its_nodes_are_not_taken_from_the_decision():
    """Counted with the rest they left the cards of the next draw unread, and a tutor for the missing piece was worth nothing (tr-r22 ia-fresh-04 row 43)."""
    tried = [(s, r) for i in range(12) if (r := search_win(s := _dealt(i, 20), CAT, Params(), 100)).apart and not r.won]
    assert tried
    for s, r in tried:
        assert r.nodes - r.wide <= 101
        assert search_win(s, CAT, Params(), 100, goals=0).apart == 0


def test_what_it_finds_is_a_line_of_legal_plays():
    from commander_lab.agents.csi.planner import _one_goal
    found = 0
    for i in range(12):
        s = _dealt(i, 20)
        r = _one_goal(s, CAT, Params(), 1500, None, None, True)
        if r.won:
            found += 1
            for a in r.acts:
                assert a.kind != "cast" or a.card in s.hand, a
                s = apply(s, a, CAT)
                assert s is not None, a
    assert found


def test_new_cards_are_worth_more_with_more_mana_and_more_of_them():
    for necro in (False, True):
        for n in (4, 7, 12, 20):
            row = [turbo.fresh(n, m, necro)[0] for m in range(1, 6)]
            assert row == sorted(row)
        assert [turbo.fresh(n, 3, necro)[0] for n in (0, 5, 10, 21)] == sorted(turbo.fresh(n, 3, necro)[0] for n in (0, 5, 10, 21))
    assert turbo.fresh(0, 3, False) == (0.0, 0.0)


# ---- the card a tutor has just found is not Chrome Mox's mana -----------------------------------------------------------
@pytest.mark.parametrize("named", ["Ad Nauseam", "Demonic Counsel"])
def test_chrome_mox_exiles_the_card_we_miss_least(named):
    """No win this turn: whichever card the cast of Chrome Mox was priced with, Ad Nauseam stays and the tutor that finds nothing yet goes."""
    row = json.loads(json.dumps(ROWS["what Chrome Mox exiles"]))
    a = agent(row)
    a.memory.__dict__["csi_pending"] = {"Chrome Mox": (row["turn"], named)}
    d = decide(a, row)
    names = {str(c["id"]): c["name"] for c in row["legal"]["choices"]}
    assert names[str(d.params["choice"])] == "Demonic Counsel", d.rationale


# ---- a pile of Lim-Dul's Vault is worth the win its card makes ----------------------------------------------------------
@pytest.mark.parametrize("key,choice", [("a pile with Lion's Eye Diamond", "no"), ("a pile without a win", "yes")])
def test_the_pile_that_wins_next_turn_stays(key, choice):
    """Diabolic Intent and Rograkh are there: Lion's Eye Diamond on top is Underworld Breach's win next turn. At the usual nodes for a draw it was not seen, and
    a life bought another five."""
    row = json.loads(json.dumps(ROWS[key]))
    d = decide(agent(row), row)
    assert d.params["choice"] == choice, d.rationale
