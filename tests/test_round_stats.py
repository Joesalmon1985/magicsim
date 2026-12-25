"""scripts/round_stats.py on a small made-up round: the two modes apart, an undone cast, a tutor selection, and an answer
held with and without the mana for it."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import round_stats as rs                                                    # noqa: E402

SEATS = [(0, "Kinnan", "Kinnan, Bonder Prodigy"), (1, "BlueFarm", "Tymna the Weaver")]


class Cards(dict):
    def get(self, name):
        return {"Basalt Monolith": {"types": ["Artifact"], "mana_value": 3}}.get(name)


def jsonl(path: Path, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [dict(r, decision_id=f"g:{i + 1}") if "player" in r and "type" not in r else r for i, r in enumerate(rows)]
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")


def row(player, hand, *, turn=3, stack=(), choices=(), choice="no", rationale="", kinnan_board=("Kinnan, Bonder Prodigy",)):
    return dict(player=player, turn=turn, step=None, active_player="Kinnan", decision_type="GAME_SELECT", message="Play",
                commander=dict((n, c) for _s, n, c in SEATS)[player], rationale=rationale, is_pass=choice == "no",
                decision=dict(choice=choice), legal=dict(choices=list(choices)),
                observation=dict(stack=list(stack), board=[
                    dict(name=n, is_you=n == player, life=40, hand=list(hand) if n == player else [],
                         battlefield=[dict(name=x, id=x) for x in (kinnan_board if n == "Kinnan" else ())])
                    for _s, n, _c in SEATS]))


MONOLITH = dict(owner="Kinnan", name="Basalt Monolith", targets=[])
FORCE = dict(id="p9", name="Force of Negation", action="cast")


def game(runs: Path, rnd: str, cell: str, bluefarm: list, kinnan: list, events: list) -> None:
    d = runs / f"{rnd}-{cell}" / "20260101-g01"
    jsonl(d / "decisions" / "seat0.jsonl", kinnan)
    jsonl(d / "decisions" / "seat1.jsonl", bluefarm)
    jsonl(d / "privileged" / "server_game_events.jsonl", events)
    (d / "game.json").write_text(json.dumps(dict(
        game_id=cell, status="completed", errors=[], winner="Kinnan", winner_seat=0, turns=9,
        seats=[dict(seat=s, name=n, commander=c) for s, n, c in SEATS])), encoding="utf-8")


def action(message):
    return dict(type="game_action", message=message)


def decision(player, query="SELECT", response=None, hands=None, step="PRECOMBAT_MAIN"):
    state = dict(step=step, active_player=player,
                 players=[dict(name=n, hand=[dict(name=c) for c in cs]) for n, cs in (hands or {}).items()])
    return dict(type="decision", query_type=query, player=player, response=response or {}, state=state if hands else None)


def build(tmp_path: Path, monkeypatch) -> tuple[dict, list]:
    monkeypatch.setattr(rs.win_audit, "audit_game", lambda d, cats=None, fed=None: dict(seats=[dict(
        deck="kinnan", seat=0, won=False, records=[dict(round=2, first_win=dict(i=0, line="x"), certain=True, failure="recognition", weak=False, own_turn=True,
                                                 engine=[], outlets=[], win=True, near=False, capped=False, taken=False,
                                                 instant_only=False)])]))
    cast = dict(id="p1", name="Mana Vault", action="cast")
    kinnan = [row("Kinnan", ["Mana Vault"], choices=[cast], choice="p1"),
              dict(row("Kinnan", ["Mana Vault"]), message="Spell cancelled"),
              row("Kinnan", [], turn=4, rationale="verified win: plan step")]
    events = [decision("Kinnan", hands={"Kinnan": ["Worldly Tutor", "Mana Vault"], "BlueFarm": ["Force of Negation"]}),
              action("Kinnan casts Worldly Tutor [ab1] from hand"),
              action("Kinnan searches their library (source: Worldly Tutor [ab1])"),
              decision("Kinnan", "PICK_TARGET", dict(type="uuid", name="Kinnan, Bonder Prodigy")),
              action("Kinnan reveals Kinnan, Bonder Prodigy"),
              decision("Kinnan", "PICK_TARGET", dict(type="uuid", name="Not A Tutor Choice")),
              action("Kinnan activates: untap Basalt Monolith [c3]. from Basalt Monolith [c3]")]
    payable = [row("BlueFarm", ["Force of Negation", "Brainstorm"], stack=[MONOLITH], choices=[FORCE])]
    broke = [row("BlueFarm", ["Force of Negation"], stack=[MONOLITH], choices=[])]
    man = dict(round="t1", cells=[dict(id=c, mode=m, seeds=s, game_seed=i, games=1) for i, (c, m, s) in enumerate(
        [("gf-seen", "gf", "seen"), ("ia-seen", "ia", "seen"), ("ia-fresh", "ia", "fresh"), ("ia-late", "ia", "fresh")])])
    (tmp_path / "t1").mkdir()
    (tmp_path / "t1" / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    game(tmp_path, "t1", "gf-seen", payable, kinnan, events)
    game(tmp_path, "t1", "ia-seen", payable, kinnan, events)
    game(tmp_path, "t1", "ia-fresh", broke, kinnan, events)
    return rs.summarise("t1", tmp_path, Cards())


def test_modes_and_seeds_are_kept_apart(tmp_path, monkeypatch):
    s, _games = build(tmp_path, monkeypatch)
    gf, ia = s["modes"]["gf"], s["modes"]["ia"]
    assert (gf["all"]["games"], gf["all"]["won"]) == (1, 1) and set(gf) == {"all", "seen"}
    assert (ia["all"]["games"], ia["all"]["won"], ia["all"]["not_finished"]) == (3, 2, 1)
    assert ia["seen"]["games"] == 1 and ia["fresh"]["games"] == 2
    assert "disruption" not in gf["all"] and ia["all"]["winning_rounds"] == [4, 4]
    assert gf["all"]["missed_wins"]["certain"] == 1 and ia["all"]["missed_wins"]["certain"] == 2
    assert gf["all"]["promises"] == dict(kept=1, broken=0, broken_by_deck={}, stopped=0, stopped_by={})


def test_undone_cast_is_counted_apart(tmp_path, monkeypatch):
    s, games = build(tmp_path, monkeypatch)
    assert s["modes"]["gf"]["all"]["undone_casts"]["by_card"] == {"Kinnan: Mana Vault": 1}
    vault = next(r for r in rs.card_rows(games) if r["mode"] == "gf" and r["card"] == "Mana Vault")
    assert (vault["undone"], vault["casts"], vault["games_in_hand"]) == (1, 0, 1)


def test_tutor_selection_casts_and_activations(tmp_path, monkeypatch):
    _s, games = build(tmp_path, monkeypatch)
    cards = {(r["mode"], r["seeds"], r["card"]): r for r in rs.card_rows(games)}
    target = cards["gf", "seen", "Kinnan, Bonder Prodigy"]
    assert (target["tutored"], target["tutored_by"]) == (1, "Worldly Tutor x1")
    assert ("gf", "seen", "Not A Tutor Choice") not in cards
    tutor = cards["gf", "seen", "Worldly Tutor"]
    assert (tutor["casts"], tutor["won_when_cast"], tutor["opening_hand"]) == (1, 1, 1)
    assert cards["ia", "fresh", "Basalt Monolith"]["activations"] == 1


def test_a_cast_counts_however_it_was_paid_or_aimed(tmp_path):
    jsonl(tmp_path / "e.jsonl", [action(m) for m in (
        "RogSi casts Mox Diamond [a4a] from hand", "Hashaton casts Fierce Guardianship [24f] without paying its mana costs targeting Imperial Seal [1e0] from hand",
        "BlueFarm casts Brain Freeze [5f5] with Escape from graveyard targeting BlueFarm from graveyard",
        "RogThras casts Mindbreak Trap [514] using alternative casting costs targeting Vampiric Tutor [0b7] Dispel [4db] from hand",
        "RogSi - Ability triggers: Rhystic Study [78d] - Whenever an opponent casts a spell, you may draw a card")])
    assert dict(rs.scan_events(tmp_path / "e.jsonl")["casts"]) == {
        ("RogSi", "Mox Diamond"): 1, ("Hashaton", "Fierce Guardianship"): 1, ("BlueFarm", "Brain Freeze"): 1, ("RogThras", "Mindbreak Trap"): 1}


def test_answer_held_with_and_without_mana(tmp_path, monkeypatch):
    s, _games = build(tmp_path, monkeypatch)
    ia = s["modes"]["ia"]
    assert ia["seen"]["disruption"]["by_status"] == {"passed": 1}
    assert ia["seen"]["disruption"]["missed_by_answer"] == {"Force of Negation": 1}
    assert ia["fresh"]["disruption"]["by_status"] == {"held, not offered": 1}
    assert ia["fresh"]["disruption"]["missed_candidates"] == 0


def test_an_answer_used_is_not_missed(tmp_path):
    jsonl(tmp_path / "s.jsonl", [row("BlueFarm", ["Force of Negation"], stack=[MONOLITH], choices=[FORCE]),
                                 row("BlueFarm", ["Force of Negation"], stack=[MONOLITH], choices=[FORCE], choice="p9")])
    got = rs.scan_seat(tmp_path / "s.jsonl", "Kinnan", 3, rs.line_cards(), {"Kinnan": "Kinnan"}, Cards())
    assert [e["status"] for e in got] == ["answered"]


def test_report_and_files(tmp_path, monkeypatch, capsys):
    build(tmp_path, monkeypatch)
    monkeypatch.setattr(rs, "load_catalogue", Cards)
    assert rs.main(["t1", "--runs", str(tmp_path), "--against", "t1"]) == 0
    md = (tmp_path / "t1" / "stats" / "summary.md").read_text(encoding="utf-8")
    assert "## Goldfish games" in md and "## Interactive games" in md and "missed disruption candidates" in md
    assert {p.name for p in (tmp_path / "t1" / "stats").iterdir()} == {"summary.json", "summary.md", "quality.jsonl", "cards.csv", "cards.md"}
    items = [json.loads(x) for x in (tmp_path / "t1" / "stats" / "quality.jsonl").read_text(encoding="utf-8").splitlines()]
    keys = {"cell", "seat", "deck", "mode", "metric", "turn", "rows", "sure", "note", "result", "card", "k"}
    assert items and all(keys <= set(x) and x["sure"] in ("confirmed", "suspected") for x in items)
    s = json.loads((tmp_path / "t1" / "stats" / "summary.json").read_text(encoding="utf-8"))
    assert s["quality"]["gf"]["Kinnan"]["payment_failed"]["n"] == 1 and "| payments failed |" in md


CATS = rs.load_cats()
PACT = dict(id="p7", name="Pact of Negation", action="cast")
SWAT = dict(id="p8", name="Deflecting Swat", action="cast")


def offered(tmp_path, stack, choice, board=()) -> tuple[str, list]:
    r = row("BlueFarm", [choice["name"]], stack=[stack], choices=[choice])
    r["observation"]["board"][1]["battlefield"] = [dict(name=n, id=n, tapped=True) for n in board]
    jsonl(tmp_path / "s.jsonl", [r])
    got = rs.scan_seat(tmp_path / "s.jsonl", "Kinnan", 3, rs.line_cards(), {"Kinnan": "Kinnan"}, Cards(), CATS)
    return got[0]["status"], got[0]["void"]


def test_a_pact_is_a_candidate_only_when_its_upkeep_can_be_paid(tmp_path):
    lands = ["Underground Sea", "Tundra", "Volcanic Island", "Badlands", "Scrubland"]
    assert offered(tmp_path, MONOLITH, PACT, lands)[0] == "passed"
    status, void = offered(tmp_path, MONOLITH, PACT, lands[:2])
    assert status == "not a usable answer" and void == ["Pact of Negation: Pact whose upkeep could not be paid"]


def test_a_redirect_against_an_ability_is_no_missed_answer(tmp_path):
    target = [dict(name="BlueFarm")]
    ability = dict(owner="Kinnan", name="Basalt Monolith", source_card="Basalt Monolith", ability_text="{3}: Untap.", targets=target)
    assert offered(tmp_path, ability, SWAT)[0] == "not a usable answer"
    assert offered(tmp_path, dict(MONOLITH, targets=target), SWAT)[0] == "passed"


def test_a_promise_an_opponent_broke_is_split_from_ours(tmp_path, monkeypatch):
    monkeypatch.setattr(rs.win_audit, "audit_game", lambda d, cats=None, fed=None: dict(seats=[]))
    monolith = dict(MONOLITH)
    swan = dict(owner="BlueFarm", name="Swan Song", targets=[dict(name="Basalt Monolith")])
    said = "[win] committed win: cast Basalt Monolith"
    ended = [row("Kinnan", [], turn=4, rationale="pass")]
    stopped = [row("Kinnan", [], stack=[monolith], rationale=said), row("Kinnan", [], stack=[swan, monolith], rationale=said),
               row("Kinnan", [], rationale="pass")] + ended
    ours = [row("Kinnan", [], stack=[monolith], rationale=said), row("Kinnan", [], rationale="pass")] + ended
    (tmp_path / "t2").mkdir()
    (tmp_path / "t2" / "manifest.json").write_text(json.dumps(dict(round="t2", cells=[
        dict(id=c, mode="gf", seeds="seen", game_seed=i) for i, c in enumerate(("hit", "own"))])), encoding="utf-8")
    game(tmp_path, "t2", "hit", [], stopped, [])
    game(tmp_path, "t2", "own", [], ours, [])
    s, _games = rs.summarise("t2", tmp_path, Cards())
    p = s["modes"]["gf"]["all"]["promises"]
    assert (p["broken"], p["stopped"], p["stopped_by"]) == (1, 1, {"Swan Song": 1})


def test_each_deck_is_reported_apart_and_nothing_unmeasured_is_a_zero(tmp_path, monkeypatch):
    s, _games = build(tmp_path, monkeypatch)
    gf = s["modes"]["gf"]["all"]["by_deck"]
    kinnan, other = gf["Kinnan"], gf["BlueFarm"]
    assert kinnan["played"] == 1 and kinnan["available_wins"] == dict(certain=1, likely=0)
    assert kinnan["missed_wins"] == dict(certain=1, likely=0) and kinnan["conversion_certain"] == 0.0
    assert other["available_wins"] == other["missed_wins"] == other["failed_executions"] == rs.NOT_MEASURED
    assert other["self_inflicted_losses"] == dict(own=0, cannot_tell=0)          # measured: the log shows no such loss
    ia = s["modes"]["ia"]["all"]["by_deck"]["BlueFarm"]
    assert ia["played"] == 2 and "missed_disruption_candidates" in ia and "missed_disruption_candidates" not in other
    assert "### Interactive: BlueFarm" in rs.markdown(s) and "not measured" in rs.markdown(s)


def test_rogsi_is_not_audited_as_rogthras():
    name = "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept"
    assert rs.win_audit.deck_of(name) == "rogsi" and rs.DECK_NAMES["rogsi"] == "RogSi"
    assert rs.win_audit.deck_of("Rograkh, Son of Rohgahh + Thrasios, Triton Hero") == "rogthras"


def test_a_free_answer_that_cannot_be_cast_for_free_is_none():
    """tr-r19 ia-fresh-02 rows 157 and 172: Force of Will offered without a blue card beside it. ia-fresh-04 row 100: Mindbreak Trap offered for
    nothing under Vexing Bauble, with two mana for its four."""
    cards = {"Force of Will": ("{3}{U}{U}", "You may pay 1 life and exile a blue card from your hand rather than pay this spell's mana cost."),
             "Mindbreak Trap": ("{2}{U}{U}", "If an opponent cast three or more spells this turn, you may pay {0} rather than pay this spell's mana cost."),
             "Swan Song": ("{U}", "Counter target enchantment, instant, or sorcery spell."), "Silence": ("{W}", ""),
             "Vexing Bauble": ("{1}", "Whenever a player casts a spell, if no mana was spent to cast it, counter that spell.")}
    cat = {k: dict(mana_cost=c, rules=[t]) for k, (c, t) in cards.items()}
    def of(offered, hand, lands, theirs=()):
        perm = lambda names: [dict(name=n, tapped=False) for n in names]      # noqa: E731
        board = [dict(name="Me", is_you=True, life=40, hand=[dict(name=h) for h in hand], battlefield=perm(lands), library_size=80),
                 dict(name="You", life=40, battlefield=perm(theirs), library_size=80)]
        r = dict(player="Me", active_player="You", turn=4, step="PRECOMBAT_MAIN", commander="Sisay, Weatherlight Captain", observation=dict(board=board))
        return rs.hollow(r, [offered], CATS, cat)
    assert of("Force of Will", ["Force of Will", "Silence"], ["Underground Sea"]) == {"Force of Will": "no blue card to exile"}
    assert not of("Force of Will", ["Force of Will", "Swan Song"], ["Underground Sea"])                     # a blue card beside it
    assert of("Force of Will", ["Force of Will", "Force of Will"], []) == {}                                # the second copy is one
    assert not of("Force of Will", ["Force of Will", "Silence"], ["Underground Sea", "Tundra", "Island", "Plateau", "Badlands"])     # five mana pay it
    bauble = ["Vexing Bauble"]
    assert of("Mindbreak Trap", ["Mindbreak Trap"], ["Underground Sea", "Tundra"], bauble) == {"Mindbreak Trap": "Vexing Bauble counters it when it is free"}
    assert of("Force of Will", ["Force of Will", "Swan Song"], ["Island"], bauble)
    assert not of("Mindbreak Trap", ["Mindbreak Trap"], ["Underground Sea", "Tundra"])
    assert not of("Mindbreak Trap", ["Mindbreak Trap"], ["Underground Sea", "Tundra", "Island", "Plateau"], bauble)
    assert not of("Swan Song", ["Swan Song"], ["Island"], bauble)
