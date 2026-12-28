"""The laws a machine can check: (position, reply, what was sent before) -> what is broken, or None.

Each is stated over rules text, never over a card's name, and is silent where the record does not settle the matter: a law
that speaks must be right. None: the law has nothing to say here; "": it applies and is kept. ``LAWS`` maps the family in families.json to its predicates."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from itertools import combinations
from typing import Any

from . import laws_play as play
from .adapter import Case, Reply
from .position import Position, Source, is_artifact, is_creature, is_land, pips, types
from .reading import (FINAL, HARM, HELP, PASS, SEARCH, abilities, asking, chosen, counters_in_hand, counts_plays, covers, is_ours, payment, plain, said_on,
                      wanted)

COST = re.compile(r"(?i)untapped|to sacrifice|to discard|discard cost|to exile|selected power")             # a prompt about a payment
Law = Callable[[Position, Reply, Case], "str | None"]
def over_offers(law: Law, p: Position, a: Reply, case: Case) -> str | None:
    """A law about the play alone: it applies as soon as some play on offer would break it."""
    if what := law(p, a, case):
        return what
    return "" if p.priority and any(law(p, Reply({"choice": str(o.get("id"))}), case) for o in p.offers) else None


# ---- payments ----------------------------------------------------------------------------------------------------
def payment_is_possible(p: Position, a: Reply, _: Case) -> str | None:
    plan = a.params.get("mana_plan")
    if not plan or not p.priority or chosen(p, a) is None:
        return None
    used, floats = p.paid(plan)
    here = {c["id"]: c for z in ("battlefield", "hand") for c in p.me.get(z) or []}
    for s, id, _r in used:
        if id not in here:
            return f"{id} is neither on our battlefield nor in our hand"
    o = p.source(a.choice)
    if floats - p.pool and not used and o is None and not a.choice.startswith("mana:"):
        return f"floating mana that is not there: {dict(floats - p.pool)}"
    known = payment(p, a)
    if known and pips(known[0]) and not any(x.mana or not x.sure for s in known[1] for x in s.abilities) and not covers(p, *known, unsure=True):
        return f"{[s.name for s in known[1]]} and {dict(known[2])} do not pay {known[0]}"
    return ""


def nothing_named_in_vain(p: Position, a: Reply, _: Case) -> str | None:
    known = payment(p, a)
    if not known or not plain(known[1]) or any(s.kind in ("cast", "activate", "mana") for s in a.plan[1:]):      # mana may float for a next step
        return None
    cost, use, floats = known
    for s in use:
        if covers(p, cost, [x for x in use if x is not s], floats):
            return f"{s.name} pays for nothing"
    return ""


def what_lasts_pays_first(p: Position, a: Reply, _: Case) -> str | None:
    known = payment(p, a)
    if not known or not plain(known[1]):
        return None
    cost, use, floats = known
    later = {i for s in a.plan[1:] for i in s.pays}
    spare = [s for s in p.sources if s not in use and s.lasting and not s.creature and s.id not in later and plain([s])
             and (p.me["life"] > 10 or not any(x.life for x in s.abilities))]
    for gone in (s for s in use if not s.lasting):
        rest = [s for s in use if s is not gone]
        for other in spare:
            if covers(p, cost, [*rest, other], floats) and not wanted(p, other, use):
                return f"{gone.name} is used up although {other.name} pays as well and stays"
    return ""


def payment_leaves_the_answer(p: Position, a: Reply, _: Case) -> str | None:
    known = payment(p, a)
    held = [c for c in counters_in_hand(p) if c["id"] != a.choice]
    if not known or not held or not p.my_turn or p.seat.get("goldfish") or not plain(known[1]):
        return None
    cost, use, floats = known
    later = {i for s in a.plan[1:] for i in s.pays}                    # what the plan pays with after this step is spoken for
    held = [c for c in held if c["id"] not in {s.source for s in a.plan}]
    every = [s for s in p.sources if s.zone == "battlefield" and not s.creature and plain([s]) and (s in use or s.id not in later)]
    if not held or len(every) > 14 or any(s not in every for s in use):
        return None

    def left(paid: list[Source]) -> set[str]:
        rest = [s for s in p.sources if s not in paid and s.id not in later]
        return {c["name"] for c in held if p.payable(c["mana_cost"], rest, floating=False, unsure=True)}
    have = left(use)
    gone, life = sum(not s.lasting for s in use), sum(min(x.life for x in s.abilities) for s in use)
    size = lambda paid: sum(max(len(o) for x in s.abilities for o in x.options) for s in paid)               # noqa: E731
    for k in range(1, len(use) + 2):
        for paid in combinations(every, k):
            if sum(not s.lasting for s in paid) <= gone and sum(min(x.life for x in s.abilities) for s in paid) <= life + 2 \
                    and size(paid) <= size(use) + 1 and covers(p, cost, list(paid), floats) and left(list(paid)) > have:
                return f"{sorted(left(list(paid)) - have)} stays payable if {[s.name for s in paid]} pay {cost}"
    return ""


def payment_does_not_kill(p: Position, a: Reply, _: Case) -> str | None:
    plan = a.params.get("mana_plan")
    if not plan:
        return None
    lost = 0
    for s, _i, rest in p.paid(plan)[0]:
        if s is not None:
            fit = [x for x in s.abilities if str(x.index) == rest] or list(s.abilities)
            lost += min(x.life for x in fit)
    return f"the payment costs {lost} of {p.me['life']} life" if lost and lost >= p.me["life"] else "" if lost else None


def x_is_within_our_means(p: Position, a: Reply, _: Case) -> str | None:
    if "amount" not in a.params or "value for {X}" not in p.message:
        return None
    x = int(a.params["amount"])
    if "life to pay" in p.message:
        return f"X = {x} at {p.me['life']} life" if x >= p.me["life"] else ""
    return None


# ---- what a play does --------------------------------------------------------------------------------------------
def _a_play_does_something(p: Position, a: Reply, _: Case) -> str | None:
    if not p.priority or p.cost(a.choice) is None and not any(c["id"] == a.choice for c in p.hand) or counts_plays(p):
        return None
    c = next((c for c in p.hand if c["id"] == a.choice), None)
    text, rest = said_on(c), [x for x in p.hand if x["id"] != a.choice]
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


def a_play_does_something(p: Position, a: Reply, case: Case) -> str | None:
    return over_offers(_a_play_does_something, p, a, case)


def a_burst_has_a_use(p: Position, a: Reply, _: Case) -> str | None:
    c = next((c for c in p.hand if c["id"] == a.choice), None)
    if c is None or not p.priority or not set(types(c["name"])) & set("IS") or a.plan[1:]:
        return None
    text = said_on(c)
    made = re.fullmatch(r"(?:As an additional cost to cast this spell, sacrifice a creature\. )?Add ((?:\{[WUBRGC]\})+)\.", text)
    if not made or counts_plays(p) or any("{T}" not in t.split(":")[0] and ":" in t and "{" in t for x in p.field for t in x.get("rules") or []):
        return None
    mana = Counter(re.findall(r"\{(\w)\}", made[1]))
    was = p.pool
    p.__dict__["pool"] = was + mana
    try:
        for x in p.hand:
            if x is c or "mana_cost" not in x or "X" in x["mana_cost"] or not (p.main or "I" in types(x["name"]) or "Flash" in said_on(x)):
                if x is not c and "X" in x.get("mana_cost", ""):
                    return None
                continue
            if not re.fullmatch(r"(?:As an additional .*?\. )?Add (\{\w\})+\.", said_on(x)) and p.payable(x["mana_cost"], p.sources, unsure=True):
                return ""
        if p.me.get("commanders") or p.taxed:
            return None
    finally:
        p.__dict__["pool"] = was
    return f"nothing in hand can be paid with what {c['name']} makes"


def _not_into_what_punishes_it(p: Position, a: Reply, _: Case) -> str | None:
    o = chosen(p, a)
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


def not_into_what_punishes_it(p: Position, a: Reply, case: Case) -> str | None:
    return over_offers(_not_into_what_punishes_it, p, a, case)


def _no_search_for_another(p: Position, a: Reply, _: Case) -> str | None:
    o = chosen(p, a)
    if o is None or not p.priority or o.get("action") == "land":
        return None
    said = " ".join(abilities(p, o))
    card = p.card(a.choice)
    # what is cast searches as it resolves or enters; an ability it could use later is another decision
    text = said if o.get("action") == "activate" and ":" in said else " ".join(t for t in (card or {}).get("rules") or [] if not re.match(r"[^.]*:.*search your library", t, re.I))
    if not SEARCH.search(text) or re.search(r"(?i)choose (one|two)", text):
        return None
    if o.get("action") == "cast" and any(re.search(r"(?i)whenever you cast a spell", t) and re.search(r"(?i)return target nonland permanent", " ".join(c.get("rules") or []))
                                         for c in p.field for t in c.get("rules") or []):
        return None                                                  # our trigger resolves before the spell and can take the thief away first
    if re.search(r"(?i)library and/or graveyard", text) and any("C" in types(c["name"]) for c in p.me.get("graveyard") or []):
        return None                                                  # the graveyard alone may be searched
    if any(re.search(r"(?i)you control your opponents while they're searching", t) for _, t in p.statics("others")):
        return f"what {o['name']} finds is taken by an opponent"
    return None


def no_search_for_another(p: Position, a: Reply, case: Case) -> str | None:
    return over_offers(_no_search_for_another, p, a, case)


# ---- targets and prompts -----------------------------------------------------------------------------------------
def harm_goes_to_them_and_help_to_us(p: Position, a: Reply, _: Case) -> str | None:
    o = chosen(p, a)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or o.get("target_type") not in ("permanent", "spell"):
        return None
    text, mine = asking(p)
    if not mine or "sacrifice" in p.message or bool(HARM.search(text)) == bool(HELP.search(text)):
        return None
    if re.search(r"(?i)you control|copy|return .{0,40}target|you own|exchange", text):
        return None
    side = is_ours(p, str(o.get("id")))
    both = {is_ours(p, str(c.get("id"))) for c in p.offers}
    if side is None or not {True, False} <= both:
        return None
    if HARM.search(text) and side:
        return f"{o['name']} is ours"
    if HELP.search(text) and not side:
        return f"{o['name']} is an opponent's"
    return ""


def one_answer_for_one_thing(p: Position, a: Reply, _: Case) -> str | None:
    o = chosen(p, a)
    text, mine = asking(p)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or not mine or not HARM.search(text) or len(p.offers) < 2:
        return None
    for s in p.stack[1:]:
        ours = (s.get("controller") or s.get("owner")) == p.me["name"]
        if ours and any(isinstance(t, dict) and t.get("id") == o.get("id") for t in s.get("targets") or []) and FINAL.search(
                p.seat.get("texts", {}).get(s.get("name"), "")) and "unless" not in p.seat.get("texts", {}).get(s.get("name"), ""):
            return f"{o['name']} is already answered by our {s['name']}"
    return ""


def no_second_legend(p: Position, a: Reply, _: Case) -> str | None:
    o = chosen(p, a)
    text, _mine = asking(p)
    if p.row["decision_type"] != "GAME_TARGET" or o is None or "copy of" not in text + p.message or COST.search(p.message) or "legendary" in text or len(p.offers) < 2:
        return None
    if p.seat.get("legends") and o["name"] in p.seat["legends"] and any(c["name"] == o["name"] for c in p.field):
        return f"a second {o['name']}: one of them goes to the graveyard"
    return ""


def no_draw_from_an_empty_library(p: Position, a: Reply, _: Case) -> str | None:
    said = re.match(r"(?i)(?:you may )?draw (a|an|one|two|three|\d+) cards?\b", p.message)
    if not said:
        return None
    n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}.get(said[1].lower()) or int(said[1])
    if p.me["library_size"] < n and a.choice == "yes":
        return f"{n} card(s) drawn from a library of {p.me['library_size']}"
    return ""


def a_debt_is_paid(p: Position, a: Reply, _: Case) -> str | None:
    text, mine = asking(p)
    if not mine or "you lose the game" not in text.lower() or not p.message.startswith("Pay "):
        return None
    cost = "".join(re.findall(r"\{\w\}", p.message))
    if not p.payable(cost, p.sources):
        return None
    return f"{cost} can be paid, and we lose without it" if a.choice == "no" else ""


def an_attack_gains_something(p: Position, a: Reply, _: Case) -> str | None:
    if "attackers" not in p.message or p.observation.get("combat"):
        return None
    if any(re.search(r"(?i)attacks?\b|deals combat damage", t) for c in p.field for t in c.get("rules") or []):
        return None
    able = {str(c["id"]) for c in p.offers if c.get("choice_type") == "attacker"}
    who = str(a.params.get("attackers") or "")
    cards = [c for c in p.field if c["id"] in (able if who == "all" else who.split(","))]
    if cards and all(int(c.get("power") or 0) <= 0 for c in cards):
        return f"{[c['name'] for c in cards]} deal no damage and may be blocked"
    return "" if any(c["id"] in able and int(c.get("power") or 0) <= 0 for c in p.field) else None


# ---- the plan and what was sent before ---------------------------------------------------------------------------
def the_plan_answers_its_prompts(p: Position, a: Reply, case: Case) -> str | None:
    """A reply that carries a plan answers a target or card prompt from it."""
    o = chosen(p, a)
    if not a.plan or o is None or p.priority or COST.search(p.message) or not (a.plan[0].targets or a.plan[0].picks):
        return None
    aimed = {str(t.get("id")) for s in p.stack[:1] for t in s.get("targets") or [] if isinstance(t, dict)}
    text = asking(p)[0]
    full = aimed and len(re.findall(r"(?i)\btarget\b", text)) <= len(aimed) and not re.search(r"(?i)(X|two|three|any number of|up to \w+) (other )?target", text)
    # the ability has its targets: what is asked now is something else, such as the land returned as its cost
    named = {*(() if full else a.plan[0].targets), *a.plan[0].picks} - aimed
    offered = {str(c.get("id")) for c in p.offers} | {str(c.get("name")) for c in p.offers}
    if not named & offered:
        return None
    if not named & {str(o.get("id")), str(o.get("name"))}:
        return f"the plan names {sorted(named & offered)}, the answer is {o.get('name')}"
    return ""


def what_was_undone_is_not_sent_again(p: Position, a: Reply, case: Case) -> str | None:
    undone = p.observation.get("cancelled")
    if not undone or not case.before:
        return None
    sent = next((r["decision"] for r in reversed(case.before) if str(r["decision"].get("choice")) == str(undone.get("id"))), None)
    if sent and a.choice == str(sent["choice"]) and sorted(str(a.params.get("mana_plan")).split(",")) == sorted(str(sent.get("mana_plan")).split(",")):
        return f"the same payment as the one just undone: {sent.get('mana_plan')}"
    return ""


LAWS: dict[str, tuple[Law, ...]] = {
    "payment-possible": (payment_is_possible, x_is_within_our_means),
    "payment-without-waste": (nothing_named_in_vain,),
    "lasting-before-one-shot": (what_lasts_pays_first,),
    "payment-leaves-later-steps": (play.payment_leaves_the_next_play,),
    "payment-leaves-the-answer": (payment_leaves_the_answer,),
    "life-and-library-are-counted": (payment_does_not_kill, no_draw_from_an_empty_library, a_debt_is_paid),
    "board-as-it-is": (play.sources_are_taken_as_they_stand,),
    "locks-and-taxes-are-read": (play.taxes_are_paid,),
    "a-play-does-something": (a_play_does_something, no_second_legend, play.no_legend_twice),
    "a-burst-has-a-use": (a_burst_has_a_use,),
    "not-into-what-punishes": (not_into_what_punishes_it, no_search_for_another),
    "an-answer-can-do-it": (play.an_answer_has_something_to_counter,),
    "one-object-by-id": (harm_goes_to_them_and_help_to_us,),
    "stack-is-read-whole": (one_answer_for_one_thing,),
    "card-is-known": (play.a_free_card_is_taken,),
    "win-is-seen": (play.a_win_is_not_passed_by,),
    "found-win-is-started": (play.a_win_stays_payable,),
    "endless-engine-is-used": (play.endless_mana_is_used,),
    "order-loses-nothing": (play.the_land_is_played,),
    "top-card-is-kept": (play.the_card_on_top_is_kept,),
    "attack-for-a-gain": (an_attack_gains_something,),
    "plan-keeps-its-turn": (play.mana_made_is_spent,),
    "prompts-follow-the-plan": (the_plan_answers_its_prompts,),
    "undone-is-not-repeated": (what_was_undone_is_not_sent_again,),
}


def verdicts(p: Position, a: Reply, case: Case) -> list[tuple[str, str]]:
    """(family, what) of every law that applies; what is empty where the law is kept."""
    return [(family, what) for family, laws in LAWS.items() for law in laws if (what := law(p, a, case)) is not None]


def broken(p: Position, a: Reply, case: Case) -> list[tuple[str, str]]:
    """(family, what) of every law this reply breaks."""
    return [(family, what) for family, what in verdicts(p, a, case) if what]


def culprits(p: Position, a: Reply, case: Case) -> list[str]:
    """The names of the laws this reply breaks."""
    return [law.__name__ for laws in LAWS.values() for law in laws if law(p, a, case)]
