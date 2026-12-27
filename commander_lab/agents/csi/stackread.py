"""What the public stack says about our own spells: which opposing object is aimed at them, and whether an answer of ours already
covers it. An executor waits, goes on or gives its plan up by it; whether and how to answer is csi/interact/'s.
"""

from __future__ import annotations

import re
from typing import Any

# opposing permanents whose abilities on the stack do interfere with a plan (a trigger or ability from any other
# permanent, Mystic Remora, Rhystic Study, The Queen of Dale ..., only taxes or draws: the plan waits for it)
DISRUPTIVE_ABILITIES = frozenset({"Ranger-Captain of Eos", "Spellskite", "Orcish Bowmasters"})


def names_target(item: dict, name: str) -> bool:
    """A stack item's targets include an object called `name` (a permanent's target name carries a suffix:
    'Kinnan, Bonder Prodigy (2/2) (Kinnan2's)'; a spell's is its plain name)."""
    for tg in item.get("targets") or []:
        n = str(tg.get("name") or "")
        if n == name or n.startswith(name + " ("):
            return True
    return False


def id_of(i: int, stack: list[dict], offered: Any = (), aside: Any = ()) -> str:
    """The id of the spell ``stack[i]``, "" where it cannot be told. The engine names what a spell is aimed at by id, and the choices of a target
    prompt, but not the spells on the stack: with two of one name the ids are theirs in the order they were cast, as the engine numbers what
    comes onto the stack. With fewer known than there are such spells: the one that nothing else can be, since no spell is aimed at itself
    or was cast before its target. ``aside``: the ids of what is not on the stack (a graveyard's card of that name)."""
    name = str(stack[i].get("name"))
    same = [k for k, it in enumerate(stack) if not it.get("ability_text") and str(it.get("name")) == name]
    aims = [{str(t["id"]) for t in it.get("targets") or [] if isinstance(t, dict) and t.get("id")} for it in stack]
    ids = {str(t["id"]) for it in stack for t in it.get("targets") or [] if isinstance(t, dict) and t.get("id") and str(t.get("name")) == name}
    ids |= {str(c["id"]) for c in offered or () if c.get("id") and str(c.get("name")) == name and c.get("target_type") != "permanent"}
    ids -= set(aside)
    if i not in same:
        return ""
    if len(ids) == len(same):
        return sorted(ids, key=lambda x: (int(re.sub(r"\D", "", x) or 0), x))[same.index(i)]
    fits = [x for x in sorted(ids) if [k for k in same if not any(x in a for a in aims[:k + 1])] == [i]]
    return fits[0] if len(fits) == 1 else ""


def spell_ids(ctx: Any) -> dict[str, int]:
    """id -> place in the stack, for the spells whose id can be told at this prompt."""
    v, stack = ctx.view, list(ctx.view.stack or [])
    aside = {str(p.id) for pl in [v.me, *v.opponents] for p in pl.battlefield} | {str(getattr(h, "id", "")) for h in v.hand} | \
        {str(g.get("id")) for pl in [v.me, *v.opponents] for g in pl.graveyard or [] if isinstance(g, dict)}
    out = {id_of(i, stack, ctx.choices, aside): i for i in range(len(stack))}
    out.pop("", None)
    return out


def place_of(item: dict, stack: list[dict]) -> int:
    """Where this item lies, the topmost of equal ones; -1: nowhere."""
    return next((i for i in reversed(range(len(stack))) if stack[i] is item), next((i for i in reversed(range(len(stack))) if stack[i] == item), -1))


def answered(i: int, stack: list[dict], mine: set[int]) -> bool:
    """An answer of ours above the opposing item ``stack[i]`` is aimed at it and stands. Two opposing objects of one name take
    two: the stack does not say which of them a target is, only how many are aimed at. ``mine``: the indices of our items."""
    name = str(stack[i].get("name"))
    same = [k for k, it in enumerate(stack) if k not in mine and not it.get("ability_text") and str(it.get("name")) == name]
    hit = {str(tg.get("id") or name) for j in mine if j > i and names_target(stack[j], name) and stands(j, stack, mine)
           for tg in stack[j].get("targets") or [] if str(tg.get("name") or "").startswith(name)}
    return bool(hit) and len(hit) >= len(same)


def handled(i: int, stack: list[dict]) -> bool:
    """Someone's answer, ours or another player's, is aimed at ``stack[i]`` and stands against all its caster has above it."""
    who = stack[i].get("controller") or stack[i].get("owner")
    return answered(i, stack, {j for j, it in enumerate(stack) if (it.get("controller") or it.get("owner")) != who})


def stands(j: int, stack: list[dict], mine: set[int]) -> bool:
    """No opposing item above our ``stack[j]`` is aimed at it, or each that is has a standing answer of its own."""
    name = str(stack[j].get("name"))
    return all(answered(k, stack, mine) for k in range(j + 1, len(stack)) if k not in mine and names_target(stack[k], name))


def still_comes(name: str, stack: list[dict], me: str) -> bool:
    """A spell of ours called ``name``, or its trigger, is on the stack and nothing aimed at it stands: it is going to resolve.
    What is aimed at the permanent ('Thassa's Oracle (1/3)') does not stop the trigger it left on the stack."""
    mine = {i for i, it in enumerate(stack) if (it.get("controller") or it.get("owner")) in (None, me)}
    return any(str(stack[i].get("name")) == name and all(
        answered(k, stack, mine) for k in range(i + 1, len(stack)) if k not in mine
        and any(str(tg.get("name") or "") == name for tg in stack[k].get("targets") or [])) for i in mine)


