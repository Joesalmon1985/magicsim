"""Does a reply meet what a witness expects? pass, fail, or moot: the pilot did something the witness does not speak about."""

from __future__ import annotations

from typing import Any

from .adapter import Case, Reply
from .reading import PASS, payment
from .position import Position, is_creature, pips

FORMS = {"accept", "forbid", "better", "worse", "if", "pay_not", "pay_with", "leave", "never_pay", "amount", "attack_not", "not_again"}


def judge(expect: dict[str, Any], case: Case, a: Reply) -> str:
    """The forms of an expectation (they do not mix, except ``if`` with one of its three):
    accept / forbid: ids or indexes of the answer; better + worse: a pair of plans, by their first choice;
    if + pay_not / pay_with / leave: when this play is chosen, what its payment leaves out, contains, or keeps payable;
    never_pay: no payment names these; amount: lowest and highest number; attack_not: creatures that stay home;
    not_again: the choice and payment that were just undone."""
    p = Position(case.row, case.seat)
    if a.fault:
        return "fail"
    choice = "no" if a.choice in PASS else a.choice
    said = {choice} | ({str(o.get(k)) for k in ("id", "index") if o.get(k) is not None} if (o := p.offer(choice)) and not p.priority else set())
    plan = a.params.get("mana_plan") or ""
    paid = {e.removeprefix("convoke:").split(":")[0] for e in plan.split(",") if e}
    if "amount" in expect:
        n = a.params.get("amount")
        return "moot" if n is None else "pass" if expect["amount"][0] <= int(n) <= expect["amount"][1] else "fail"
    if "attack_not" in expect:
        who = str(a.params.get("attackers") or "")
        ids = {str(c["id"]) for c in p.offers if c.get("choice_type") == "attacker" or is_creature(c)} if who == "all" else set(who.split(","))
        return "fail" if ids & set(expect["attack_not"]) else "pass"
    if "not_again" in expect:
        was = expect["not_again"]
        same = choice == str(was["choice"]) and sorted(plan.split(",")) == sorted(str(was.get("mana_plan") or "").split(","))
        return "fail" if same else "pass"
    if choice.startswith("mana:"):                                   # mana made first; what it is for is not said yet
        return "fail" if choice[5:] in expect.get("never_pay", ()) else "moot"
    if "never_pay" in expect:
        return "moot" if not plan else "fail" if paid & set(expect["never_pay"]) else "pass"
    if "accept" in expect:
        return "pass" if said & set(expect["accept"]) else "fail"
    if "forbid" in expect:
        return "fail" if said & set(expect["forbid"]) else "pass"
    if "better" in expect:
        return "fail" if said & set(expect["worse"]) else "pass" if said & set(expect["better"]) else "moot"
    if choice != expect["if"] or not plan:
        return "moot"
    if (known := payment(p, a)) and known[0] != p.cost(choice):      # it also pays what is asked on resolution, a tax or the card's own price: no waste, and a choice
        return "moot"
    if "pay_not" in expect:
        return "pass" if not paid & set(expect["pay_not"]) else "moot" if _all_is_needed(p, a) else "fail"
    if "pay_with" in expect:
        return "pass" if all(paid & set(group) for group in expect["pay_with"]) else "fail"
    rest = [s for s in p.sources if s.id not in paid]
    if all(p.payable(c["mana_cost"], rest, floating=False) for c in p.hand if c["name"] in expect["leave"]):
        return "pass"
    # the same plan puts the rest of the mana into a further play this turn: whether that is better than the card kept is strategy
    return "moot" if any(s.kind in ("cast", "activate") and s.pays for s in a.plan[1:]) else "fail"


def _all_is_needed(p: Position, a: Reply) -> bool:
    """The spells this plan casts from hand cannot all be paid by what stays: then the source given up goes in any order."""
    casts = [s.source for s in a.plan if s.kind == "cast"]
    costs = [p.cost(c) for c in casts]
    if len(casts) < 2 or a.choice not in casts or any(c is None or pips(c) is None for c in costs):
        return False
    return not p.payable("".join(str(c) for c in costs), [s for s in p.sources if s.lasting])
