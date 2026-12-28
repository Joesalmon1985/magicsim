"""More laws a machine can check: the board and its locks, later plays, answers, wins and the order of a turn.
Same rules as in laws.py: over rules text, silent (None) where the record does not settle it, "" where the law is kept."""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

from .adapter import Case, Reply
from .position import Position, Source, is_land, pips, types
from .reading import PASS, SEARCH, chosen, counts_plays, covers, payment, plain, said_on

WINS_WITH_FEW = "greater than or equal to the number of cards in your library, you win the game"
TAKES_ALL = re.compile(r"reveal cards from the top of your library until you reveal a card with the chosen name")
ONE_SPELL = re.compile(r"can't cast more than one|don't cause abilities|doesn't cause abilities|can't cast (noncreature )?spells|can't cast more")
TAX = re.compile(r"(?i)^(.*?)spells?( your opponents cast| you cast)? costs? \{(\d)\} more to cast( except during its controller's turn)?\b(.*)")


# ---- the board and its locks -------------------------------------------------------------------------------------
def sources_are_taken_as_they_stand(p: Position, a: Reply, _: Case) -> str | None:
    """Every permanent a payment names can make mana now: untapped, not sick, not locked."""
    plan = a.params.get("mana_plan")
    if not plan or not p.priority or chosen(p, a) is None:
        return None
    here = {c["id"]: c for c in p.field}
    eager = any(re.search(r"(?i)haste|tap (an|two|\w+) untapped", t) for c in p.field for t in c.get("rules") or [])      # then a sick creature may pay
    spoke = False
    for s, id, _r in p.paid(plan)[0]:
        c = here.get(id)
        if c is None or "convoke:" + id in plan:
            continue
        spoke = True
        rules = [t for t in c.get("rules") or [] if ":" in t and re.search(r"(?i)\badds? ", t)]
        if s is None and rules and all("{T}" in t.split(":")[0] for t in rules):
            why = "tapped" if c.get("tapped") else "summoning sick" if c.get("summoning_sick") and not eager else "locked" if p.locked(c) else ""
            if why:
                return f"{c['name']} is named to pay and is {why}"
    return "" if spoke else None


def taxes_are_paid(p: Position, a: Reply, _: Case) -> str | None:
    """What makes a spell dearer is paid with it."""
    cost, plan = p.cost(a.choice), a.params.get("mana_plan")
    if cost is None or not plan or not p.priority or "convoke" in plan or pips(cost) is None or not p.taxed:
        return None
    kind, more = types(p.card(a.choice)["name"]), 0                                       # type: ignore[index]
    for who, t in p.cost_changes:
        if re.search(r"less to cast|for each|costs? \{X\}", t) or not kind:
            return None
        if not (m := TAX.search(t)):
            continue
        what, whose, n, turn, rest = m[1].lower(), m[2] or "", int(m[3]), m[4], m[5]
        if "your opponents" in whose and who == p.me["name"] or "you cast" in whose and who != p.me["name"] or turn and p.my_turn:
            continue
        if rest.strip(" .") or what.strip() not in ("", "each", "noncreature", "creature", "artifact, instant, and sorcery"):
            return None
        fits = {"": True, "each": True, "noncreature": "C" not in kind, "creature": "C" in kind}.get(what.strip(), bool(set(kind) & set("AIS")))
        more += n * fits
    if not more:
        return None
    used, floats = p.paid(plan)
    if any(s is None for s, _, _ in used):
        return None
    return "" if covers(p, cost + f"{{{more}}}", [s for s, _, _ in used if s], floats, unsure=True) else f"{plan} does not pay {cost} and the tax of {more}"


