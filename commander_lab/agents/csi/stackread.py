"""What the public stack says about our own spells: which opposing object is aimed at them, and whether an answer of ours already
covers it. An executor waits, goes on or gives its plan up by it; whether and how to answer is csi/interact/'s.
"""

from __future__ import annotations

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
    open_ = []
    for it in threats:
        if not any(names_target(it, n) for n in guarded):
            return None
        i = idx.get(id(it), -1)
        if not any(j > i and id(stack[j]) in mine and names_target(stack[j], str(it.get("name")))
                   for j in range(len(stack))):
            open_.append(it)
    if not open_:
        return "covered", threats[-1], ""
    t = max(open_, key=lambda it: idx.get(id(it), -1))   # the topmost resolves first
    return "open", t, next(n for n in guarded if names_target(t, n))
