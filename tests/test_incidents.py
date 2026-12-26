"""scripts/incidents.py: what counts as an incident, how it is named and matched. The rows are made by hand after rows of rounds 16 to 18."""
import json

import pytest

from scripts import failures, incidents as I


def rows(*specs):
    base = dict(seq=0, turn=1, step="PRECOMBAT_MAIN", mine=True, type="SELECT", msg="", pick=None, act="cast", pid="p1", amount=None, why="", passed=False,
                names=[], lands=[], me="RogSi", stack=[], life=40, hand=[], board=[])
    return [base | {"i": n, "seq": n * 10} | s for n, s in enumerate(specs, 1)]


def finds(det, *a):
    return [(x[1], x[2], x[3]) for x in det(*a)]


def test_target_that_is_not_the_reason_and_one_that_is():
    cast = dict(pick="Cyclonic Rift", why="[conserve] staple: L6 general: [staple] Cyclonic Rift: answer Birds of Paradise now (imminent: engine)")
    aim = dict(type="TARGET", stack=[("RogSi", "Cyclonic Rift", False, [])], names=["Birds of Paradise", "Orc Army Token"])
    assert finds(I.aims, rows(cast, aim | {"pick": "Orc Army Token"})) == [("aimed at another permanent than its reason", "Cyclonic Rift", [1, 2])]
    assert finds(I.aims, rows(cast, aim | {"pick": "Birds of Paradise"})) == []
    behind = dict(pick="Cyclonic Rift", why="[conserve] staple: L6 general: [staple] value of the specialists SCS supersedes on this card (SCS agrees); [staple] Cyclonic Rift: remove Birds of Paradise (public danger 7.0)")
    assert finds(I.aims, rows(behind, aim | {"pick": "Orc Army Token"})) == [("aimed at another permanent than its reason", "Cyclonic Rift", [1, 2])]
    other = dict(pick="Cyclonic Rift", why="[conserve] csi: L2 victory: [csi] disrupt: Cyclonic Rift at Orc Army Token before their turn; [removal] removal Cyclonic Rift on Birds of Paradise (value 9)")
    assert finds(I.aims, rows(other, aim | {"pick": "Orc Army Token"})) == []


def test_mode_that_does_not_counter():
    cast = dict(pick="Red Elemental Blast", why="[disrupt] csi: L2 victory: [csi] stop a win: Kinnan's Kinnan completes it: counter Kinnan with Red Elemental Blast")
    mode = dict(type="CHOOSE_ABILITY", stack=[("RogSi", "Red Elemental Blast", False, [])], why="[sequencing] mode/ability:   destroy target blue permanent.")
    assert finds(I.aims, rows(cast, mode)) == [("cast to counter, mode destroys", "Red Elemental Blast", [1, 2])]


def test_set_up_that_loses_its_last_cast():
    why = "[set-up] set-up: (a set-up: the next turn wins) cast Imposter Mech -> Birds of Paradise; cast Transmute Artifact -> Basalt Monolith; committed set-up: cast Imposter Mech"
    dropped = rows(dict(pick="Imposter Mech", why=why), dict(pick="Badgermole Cub", why="[set-up] committed set-up: cast Badgermole Cub"))
    assert finds(I.setups, dropped) == [("set-up dropped before its last cast", "Transmute Artifact", [1, 2])]
    assert finds(I.setups, rows(dict(pick="Imposter Mech", why=why), dict(pick="Transmute Artifact"))) == []


def test_equip_again_only_when_the_same_creature_wears_it():
    eq, on = dict(pick="Paradise Mantle", act="activate", pid="p9", why="[win] activated: L6 general: [activated] equip a creature"), dict(type="TARGET", pick="Orc Army Token")
    assert finds(I.repeats, rows(eq, on | {"pid": "p5"}, eq, on | {"pid": "p6"})) == []
    assert finds(I.repeats, rows(eq, on | {"pid": "p5"}, eq, on | {"pid": "p5"})) == [("equips the creature that wears it", "Paradise Mantle", [3, 4])]


def test_top_card_shuffled_away_before_it_is_drawn():
    seat = rows(dict(type="TARGET", pick="Thassa's Oracle", stack=[("RogSi", "Vampiric Tutor", False, [])]), dict(pick="Diabolic Intent"), dict())
    log = [(11, "RogSi's library is shuffled (source: Vampiric Tutor [abc])"), (25, "RogSi's library is shuffled (source: Diabolic Intent [abd])")]
    assert finds(I.top_card, seat, log) == [("card put on top is shuffled away", "Vampiric Tutor", [1, 2])]
    seat[1]["hand"] = ["Thassa's Oracle"]
    assert finds(I.top_card, seat, log) == []