def open_threats(stack: list[dict], me: str) -> list[dict]:
    """The opposing spells aimed at a spell of ours on the stack that nothing of ours answers yet, top last. A spell without a
    target of ours (an opponent's counter for another opponent, a Mindbreak Trap whose target was changed away) is none."""
    mine = {i for i, it in enumerate(stack) if (it.get("controller") or it.get("owner")) in (None, me)}
    ours = {str(stack[i].get("name")) for i in mine if not stack[i].get("ability_text")}
    return [it for i, it in enumerate(stack) if i not in mine and not it.get("ability_text")
            and any(names_target(it, n) for n in ours) and not answered(i, stack, mine)]


def aimed_elsewhere(it: dict, stack: list[dict], me: str) -> bool:
    """An opposing counterspell whose target is nothing of ours: it resolves, whatever we do (an engine lists the target of every
    counterspell; one without any has lost it)."""
    from .cardfacts import stops_spells
    ours = {str(o.get("name")) for o in stack if (o.get("controller") or o.get("owner")) in (None, me)}
    return not it.get("ability_text") and stops_spells(str(it.get("name"))) and not any(names_target(it, n) for n in ours)


def harmless_trigger(it: dict, opp_permanents: frozenset[str], players: frozenset[str] = frozenset()) -> bool:
    """An opponent's triggered or activated ability that cannot stop our line: a tax or draw trigger (Rhystic Study,
    Mystic Remora, Esper Sentinel ...). Abilities carry ability_text or source_card in the live engine (pod round 3:
    every Rhystic Study trigger did, and still dropped the plan); a nameless trigger is recognised by its source on
    an opponent's battlefield. Not harmless: a known disruptive source, or an ability that targets anything but a
    player (Spellskite's redirect, a counter of an ability, a bounce of our permanent)."""
    name = str(it.get("source_card") or it.get("name"))
    is_ability = it.get("ability_text") is not None or it.get("source_card") is not None or name in opp_permanents
    if not is_ability or name in DISRUPTIVE_ABILITIES:
        return False
    for tg in it.get("targets") or []:
        n = str(tg.get("name") or "")
        # its controller's own permanent (Emiel's counter on Sisay's token; tr-r05 g06-4db9 rows 163, 235)
        if not (n.endswith("(you)") or n in players or n.endswith(f"({it.get('owner')}'s)")):
            return False
    return True


def past_its_trigger(it: dict, stack: list[dict], me: str) -> bool:
    """An opponent's ability aimed at a permanent of ours whose own trigger waits on the stack and at nothing else: what becomes of the
    permanent does not stop the trigger (tr-r24 ia-seen-03 s2 row 234: Selvala's trigger named Thassa's Oracle, the plan was given up, and
    the Oracle resolved with Demonic Consultation in hand)."""
    names = [str(t.get("name") or "") for t in it.get("targets") or [] if isinstance(t, dict)]
    waiting = [str(o.get("name")) for o in stack if o.get("ability_text") and (o.get("controller") or o.get("owner")) in (None, me)]
    return it.get("ability_text") is not None and bool(names) and all(any(n.startswith(w + " (") for w in waiting) for n in names)


def win_spell_defence(stack: list[dict], me: str, issued: set[str], opp_permanents: frozenset[str] = frozenset(),
                      players: frozenset[str] = frozenset()):
    """turnplan._defence for a win step cast outside a turn plan (the Kinnan loop executor's Finale of Devastation, tr-r01
    g01-997c row 854: An Offer You Can't Refuse on it with Pact of Negation and Sink into Stupor offered, and the
    pilot passed). `issued`: the names of our spells cast this turn as a win step; stack top last."""
    ours = [it for it in stack if (it.get("controller") or it.get("owner")) in (None, me)]
    theirs = [it for it in stack if not any(it is o for o in ours)]
    threats = [it for it in theirs if not harmless_trigger(it, opp_permanents, players)]
    if not threats:
        return None
    return defence_of(issued, stack, ours, threats)


def defence_of(issued: set[str], stack: list[dict], ours: list[dict], threats: list[dict]):
    mine = {id(it) for it in ours}
    pos = [i for i, it in enumerate(stack) if id(it) in mine and not it.get("ability_text")
           and str(it.get("name")) in issued]
    if not pos:
        return None
    guarded = [str(it.get("name")) for i, it in enumerate(stack) if i >= min(pos) and id(it) in mine
               and not it.get("ability_text")]
    idx = {id(it): i for i, it in enumerate(stack)}
    own = {i for i, it in enumerate(stack) if id(it) in mine}
    open_ = []
    for it in threats:
        if not any(names_target(it, n) for n in guarded):
            return None
        if id(it) not in idx or not answered(idx[id(it)], stack, own):
            open_.append(it)
    if not open_:
        return "covered", threats[-1], ""
    t = max(open_, key=lambda it: idx.get(id(it), -1))   # the topmost resolves first
    return "open", t, next(n for n in guarded if names_target(t, n))
