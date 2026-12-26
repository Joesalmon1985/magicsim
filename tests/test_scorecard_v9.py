"""scripts/scorecard_v9.py: relevant decisions, execution apart from judgement, how plans end, questions no pilot saw, rules that never fire, two rounds compared."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]

import combo_reader                                                         # noqa: E402
import round_stats as rs                                                    # noqa: E402
import scorecard_v9 as v                                                    # noqa: E402
import test_round_stats as T                                                # noqa: E402


def row(kind="GAME_SELECT", choices=(), choice="no", seq=0, plan=None, source="competitive", turn=1, me="RogSi", hand=(), board=(), message="", stack=(), **legal):
    return dict(player=me, active_player=me, turn=turn, step="PRECOMBAT_MAIN", decision_type=kind, message=message, game_seq=seq, source=source, is_pass=choice == "no",
                rationale="", decision=dict(choice=choice), latency_ms=5.0, plan=json.dumps(plan) if plan else None, legal=dict(choices=list(choices), **legal),
                observation=dict(stack=list(stack), land_drops_used=1, board=[dict(name=me, is_you=True, life=40, hand=[dict(name=x) for x in hand],
                                                                              battlefield=[dict(name=n, id=n + str(k), tapped=t) for k, (n, t) in enumerate(board)])]))


def seat(*rows, cat=None):
    s = v.Seat("RogSi", cat)
    for i, r in enumerate(rows):
        s.see(r, i)
    s.finish()
    return s


A, B = dict(id="p1", name="Dark Ritual", action="cast"), dict(id="p2", name="Brainstorm", action="cast")


def test_a_decision_is_relevant_only_with_a_real_choice_that_a_pilot_made():
    assert v.real_choice(row(choices=[A])) and not v.real_choice(row())
    assert v.real_choice(row("GAME_ASK")) and not v.real_choice(row("GAME_PLAY_MANA", [A, B]))
    twins = [dict(id="1", name="Squirrel Token"), dict(id="2", name="Squirrel Token")]
    assert not v.real_choice(row("GAME_TARGET", twins, required=True)) and v.real_choice(row("GAME_TARGET", [*twins, B], required=True))
    assert v.real_choice(row("GAME_TARGET", twins[:1], can_cancel=True, required=False)) and not v.real_choice(row("GAME_TARGET", twins[:1], can_cancel=True, required=True))
    assert v.real_choice(row("GAME_GET_AMOUNT", min=0, max=3)) and not v.real_choice(row("GAME_GET_AMOUNT", min=2, max=2))
    step = dict(committed_win=dict(route=["cast X"], decisions=1, steps=1, why=""))
    s = seat(row(choices=[A]), row(choices=[A], source="plan:skip"), row(source="deterministic"), row(choices=[A], plan=step))
    assert (s.relevant, s.held) == (1, 1)


def said(*parts):
    return dict(lead="csi", level=4, contributions=[dict(specialist=w, level=lv, score=sc, reason="x") for w, lv, sc in parts])


def test_a_vetoed_answer_that_is_taken_shows_that_everything_was_vetoed():
    assert v.all_vetoed(said(("staple", 4, -15), ("sequencing", 6, 1)), "competitive") == "every answer vetoed"
    assert v.all_vetoed(said(("csi", 3, 20), ("staple", 4, -15)), "competitive") is None                       # a line's step stands above the veto
    assert v.all_vetoed(said(("csi", 3, 20), ("staple", 3, -15)), "competitive") == "every answer vetoed"      # but not above one of its own level
    assert v.all_vetoed(said(("priority", 6, -1)), "competitive") is None
    assert v.all_vetoed({}, "fallback") == "no valid proposal"


def held(at, left, **more):
    return dict(committed_win=dict(route=["a", "b"], decisions=at, steps=left, why="a set-up: more mana", **more))


def event(text):
    return dict(committed_win=dict(event=text))


def test_a_set_up_that_ends_with_its_last_step_was_carried_out():
    gone = "committed set-up abandoned: no route is left after cast X"
    assert [(p["kind"], p["end"]) for p in seat(row(plan=held(1, 2)), row(plan=held(2, 1)), row(plan=event(gone))).plans] == [("set-up", "done")]
    left = seat(row(plan=held(1, 2)), row(plan=event("committed set-up gives way: an answer")), row(plan=held(2, 2)), row(plan=event(gone))).plans
    assert [(p["end"], p["gave_way"], v.reason(p)) for p in left] == [("ended", 1, "no route left")]
    assert [p["end"] for p in seat(row(plan=held(1, 2)), row(plan=held(1, 3), turn=2)).plans] == [None, None]


def test_a_turn_plan_counts_from_its_first_step():
    def plan(event, name="verified win (x)"):
        return dict(turn_plan=dict(objective=name, kind="victory", event=event))
    assert not seat(row(plan=plan("planned verified win (x)")), row(turn=2)).plans
    ends = seat(row(plan=plan("planned verified win (x); step 1/2: cast A")), row(plan=plan("abandoned: opponent interaction: Force of Will on the stack; planned verified win (y); step 1/1: cast B")),
                row(plan=plan("waiting for B to resolve"))).plans
    assert [(p["end"], "opponent" in p["why"]) for p in ends] == [("ended", True), ("done", False)]


def ask(seq, kind, message="", options=None, required=True, who="RogSi"):
    return seq, who, kind, message, options, required


def test_a_question_nobody_saw_is_counted_but_no_payment_and_no_single_answer():
    s = seat(row(seq=1, choices=[A], choice="p1"), row("GAME_CHOOSE_ABILITY", [A, B], seq=5))
    modes = ["counter", "destroy", "Cancel"]
    asked = [ask(1, "SELECT"), ask(2, "CHOOSE_MODE", "Choose mode", modes), ask(3, "CHOOSE_MODE", "Choose mode", modes[1:]), ask(4, "PLAY_MANA"),
             ask(4, "CHOOSE_ABILITY", "Choose", ["{T}: Add {U}.", "{T}: Add {B}."]), ask(5, "CHOOSE_MODE", "Choose mode", modes), ask(6, "CHOOSE_MODE", "min 0", ["destroy", "Done", "Cancel"])]
    of, missed = v.unseen(asked, {"RogSi": s})
    assert of["RogSi"] == 3 and [x[1] for x in missed] == [2, 6]


def test_what_the_play_had_said_is_no_open_question():
    named, block = row(seq=1, choices=[A], choice="p1"), row(seq=10)
    named["decision"]["text"], block["decision"] = "untap two", dict(blockers="p1:p2,p3:p4")
    s = seat(named, block, row(seq=20, choices=[A], choice="p1"))
    asked = [ask(1, "SELECT"), ask(2, "CHOOSE_ABILITY", "", ["untap one", "untap two"]), ask(10, "SELECT"), ask(11, "PICK_TARGET", "Select attacker to block", ["x", "y"]), ask(12, "SELECT"),
             ask(13, "PICK_TARGET", "Select attacker to block", ["x", "y"]), ask(20, "SELECT"), ask(21, "CHOOSE_ABILITY", "", ["", "Cycling {2}"])]
    assert v.unseen(asked, {"RogSi": s})[1] == []
    assert len(v.unseen([ask(20, "SELECT"), ask(21, "CHOOSE_ABILITY", "", ["", "Bestow {1}{G}"])], {"RogSi": s})[1]) == 1


def test_a_colour_spent_that_the_hand_needed(monkeypatch):
    units = {"Island": "U", "Tundra": "UW", "Wastes": "C"}
    monkeypatch.setattr(v.Seat, "_units", lambda self, raw: [units[p["name"]] for p in raw["observation"]["board"][0]["battlefield"] if not p["tapped"]])
    offer = [dict(id="p1", name="Ponder", action="cast", mana_cost="{U}"), dict(id="p2", name="Swords", action="cast", mana_cost="{W}")]
    first = row(choices=offer, choice="p1", hand=["Ponder", "Swords"], board=[("Island", False), ("Tundra", False)])
    wrong = seat(first, row(seq=9, hand=["Swords"], board=[("Island", False), ("Tundra", True)]), cat={})
    assert [(x["paid"], x["card"]) for x in wrong.regrets] == [("Ponder", "Swords")] and wrong.paid == 1
    right = seat(first, row(seq=9, choices=offer[1:], hand=["Swords"], board=[("Island", True), ("Tundra", False)]), cat={})
    assert not right.regrets and right.paid == 1
    short = row(choices=offer, choice="p1", hand=["Ponder", "Swords"], board=[("Wastes", False), ("Wastes", True), ("Tundra", False)])
    assert not seat(short, row(seq=9, hand=["Swords"], board=[("Tundra", True)]), cat={}).regrets                  # nothing was left to pay with
    assert combo_reader.spend(["U", "UW"], "{U}{W}") == []


def test_execution_and_judgement_are_kept_apart():
    assert v.side("failed_payment", "payment_failed: undone", "confirmed") == v.EXECUTION
    assert v.side("missed_win", "win_missed: not seen", "confirmed") == v.EXECUTION and v.side("missed_win", "win_missed: recognised", "confirmed") == v.JUDGEMENT
    assert v.side("missed_disruption", "disruption: missed", "confirmed") == v.HINDSIGHT and v.side("missed_disruption", "disruption: missed", "suspected") == v.JUDGEMENT
    assert v.side("plan_change", "set-up dropped before its last cast", "confirmed") is None
    assert v.weighed(dict(what=v.CHANGED[0], sure="confirmed"))["sure"] == "suspected"


def test_one_place_counts_once_and_the_surest_is_kept():
    def x(kind, rows, sure, what="w", turn=1):
        return dict(seat=0, kind=kind, rows=rows, sure=sure, what=what, turn=turn, card="*")
    got = v.once([x("wasted_action", [4], "suspected"), x("wasted_action", [4, 6], "confirmed"), x("wasted_action", [9], "suspected"), x("failed_payment", [4], "confirmed")])
    assert sorted((y["kind"], y["sure"]) for y in got) == [("failed_payment", "confirmed"), ("wasted_action", "confirmed"), ("wasted_action", "suspected")]
    assert len(v.once([x("plan_change", [k], "suspected") for k in range(50)])) == 1


def games(rate, n, mode="ia"):
    return [dict(mode=mode, decks=["Sisay"], v9=dict(fig=dict(Sisay=dict(wins=[int(k < rate * n), 1], payment_failed=[10, 10])))) for k in range(n)]


def test_two_rounds_say_what_the_games_can_carry():
    def wins(a, b):
        return next(r for r in v.compare(b, a)["ia"]["Sisay"] if r["figure"] == "wins")
    big, small = wins(games(0.1, 40), games(0.9, 40)), wins(games(0.25, 12), games(0.35, 12))
    assert (big["change"], big["verdict"]) == ("better", "yes")
    assert (small["change"], small["verdict"]) == ("better", "no") and small["need"] > 100
    assert wins(games(0.9, 40), games(0.1, 40))["change"] == "worse"
    rows = {r["figure"]: r for r in v.compare(games(0.5, 9), games(0.5, 9))["ia"]["Sisay"]}
    assert rows["payment_failed"]["change"] == "same" and rows["cost"]["verdict"] == v.UNMEASURED
    assert "gf" not in v.compare(games(0.5, 9), games(0.5, 9, "gf"))
    assert "worse" in "\n".join(v.versus(v.compare(games(0.1, 40), games(0.9, 40))["ia"], "old", "interactive"))


def test_a_rule_of_the_code_that_never_fired_is_listed_with_its_place():
    code = {"a.py": 'def f(sp):\n    sp.rec(a, 1.0, f"counter {x} with {y}: worth it")\n    sp.rec(a, 1.0, "nothing here is worth a card")\n', "b.py": "def broken(:"}
    rules = v.written(code)
    assert sorted(r[2] for r in rules) == ["a.py:2", "a.py:3"]
    s = seat(row(plan=dict(level=3, controller=dict(chose="interact", vetoes=[dict(part="win", why="held: 3 turns")]),
                           contributions=[dict(specialist="csi", level=3, score=9, reason="counter Necropotence with Force of Will: worth it 2.4"), dict(specialist="staple", level=6, score=1, reason="use mana")])))
    out = v.rule_rows([dict(mode="ia", decks=["RogSi"], v9=dict(rules=dict(RogSi=s.rules)))], rules)
    by = {r["rule"]: r for r in out}
    assert (by["counter ~ with ~: worth it"]["decided"], by["counter ~ with ~: worth it"]["RogSi"], by["counter ~ with ~: worth it"]["part"]) == (1, 1, "interact")
    assert by["use mana"]["supported"] == 1 and by["held"]["vetoed"] == 1
    assert by["nothing here is worth a card"]["decided"] == 0 and by["nothing here is worth a card"]["source"] == "a.py:3"


def test_a_repaired_failure_that_comes_back_needs_the_repair_in_the_build():
    led = dict(failures=[dict(id="F-001", status="fixed", commits=["c1"], signatures=["failed_payment | * | *"]), dict(id="F-002", status="fixed", commits=["c2"], signatures=["counter_war | * | *"]),
                         dict(id="F-003", status="fixed", commits=["c1"])])
    raw = [dict(cell="ia-1", seat=0, deck="RogSi", kind=k, what="w", card="X", rows=[7], turn=1, sure="confirmed", note="") for k in ("failed_payment", "counter_war")]
    back = v.came_back([dict(mode="ia", v9=dict(raw=raw))], "head", led, lambda c, b: c == "c1")
    assert back["RogSi"] == dict(n=1, of=1, ids={"F-001": ["ia-1 s0 r7"]}) and back["without_signature"] == 1
    assert v.came_back([], None) is None


def test_the_report_holds_the_scorecard_and_nothing_unmeasured_is_a_zero(tmp_path, monkeypatch, capsys):
    T.build(tmp_path, monkeypatch)
    monkeypatch.setattr(rs, "load_catalogue", T.Cards)
    monkeypatch.setattr(v, "sources", lambda build: {})
    assert rs.main(["t1", "--runs", str(tmp_path), "--out", str(tmp_path / "elsewhere"), "--procs", "1"]) == 0
    capsys.readouterr()
    s = json.loads((tmp_path / "elsewhere" / "summary.json").read_text(encoding="utf-8"))
    assert not (tmp_path / "t1" / "stats").exists() and (tmp_path / "elsewhere" / "rules.csv").exists()
    for mode, decks in s["v9"].items():
        for e in decks.values():
            assert e["cost"] == v.UNMEASURED and e["back"] == v.UNMEASURED and e["latency"] == v.UNMEASURED
            assert ("protection" in e) == (mode == "ia")
    md = (tmp_path / "elsewhere" / "summary.md").read_text(encoding="utf-8")
    assert "Scorecard of brief v9: interactive games" in md and "Scorecard of brief v9: goldfish games" in md
