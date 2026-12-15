"""Opponent recognition: how opposing public cards should change OUR choices (brief section 9).

Owner: Agent F (with threat.py). Card advisers grade their own card when an opponent controls it (``threat``
hook, returning a Threat with ``restricts``); threat.py fills the vocabulary for cards without one. This module
turns those restrictions into advice on our priority choices. Every advice names the restricting card and its
controller in ``features`` and uses the ``card`` band; nothing here acts on unseen cards.

Vocabulary handled (see docs/staple/opponent-recognition.md):

* ``search`` / ``tutor_reveal``  avoid tutors and fetches unless the tutored card wins this turn;
* ``extra_draw``                 avoid draws outside our draw step (wheels worst); Notion Thief steals them;
* ``commander``                  value removal that can free the commander;
* ``cast`` / ``noncreature``     tax: penalise low-value spells we cannot pay for; prefer spare mana;
* ``second_spell``               do not stack a second spell into a punisher;
* ``artifact_mana``              our artifact mana is worth less;
* ``counter_our_spells``         Grand Abolisher style: instants held for their turn are dead, use them now;
* ``graveyard``                  our escape / recursion lines are risky;
* ``etb``, ``lifegain``, ``activated``: value of cards that rely on them is reduced.
``attack`` restricts declarations, which are not priority choices: it is graded in the threat only.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ..framework import Advice, Threat
from ..threat import answer_worthy  # noqa: F401  (re-exported for control.py / interaction.py)

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState

ADVISER = "opponent_restriction"
TAX = {"Rhystic Study": 1, "Mystic Remora": 4, "Esper Sentinel": 1, "Grand Arbiter Augustin IV": 1,
       "Thalia, Guardian of Thraben": 1, "Sphere of Resistance": 1}
NONCREATURE_ONLY = {"Mystic Remora", "Esper Sentinel", "Thalia, Guardian of Thraben"}
ARTIFACT_STIFLERS = {"Collector Ouphe", "Null Rod", "Stony Silence"}
_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "x": 3}
_DRAW = re.compile(r"\bdraws? (a|an|one|two|three|four|five|six|seven|x|\d+) cards?\b")


# ---- classifying our choice ------------------------------------------------------------------------------------------

def classify(s: "StapleState", choice: dict[str, Any]) -> dict[str, Any]:
    name = str(choice.get("name") or "")
    e = s.ctx.catalogue.get(name) or {}
    rules = " ".join(str(r) for r in (e.get("rules") or [])).lower()
    if not rules:
        for h in s.view.hand:
            if h.name == name:
                rules = " ".join(h.rules).lower()
    for a in choice.get("playable_abilities") or []:
        rules += " " + str(a).lower()
    types = set(e.get("types") or [])
    action = choice.get("action")
    is_cast = action in ("cast", "commander")
    land = "Land" in types
    draws = 0
    for m in _DRAW.finditer(rules):
        w = m.group(1)
        draws += int(w) if w.isdigit() else _NUM.get(w, 1)
    wheel = "each player" in rules and "draw" in rules or "discards their hand, then draws" in rules
    mana_text = "add {" in rules or "add one mana" in rules
    return {
        "name": name, "action": action, "cast": is_cast, "activate": action == "activate", "land": land,
        "types": types, "rules": rules,
        "commander": action == "commander",
        "search": "search your library" in rules,
        "fetch": land and "search your library" in rules or ("sacrifice" in rules and "search your library" in rules
                                                            and "basic land" in rules),
        "draws": draws, "wheel": wheel,
        "noncreature": is_cast and not land and "Creature" not in types,
        "artifact_mana": "Artifact" in types and mana_text,
        "etb": "enters" in rules and ("when" in rules or "whenever" in rules),
        "lifegain": "gain" in rules and "life" in rules,
        "graveyard": any(k in rules for k in ("escape", "flashback", "from your graveyard", "from a graveyard")),
        "instant": "Instant" in types or "flash" in rules,
        "removal": bool(re.search(r"(destroy|exile|return|bounce|sacrifice)\b.*\btarget\b|\btarget\b.*\b(to its owner's hand)",
                                  rules)),
        "mv": s.mv_of(name) if name else 0,
        "mana": mana_text,
    }


def _winning(s: "StapleState", name: str) -> bool:
    return bool(s.line_ready())


def _adv(threat: Threat, choice: dict[str, Any], score: float, why: str, restriction: str, **kw: Any) -> Advice:
    cid = str(choice.get("id", choice.get("index")))
    feats = {"restricted_by": threat.card, "controller": threat.controller, "restriction": restriction,
             "threat_level": threat.level}
    feats.update(kw)
    return Advice(action={"choice": cid}, score=float(score), explanation=f"{threat.card} ({threat.controller}): {why}",
                  card=threat.card, adviser=ADVISER, band="card", features=feats,
                  timing="hold" if score < 0 else None, avoid=[why] if score < 0 else [])


def _spells_this_turn(s: "StapleState") -> int:
    obs = s.ctx.req.observation or {}
    for k in ("my_spells_cast_this_turn", "spells_cast_this_turn"):
        if isinstance(obs.get(k), (int, float)):
            return int(obs[k])
    return sum(1 for it in (s.view.stack or []) if (it.get("controller") or it.get("owner")) == s.me)


def _commander_waiting(s: "StapleState") -> bool:
    on_bf = {p.name for p in s.view.me.battlefield}
    return any(c not in on_bf for c in s.view.me.commanders)


def _threat_types(s: "StapleState", name: str) -> set[str]:
    return set((s.ctx.catalogue.get(name) or {}).get("types") or [])


def _can_hit(rules: str, types: set[str]) -> bool:
    if "nonland permanent" in rules or "target permanent" in rules:
        return True
    return any(t.lower() in rules for t in types if t in ("Creature", "Artifact", "Enchantment", "Planeswalker"))


# ---- the advice ----------------------------------------------------------------------------------------------------

def restriction_advice(s: "StapleState", choice: dict[str, Any], threats: list[Threat]) -> list[Advice]:
    """Advice on one of our priority choices given the opposing restrictions in play."""
    if choice.get("action") not in ("cast", "commander", "activate") or not threats:
        return []
    k = classify(s, choice)
    if k["land"] and k["cast"]:
        return []
    out: list[Advice] = []
    winning = _winning(s, k["name"])
    done: set[tuple[str, str, int]] = set()
    for t in threats:
        for r in t.restricts:
            fn = _HANDLERS.get(r)
            key = (t.card, t.controller, id(fn))
            if fn is None or key in done:
                continue
            done.add(key)
            a = fn(s, choice, k, t, winning)
            if a is not None:
                out.append(a)
    return out


def _search(s, c, k, t, winning):
    if not k["search"]:
        return None
    if winning:
        return _adv(t, c, -1.0, "tutor allowed: it completes a ready win (still gives them the card)", "search")
    land_fetch = k["fetch"]
    base = -2.0 if land_fetch else -7.0
    if "tutor_reveal" in t.restricts and not land_fetch:
        base -= 1.5
    return _adv(t, c, base, "they control the search and may take the card; avoid tutoring now", "search",
                tutor=not land_fetch)


def _extra_draw(s, c, k, t, winning):
    if not (k["draws"] or k["wheel"]):
        return None
    n = 7 if k["wheel"] else k["draws"]
    pen = min(10.0, 2.0 + 1.2 * n)
    if t.card == "Notion Thief":
        pen = min(10.0, pen * 1.5 + 2)
    if winning:
        pen = min(pen, 2.0)
    return _adv(t, c, -pen, f"{n} extra card(s) outside the draw step feed {t.card}", "extra_draw", cards=n)


def _tax(s, c, k, t, winning):
    if not k["cast"] or k["commander"]:
        return None
    if t.card in NONCREATURE_ONLY and not k["noncreature"]:
        return None
    tax = TAX.get(t.card, 1)
    spare = s.mana_total - k["mv"]
    if spare >= tax:
        return _adv(t, c, 0.5, f"pay the {{{tax}}} tax from spare mana ({spare} spare)", "cast", tax=tax, spare=spare)
    if winning:
        return None
    low = k["mv"] <= 2 and not k["mana"] and not s.line_live(k["name"])
    pen = -3.0 if low else -1.0
    return _adv(t, c, pen, f"cannot pay the {{{tax}}} tax; "
                + ("a low-value spell just feeds them" if low else "casting it gives them value"),
                "cast", tax=tax, spare=spare)


def _second_spell(s, c, k, t, winning):
    if not k["cast"] or _spells_this_turn(s) < 1:
        return None
    if t.card == "Deafening Silence" and not k["noncreature"]:
        return None
    return _adv(t, c, -1.0 if winning else -2.5, "a second spell this turn triggers its punishment", "second_spell")


def _artifact_mana(s, c, k, t, winning):
    if k["artifact_mana"] and k["cast"]:
        return _adv(t, c, -5.0, "artifact mana is blanked while it stays", "artifact_mana")
    return None


def _counter_our_spells(s, c, k, t, winning):
    if k["instant"] and k["cast"] and s.my_turn and s.stack_empty and s.main_phase:
        return _adv(t, c, 1.5, "it stops our spells on their turn: use instants on ours", "counter_our_spells")
    return None


def _graveyard(s, c, k, t, winning):
    if k["graveyard"] or k["name"] == "Underworld Breach":
        return _adv(t, c, -1.0 if winning else -4.0, "graveyard hate in play: recursion/escape lines are risky",
                    "graveyard")
    return None


def _etb(s, c, k, t, winning):
    if k["cast"] and k["etb"] and "Creature" in k["types"]:
        return _adv(t, c, -4.0, "its enter trigger is off: value mostly lost", "etb")
    return None


def _lifegain(s, c, k, t, winning):
    if k["lifegain"] and k["cast"]:
        return _adv(t, c, -3.0, "life gain is prevented", "lifegain")
    return None


def _activated(s, c, k, t, winning):
    if not k["cast"] or "{t}:" not in k["rules"] or k["mana"]:
        return None
    if "Artifact" in k["types"] and t.card in ARTIFACT_STIFLERS or "Creature" in k["types"] and t.card == "Cursed Totem":
        return _adv(t, c, -4.0, "its abilities would be switched off", "activated")
    return None


def _commander(s, c, k, t, winning):
    """Drannith Magistrate: the engine will not offer the cast, so value the removal that frees the commander."""
    if k["removal"] and _commander_waiting(s) and t.level in ("useful", "imminent", "remove_now") \
            and _can_hit(k["rules"], _threat_types(s, t.card)):
        return _adv(t, c, 3.0, "answering it lets our commander be cast again", "commander")
    return None


_HANDLERS = {"search": _search, "tutor_reveal": lambda *a: None, "extra_draw": _extra_draw, "cast": _tax,
             "noncreature": _tax, "second_spell": _second_spell, "artifact_mana": _artifact_mana,
             "counter_our_spells": _counter_our_spells, "graveyard": _graveyard, "etb": _etb,
             "lifegain": _lifegain, "activated": _activated, "commander": _commander}
