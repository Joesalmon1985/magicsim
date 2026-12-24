"""scripts/kept_promises.py: turns on which a pilot said it wins and did not."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kept_promises as kp  # noqa: E402


def test_what_counts_as_a_promise():
    assert kp.promised("sisay dev: float Bloom Tender (wins this turn: loyal Tyvar; attack)")
    assert kp.promised("[win] committed win: engine: tap Basalt Monolith")
    assert not kp.promised("[set-up] set-up: (a set-up: more mana) cast Mox Opal; committed set-up: cast Mox Opal")
    assert not kp.promised("sisay dev: cast Relic (wins in 2 turn(s): cast Relic)")
    assert not kp.promised("rog lines: Oboro (digs (not a verified win): oboro_talon_cradle)")
    assert not kp.promised("")


def test_a_win_is_promised_whatever_its_line_is_called_and_its_step_does():
    assert kp.promised("[win] csi: verified win (pile (breach_led_brainfreeze)): plan step 1/1 cast Intuition -> pile")
    assert kp.promised("[csi] verified win (oracle_consultation): activate Wishclaw Talisman -> Culling the Weak then cast Culling the Weak")
    assert not kp.promised("[csi] verified win (pile (breach_led_brainfreeze)): plan waiting for Intuition to resolve")
    assert not kp.promised("keep the lands for the verified win (oracle_consultation)")
    assert not kp.promised("verified win next turn: cast Thassa's Oracle")


def test_a_remark_about_an_opponents_win_is_no_promise():
    chant = "[disrupt] csi: L2 victory: [csi] Orim's Chant: RogSi wins this turn with Ad Nauseam still to be cast"
    assert not kp.promised(chant)
    assert kp.promised(chant + "; [csi] verified win (oracle_consultation): plan step 1/3 cast Thassa's Oracle")
    assert kp.promised("rog lines: float Forest's mana (wins this turn: squirrel_vitality_shangchi)")
    assert kp.promised("digs the deck first, then wins this turn (thrasios verified)")


def test_a_turn_is_broken_unless_the_seat_won_on_it():
    rows = [{"turn": 5, "rationale": "wins this turn: a"}, {"turn": 5, "rationale": "x"}, {"turn": 5, "rationale": "committed win: b"},
            {"turn": 9, "rationale": "wins this turn: c"}]
    assert kp.broken(rows, 9) == [(5, 0, 2, "wins this turn: a")]
    assert [t for t, *_ in kp.broken(rows, None)] == [5, 9]


def test_a_game_folder(tmp_path):
    g = tmp_path / "run" / "game"
    (g / "decisions").mkdir(parents=True)
    (g / "game.json").write_text(json.dumps({"winner": "Sisay"}))
    for i, (who, t) in enumerate((("Sisay", 9), ("Kinnan", 8))):
        (g / "decisions" / f"seat{i}.jsonl").write_text(json.dumps({"player": who, "turn": t, "rationale": "wins this turn"}) + "\n")
    kept, bad = kp._game(str(g))
    assert kept == 1 and len(bad) == 1 and bad[0].startswith("Kinnan") and "T8" in bad[0]