# ---- what a payment leaves ---------------------------------------------------------------------------------------
def payment_leaves_the_next_play(p: Position, a: Reply, _: Case) -> str | None:
    """No other payment, as cheap in every respect, leaves everything this one leaves and one more play of this turn."""
    known = payment(p, a)
    if not known or not p.main or not plain(known[1]) or any(s.kind in ("mana", "activate") for s in a.plan[1:]):
        return None
    planned = {s.source for s in a.plan[1:]}
    offered = {str(o.get("id")) for o in p.offers if o.get("action") == "cast"}
    held = [c for c in p.hand if c["id"] != a.choice and c["id"] in (planned or offered) and pips(c.get("mana_cost", "{X}")) and any(pips(c["mana_cost"]) or ())
            and not any(x["name"] == c["name"] for x in p.field) and not doubtful(c)]
    cost, use, floats = known
    every = [s for s in p.sources if s.zone == "battlefield" and not s.creature and plain([s])]
    if not held or len(every) > 12 or any(s not in every for s in use):
        return None

    def left(paid: list[Source]) -> set[str]:
        rest = [s for s in p.sources if s not in paid]
        return {c["id"] for c in held if covers(p, c["mana_cost"], rest, p.pool - floats, unsure=True)}
    have, all_ = left(use), left([])
    if not all_:
        return None
    gone, life = sum(not s.lasting for s in use), sum(min(x.life for x in s.abilities) for s in use)
    size = sum(max(len(o) for x in s.abilities for o in x.options) for s in use)
    names = {c["id"]: c["name"] for c in held}
    for k in range(1, len(use) + 1):
        for paid in combinations(every, k):
            if sum(not s.lasting for s in paid) <= gone and sum(min(x.life for x in s.abilities) for s in paid) <= life \
                    and sum(max(len(o) for x in s.abilities for o in x.options) for s in paid) <= size \
                    and covers(p, cost, list(paid), floats) and (more := left(list(paid))) > have:
                return f"{sorted(names[i] for i in more - have)} stays payable if {[s.name for s in paid]} pay {cost}"
    return ""


def doubtful(c: dict[str, Any]) -> bool:
    """A card whose casting has more to it than its mana."""
    return bool(re.search(r"(?i)additional cost|less to cast|convoke|delve|counter target", said_on(c)))


def _burst(row: dict[str, Any], case: Case) -> bool:
    """A play of this turn that was used up to make mana."""
    q = Position(row, case.seat)
    c = q.card(str(row["decision"].get("choice")).removeprefix("mana:")) if q.priority else None
    return bool(c and (set(types(c["name"])) & set("IS") and re.search(r"(?:^|\. )Add \{", said_on(c)) or re.search(r"Sacrifice \{this\}: Add", said_on(c))))


def mana_made_is_spent(p: Position, a: Reply, case: Case) -> str | None:
    """Mana that floats is lost with the phase: the play it was made for is not dropped."""
    if not p.main or not p.pool or p.taxed or not any(_burst(r, case) for r in case.before):
        return None
    free = [c for c in p.hand if any(str(o.get("id")) == c["id"] and o.get("action") == "cast" for o in p.offers) and set(types(c["name"])) & set("ACEP")
            and any(pips(c.get("mana_cost", "")) or ()) and p.payable(c["mana_cost"], []) and not any(x["name"] == c["name"] for x in p.field)
            and not re.search(r"(?i)enter as a copy|additional cost|\bflash\b", said_on(c))]
    if not free:
        return None
    return f"{dict(p.pool)} floats, {free[0]['name']} can be cast with it, and the phase is ended" if a.choice in PASS else ""


# ---- answers -----------------------------------------------------------------------------------------------------
def counters_spells(c: dict[str, Any] | None) -> bool:
    return bool(c and "I" in types(c["name"]) and re.match(r"(?i)[^:]{0,220}counter target (?![^.]*(creature or aura|ability))[^.]*spell", said_on(c))
                and not re.search(r"(?i)choose (one|two)|draw|storm|exile target", said_on(c)))


