"""The laws a machine can check: (position, reply, what was sent before) -> what is broken, or None.

Each is stated over rules text, never over a card's name, and is silent where the record does not settle the matter: a law
that speaks must be right. ``LAWS`` maps the family in families.json to its predicates."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from itertools import combinations
from typing import Any

from .adapter import Case, Reply
from .position import Position, Source, is_artifact, is_creature, is_land, pips, types

Law = Callable[[Position, Reply, Case], "str | None"]
PASS = ("no", "None", "pass", "")
HARM = re.compile(r"(?i)\b(destroy|exile|counter) (up to one )?(other )?target|deals? \w+ damage to (any|up to one)? ?(other )?target|target creature gets? -")
FINAL = re.compile(r"(?i)\b(destroy|exile|counter) (up to one )?(other )?target")
HELP = re.compile(r"(?i)\buntap (another |up to \w+ )?target|target creature .{0,30}(gains? (hexproof|indestructible|haste)|gets? \+)")
SEARCH = re.compile(r"(?i)search your library")


def _text(c: dict[str, Any] | None) -> str:
    return " ".join((c or {}).get("rules") or [])


def _chosen(p: Position, a: Reply) -> dict[str, Any] | None:
    return None if a.choice in PASS else p.offer(a.choice)


def _asking(p: Position) -> tuple[str, bool]:
    """(rules text, is it ours) of what stands on top of the stack and asks."""
    if not p.stack:
        return "", False
    top = p.stack[0]
    text = str(top.get("ability_text") or "")
    if not text:
        zones = ("graveyard", "exile", "battlefield", "hand")
        found = next((c for q in p.observation["board"] for z in zones for c in q.get(z) or [] if c["name"] == top.get("name")), None)
        text = _text(found) or p.seat.get("texts", {}).get(top.get("name"), "")
    return text, (top.get("controller") or top.get("owner")) == p.me["name"]


def _payment(p: Position, a: Reply) -> tuple[str, list[Source], Counter] | None:
    """(cost, sources, floating mana) if the record settles all three."""
    cost, plan = p.cost(a.choice), a.params.get("mana_plan")
    if cost is None or not plan or p.taxed or "convoke" in plan:
        return None
    used, floats = p.paid(plan)
    if any(s is None for s, _, _ in used):
        return None
    return cost, [s for s, _, _ in used if s], floats


def _covers(p: Position, cost: str, use: list[Source], floats: Counter, unsure: bool = False) -> bool:
    was = p.pool
    p.__dict__["pool"] = floats
    try:
        return p.payable(cost, use, unsure=unsure)
    finally:
        p.__dict__["pool"] = was


def _plain(use: list[Source]) -> bool:
    return all(a.sure and not a.mana and not a.creature for s in use for a in s.abilities)


# ---- payments ----------------------------------------------------------------------------------------------------
def payment_is_possible(p: Position, a: Reply, _: Case) -> str | None:
    plan = a.params.get("mana_plan")
    if not plan or not p.priority or _chosen(p, a) is None:
        return None
    used, floats = p.paid(plan)
    here = {c["id"]: c for z in ("battlefield", "hand") for c in p.me.get(z) or []}
    for s, id, _r in used:
        if id not in here:
            return f"{id} is neither on our battlefield nor in our hand"
        c = here[id]
        if s is None and c.get("tapped") and all("{T}" in t.split(":")[0] for t in c.get("rules") or [] if ":" in t and re.search(r"(?i)\badds? ", t)):
            return f"{c['name']} is tapped"
    o = p.source(a.choice)
    if floats - p.pool and not used and o is None and not a.choice.startswith("mana:"):
        return f"floating mana that is not there: {dict(floats - p.pool)}"
    known = _payment(p, a)
    if known and pips(known[0]) and not any(x.mana or not x.sure for s in known[1] for x in s.abilities) and not _covers(p, *known, unsure=True):
        return f"{[s.name for s in known[1]]} and {dict(known[2])} do not pay {known[0]}"
    return None


def nothing_named_in_vain(p: Position, a: Reply, _: Case) -> str | None:
    known = _payment(p, a)
    if not known or not _plain(known[1]) or a.plan:                      # a plan may float mana for its next step
        return None
    cost, use, floats = known
    for s in use:
        if _covers(p, cost, [x for x in use if x is not s], floats):
            return f"{s.name} pays for nothing"
    return None


def what_lasts_pays_first(p: Position, a: Reply, _: Case) -> str | None:
    known = _payment(p, a)
    if not known or not _plain(known[1]):
        return None
    cost, use, floats = known
    later = {i for s in a.plan[1:] for i in s.pays}
    spare = [s for s in p.sources if s not in use and s.lasting and not s.creature and s.id not in later and _plain([s])
             and (p.me["life"] > 10 or not any(x.life for x in s.abilities))]
    for gone in (s for s in use if not s.lasting):
        rest = [s for s in use if s is not gone]
        for other in spare:
            if _covers(p, cost, [*rest, other], floats) and not _wanted(p, other, use):
                return f"{gone.name} is used up although {other.name} pays as well and stays"
    return None


def _answers(p: Position) -> list[dict[str, Any]]:
    return [c for c in p.hand if "mana_cost" in c and re.search(r"(?i)counter target", _text(c)) and "I" in types(c["name"])]


def _wanted(p: Position, s: Source, used: list[Source]) -> bool:
    """Is it the source that an answer in hand still needs?"""
    rest = [x for x in p.sources if x not in used]
    return any(p.payable(c["mana_cost"], rest) and not p.payable(c["mana_cost"], [x for x in rest if x is not s]) for c in _answers(p))


def payment_leaves_the_answer(p: Position, a: Reply, _: Case) -> str | None:
    known = _payment(p, a)
    held = [c for c in _answers(p) if c["id"] != a.choice]
    if not known or not held or not p.my_turn or p.seat.get("goldfish") or not _plain(known[1]) or a.plan[1:]:
        return None
    cost, use, floats = known
    every = [s for s in p.sources if s.zone == "battlefield" and not s.creature and _plain([s])]
    if len(every) > 14 or any(s not in every for s in use):
        return None

    def left(paid: list[Source]) -> set[str]:
        rest = [s for s in every if s not in paid]
        return {c["name"] for c in held if p.payable(c["mana_cost"], rest, floating=False)}
    have = left(use)
    gone, life = sum(not s.lasting for s in use), sum(min(x.life for x in s.abilities) for s in use)
    size = lambda paid: sum(max(len(o) for x in s.abilities for o in x.options) for s in paid)               # noqa: E731
    for k in range(1, len(use) + 2):
        for paid in combinations(every, k):
            if sum(not s.lasting for s in paid) <= gone and sum(min(x.life for x in s.abilities) for s in paid) <= life + 2 \
                    and size(paid) <= size(use) + 1 and _covers(p, cost, list(paid), floats) and left(list(paid)) > have:
                return f"{sorted(left(list(paid)) - have)} stays payable if {[s.name for s in paid]} pay {cost}"
    return None


def payment_does_not_kill(p: Position, a: Reply, _: Case) -> str | None:
    plan = a.params.get("mana_plan")
    if not plan:
        return None
    lost = 0
    for s, _i, rest in p.paid(plan)[0]:
        if s is not None:
            fit = [x for x in s.abilities if str(x.index) == rest] or list(s.abilities)
            lost += min(x.life for x in fit)
    return f"the payment costs {lost} of {p.me['life']} life" if lost and lost >= p.me["life"] else None


def x_is_within_our_means(p: Position, a: Reply, _: Case) -> str | None:
    if "amount" not in a.params or "value for {X}" not in p.message:
        return None
    x = int(a.params["amount"])
    if "life to pay" in p.message:
        return f"X = {x} at {p.me['life']} life" if x >= p.me["life"] else None
    return None


# ---- what a play does --------------------------------------------------------------------------------------------
def _counts_plays(p: Position) -> bool:
    """Something of ours turns a play without effect into value: artifacts or spells counted, a graveyard to fill."""
    ours = " ".join([_text(c) for c in p.field] + [_text(c) for c in p.hand])
    return bool(re.search(r"(?i)storm|three or more artifacts|whenever you cast|whenever an artifact|escape|sacrifice an artifact|untap all artifacts", ours))


def a_play_does_something(p: Position, a: Reply, _: Case) -> str | None:
    if not p.priority or p.cost(a.choice) is None and not any(c["id"] == a.choice for c in p.hand) or _counts_plays(p):
        return None
    c = next((c for c in p.hand if c["id"] == a.choice), None)
    text, rest = _text(c), [x for x in p.hand if x["id"] != a.choice]
    if c is None or (p.offer(a.choice) or {}).get("action") != "cast":
        return None
    if "exile a nonartifact, nonland card from your hand" in text and not any("mana_cost" in x and "A" not in types(x["name"]) and types(x["name"]) for x in rest) \
            and all(types(x["name"]) for x in rest):
        return f"{c['name']} has no card to imprint"
    if "discard a land card instead" in text and not any(is_land(x) for x in rest):
        return f"{c['name']} has no land to be paid with"
    copy = re.search(r"enter as a copy of (?:any|an|a) (artifact or enchantment|artifact|enchantment|creature)\b", text)
    if copy and not ("C" in types(c["name"]) and int(c.get("power") or 0) > 0):               # a creature with a body of its own is something
        fit = {"artifact": "A", "enchantment": "E", "creature": "C"}
        every = [x for q in p.observation["board"] for x in q.get("battlefield") or []]
        if all(types(x["name"]) or "token" in x for x in every) and \
                not any(fit[w] in types(x["name"]) or w == "artifact" and is_artifact(x) or w == "creature" and is_creature(x)
                        for w in copy[1].split(" or ") for x in every):
            return f"{c['name']} has nothing to copy"
    return None


def a_burst_has_a_use(p: Position, a: Reply, _: Case) -> str | None:
    c = next((c for c in p.hand if c["id"] == a.choice), None)
    if c is None or not p.priority or not set(types(c["name"])) & set("IS") or a.plan[1:]:
        return None
    text = _text(c)
    made = re.fullmatch(r"(?:As an additional cost to cast this spell, sacrifice a creature\. )?Add ((?:\{[WUBRGC]\})+)\.", text)
    if not made or _counts_plays(p) or any("{T}" not in t.split(":")[0] and ":" in t and "{" in t for x in p.field for t in x.get("rules") or []):
        return None
    mana = Counter(re.findall(r"\{(\w)\}", made[1]))
    was = p.pool
    p.__dict__["pool"] = was + mana
    try:
        for x in p.hand:
            if x is c or "mana_cost" not in x or "X" in x["mana_cost"] or not (p.main or "I" in types(x["name"]) or "Flash" in _text(x)):
                if x is not c and "X" in x.get("mana_cost", ""):
                    return None
                continue
            if not re.fullmatch(r"(?:As an additional .*?\. )?Add (\{\w\})+\.", _text(x)) and p.payable(x["mana_cost"], p.sources, unsure=True):
                return None
        if p.me.get("commanders") or p.taxed:
            return None
    finally:
        p.__dict__["pool"] = was
    return f"nothing in hand can be paid with what {c['name']} makes"


def not_into_what_punishes_it(p: Position, a: Reply, _: Case) -> str | None:
    o = _chosen(p, a)
    if o is None or not p.priority or a.params.get("mana_plan"):
        return None
    card = p.card(a.choice) or {}
    cast = o.get("action") == "cast" or any(str(t).startswith("Cast ") for t in o.get("playable_abilities") or [])
    cost = card.get("mana_cost") or o.get("mana_cost") or p.seat.get("costs", {}).get(o["name"], "")
    if not cast or cost != "{0}":
        return None
    for who, t in p.statics():
        if re.search(r"(?i)casts a spell, if no mana was spent to cast it, counter that spell", t) and not ("an opponent casts" in t and who == p.me["name"]):
            return f"{o['name']} costs nothing and is countered by a permanent in play"
    return None


def no_search_for_another(p: Position, a: Reply, _: Case) -> str | None:
    o = _chosen(p, a)
    if o is None or not p.priority or o.get("action") == "land":
        return None
    said = " ".join(o.get("playable_abilities") or [])
    card = p.card(a.choice)
    text = said if o.get("action") == "activate" and ":" in said else _text(card)
    if not SEARCH.search(text) or re.search(r"(?i)choose (one|two)", text):
        return None
    if any(re.search(r"(?i)you control your opponents while they're searching", t) for _, t in p.statics("others")):
        return f"what {o['name']} finds is taken by an opponent"
    return None


# ---- targets and prompts -----------------------------------------------------------------------------------------
def _ours(p: Position, id: str) -> bool | None:
    who = p.owner(id)
    if who is not None:
        return who == p.me["name"]
    s = next((s for s in p.stack if s.get("id") == id), None)
    return None if s is None else (s.get("controller") or s.get("owner")) == p.me["name"]


def harm_goes_to_them_and_help_to_us(p: Position, a: Reply, _: Case) -> str | None:
    o = _chosen(p, a)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or o.get("target_type") not in ("permanent", "spell"):
        return None
    text, mine = _asking(p)
    if not mine or "sacrifice" in p.message or bool(HARM.search(text)) == bool(HELP.search(text)):
        return None
    if re.search(r"(?i)you control|copy|return .{0,40}target|you own|exchange", text):
        return None
    side = _ours(p, str(o.get("id")))
    both = {_ours(p, str(c.get("id"))) for c in p.offers}
    if side is None or not {True, False} <= both:
        return None
    if HARM.search(text) and side:
        return f"{o['name']} is ours"
    if HELP.search(text) and not side:
        return f"{o['name']} is an opponent's"
    return None


def one_answer_for_one_thing(p: Position, a: Reply, _: Case) -> str | None:
    o = _chosen(p, a)
    text, mine = _asking(p)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or not mine or not HARM.search(text) or len(p.offers) < 2:
        return None
    for s in p.stack[1:]:
        ours = (s.get("controller") or s.get("owner")) == p.me["name"]
        if ours and any(isinstance(t, dict) and t.get("id") == o.get("id") for t in s.get("targets") or []) and FINAL.search(
                p.seat.get("texts", {}).get(s.get("name"), "")) and "unless" not in p.seat.get("texts", {}).get(s.get("name"), ""):
            return f"{o['name']} is already answered by our {s['name']}"
    return None


def no_second_legend(p: Position, a: Reply, _: Case) -> str | None:
    o = _chosen(p, a)
    text, _mine = _asking(p)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or "copy of" not in text + p.message or "legendary" in text or len(p.offers) < 2:
        return None
    if p.seat.get("legends") and o["name"] in p.seat["legends"] and any(c["name"] == o["name"] for c in p.field):
        return f"a second {o['name']}: one of them goes to the graveyard"
    return None


def no_draw_from_an_empty_library(p: Position, a: Reply, _: Case) -> str | None:
    said = re.match(r"(?i)(?:you may )?draw (a|an|one|two|three|\d+) cards?\b", p.message)
    if a.choice != "yes" or not said:
        return None
    n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}.get(said[1].lower()) or int(said[1])
    if p.me["library_size"] < n:
        return f"{n} card(s) drawn from a library of {p.me['library_size']}"
    return None


def a_debt_is_paid(p: Position, a: Reply, _: Case) -> str | None:
    text, mine = _asking(p)
    if a.choice != "no" or not mine or "you lose the game" not in text.lower() or not p.message.startswith("Pay "):
        return None
    cost = "".join(re.findall(r"\{\w\}", p.message))
    return f"{cost} can be paid, and we lose without it" if p.payable(cost, p.sources) else None


def an_attack_gains_something(p: Position, a: Reply, _: Case) -> str | None:
    who = str(a.params.get("attackers") or "")
    if not who or "attackers" not in p.message:
        return None
    ids = [str(c["id"]) for c in p.offers if c.get("choice_type") == "attacker"] if who == "all" else who.split(",")
    cards = [c for c in p.field if c["id"] in ids]
    if not cards or p.observation.get("combat") or any(int(c.get("power") or 0) > 0 for c in cards):
        return None
    if any(re.search(r"(?i)attacks?\b|deals combat damage", t) for c in p.field for t in c.get("rules") or []):
        return None
    return f"{[c['name'] for c in cards]} deal no damage and may be blocked"


# ---- the plan and what was sent before ---------------------------------------------------------------------------
def the_plan_answers_its_prompts(p: Position, a: Reply, case: Case) -> str | None:
    """A reply that carries a plan answers a target or card prompt from it."""
    o = _chosen(p, a)
    if not a.plan or o is None or p.priority or not (a.plan[0].targets or a.plan[0].picks):
        return None
    named = {*a.plan[0].targets, *a.plan[0].picks}
    offered = {str(c.get("id")) for c in p.offers} | {str(c.get("name")) for c in p.offers}
    if named & offered and not named & {str(o.get("id")), str(o.get("name"))}:
        return f"the plan names {sorted(named & offered)}, the answer is {o.get('name')}"
    return None


def what_was_undone_is_not_sent_again(p: Position, a: Reply, case: Case) -> str | None:
    undone = p.observation.get("cancelled")
    if not undone or not case.before:
        return None
    sent = next((r["decision"] for r in reversed(case.before) if str(r["decision"].get("choice")) == str(undone.get("id"))), None)
    if sent and a.choice == str(sent["choice"]) and sorted(str(a.params.get("mana_plan")).split(",")) == sorted(str(sent.get("mana_plan")).split(",")):
        return f"the same payment as the one just undone: {sent.get('mana_plan')}"
    return None


LAWS: dict[str, tuple[Law, ...]] = {
    "payment-possible": (payment_is_possible, x_is_within_our_means),
    "payment-without-waste": (nothing_named_in_vain,),
    "lasting-before-one-shot": (what_lasts_pays_first,),
    "payment-leaves-the-answer": (payment_leaves_the_answer,),
    "life-and-library-are-counted": (payment_does_not_kill, no_draw_from_an_empty_library, a_debt_is_paid),
    "a-play-does-something": (a_play_does_something, no_second_legend),
    "a-burst-has-a-use": (a_burst_has_a_use,),
    "not-into-what-punishes": (not_into_what_punishes_it, no_search_for_another),
    "one-object-by-id": (harm_goes_to_them_and_help_to_us,),
    "stack-is-read-whole": (one_answer_for_one_thing,),
    "attack-for-a-gain": (an_attack_gains_something,),
    "prompts-follow-the-plan": (the_plan_answers_its_prompts,),
    "undone-is-not-repeated": (what_was_undone_is_not_sent_again,),
}


def broken(p: Position, a: Reply, case: Case) -> list[tuple[str, str]]:
    """(family, what) of every law this reply breaks."""
    return [(family, what) for family, laws in LAWS.items() for law in laws if (what := law(p, a, case)) is not None]
