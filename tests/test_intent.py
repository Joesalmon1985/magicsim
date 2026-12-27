"""What each spell of ours was cast for is kept until it has left the stack, and answers its prompts (csi/intent.py)."""

import copy
import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import bound, intent
from commander_lab.agents.generalist.core import Recommendation
from tests import test_answer_mode as mode
from tests.test_competitive import _replay

ROWS = json.loads((mode.ROOT / "tests/fixtures/intent.json").read_text(encoding="utf-8"))
mode.COMMANDERS.setdefault("kinnan", ("Kinnan, Bonder Prodigy",))


def ask(p, key, change=lambda row: None):
    """(the name chosen, else the bare choice; the record of the intentions)."""
    row = copy.deepcopy(ROWS[key])
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    d = p.decide(req)
    assert not [k for k in p.memory.unsupported if k.startswith("intent_error")]
    pick = str(d.params.get("choice"))
    name = next((str(c.get("name") or c.get("description")) for i, c in enumerate(row["legal"].get("choices") or [])
                 if pick in (str(c.get("id")), str(c.get("index", i)))), pick)
    return name, json.loads(d.plan or "{}").get("intent") or []


def kept(p):
    """What is kept beside Basalt Monolith, the spell that all of it protects."""
    return [i.card for i in p.memory.__dict__.get(intent.OPEN) or [] if i.card != "Basalt Monolith"]


def no_horror(row):
    for q in row["observation"]["board"]:
        q["battlefield"] = [c for c in q["battlefield"] if c["name"] != "Hullbreaker Horror"]
        if q.get("is_you"):
            q["hand"] = [c for c in q["hand"] if c["name"] != "Nyxbloom Ancient"]


def pilot():
    """Kinnan with Basalt Monolith cast as the step of a set-up: what Misdirection protects. (Without Hullbreaker Horror on that one row: with it
    the search now finds a win that casts something else first, and with Nyxbloom Ancient in hand its
    colours float before the Monolith is cast.)"""
    p = mode.pilot("kinnan")
    assert ask(p, "set_up", no_horror)[0] == "Basalt Monolith"
    return p


def war(p, *keys):
    return [ask(p, k) for k in keys]


def test_a_second_answer_does_not_wipe_out_what_the_first_was_for():
    """tr-r16 ia-seen-04 seat 2 rows 264 to 316: Misdirection at Daze, Flusterstorm at Mindbreak Trap over it. When Misdirection resolved, the
    only note was Flusterstorm's, and "Select a spell" was answered "no" eleven times."""
    p = pilot()
    (first, made), (second, over), (at, _) = war(p, "redirect", "storm", "storm_at")
    assert (first, second, at) == ("Misdirection", "Flusterstorm", "Mindbreak Trap")
    assert (made[-1]["target"], made[-1]["how"], over[-1]["target"]) == ("Daze", "pitch", "Mindbreak Trap")
    assert kept(p) == ["Misdirection", "Flusterstorm"]
    assert ask(p, "new_target")[0] == "Misdirection"
    assert kept(p) == ["Misdirection"]                          # Flusterstorm has resolved


def test_without_the_first_note_the_prompt_has_no_answer():
    """The near miss: a pilot that never cast it knows nothing, and says so."""
    assert ask(mode.pilot("kinnan"), "new_target")[0] == "no"


def test_the_price_that_was_announced_is_paid():
    p = pilot()
    ask(p, "redirect")
    assert "exile" in ask(p, "price")[0].lower()


def test_an_intention_ends_when_its_spell_has_left_the_stack():
    p = pilot()
    ask(p, "redirect")
    assert ask(p, "price") and kept(p) == ["Misdirection"]

    def gone(row):
        row["observation"]["stack"] = []
    ask(p, "storm", gone)
    assert "Misdirection" not in kept(p)


def test_a_cast_that_was_undone_is_logged_as_a_change_of_plan():
    p = pilot()
    ask(p, "redirect")
    key = p.memory.__dict__[intent.OPEN][-1].key

    def undone(row):
        row["observation"]["stack"] = [it for it in row["observation"]["stack"] if it["name"] != "Misdirection"]
        row["observation"]["cancelled"] = {"id": key, "reason": "not paid"}
    _, log = ask(p, "storm", undone)
    assert [(r["for"], r["change"]) for r in log if "change" in r] == [("Misdirection", "undone: not paid")]


