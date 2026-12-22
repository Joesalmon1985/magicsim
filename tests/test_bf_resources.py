"""What Blue Farm gives up for a win: Gemstone Caverns' exile (tr-r10b seen-04), Necropotence's life and its cleanup (seen-02,
fresh-05), a ritual on another player's turn (tr-r11 fresh-08)."""
import copy
import json
from dataclasses import replace
from pathlib import Path

from commander_lab.agents.csi import specialist as S
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_tutors import _play
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/bf-resources.json").read_text(encoding="utf-8"))


def interactive(row):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    q = _replay(row)
    q.player_name = "BlueFarm"
    d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), str(d.params.get("choice"))), d


def test_caverns_takes_the_card_the_turn_one_win_can_spare():
    name, d, ag = _play(ROWS["caverns"])
    assert name in ("Otawara, Soaring City", "Arid Mesa"), d.rationale                  # Mana Vault
    s = ag.csi_last.state
    from commander_lab.agents.csi.bf_far import Far
    far = Far(ag.csi_valuer, 24000)
    assert far.opening(S._without(s, name, "hand")) > 90 > 50 > far.opening(S._without(s, "Mana Vault", "hand"))


def test_no_early_win_leaves_the_ordinary_order():
    _n, _d, ag = _play(ROWS["caverns"])
    s = ag.csi_last.state
    ctx = type("C", (), {"csi_valuer": ag.csi_valuer, "view": type("V", (), {"step": "", "stack": []})()})()
    bare = replace(s, hand=("Swan Song", "Otawara, Soaring City", "Force of Will"))
    assert ag.csi._opening_exile(ctx, bare, list(bare.hand)) is None
    assert ag.csi._opening_exile(ctx, replace(s, battlefield=s.battlefield | {"Tundra"}), list(s.hand)) is None


def test_necropotence_is_paid_at_26_life():
    name, d, _ag = _play(ROWS["necro-paid-none"])
    assert name == "Necropotence" and "life 26, floor 10" in d.rationale, d.rationale


def test_the_hand_stops_at_twenty_and_life_at_ten():
    row = copy.deepcopy(ROWS["necro"][0])
    _n, d, ag = _play([row])
    held = len(ag.csi_last.state.hand)
    assert f"of {20 - held} " in d.rationale, d.rationale
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    me["life"] = 10
    name, d, _ag = _play([row])
    assert name != "Necropotence", d.rationale


def test_cleanup_bins_a_counter_before_a_ritual_in_a_race():
    for r in ROWS["cleanup"]:
        name, d, ag = _play([r])
        from commander_lab.agents.csi.goldfish import interaction_cards
        assert name in interaction_cards(), d.rationale
    # with opponents to answer the free counter is kept, as before
    name, d = interactive(ROWS["cleanup"][1])
    assert name != "Force of Negation", d.rationale


def test_a_ritual_is_not_burnt_on_their_turn():
    _name, d, ag = _play(ROWS["ritual"])
    assert d.params.get("choice") == "no", d.rationale