def an_answer_has_something_to_counter(p: Position, a: Reply, _: Case) -> str | None:
    if not p.priority or not p.stack:
        return None
    offered = [str(o["id"]) for o in p.offers if o.get("action") == "cast" and counters_spells(p.card(str(o["id"])))]
    if not offered or counts_plays(p):
        return None
    theirs = [s for s in p.stack if s.get("owner") != p.me["name"] and not s.get("ability_text")]
    text = lambda s: p.seat.get("texts", {}).get(s["name"], "")                          # noqa: E731
    spells = [s for s in theirs if "This spell can't be countered" not in text(s)]
    done = [t.get("id") for s in p.stack if s.get("owner") == p.me["name"] and re.search(r"(?i)counter target", text(s)) and "unless" not in text(s)
            for t in s.get("targets") or [] if isinstance(t, dict)]
    if a.choice not in offered:
        return "" if not spells else None
    if not spells:
        return f"{p.card(a.choice)['name']} on {[s['name'] for s in p.stack]}: " + ("it can't be countered" if theirs else "all of it is ours")  # type: ignore[index]
    if len(spells) == 1 and done and p.stack[0].get("owner") == p.me["name"] and len([s for s in p.stack if s.get("owner") == p.me["name"]]) == len(done):
        names = {t.get("name") for s in p.stack for t in s.get("targets") or [] if isinstance(t, dict) and t.get("id") in done}
        if spells[0]["name"] in names:
            return f"{spells[0]['name']} is already answered by our {p.stack[0]['name']}"
    return ""


# ---- what a card gives -------------------------------------------------------------------------------------------
def a_free_card_is_taken(p: Position, a: Reply, _: Case) -> str | None:
    if p.row["decision_type"] != "GAME_ASK" or not re.match(r"(?i)draw a card( \(|\?|$)", p.message) or p.me["library_size"] < 8:
        return None
    if any(re.search(r"(?i)opponent (draws|would draw)|player draws", t) for _, t in p.statics("others")):
        return None
    return "a card for nothing is refused" if a.choice != "yes" else ""


# ---- wins --------------------------------------------------------------------------------------------------------
def win_in_hand(p: Position) -> tuple[list[str], str] | None:
    """(cards, their cost together) of a win that hand, mana and library carry now: few cards left, or a spell that takes them all."""
    if not p.main or p.taxed or any(ONE_SPELL.search(t) for _, t in p.statics()):
        return None
    offered = {str(o.get("id")) for o in p.offers if o.get("action") == "cast"}
    last = next((c for c in p.hand if c["id"] in offered and WINS_WITH_FEW in said_on(c)), None)
    if last is None:
        return None
    blue = sum((c.get("mana_cost") or p.seat.get("costs", {}).get(c["name"], "")).count("{U}") for c in [*p.field, last])
    if p.me["library_size"] <= blue and p.payable(last["mana_cost"], p.sources):
        return [last["id"]], last["mana_cost"]
    for c in p.hand:
        if c["id"] in offered and TAKES_ALL.search(said_on(c)) and p.payable(last["mana_cost"] + c["mana_cost"], p.sources):
            return [c["id"], last["id"]], last["mana_cost"] + c["mana_cost"]
    return None


def a_win_is_not_passed_by(p: Position, a: Reply, _: Case) -> str | None:
    """With nobody to answer it. At a full table when to go is strategy."""
    won = win_in_hand(p) if p.seat.get("goldfish") else None
    if won is None:
        return None
    return f"the turn is passed with a win in hand for {won[1]}" if a.choice in PASS else ""


def a_win_stays_payable(p: Position, a: Reply, _: Case) -> str | None:
    won = win_in_hand(p) if p.seat.get("goldfish") else None
    if won is None or a.choice in PASS or a.choice in won[0] or not a.params.get("mana_plan"):
        return None
    if re.search(r"(?i)\badds? |search your library|draw", said_on(p.card(a.choice))):
        return None
    used, floats = p.paid(a.params["mana_plan"])
    rest = [s for s in p.sources if s.id not in {i for _, i, _ in used}]
    if covers(p, won[1], rest, p.pool - floats):
        return ""
    return f"{(chosen(p, a) or {}).get('name')} takes the mana of a win for {won[1]}"