def test_own_counter_on_our_own_spell_but_not_one_turned_by_a_redirect():
    own = [(1, "RogSi casts Rite of Flame [aa1] from exile zone"), (2, "RogSi casts Mental Misstep [aa2] targeting Rite of Flame [aa1] from exile zone")]
    assert [w[2:4] for w in I.wars(own)] == [("our counterspell is aimed at our own spell", "Mental Misstep")]
    turned = [(1, "RogSi casts Imperial Seal [b1] from hand"), (2, "RogThras casts Mindbreak Trap [b2] using alternative casting costs targeting Imperial Seal [b1] from hand"),
              (3, "RogSi casts Force of Will [b3] using alternative casting costs targeting Mindbreak Trap [b2] from hand"), (4, "Imperial Seal [b1] is countered by Force of Will [b3]")]
    assert {(w[0], w[1], w[2]) for w in I.wars(turned)} == {("RogSi", "counter_war", "one counter spent, our spell is lost")}


def test_a_trap_that_resolves_exiles_its_target_and_the_price_of_a_counter_is_named():
    # tr-r22 ia-fresh-09: Swan Song was countered, Mindbreak Trap took Ad Nauseam; the log says only that the Trap left the stack
    log = [(1, "RogSi casts Ad Nauseam [a1] from hand"), (2, "Sisay moves Rhystic Study [a9] from hand to the exile zone (source: Force of Will [a2])"),
           (3, "Sisay casts Force of Will [a2] using alternative casting costs targeting Ad Nauseam [a1] from hand"),
           (4, "RogSi casts Fierce Guardianship [a3] targeting Force of Will [a2] from hand"), (5, "Force of Will [a2] is countered by Fierce Guardianship [a3]")]
    assert [(w[0], w[2], w[6]) for w in I.wars(log)] == [("Sisay", "one counter spent, their spell resolves",
                                                          "Ad Nauseam (RogSi) > Force of Will (Sisay, Rhystic Study given for it) > Fierce Guardianship (RogSi)")]
    trap = [(6, "BlueFarm casts Mindbreak Trap [a4] using alternative casting costs targeting Ad Nauseam [a1] from hand"),
            (7, "BlueFarm puts Mindbreak Trap [a4] from stack into their graveyard")]
    assert {(w[0], w[2]) for w in I.wars(log + trap)} == {("RogSi", "one counter spent, our spell is lost")}
    turned = [trap[0], (6.5, "RogSi casts Misdirection [a5] targeting Mindbreak Trap [a4] from hand"), trap[1]]
    assert {w[0] for w in I.wars(log + turned)} == {"Sisay", "BlueFarm"}


def test_win_piece_as_pitch_and_partner_in_hand():
    assert [w[2:4] for w in I.wars([(1, "RogSi moves Thassa's Oracle [c1] from hand to the exile zone (source: Force of Will [c2])")])] == \
        [("win piece exiled to pay for another card", "Thassa's Oracle")]
    pact = dict(pick="Tainted Pact", why="[conserve] csi: L3 execution: [csi] Tainted Pact for the missing card")
    assert finds(I.held_back, rows(pact | {"hand": ["Thassa's Oracle"]})) == [("half of a win is cast as a search with the other half in hand", "Tainted Pact", [1])]
    assert finds(I.held_back, rows(pact)) == []


def test_tutor_for_the_top_and_answer_land():
    tutor = [dict(pick="Vampiric Tutor"), dict(type="TARGET", pick="Basalt Monolith", stack=[("RogSi", "Vampiric Tutor", False, [])]), dict()]
    assert [f[1:] for f in finds(I.held_back, rows(*tutor))] == [("Vampiric Tutor", [1])]
    assert finds(I.held_back, rows(tutor[0], tutor[1], dict(hand=["Basalt Monolith"]))) == []              # drawn in the same turn
    assert finds(I.held_back, rows(tutor[0] | {"mine": False}, tutor[1] | {"mine": False})) == []
    land = dict(pick="Boseiju, Who Endures", act="land")
    assert finds(I.held_back, rows(land | {"lands": ["Boseiju, Who Endures", "Forest"]})) == [("land that is an answer is played with another land in hand", "Boseiju, Who Endures", [1])]
    assert finds(I.held_back, rows(land | {"lands": ["Boseiju, Who Endures"]})) == []


def test_merge_names_the_behaviour_and_the_longest_pattern_wins():
    led = [{"id": "F-001", "signatures": ["failed_payment | * | *"]}, {"id": "F-002", "signatures": ["failed_payment | * | Chord of Calling"]}]
    x = dict(cell="ia-seen-01", seat=2, deck="RogSi", kind="failed_payment", turn=6, sure="suspected", what="cast undone", card="Chord of Calling", note="a")
    got = I.merge([x | {"rows": [9]}, x | {"rows": [4], "turn": 5, "sure": "confirmed"}, x | {"rows": [1], "card": "Snapback"}, x | {"rows": [2], "kind": "missed_win"}], led)
    assert [(g["signature"], g["failure"], g["rows"], g["turn"], g["sure"]) for g in got] == [
        ("failed_payment | cast undone | Chord of Calling", "F-002", [4, 9], 5, "confirmed"), ("failed_payment | cast undone | Snapback", "F-001", [1], 6, "suspected"),
        ("missed_win | cast undone | Chord of Calling", None, [2], 6, "suspected")]


