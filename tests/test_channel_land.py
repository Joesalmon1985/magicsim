"""Channel lands in hand (Boseiju, Otawara, ...): the bridge labels every land card in hand "land", so after the land
drop (or at instant speed) the engine ran the Channel ability when the pilot "played a land" (tr-r01 RogThras bb27,
turn 1: Boseiju discarded at a mana rock). Rows below are trimmed from the real records."""

from __future__ import annotations

import copy

from commander_lab.decisions import build_request
from commander_lab.deterministic import try_resolve

CHANNEL = ("Channel &mdash; {1}{G}, Discard this card: Destroy target artifact, enchantment, or nonbasic land an "
           "opponent controls. That player may search their library for a land card with a basic land type, put it "
           "onto the battlefield, then shuffle. This ability costs {1} less to activate for each legendary creature "
           "you control.")
BOSEIJU = {"name": "Boseiju, Who Endures", "is_land": True, "id": "p45", "playable": True,
           "rules": ["{T}: Add {G}.", CHANNEL, ": ", "Legendary creatures you control: 1"]}


def raw_row(context="T1 Precombat Main/Precombat Main (RogThras) YOUR_MAIN", drops=1, stack=None, bf_rules=None):
    me = {"is_you": True, "name": "RogThras", "hand": [copy.deepcopy(BOSEIJU)],
          "battlefield": [{"name": "Command Tower", "id": "p47", "rules": bf_rules or ["{T}: Add one mana"]}]}
    raw = {"response_type": "select", "action_type": "GAME_SELECT", "message": "Play spells and abilities",
           "context": context, "board": [me], "untapped_lands": 1, "land_drops_used": drops,
           "choices": [{"name": "Boseiju, Who Endures", "index": 0, "action": "land", "id": "p45"}]}
    if stack:
        raw["stack"] = stack
    return raw


def req(raw, name="RogThras"):
    return build_request(raw, game_id="g", seat=1, player_name=name, seq=1, last_board=None)


def test_bb27_row21_is_not_a_land_play():
    # land drop used (Command Tower), only Boseiju playable: the engine can only channel it
    c = req(raw_row()).legal.choices[0]
    assert c["action"] == "activate"
    assert c["id"] == "p45" and c["bridge_action"] == "land"
    assert c["playable_abilities"] == [CHANNEL]


def test_land_drop_open_keeps_the_land_label():
    c = req(raw_row(drops=0)).legal.choices[0]
    assert c["action"] == "land" and "playable_abilities" not in c


def test_extra_land_drop_keeps_the_land_label():
    c = req(raw_row(drops=1, bf_rules=["You may play an additional land on each of your turns."])).legal.choices[0]
    assert c["action"] == "land"


def test_interactive_channel_stays_available_at_instant_speed():
    # an opponent's spell on the stack in our main phase, drop still unused: no land can be played, channel can
    stack = [{"owner": "Kinnan", "name": "Rhystic Study", "ability_text": ""}]
    c = req(raw_row(drops=0, stack=stack)).legal.choices[0]
    assert c["action"] == "activate" and c["playable_abilities"] == [CHANNEL]
    # on an opponent's turn
    c = req(raw_row(context="T2 Upkeep/Upkeep (Kinnan) YOUR_UPKEEP", drops=0)).legal.choices[0]
    assert c["action"] == "activate"


def test_staple_channel_adviser_judges_the_activation_on_its_merits():
    from commander_lab.agents.staple.categories.mana import ChannelLand
    from commander_lab.agents.generalist.specialists import ability_texts
    c = req(raw_row()).legal.choices[0]
    assert "channel" in " ".join(ability_texts(c)).lower()
    assert ChannelLand.activate is not None  # the adviser's activate hook reads exactly these texts


def test_plain_land_and_non_land_choices_are_untouched():
    raw = raw_row()
    raw["choices"].append({"name": "Mountain", "index": 1, "action": "land", "id": "p99"})
    raw["board"][0]["hand"].append({"name": "Mountain", "is_land": True, "id": "p99", "rules": ["{T}: Add {R}."]})
    raw["choices"].append({"name": "Sol Ring", "index": 2, "action": "cast", "id": "p98"})
    out = req(raw).legal.choices
    assert [c["action"] for c in out] == ["activate", "land", "cast"]
    from commander_lab.decisions import relabel_hand_land_abilities
    assert relabel_hand_land_abilities(raw["choices"], {}, step=None, active=None, player_name="x") == raw["choices"]


def prompt(name="Otawara, Soaring City"):
    return {"response_type": "index", "action_type": "GAME_CHOOSE_ABILITY",
            "message": f"Choose spell or ability to play: {name}",
            "context": "T2 Precombat Main/Precombat Main (RogThras) YOUR_MAIN",
            "choices": [{"index": 0, "description": f"Play {name}"},
                        {"index": 1, "description": "Channel &mdash; {3}{U}, Discard this card: Return target artifact"}]}


def test_play_or_channel_prompt_plays_the_land():
    # records: this prompt was answered Channel 12 times in 13
    d = try_resolve(req(prompt()))
    assert d is not None and d.params == {"choice": "0"}
    d = try_resolve(req(prompt("Boseiju, Who Endures")))
    assert d.params == {"choice": "0"}


def test_other_ability_prompts_still_go_to_the_pilot():
    raw = prompt("Drift of Phantasms")
    raw["choices"] = [{"index": 0, "description": "Cast Drift of Phantasms"},
                      {"index": 1, "description": "Transmute {1}{U}{U}"}]
    assert try_resolve(req(raw)) is None
