"""scripts/quality.py on small made-up games: what counts as an item of each metric, and what is only suspected."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import quality as q                                                         # noqa: E402
from test_scorecard import CONSULT, ORACLE, Cards, Table, win      # noqa: E402,F401

RITUAL = "Dark Ritual"


def plan(**parts):
    return json.dumps(parts, separators=(",", ":"))


def run(t: Table, mode="ia", **facts):
    """(items, denominators) of a made-up game."""
    g = t.game()
    seats = {}
    for k, n in enumerate(t.names):
        seats[n] = q.Seat(n, k)
        for i, r in enumerate(t.rows[n]):
            seats[n].see(r, i)
    base = dict(cell="c", k=0, mode=mode, seats=seats, game=g, score=g.result(), audited=dict(seats=[]), missed=[], losses=[], undone=[], messages=t.msgs,
                disruption=[], catalogue=Cards(), winner=t.won, won_round=t.won_round, decks={n: n for n in t.names})
    return q.items(base | facts)


def of(items, metric, seat=0):
    return [(x["sure"], x["result"], x["rows"]) for x in items if x["metric"] == metric and x["seat"] == seat]


def countered(**kw):
    """The table of test_scorecard.attempt: our Oracle meets Force of Will."""
    t = Table(won="Foe", won_round=6)
    t.hand["Me"], t.hand["Foe"] = list(kw.get("hold", ())), ["Force of Will"]
    t.look("Me", [ORACLE], ORACLE, said="verified win: x")
    t.cast("Me", ORACLE)
    t.look("Foe", ["Force of Will"], "Force of Will")
    t.cast("Foe", "Force of Will", ORACLE)
    t.look("Me", list(kw.get("hold", ())))
    t.counter(ORACLE, "Force of Will")
    t.look("Me")
    return t


def test_a_win_is_available_recognised_attempted_and_done():
    t = win("Force of Negation")
    t.rows["Me"][0]["plan"] = plan(strategy=dict(name="win", reason="verified win this turn (oracle)"))
    items, n = run(t)
    for metric in q.EARLIEST:
        assert [x[:2] for x in of(items, metric)] == [("confirmed", "earliest")]
    assert of(items, "win_done") == [("confirmed", "won", [1])]
    assert n["Me|win_done"] == 1 and n["Foe|win_available"] == 1 and not of(items, "win_available", 1)
    assert not of(items, "win_missed") and not of(items, "win_abandoned") and not of(items, "win_misverified")


def test_words_and_odds_and_set_ups_are_no_recognised_win():
    t = win("Force of Negation")
    assert of(run(t)[0], "win_recognised")[0][0] == "suspected"                       # only its words
    t.rows["Me"][0]["plan"] = plan(strategy=dict(name="win", reason="verified win this turn (ad_nauseam)"))
    assert of(run(t)[0], "win_recognised")[0][0] == "suspected"                       # the cards are still to be drawn
    t.rows["Me"][0].update(rationale="", plan=plan(committed_win=dict(route=["x"], why="a set-up: more mana and looks")))
    assert not of(run(t)[0], "win_recognised")


def test_a_stopped_attempt_is_the_opponents_doing_and_a_reply_passed_on_is_a_miss():
    items, n = run(countered(hold=["Swan Song"]))
    assert of(items, "win_disrupted") == [("confirmed", "stopped", [1])]
    assert of(items, "protection") == [("confirmed", "missed", [2])] and n["Me|protection"] == 1
    assert of(items, "disruption", 1)[0][:2] == ("confirmed", "taken") and of(items, "disruption", 1)[0][2]
    assert not of(items, "win_abandoned")
    assert not [m for m in ("protection", "win_abandoned", "win_missed") if of(run(countered())[0], m)]        # nothing held: no fault


def test_recovery_counts_only_with_a_later_own_turn():
    t = countered()
    assert of(run(t)[0], "recovery")[0][1] == "no time" and "Me|recovery" not in run(t)[1]
    t.turn = 4
    t.look("Me")
    items, n = run(t)
    assert of(items, "recovery")[0][1] == "still open" and n["Me|recovery"] == 1
    t.look("Me", [CONSULT], CONSULT, said="verified win: x")
    t.cast("Me", CONSULT)
    [x] = [x for x in run(t)[0] if x["metric"] == "recovery"]
    assert (x["result"], x["own_turns"]) == ("tried again", 1)


def broken(event, between=None):
    t = Table(won=None, won_round=None)
    steps = dict(kind="victory", objective="verified win (oracle)", steps=[f"cast {ORACLE}", f"cast {CONSULT}"])
    t.look("Me", [ORACLE], ORACLE, said="verified win: x")
    t.rows["Me"][-1]["plan"] = plan(turn_plan=steps)
    t.cast("Me", ORACLE)
    t.stack = []
    if between:
        t.look("Me", [between], between)
        t.rows["Me"][-1]["plan"] = plan(turn_plan=steps)
        t.cast("Me", between)
        t.stack = []
    t.look("Me")
    t.rows["Me"][-1]["plan"] = plan(turn_plan=steps | dict(event=event))
    return t


def test_a_line_the_engine_refused_was_verified_wrongly_and_one_we_left_was_abandoned():
    items, _ = run(broken("abandoned: step not offered by the engine: cast Demonic Consultation"))
    assert [x[:2] for x in of(items, "win_misverified")] == [("confirmed", "the line did not go through")] and not of(items, "win_abandoned")
    items, _ = run(broken("plan done: all steps taken"))
    assert [x[:2] for x in of(items, "win_misverified")] == [("confirmed", "all steps taken, no win")]
    items, _ = run(broken("abandoned: step not offered by the engine: cast Demonic Consultation", between="Demonic Tutor"))
    assert [x[:2] for x in of(items, "win_abandoned")] == [("confirmed", "left its line")] and not of(items, "win_misverified")


def test_a_verified_win_left_for_another_line_was_dropped():
    """tr-r18 gf-fresh-01 rows 218 to 224: Breach resolved, the plan was called done, and a fresh search took another line."""
    t = broken("abandoned: step not offered by the engine: cast Demonic Consultation")
    first = json.loads(t.rows["Me"][0]["plan"])
    first["turn_plan"]["objective"] = "verified win (breach)"
    t.rows["Me"].insert(0, dict(t.rows["Me"][0], plan=json.dumps(first, separators=(",", ":"))))
    items, _ = run(t)
    assert of(items, "win_abandoned") == [("confirmed", "left for another line", [1, 2])]
    assert [x[:2] for x in of(items, "win_misverified")] == [("confirmed", "the line did not go through")]


def test_the_reviewers_wins_stand_beside_the_audits(tmp_path):
    line = dict(cell="c", seat=0, deck="Me", question=1, turn=3, rows=[4], sure="certain", failure="F-031")
    (tmp_path / "findings-a.jsonl").write_text("\n".join(json.dumps(line | x) for x in (
        {}, dict(rows=[5]), dict(turn=4), dict(sure="on odds"), dict(question=3), dict(works=True, turn=5))), encoding="utf-8")
    told = q.reviews(tmp_path)
    assert [x["turn"] for x in told] == [3, 3, 4] and q.reviews(tmp_path / "none") is None
    seen = dict(cell="c", k=0, seat=0, deck="Me", mode="gf", metric="win_available", turn=3, sure="confirmed", result="earliest", own_turn=3, rounds=[3])
    g = dict(cell="c", mode="gf", quality=([seen], {"Me|win_missed": 1}))
    fig = q.tally([g], told)["gf"]["Me"]["win_missed"]
    assert fig["reviewed"] == dict(n=2, seen=1) and fig["n"] == 0
    assert "| 2, the audit saw 1 |" in "\n".join(q.markdown("gf", q.tally([g], told)["gf"]))
    assert "| not reviewed |" in "\n".join(q.markdown("gf", q.tally([g])["gf"]))


def test_a_win_the_audit_finds_and_nobody_tries():
    t = Table(won=None, won_round=None)
    t.look("Me")
    rec = dict(round=3, win=True, certain=True, weak=False, first_win=dict(i=0, line="x"))
    seen = lambda **kw: of(run(t, audited=dict(seats=[dict(seat=0, records=[rec | kw])]))[0], "win_missed")       # noqa: E731
    assert seen() == [("confirmed", "not seen", [1])]
    assert seen(certain=False)[0][0] == seen(weak=True)[0][0] == "suspected"


def test_payments_and_losses_come_from_the_older_tools():
    t = Table(won="Foe", won_round=3)
    t.look("Me")
    items, n = run(t, undone=[dict(deck="Me", turn=3, row=0, card="Snapback")],
                   losses=[dict(player="Me", cls="own", cause="its own Pact of Negation: lose the game", card="Pact of Negation", row=0)])
    assert of(items, "payment_failed") == [("confirmed", "undone", [1])] and n["Me|payment_failed"] == 1
    assert of(items, "unforced_loss") == [("confirmed", "own card", [1])] and n["Me|unforced_loss"] == 1
    late = [dict(player="Me", cls="own", cause="its own Ancient Tomb took the last life", card="Ancient Tomb", row=0)]
    t.look("Me")
    t.rows["Me"][-1]["turn"] = 5
    assert of(run(t, losses=late)[0], "unforced_loss") == [("confirmed", "own card", [2])]        # its last use, not the turn it was played


def test_a_target_or_mode_against_the_reason():
    def aimed(why, target, message="Select a nonland permanent", offered=("Mox Amber", "Bear")):
        t = Table(won=None, won_round=None)
        t.look("Me", ["Chain of Vapor"], "Chain of Vapor", said=why)
        t.cast("Me", "Chain of Vapor")
        t.look("Me")
        t.rows["Me"][-1].update(decision_type="GAME_TARGET", message=message, is_pass=False, decision=dict(choice=target),
                                legal=dict(choices=[dict(id=x, name=x, controller="Foe") for x in offered]))
        return of(run(t)[0], "wrong_target_or_mode")
    why = "[conserve] staple: L6 general: [staple] Chain of Vapor: remove Mox Amber (public danger 7.5); [staple] more"
    assert aimed(why, "Bear") == [("confirmed", "target against the reason", [1, 2])]
    assert aimed(why.replace("[staple] Chain", "[staple] value of the specialists SCS supersedes on this card (SCS agrees); [staple] Chain"), "Bear")
    assert not aimed(why, "Mox Amber")
    assert not aimed(why, "Bear", offered=("Bear",))                                  # what it was cast for is gone
    assert aimed("csi: L2 victory: [csi] counter Mox Amber with Extirpate (exiles Bear): it slows them", "Bear")[0][0] == "suspected"      # tr-r19 ia-seen-09 row 140
    assert not aimed(why, "Bear", message="Select a blue card from your hand")        # the price, not the target


def test_our_own_spell_countered_by_us():
    t = Table(won=None, won_round=None)
    t.look("Me", [CONSULT], CONSULT)
    t.cast("Me", CONSULT)
    t.look("Me", ["Force of Will"], "Force of Will")
    t.cast("Me", "Force of Will", CONSULT)
    assert of(run(t)[0], "wrong_target_or_mode") == [("confirmed", "at its own spell", [2])]


def test_a_tutored_card_shuffled_away_and_a_ritual_for_nothing():
    t = Table(won=None, won_round=None)
    t.look("Me", ["Demonic Tutor"], "Demonic Tutor")
    t.cast("Me", "Demonic Tutor")
    t.say(f"Me puts a card from library to the top of their library (source: Demonic Tutor [{t.ids['Demonic Tutor']}])")
    t.stack = []
    t.look("Me", [], acts=["Flooded Strand"], pick="Flooded Strand")
    t.say("Me activates: search. from Flooded Strand [abc]")
    t.say("Me's library is shuffled (source: Flooded Strand [abc])")
    t.look("Me", [RITUAL], RITUAL)
    t.cast("Me", RITUAL)
    for pool in ({"B": 3}, {}):
        t.look("Me")
        t.rows["Me"][-1]["observation"]["board"][0]["mana_pool"] = pool
    assert [x[1:] for x in of(run(t)[0], "wasted_action")] == [("card on top shuffled away", [1, 2]), ("ritual, nothing paid", [3])]


def test_figures_never_add_the_suspected_and_goldfish_has_no_opponents():
    item = lambda sure, result: dict(cell="c", k=0, seat=0, deck="Me", mode="ia", metric="protection", turn=3, sure=sure, result=result)     # noqa: E731
    g = dict(cell="c", mode="ia", quality=([item("confirmed", "taken"), item("suspected", "missed"), item("suspected", "missed")], {"Me|protection": 1}))
    fig = q.tally([g])["ia"]["Me"]["protection"]
    assert (fig["n"], fig["of"], fig["confirmed"], fig["suspected"]) == (1, 1, 1, 0) and fig["results"]["missed"] == dict(confirmed=0, suspected=2)
    text = "\n".join(q.markdown("ia", q.tally([g])["ia"]))
    assert "| protection taken | 1 of 1 |" in text and "| protection missed | 0 of 1 (+2?) |" in text
    items, _ = run(countered(hold=["Swan Song"]), mode="gf")
    assert not {x["metric"] for x in items} & {"protection", "recovery", "attempt_protected"}
    assert set(q.METRICS) == {m for _, m, _ in q.ROWS}


def test_the_copy_of_the_next_prompt_is_cut_off():
    row = b'{"a":1,"decision":{"choice":"x"},"next_observation":{"board":[{"b":2}]}}'
    assert json.loads(q.cut(row)) == dict(a=1, decision=dict(choice="x")) and q.cut(b'{"a":1}') == b'{"a":1}'