def test_quality_lines_only_faults_of_interactive_games(tmp_path):
    q = dict(cell="ia-seen-01", seat=1, deck="Kinnan", mode="ia", turn=4, rows=[7], sure="confirmed", note="", result="missed", card=None, k=1)
    lines = [q | {"metric": "protection"}, q | {"metric": "protection", "result": "taken"}, q | {"metric": "win_done"}, q | {"metric": "win_missed", "mode": "gf"},
             q | {"metric": "unforced_loss", "result": "cannot tell"}]
    f = tmp_path / "quality.jsonl"
    f.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    assert [(x["kind"], x["what"], x["card"]) for x in I.from_quality(f)] == [("missed_protection", "protection: missed", "*")]
    pact = q | {"metric": "disruption", "card": "Pact of Negation", "note": "cannot tell: Pact of Negation its own Pact could not have been paid, against Sisay"}
    left = q | {"metric": "win_abandoned", "result": "after an opposing answer"}
    f.write_text("".join(json.dumps(x) + "\n" for x in (pact, left, left | {"turn": 5}, q | {"metric": "win_done", "turn": 5})), encoding="utf-8")
    assert [(x["what"], x["turn"]) for x in I.from_quality(f)] == [("win_abandoned: after an opposing answer", 4)]


def test_page_puts_new_first_and_marks_a_fix_that_was_in_the_build():
    led = [{"id": "F-001", "title": "t", "status": "fixed", "commits": ["abc"], "signatures": ["failed_payment | *"]}]
    x = dict(cell="ia-seen-01", seat=2, deck="RogSi", turn=6, rows=[4], sure="suspected", note="", card="*")
    text = I.page("tr-r99", I.merge([x | dict(kind="failed_payment", what="a"), x | dict(kind="missed_win", what="b")], led), led, "bbb", "test", holds=lambda c, b: True)
    assert text.index("Missed wins**: b") < text.index("| F-001 | t | **fixed in this build, look again**")


def test_patterns_of_the_ledger_belong_to_one_entry_and_a_known_kind():
    pats = [p for e in failures.load()["failures"] for p in e.get("signatures") or []]
    assert pats and len(pats) == len(set(pats)) and all(p.split(" | ")[0] in I.KINDS and p.count(" | ") == 2 for p in pats)


@pytest.mark.parametrize("metric, result, card, entry", [
    ("win_abandoned", "left its line", None, "F-003"), ("payment_failed", "undone", "Snapback", "F-011"), ("payment_failed", "undone", "Chord of Calling", "F-012"),
    ("wrong_target_or_mode", "target against the reason", "Snapback", "F-001"), ("wrong_target_or_mode", "mode against the reason", "Pyroblast", "F-002"),
    ("wrong_target_or_mode", "at its own spell", "Dispel", "F-048"), ("wasted_action", "equipped again", "Paradise Mantle", "F-090"),
    ("wasted_action", "card on top shuffled away", "Vampiric Tutor", "F-055"), ("wasted_action", "ritual, nothing paid", "Rite of Flame", "F-091"),
    ("unforced_loss", "own card", "Pact of Negation", "F-054"), ("disruption", "missed", "Force of Negation", None), ("win_missed", "not seen", None, None)])
def test_what_quality_calls_a_fault_finds_its_entry(tmp_path, metric, result, card, entry):
    f = tmp_path / "quality.jsonl"
    f.write_text(json.dumps(dict(cell="ia-seen-01", seat=1, deck="Kinnan", mode="ia", turn=4, rows=[7], sure="confirmed", note="", metric=metric, result=result, card=card, k=1)), encoding="utf-8")
    assert [x["failure"] for x in I.merge(I.from_quality(f), failures.load()["failures"])] == [entry]


@pytest.mark.parametrize("name", ["human-20261201", "tr-r18-ia-seen-01", "../x"])
def test_only_training_rounds_are_read(name):
    with pytest.raises(SystemExit):
        I.main([name])


def test_a_round_the_ledger_does_not_know_takes_its_build_from_the_manifest(tmp_path):
    from scripts import incidents
    (tmp_path / "manifest.json").write_text('{"build": {"head": "abc123"}}', encoding="utf-8")
    assert incidents.manifest_build(tmp_path / "manifest.json") == "abc123"
    assert incidents.manifest_build(tmp_path / "none.json") is None


def test_a_round_played_again_is_read_and_a_persons_games_are_not(tmp_path, capsys):
    """The games of ``train_round --replay-of`` lie in folders with "rp-" before the cell (tr-v9-rp-ia-seen-01-g1)."""
    for cell in ("ia-seen-01", "rp-ia-seen-02-g1", "rp-gf-seen-01-g1"):
        (tmp_path / f"tr-v9-{cell}" / "20260101-000000-g01-aaaa").mkdir(parents=True)
    assert [d.parent.name for k in I.PLAYED for d in sorted(tmp_path.glob(f"tr-v9-{k}*/2*/"))] == ["tr-v9-ia-seen-01", "tr-v9-rp-ia-seen-02-g1"]
    for name in ("human-race", "human-goldfish", "human-bench", "tr-v", "play-v9"):
        with pytest.raises(SystemExit):
            I.main([name, "--runs", str(tmp_path)])
        assert "games with a person are never read" in capsys.readouterr().err