def test_an_answer_against_the_intention_is_logged_with_who_gave_it():
    p = pilot()
    war(p, "redirect", "storm")
    said = p.memory.__dict__[intent.OPEN][-1]
    said.target, said.notes, said.aim = "Daze", {}, bound.Aim(("Daze",), bound.SPELL, "test")                        # as if it had been cast for the other spell

    def other(row):
        row["legal"]["choices"].append({"name": "Daze", "target_type": "card", "index": len(row["legal"]["choices"]), "id": "p536"})
    name, log = ask(p, "storm_at", other)
    logged = [r for r in log if "against" in r]
    assert (name == "Daze" and not logged) or [(r["for"], r["target"], r["against"]) for r in logged] == [("Flusterstorm", "Daze", name)] \
        or [r["replanned"] for r in log if "replanned" in r] == ["another answer of ours has the target"]          # Misdirection has it (bound.py)


def test_passing_and_lands_make_no_intention():
    p = pilot()

    def nothing(row):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "nothing"]
    ask(p, "storm", nothing)
    assert kept(p) == []


def verdict(lead, choice="p1"):
    return SimpleNamespace(lead=lead, action={"choice": choice}, reason=f"[{lead}] because")


def prompt(kind="target", *names):
    """A prompt with these choices, and nothing remembered."""
    return SimpleNamespace(kind=kind, choices=[{"id": f"p{n}", "name": x} for n, x in enumerate(names, 1)], memory=SimpleNamespace(),
                           req=SimpleNamespace(message="Put Mana Vault into your hand?"))


@pytest.mark.parametrize("level, purpose, lead, names, logged", [
    (1, "oracle_pact: plan step 2/3 cast Tainted Pact", "staple", ("yes", "no"), True),
    (3, "[csi] verified win (oracle_pact): cast Tainted Pact", "targeting", ("yes", "no"), True),
    (1, "oracle_pact: plan step 2/3 cast Tainted Pact", "csi", ("yes", "no"), False),           # the step answered it
    (6, "[tutor] cast Tainted Pact early", "staple", ("yes", "no"), False),                      # no win hangs on it
    (1, "oracle_pact: plan step 2/3 cast Tainted Pact", "staple", ("yes",), False)])             # there was nothing to decide
def test_a_winning_steps_prompt_that_somebody_else_answered_is_logged(level, purpose, lead, names, logged):
    """tr-r18 gf-fresh-01 seat 0 row 291: a rule for any deck stopped Tainted Pact at Mana Vault, and the win was over without a word."""
    i = intent.Intent(3, "Tainted Pact", "p9", purpose, "csi", level)
    got = intent.heard(prompt("ask", *names), verdict(lead), i)
    assert [r["took"] for r in got if "unanswered" in r] == (["yes"] if logged else [])


NORMAL, PITCH, LIFE = "Cast with no alternative cost: {3}{U}{U}", "Cast with alternative cost: Exile a blue card", "Cast with alternative cost: Pay 1 life"


def price(how="free", level=2, options=(PITCH, NORMAL), message="You may choose an alternative cost", stack=("Force of Will",), ours=True):
    """What is paid for Force of Will on top of the stack, cast with this intention."""
    mem = SimpleNamespace()
    ctx = SimpleNamespace(kind="choose_choice", memory=mem, choices=[{"index": n, "description": d} for n, d in enumerate(options)],
                          req=SimpleNamespace(message=message), view=SimpleNamespace(me=SimpleNamespace(name="A"), my_turn=ours, stack=[{"name": n, "controller": "A"} for n in stack]))
    mem.csi_intents = [intent.Intent(3, "Force of Will", "p1", "protect", "csi", level, how=how)]
    player = SimpleNamespace(csi=SimpleNamespace(rec=lambda a, score, why, **_k: a["choice"]))
    return intent.answers(player, ctx)


def test_an_answer_announced_as_free_is_not_paid_with_the_wins_mana():
    """tr-r17 ia-fresh-01 seat 1 row 1360: Force of Will, announced as free, was paid with {3}{U}{U}."""
    assert price() == ["0"]


@pytest.mark.parametrize("kw", [{"how": ""}, {"level": 6}, {"options": (LIFE, PITCH, NORMAL)}, {"options": (NORMAL,)},
                                {"message": "Choose a mode"}, {"stack": ("Force of Will", "Pact of Negation")}, {"ours": False}])
def test_any_other_price_is_left_to_the_payment_rules(kw):
    """Not announced, no purpose, two other prices, none, another prompt, another spell that asks, another player's turn (tr-r19 ia-fresh-08 seat 2 rows 278, 429:
    the mana comes back before we need it, the card pitched does not)."""
    assert price(**kw) == []


