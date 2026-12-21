"""Patch 0016, the pilots' side: filters named by their index, a hand ability activated once, the cancel reason kept."""

from types import SimpleNamespace

from commander_lab.agents.competitive.mana import build_plan, filter_mana_plan
from commander_lab.agents.csi.payment import name_filters
from commander_lab.agents.csi.specialist import hand_ability_vetoes
from commander_lab.agents.generalist.view import build_perm
from commander_lab.decisions import build_request

GATES = "Talon Gates of Madara"
GATES_RULES = ["When {this} enters, up to one target creature phases out.", "{T}: Add {C}.",
               "{1}, {T}: Add one mana of any color.", "{4}: Put {this} from your hand onto the battlefield."]


CAT = {}


def _view(*perms):
    bf = [build_perm({"id": f"p{i}", "name": n, "rules": r, "is_land": land, "tapped": False}, "me", CAT, [])
          for i, (n, r, land) in enumerate(perms, 1)]
    return SimpleNamespace(me=SimpleNamespace(battlefield=bf, life=40, name="me"), hand=[], opponents=[], stack=[])


def test_a_filter_among_several_abilities_is_named_by_its_index():
    v = _view((GATES, GATES_RULES, True), ("Ancient Tomb", ["{T}: Add {C}{C}. {this} deals 2 damage to you."], True))
    assert name_filters(v, filter_mana_plan(v, build_plan(v), "{U}")) == "p1:1,p2"
    assert name_filters(v, "p2,p1:0,COLORLESS") == "p2,p1:0,COLORLESS"


def _ctx(stack, action="activate"):
    choices = [{"id": "p9", "name": GATES, "action": action, "index": 0}]
    return SimpleNamespace(choices=choices, catalogue={GATES: {"name": GATES, "rules": GATES_RULES}},
                           view=SimpleNamespace(stack=stack, hand=[SimpleNamespace(id="p9", name=GATES)],
                                                me=SimpleNamespace(name="me")), req=SimpleNamespace(player_name="me"))


def _rec(action, score, why, **_k):
    return SimpleNamespace(action=action, score=score, why=why)


def test_talon_gates_is_not_repeated_while_its_ability_waits():
    item = {"name": "Ability", "source_card": GATES, "controller": "me", "owner": "me",
            "ability_text": "{4}: Put {this} from your hand onto the battlefield."}
    assert not hand_ability_vetoes(_ctx([]), _rec)
    for action in ("land", "activate"):
        got = hand_ability_vetoes(_ctx([item], action), _rec)
        assert len(got) == 1 and got[0].score <= -1000


def test_the_cancel_reason_reaches_the_seat():
    raw = {"action_type": "GAME_SELECT", "response_type": "select", "message": "Play spells and abilities", "choices": [],
           "context": "", "cancelled": {"id": "p3", "prompt": "Pay {G} Birds of Paradise", "reason": "no mana source left"}}
    req = build_request(raw, game_id="g", seat=0, player_name="me", seq=1, last_board=None)
    assert req.observation["cancelled"]["reason"] == "no mana source left"