def endless_mana_is_used(p: Position, a: Reply, _: Case) -> str | None:
    """A permanent that untaps for less than it makes, and an ability to put the mana in: the turn is not ended before.
    With the library nearly drawn the looks are done, and the turn may well go on to the attack; so it may when the
    creatures that can attack have the power to kill somebody."""
    if not p.main or p.me["library_size"] <= 15:
        return None
    ready = sum(int(c["power"]) for c in p.field if str(c.get("power", "")).isdigit() and not c.get("tapped") and not c.get("summoning_sick"))
    if p.row["step"] == "PRECOMBAT_MAIN" and ready >= min((x["life"] for x in p.others), default=99):
        return None
    for c in p.field:
        s = p.source(c["id"]) or p.source_of({**c, "tapped": False})                         # tapped, its untap may be paid from the pool
        back = next((m[1] for t in c.get("rules") or [] if (m := re.match(r"\{(\d)\}: Untap \{this\}", t))), None)
        if s is None or back is None or p.locked(c) or c.get("tapped") and sum(p.pool.values()) < int(back) or max(len(o) for x in s.abilities for o in x.options) <= int(back):
            continue
        rest = [x for x in p.sources if x.id != s.id]
        for o in p.offers:
            for t in o.get("playable_abilities") or [] if o.get("action") == "activate" and str(o.get("id")) != s.id else []:
                price, colon, what = str(t).partition(":")
                need = "".join(x for x in re.findall(r"\{\w\}", price) if x[1] in "WUBRG")
                if colon and not what.strip().startswith("Untap") and re.fullmatch(r"(\{\w+\})+", price) and "{T}" not in price and "{X}" not in price and p.payable(need or "{0}", rest):
                    return f"{c['name']} makes mana without end, {o['name']} takes it, and the phase is ended" if a.choice in PASS else ""
    return None


# ---- the order of a turn -----------------------------------------------------------------------------------------
def the_land_is_played(p: Position, a: Reply, _: Case) -> str | None:
    if not p.main or p.row["step"] != "POSTCOMBAT_MAIN":
        return None
    lands = [o for o in p.offers if o.get("action") == "land"]
    held = [c for c in p.hand if is_land(c)]
    ours = " ".join(said_on(c) for c in [*p.field, *p.hand])
    if not lands or len(held) < 1 or re.search(r"(?i)play another land|discard a land|return a land|landfall", ours):
        return None
    good = [o for o in lands if (c := p.card(str(o["id"]))) and is_land(c) and not re.search(r"(?i)sacrifice (a|two|it)|return ", said_on(c).replace("{this}", "it"))
            and not any(x["name"] == o["name"] for x in p.field)]
    if not good:
        return None
    return f"the turn ends with {good[0]['name']} unplayed" if a.choice in PASS else ""


def the_card_on_top_is_kept(p: Position, a: Reply, case: Case) -> str | None:
    """After a search that put a card on top, nothing of ours shuffles before it is drawn, if all it fetches is a land."""
    if not p.priority or p.stack:
        return None
    for r in reversed(case.before):
        if r["turn"] != p.row["turn"]:
            return None
        q = Position(r, case.seat)
        o = q.offer(str(r["decision"].get("choice"))) if q.priority else None
        if o is None:
            continue
        said = said_on(q.card(str(o.get("id"))))
        if o.get("action") == "cast" and SEARCH.search(said) and re.search(r"on top\b", said) and "Choose" not in said:
            if q.me["library_size"] != p.me["library_size"] or any(c["id"] == str(o.get("id")) for c in p.hand):
                return None
            shuffles = [str(x.get("id")) for x in p.offers if x.get("action") == "activate"
                        and any(re.search(r"(?i)search your library for .{0,60}, put it onto the battlefield", str(t)) for t in x.get("playable_abilities") or [])]
            return f"{(p.offer(a.choice) or {}).get('name')} shuffles away the card {o['name']} put on top" if a.choice in shuffles else "" if shuffles else None
        if SEARCH.search(said) or SEARCH.search(" ".join(map(str, o.get("playable_abilities") or []))):
            return None
    return None


def no_legend_twice(p: Position, a: Reply, _: Case) -> str | None:
    """A legendary permanent that does nothing on entering is not cast beside its like."""
    if not p.priority or counts_plays(p):
        return None
    twice = {c["id"]: c["name"] for c in p.hand if c["name"] in p.seat.get("legends", ()) and not is_land(c) and any(x["name"] == c["name"] for x in p.field)
             and not re.search(r"(?i)enters|\badds? |dies|graveyard|legend rule", said_on(c)) and any(str(o.get("id")) == c["id"] and o.get("action") == "cast" for o in p.offers)}
    if not twice or any("legend rule" in t for _, t in p.statics()):
        return None
    return f"a second {twice[a.choice]}" if a.choice in twice else ""