def test_two_spells_of_one_name_each_keep_their_own():
    """The one cast last is on top."""
    ctx = SimpleNamespace(memory=SimpleNamespace(), view=SimpleNamespace(me=SimpleNamespace(name="A"), stack=[{"name": "Dispel", "controller": "A"}] * 2))
    first, last = (intent.Intent(3, "Dispel", k, "", "csi", 2, target=t) for k, t in (("p1", "Swan Song"), ("p2", "Negate")))
    ctx.memory.csi_intents = [first, last]
    assert intent.of(ctx) is last


def used(target="Earthcraft", ability=True, offered=("Kinnan, Bonder Prodigy", "Earthcraft"), others=(), told=(), aimed=()):
    """What the target prompt of Otawara, used for this permanent, gets from its own intention."""
    held = [SimpleNamespace(id=f"p{n}", name=x) for n, x in enumerate(offered, 1)]
    top = {"name": "Otawara, Soaring City", "source_card": "Otawara, Soaring City", "controller": "A", "targets": list(aimed)}
    ctx = prompt("target", *offered)
    ctx.view = SimpleNamespace(me=SimpleNamespace(name="A", battlefield=[]), opponents=[SimpleNamespace(battlefield=held)],
                               stack=[top | ({"ability_text": "Return target ..."} if ability else {})])
    ctx.memory.csi_intents = [intent.Intent(3, "Otawara, Soaring City", "p9", "channel", "staple", 6, ability, target, told=set(told))]
    player = SimpleNamespace(csi=SimpleNamespace(rec=lambda a, score, why, **_k: a["choice"]))
    recs = [Recommendation({"choice": "p1"}, 500.0, why, "csi", {"csi_level": 2}) for why in others]
    return intent.answers(player, ctx, recs)


def test_an_ability_is_aimed_at_what_it_was_used_for():
    """F-001: tr-r16 ia-seen-03, seat 2 row 219 (Otawara for Earthcraft, aimed at Kinnan) and seat 0 row 250."""
    assert used() == ["p2"]
    assert used(others=["Otawara at Kinnan: it slows their win the most (danger 2.08)"]) == ["p2"]


@pytest.mark.parametrize("kw", [{"others": ["Otawara at Kinnan: without it they do not win this turn"]},
                                {"others": ["Otawara at Kinnan: without it we live through their attack"]},
                                {"offered": ("Kinnan, Bonder Prodigy",)}, {"target": ""}, {"ability": False}, {"told": ("aimed",)},
                                {"aimed": ({"id": "p2"},)}])
def test_what_goes_before_the_ability_s_own_target(kw):
    """A win of this turn, our life, a target that is gone, no named one, a spell (the interaction part's to aim), a second prompt."""
    assert used(**kw) == []


@pytest.mark.parametrize("reason,others,want", [
    ("L5 progress: [csi] progress: cast Enlightened Tutor -> Sol Ring (+3.2; next-turn win p=0.04 vs 0.00); [staple] tutor for Chrome Mox", "Chrome Mox", "Sol Ring"),
    ("L1 legality: [csi] verified win (x): plan step 3/3 cast Beseech the Mirror -> Gifts Ungiven [free, Brain Freeze]", "", "Gifts Ungiven"),
    ("L3 execution: [csi] progress: cast Intuition -> pile [Thassa's Oracle, Demonic Tutor] (+51.3)", "Thassa's Oracle", ""),
    ("L6 general: [csi] value; [staple] remove Kraum", "Kraum, Ludevic's Opus", "")])
def test_whoever_decides_says_what_it_is_for(reason, others, want):
    """tr-r19 ia-seen-09 seat 2 row 7: the search was for Sol Ring; the record named the card another adviser would have taken."""
    ctx = SimpleNamespace(kind="priority", choices=[{"id": "p1", "name": "Any Card", "action": "cast"}], memory=SimpleNamespace(),
                          view=SimpleNamespace(turn=1, me=SimpleNamespace(battlefield=[]), opponents=[], stack=[]))
    said = [{"specialist": "csi", "score": 5.0, "level": 5, "features": {}}, {"specialist": "staple", "score": 5.0, "features": {"target": others}}]
    v = SimpleNamespace(action={"choice": "p1"}, reason=reason, lead="csi", contributions=said)
    assert intent.note_verdict(ctx, v).target == want
    said[0]["features"] = {"target": "Its Own"}
    assert intent.note_verdict(ctx, v).target == "Its Own"
