"""The interactive scorecard: for every deck how fast it tries to win, whether it guards its own tries, and what it did about the others'.

    from round_stats.py: one Watch per seat, fed each decision row as it is read, then Game(...).result() once a game.

It judges with what the whole table's logs show after the game (every seat's own rows, the engine's own casts and counters), so an answer
is called missed by what the winner then really did. It does not say that the pilot could have known.

An attempt (one a seat and round) is a round the seat won in; or one in which its pilot said it wins this turn; or one in which an opponent
stopped a line the win audit had found, or a spell that completed a line. It is finished, stopped (by whom, with what) or broken off by the
seat itself. A line assembled with no such words, or for a later turn, is no attempt; when it could have won, it is a certain missed win.

An answer "would have stopped it" when the engine offered it at that row (so it was legal and payable) and
  a counter         could hit a card of the line (combo catalogue), or a tutor that then found one; not a mana rock, unless it completed the line
  a Silence effect  came before a card of the line that the winner still cast
  a graveyard card  (Endurance) would have refilled the library under Thassa's Oracle's trigger; a card that says no opponent can win likewise
It is "cannot tell" when the other seat could have answered it, paid its tax, cast the card again from its graveyard, or held another
tutor; and for removal, whose effect on a line the logs do not decide. Only attempts that won count as misses."""
from __future__ import annotations

import collections
import re
import statistics

from commander_lab.agents.competitive import roles
from commander_lab.agents.csi import cardfacts, interaction

INF = float("inf")
BREACH, PACT = "Underworld Breach", "Pact of Negation"
OBJ = r"(.+?) \[([0-9a-f]+)\]"
CAST = re.compile(r"^(.+?) casts " + OBJ)
AIMED = re.compile(OBJ + r"(?: |$)")
ACTIVATE = re.compile(r"^(.+?) activates: .* from " + OBJ)
COUNTERED = re.compile(r"^(?:Ability \(.*\) of )?" + OBJ + r" (?:is|has been) countered by " + OBJ)
IMMUNE = re.compile(r"^" + OBJ + r": This spell can't be countered")
PITCHED = re.compile(r"^(.+?) moves " + OBJ + r" from hand to the exile zone \(source: " + OBJ)
GUARD = re.compile(r"opponents can't cast (?:noncreature )?spells|opponents can cast spells only|spells you control can't be countered|"
                   r"cost \{\d\} more to cast except|if no mana was spent to cast it, counter")
NO_WIN = re.compile(r"opponents can't win the game this turn")
REFILL = re.compile(r"puts? (?:all )?the cards (?:from|in) (?:their|that player's) graveyard on the bottom of (?:their|that player's) library")
SOFT = re.compile(r"unless (?:its|that spell's) controller pays")
COUNTER_CARDS = tuple(dict.fromkeys([*cardfacts.COUNTERS, *cardfacts.COUNTER_BODIES, *roles.COUNTERS, *sorted(cardfacts.ABILITY_COUNTERS)]))

# what became of the opponents' attempts a seat saw
STATUS = ("stopped it", "missed", "used, beaten", "did not stop it", "cannot tell", "held, not payable", "nothing held")
REPLY = ("no answer possible (split second)", "used", "payable, not used", "held, not payable", "nothing held", "cannot tell")
# what a seat had against an attempt it did nothing about, the nearest to an answer first
LACK = ("payable", "payable, cannot tell", "shut out by a shield", "tapped out in its own turn", "tapped out since", "free only at a price it could not pay", "too few mana sources",
        "no moment for it", "removal only (not judged)", "a card that does not fit", "no such card")
SHUT = re.compile(r"opponents can't cast (?:noncreature )?spells|opponents can cast spells only")
FREE = re.compile(r"rather than pay|without paying|evoke")
GUARDED = ("in play", "cast", "held up", "payable, not cast", "held, not payable", "nothing held")


def timeline(messages) -> list[tuple]:
    """(seq, kind, ...) of the engine's own words: ("cast", player, card, id, ids aimed at), ("activate", player, card, id),
    ("countered", card, id, by card, by id), ("immune", card, id), ("pitched", player, card, for what)."""
    out = []
    for seq, m in messages:
        if x := CAST.match(m):
            aim = m[x.end():].partition(" targeting ")[2]
            out.append((seq, "cast", x[1], x[2], x[3], tuple(y[2] for y in AIMED.finditer(aim))))
        elif x := COUNTERED.match(m):
            out.append((seq, "countered", x[1], x[2], x[3], x[4]))
        elif x := IMMUNE.match(m):
            out.append((seq, "immune", x[1], x[2]))
        elif x := ACTIVATE.match(m):
            out.append((seq, "activate", x[1], x[2], x[3]))
        elif x := PITCHED.match(m):
            out.append((seq, "pitched", x[1], x[2], x[4]))
    return out


def line_cards(cat: dict | None) -> tuple[frozenset, frozenset]:
    """(cards of an engine or a finisher, tutors) of a deck's combo catalogue; lands are left out."""
    pieces, tutors = set(), set()
    for r in (cat or {}).get("rules", ()):
        for q in r["req"]:
            for a in q if isinstance(q, list) else [q]:
                k, _, v = a.partition(":")
                if k in ("bf", "untapped", "ready", "refresh", "hand", "gy", "lib", "inplay_or_castable", "abil") and "land" not in cat["cards"].get(v, {}).get("types", ()):
                    (tutors if r["kind"] == "tutor" else pieces).add(v)
    tutors |= {n for n in (cat or {}).get("cards", ()) if n in roles.TUTORS}
    return frozenset(pieces - tutors), frozenset(tutors)


class Watch:
    """The part of one seat's rows the scorecard needs."""
    def __init__(self, me: str, seat: int, pact_payable=lambda row: True, untapped=lambda row, cards: set(), hollow=lambda row, cards: ()):
        """`untapped`: those of the cards that the seat could cast for mana if all its permanents were untapped;
        `hollow`: those of the offered cards that could not in fact be cast, or would be countered for being free."""
        self.me, self.seat, self.pact_payable, self.untapped, self.hollow, self.rows, self.completed = me, seat, pact_payable, untapped, hollow, [], []

    def see(self, row: dict, i: int) -> None:
        obs = row.get("observation") or {}
        stack, boards = obs.get("stack") or [], obs.get("board") or []
        mine = next((b for b in boards if b.get("is_you")), {})
        hand = {x if isinstance(x, str) else x.get("name") for x in (mine.get("hand") or obs.get("your_hand") or [])}
        select = row.get("decision_type") == "GAME_SELECT"
        choices = (row.get("legal") or {}).get("choices") or [] if select else []
        picked = None
        if not row.get("is_pass"):
            chosen = str((row.get("decision") or {}).get("choice"))
            picked = next((c.get("name") for c in choices if str(c.get("id")) == chosen and c.get("action") in ("cast", "activate")), None)
        r = dict(i=i, seq=row.get("game_seq", i), turn=row.get("turn"), active=row.get("active_player"), select=select, stack=stack, hand=hand,
                 board={b.get("name"): frozenset(p["name"] for p in b.get("battlefield") or []) for b in boards},
                 casts={c.get("name") for c in choices if c.get("action") == "cast"},
                 acts={c.get("name") for c in choices if c.get("action") == "activate"}, picked=picked)
        if r["casts"]:
            r["casts"] -= set(self.hollow(row, r["casts"])) - {picked}
        if stack:
            r["zones"] = {b.get("name"): (b.get("library_size"), len(b.get("graveyard") or [])) for b in boards}
            r["open"] = {b.get("name"): bool(any((b.get("mana_pool") or {}).values()) or any(
                not p.get("tapped") and "add {" in " ".join(map(str, p.get("rules") or ["add {"])).lower() for p in b.get("battlefield") or []))
                for b in boards}
            r["pact"] = PACT not in r["casts"] or self.pact_payable(row)
        r["up"] = frozenset(p.get("id") or p.get("name") for p in mine.get("battlefield") or [] if not p.get("tapped"))
        if select and hand - r["casts"]:
            r["tapped"] = self.untapped(row, hand - r["casts"])
        self.rows.append(r)
        for x in stack:
            if x.get("owner") == self.me and not x.get("ability_text"):
                others = {str(y.get("source_card") or y.get("name")) for y in stack if y is not x and y.get("owner") == self.me}
                if interaction.completes_combo(str(x.get("name")), r["board"].get(self.me, frozenset()) | others):
                    self.completed.append((row.get("turn"), i, str(x.get("name"))))


class Game:
    """One interactive game. `watches`: name -> Watch; `cats`: name -> combo catalogue; `can_stop`: round_stats.can_stop (counter against a
    spell); `found`: (seq, player, card, tutor) of the library searches; `said`: name -> round -> kept_promises' (first row, last row, words);
    `stopped`: name -> round -> {by, stopper, card, row}; `stops`: name -> what win_audit.Stops found."""
    def __init__(self, watches, decks, cats, catalogue, can_stop, events, found, winner, won_round, said, stopped, stops):
        self.w, self.decks, self.catalogue, self._can_stop, self.events = watches, decks, catalogue, can_stop, events
        self.found, self.winner, self.won_round, self.said, self.stopped, self.stops = found, winner, won_round, said, stopped, stops
        self.lines = {n: line_cards(cats.get(n)) for n in watches}
        self._text = {}
        self.attempts = sorted((a for n in watches for a in self.attempts_of(n)), key=lambda a: a["start"])

    def text(self, card: str) -> str:
        if card not in self._text:
            rules = (self.catalogue.get(card) or {}).get("rules") or []
            self._text[card] = re.sub(r"<[^>]+>", "", " ".join(map(str, rules))).replace("\u2019", "'").lower()
        return self._text[card]

    def hushes(self, card: str) -> bool:
        return cardfacts.hushes((self.catalogue.get(card) or {}).get("rules")) or card in ("Silence", "Orim's Chant")

    def hits(self, answer: str, item: dict) -> bool:
        """Whether the counter can be aimed at this stack object."""
        if answer not in COUNTER_CARDS or answer in roles.REDIRECTS:
            return False
        if item.get("ability_text"):
            return answer in cardfacts.ABILITY_COUNTERS
        return cardfacts.can_counter(answer, str(item.get("name")), self.catalogue) or self._can_stop(answer, item, self.catalogue)

    def hush_spell(self, card: str) -> bool:
        """A Silence effect that is cast; Ranger-Captain of Eos is a creature whose sacrifice is the effect."""
        return self.hushes(card) and "Creature" not in ((self.catalogue.get(card) or {}).get("types") or ())

    def is_use(self, e: tuple, name: str) -> bool:
        """Whether this event is `name` using an answer."""
        if e[1] not in ("cast", "activate") or e[2] != name:
            return False
        if e[1] == "activate":
            return self.hushes(e[3]) and not self.hush_spell(e[3])
        return self.is_answer(e[3])

    def is_answer(self, card: str) -> bool:
        return bool(card) and (card in COUNTER_CARDS or card in roles.REDIRECTS or self.hush_spell(card) or bool(
            NO_WIN.search(self.text(card)) or REFILL.search(self.text(card))))

    # ---- attempts
    def attempts_of(self, name: str) -> list[dict]:
        w, first, why = self.w[name], {}, {}
        for t, (a, _b, _w) in self.said.get(name, {}).items():
            first[t] = a
        for t, hit in self.stopped.get(name, {}).items():
            why[t] = hit
            first.setdefault(t, hit["row"])
        for t, i, card in w.completed:
            e = next((e for e in self.stops.get(name, ()) if e["round"] == t and e["card"] == card and e["kind"] == "spell"), None)
            if e and t not in first:
                first[t], why[t] = i, dict(by=e["by"], stopper=e["stopper"], card=card, row=e["i"])
        if name == self.winner and w.rows:
            first.setdefault(self.won_round, None)
        out = []
        pieces, tutors = self.lines[name]
        for t, i in sorted(first.items()):
            rows = [r for r in w.rows if r["turn"] == t]
            if not rows:
                continue
            active = (rows[-1] if i is None else next((r for r in rows if r["i"] >= i), rows[-1]))["active"]
            rows = [r for r in rows if r["active"] == active]
            begun = next((r["seq"] for r in rows if i is not None and r["i"] >= i), INF)
            begun = min([begun] + [e[0] for e in self.events if e[1] in ("cast", "activate") and e[2] == name and e[3] in pieces | tutors
                                   and rows[0]["seq"] <= e[0] <= rows[-1]["seq"]])
            if begun == INF:
                begun = rows[0]["seq"]
            at = next((r["i"] for r in rows if r["seq"] >= begun), rows[-1]["i"])
            done = name == self.winner and t == self.won_round
            over = max(r["seq"] for x in self.w.values() for r in x.rows if r["turn"] == t and r["active"] == active)
            a = dict(name=name, deck=self.decks[name], seat=w.seat, round=t, active=active, start=begun, end=INF if done else over,
                     turn_start=rows[0]["seq"], row=at + 1, outcome="finished" if done else "stopped" if t in why else "broken off")
            if a["outcome"] == "stopped":
                a.update(by=self.decks.get(why[t]["by"], why[t]["by"]), by_name=why[t]["by"], stopper=why[t]["stopper"], stopped_card=why[t]["card"],
                         **self.reply(name, why[t]))
            a["guard"], a["guard_cards"] = self.guard(a)
            out.append(a)
        return out

    def setups_of(self, name: str) -> list[dict]:
        """A piece or tutor of its lines that an opponent countered in a round without an attempt: the preparation for a later turn was
        stopped. Mana rocks are left out."""
        pieces, tutors = self.lines[name]
        tried = {a["round"] for a in self.attempts if a["name"] == name}
        done = {(e[2], e[4]) for e in self.events if e[1] == "countered"}       # a counter that was itself countered stopped nothing
        return [dict(deck=self.decks[name], seat=self.w[name].seat, round=e["round"], row=e["i"] + 1, card=e["card"], stopper=e["stopper"],
                     by=self.decks.get(e["by"], e["by"])) for e in self.stops.get(name, ())
                if e["kind"] == "spell" and e["card"] in (pieces | tutors) - set(roles.FAST_MANA) and e["round"] not in tried
                and (e["card"], e["stopper"]) in done]

    def reply(self, name: str, hit: dict) -> dict:
        """What the seat held against the stop itself, while that was on the stack."""
        if "split second" in self.text(hit["stopper"]):
            return dict(reply=REPLY[0], reply_cards=[], reply_row=None)
        held, row, cards, seen = set(), None, [], False
        for r in self.w[name].rows:
            if r["i"] < hit["row"]:
                continue
            item = next((x for x in r["stack"] if x.get("owner") == hit["by"] and x.get("name") == hit["stopper"]), None)
            if item is None:
                break
            seen = seen or r["select"]
            fits = lambda c: self.hits(c, item) or c in cardfacts.COPIES or c in roles.REDIRECTS and len(item.get("targets") or []) == 1
            held |= {c for c in r["hand"] if fits(c)}
            if r["picked"] and fits(r["picked"]):
                return dict(reply="used", reply_cards=[r["picked"]], reply_row=r["i"] + 1)
            offered = sorted(c for c in r["casts"] if fits(c))
            if offered and row is None:
                row, cards = r["i"] + 1, offered
        if row is not None:
            return dict(reply="payable, not used", reply_cards=cards, reply_row=row)
        return dict(reply="held, not payable" if held and seen else "nothing held" if seen else "cannot tell", reply_cards=sorted(held), reply_row=None)

    def guard(self, a: dict) -> tuple[str, list[str]]:
        """What protected the attempt: a permanent, a spell cast first, or a counter payable while its first spell was on the stack (not one drawn on the way)."""
        me = a["name"]
        rows = [r for r in self.w[me].rows if a["turn_start"] <= r["seq"] <= a["end"] and r["turn"] == a["round"]]
        go = next((r for r in rows if r["seq"] >= a["start"]), rows[-1])
        shield = lambda c: self.hushes(c) or c in cardfacts.SHIELDS | cardfacts.PROTECT_SPELLS or bool(GUARD.search(self.text(c)))
        # a counter that takes no instant (Strix Serenade) guards nothing against a counterspell
        parries = lambda c: c in roles.REDIRECTS or self.hits(c, dict(name="Swan Song"))
        if on := sorted(c for c in go["board"].get(me, ()) if shield(c) and not self.hushes(c)):
            return "in play", on
        cast = [e[3] for e in self.events if e[1] == "cast" and e[2] == me and a["turn_start"] <= e[0] <= a["end"]]
        if on := sorted({c for c in cast if shield(c) or c in COUNTER_CARDS or c in roles.REDIRECTS}):
            return "cast", on
        ours = next((r for r in rows if r["seq"] >= a["start"] and r["select"] and any(
            x.get("owner") == me and not x.get("ability_text") for x in r["stack"])), dict(casts=()))
        if up := sorted(filter(parries, ours["casts"])):
            return "held up", up
        if idle := sorted({c for r in rows for c in r["casts"] if shield(c)}):
            return "payable, not cast", idle
        held = sorted({c for c in go["hand"] if shield(c) or parries(c)})
        return ("held, not payable" if held else "nothing held"), held

    # ---- the others' attempts
    def back(self, a: dict, seq, answer: str) -> str | None:
        """What the attempting seat could have done about `answer` at that moment."""
        if "split second" in self.text(answer):
            return None
        rows = [r for r in self.w[a["name"]].rows if r["seq"] <= seq and r["turn"] == a["round"]]
        if not rows:
            return None
        asked = next((r for r in reversed(rows) if r["stack"] and r["select"]), None)
        hand = rows[-1]["hand"]
        could = {c for c in (asked["casts"] & hand if asked else hand) if self.hits(c, dict(name=answer))}
        if "Instant" in ((self.catalogue.get(answer) or {}).get("types") or ()):
            could |= hand & cardfacts.COPIES
        return f"{a['deck']} could answer it with {', '.join(sorted(could))}" if could else None

    def would_stop(self, a: dict, r: dict, card: str) -> tuple[str, str] | None:
        """("yes", what) or ("cannot tell", why) for an offered card at row `r` of another seat during attempt `a`, which won."""
        who, (pieces, tutors) = a["name"], self.lines[a["name"]]
        board = r["board"].get(who, frozenset())
        text, doubt = self.text(card), None
        if self.hushes(card):
            later = [e[3] for e in self.events if e[1] == "cast" and e[2] == who and r["seq"] < e[0] <= a["end"]]
            still = [c for c in later if c in pieces and not (
                "noncreature" in text and "Creature" in ((self.catalogue.get(c) or {}).get("types") or ()))]
            if still:
                why = self.back(a, r["seq"], card) if card in r["casts"] else None
                return ("cannot tell", why) if why else ("yes", f"before {still[0]}")
            return ("cannot tell", f"only {later[0]} was still to come") if later else None
        trigger = next((x for x in r["stack"] if x.get("owner") == who and "win the game" in str(x.get("ability_text") or "").lower()), None)
        if trigger and NO_WIN.search(text):
            return "yes", f"at the trigger of {trigger.get('source_card') or trigger.get('name')}"
        if REFILL.search(text):
            lib, grave = r.get("zones", {}).get(who, (None, 0))
            blue = sum(str((self.catalogue.get(n) or {}).get("mana_cost") or "").count("{U}") for n in board)
            if trigger and lib is not None and lib <= blue < lib + grave:
                why = self.back(a, r["seq"], card)
                return ("cannot tell", why) if why else ("yes", f"{grave} cards under a library of {lib}, devotion {blue}")
            return ("cannot tell", f"{BREACH} is in play") if BREACH in board and grave else None
        for item in r["stack"]:
            if item.get("owner") != who or not self.hits(card, item):
                continue
            name = str(item.get("source_card") or item.get("name"))
            if card == PACT and not r.get("pact", True):
                doubt = doubt or ("cannot tell", "its own Pact could not have been paid")
                continue
            if item.get("ability_text"):
                if item is trigger:
                    return "yes", f"the trigger of {name}"
                if name in pieces:
                    doubt = doubt or ("cannot tell", f"an ability of {name}")
                continue
            counters = "counter target" in text
            if counters and ("spells you control can't be countered" in " ".join(self.text(n) for n in board)
                             or any(e[1] == "immune" and e[2] == name and a["turn_start"] <= e[0] <= a["end"] for e in self.events)):
                continue
            completes = interaction.completes_combo(name, board)
            if completes or name in pieces and name not in roles.FAST_MANA:
                what = name
            elif name in tutors:
                got = next((c for s, p, c, t in self.found if p == who and t == name and s > r["seq"]), None)
                if got not in pieces:
                    continue
                if more := sorted((self.hand_at(who, r["seq"]) & tutors) - {name}):
                    doubt = doubt or ("cannot tell", f"{a['deck']} held {', '.join(more)} as well")
                    continue
                what = f"{name}, which found {got}"
            else:
                continue
            why = ("its tax could be paid" if SOFT.search(text) and r.get("open", {}).get(who) else
                   f"{BREACH} can cast it again" if BREACH in board and counters and "exile it instead" not in text else self.back(a, r["seq"], card))
            if not why:
                return "yes", what
            doubt = doubt or ("cannot tell", why)
        if doubt is None and card in roles.REMOVAL and board & (pieces - set(roles.FAST_MANA)):
            doubt = "cannot tell", "removal: what it does to the line is not judged"
        return doubt

    def hand_at(self, name: str, seq) -> set:
        r = next((r for r in reversed(self.w[name].rows) if r["seq"] <= seq), None)
        return r["hand"] if r else set()

    def beaten(self, cast: tuple) -> bool:
        return any(e[1] == "countered" and e[3] == cast[4] and e[0] > cast[0] for e in self.events)

    def met(self, a: dict, name: str) -> dict | None:
        """What seat `name` did about attempt `a`; None when it got no decision while the attempt ran."""
        rows = [r for r in self.w[name].rows if r["select"] and a["start"] <= r["seq"] <= a["end"] and r["turn"] == a["round"]]
        if not rows:
            return None
        used = [e for e in self.events if a["start"] <= e[0] <= a["end"] and self.is_use(e, name)]
        e = dict(name=name, deck=self.decks[name], seat=self.w[name].seat, against=a["deck"], round=a["round"], outcome=a["outcome"], row=None,
                 answer=None, why="", used=[u[3] for u in used])
        if a["outcome"] != "finished":
            by = {s["by"] for s in self.stops.get(a["name"], ()) if s["round"] == a["round"]} if a["outcome"] == "stopped" else set()
            e["status"] = "stopped it" if name == a.get("by_name") or name in by and used else (
                "another seat stopped it" if a["outcome"] == "stopped" else "ended by itself")
            return e
        firm, doubt, good = [], None, False
        for r in rows:
            for card in sorted({c for c in r["casts"] if not self.hushes(c) or self.hush_spell(c)} | {c for c in r["acts"] if self.hushes(c)}):
                got = self.would_stop(a, r, card)
                if got is None:
                    continue
                if r["picked"] == card:
                    good = good or got[0] == "yes" or "could answer it" in got[1]
                    firm = [f for f in firm if f[1] != card]                  # it was kept for this moment
                elif got[0] == "yes":
                    firm.append((r["i"] + 1, card, got[1]))
                elif doubt is None:
                    doubt = (r["i"] + 1, card, got[1])
        wrong = next((u for u in used if not self.beaten(u)), None)
        lost = next((u for u in used if self.beaten(u)), None)
        if firm:
            e.update(status="missed", row=firm[0][0], answer=firm[0][1], why=firm[0][2], rows=len({f[0] for f in firm}))
        elif used:
            u = lost if good and lost else wrong or lost
            at = next((r["i"] + 1 for r in rows if r["picked"] == u[3]), None)
            e.update(status="used, beaten" if u is lost else "did not stop it", row=at, answer=u[3], why=self.aim(u))
        elif doubt:
            e.update(status="cannot tell", row=doubt[0], answer=doubt[1], why=doubt[2])
        else:
            pieces = self.lines[a["name"]][0]
            fits = sorted({c for r in rows for c in r["hand"] if self.hush_spell(c) or any(
                x.get("owner") == a["name"] and str(x.get("source_card") or x.get("name")) in pieces and self.hits(c, x) for x in r["stack"])})
            offered = {c for r in rows for c in r["casts"]}
            held = [c for c in fits if c not in offered]
            e.update(status="held, not payable" if held else "nothing held", answer=", ".join(held) or None)
        return e

    def lack(self, a: dict, name: str) -> tuple[str, list[str]]:
        """What seat `name` had against attempt `a`, whether the attempt needed stopping or not: (LACK, the cards). The nearest card counts.
        A hand is judged at the rows in which the seat was asked during the attempt."""
        best: dict[int, set] = {}
        rows = [r for r in self.w[name].rows if r["select"] and a["start"] <= r["seq"] <= a["end"] and r["turn"] == a["round"]]
        pieces, tutors = self.lines[a["name"]]
        shown = any(x.get("owner") == a["name"] and str(x.get("source_card") or x.get("name")) in pieces | tutors for r in rows for x in r["stack"])
        for r in rows:
            shut = r["active"] == a["name"] and any(SHUT.search(self.text(c)) and not self.hushes(c) for c in r["board"].get(a["name"], ())) or any(
                self.is_use(e, a["name"]) and self.hushes(e[3]) and a["turn_start"] <= e[0] < r["seq"] and not self.beaten(e) for e in self.events)
            board = {c for c in r["board"].get(name, ()) if self.hushes(c) and not self.hush_spell(c)}
            for card in {c for c in r["hand"] if self.is_answer(c) or c in roles.REMOVAL} | board:
                got = self.would_stop(a, r, card)
                if got is None:
                    k = "a card that does not fit" if shown else "no moment for it"
                    k = "removal only (not judged)" if card in roles.REMOVAL and not self.is_answer(card) else k
                elif got[1].startswith("removal"):
                    k = "removal only (not judged)"
                elif card in (r["acts"] if card in board else r["casts"]):
                    k = "payable" if got[0] == "yes" else "payable, cannot tell"
                elif shut:
                    k = "shut out by a shield"
                elif card in r.get("tapped", ()):
                    own = next((x for x in reversed(self.w[name].rows) if x["active"] == name and x["seq"] < r["seq"]), r)
                    k = "tapped out since" if any(own["up"] - x["up"] for x in self.w[name].rows if own["seq"] < x["seq"] <= r["seq"]) else "tapped out in its own turn"
                elif FREE.search(self.text(card)):
                    k = "free only at a price it could not pay"
                else:
                    k = "too few mana sources"
                best.setdefault(LACK.index(k), set()).add(card)
        return (LACK[min(best)], sorted(best[min(best)])) if best else (LACK[-1], [])

    def aim(self, u: tuple) -> str:
        names = {e[4]: e[3] for e in self.events if e[1] == "cast"}
        by = next((e[4] for e in self.events if e[1] == "countered" and e[3] == u[4] and e[0] > u[0]), None)
        at = ", ".join(names.get(i, "a permanent") for i in (u[5] if u[1] == "cast" else ()))
        return (f"at {at}" if at else "no target") + (f"; countered by {by}" if by else "")

    def spent(self, name: str, a: dict) -> list[dict]:
        """Answers this seat gave away before attempt `a` won, on something that was no attempt, that would have fitted a card of the win."""
        cards = [e[3] for e in self.events if e[1] == "cast" and e[2] == a["name"] and a["start"] <= e[0] <= a["end"]]
        pieces = [c for c in cards if c in self.lines[a["name"]][0] and c not in roles.FAST_MANA]
        out = []
        for e in self.events:
            if e[0] >= a["start"] or not (self.is_use(e, name) or e[1] == "pitched" and e[2] == name and self.is_answer(e[3])):
                continue
            if any(b["start"] <= e[0] <= b["end"] for b in self.attempts):
                continue
            hit = next((c for c in pieces if self.hushes(e[3]) or self.hits(e[3], dict(name=c))), None)
            if hit is None:
                continue
            row = next((r for r in reversed(self.w[name].rows) if r["seq"] <= e[0]), None)
            out.append(dict(deck=self.decks[name], seat=self.w[name].seat, answer=e[3], round=row["turn"] if row else None,
                            row=row["i"] + 1 if row else None, on=self.aim(e) if e[1] != "pitched" else f"given up for {e[4]}",
                            later=f"{a['deck']}'s {hit}, round {a['round']}"))
        return out

    def result(self) -> dict:
        met, spent = [], []
        for a in self.attempts:
            for n in self.w:
                e = None if n == a["name"] else self.met(a, n)
                if e is None:
                    continue
                if e["status"] not in ("stopped it", "missed", "used, beaten", "did not stop it"):
                    e["lack"], e["lack_cards"] = self.lack(a, n)
                met.append(e)
                if e["status"] in ("nothing held", "held, not payable"):
                    spent += self.spent(n, a)
        drop = ("start", "end", "turn_start", "name", "by_name", "active")
        return dict(attempts=[{k: v for k, v in a.items() if k not in drop} for a in self.attempts],
                    met=[{k: v for k, v in e.items() if k != "name"} for e in met], spent=spent,
                    setups=[x for n in self.w for x in self.setups_of(n)])


# ---------------------------------------------------------------- one deck over a round

def of_deck(deck: str, ia: list[dict], gf: list[dict]) -> dict:
    """The scorecard of one deck. `ia`, `gf`: its analysed games of each mode."""
    scored = [g for g in ia if g.get("score")]
    tries = [[a for a in g["score"]["attempts"] if a["deck"] == deck] for g in scored]
    mine = [a for t in tries for a in t]
    met = [e for g in scored for e in g["score"]["met"] if e["deck"] == deck]
    stat = lambda xs: dict(n=len(xs), mean=round(sum(xs) / len(xs), 2), median=statistics.median(xs)) if xs else dict(n=0, mean=None, median=None)
    count = lambda key, order, rows: {k: n for k in order if (n := sum(r.get(key) == k for r in rows))}
    ends = collections.Counter(a["outcome"] for a in mine)
    halted = [a for a in mine if a["outcome"] == "stopped"]
    acts = collections.Counter(e["status"] for e in met)
    used = acts["stopped it"] + acts["used, beaten"]
    return dict(
        seats=len(tries), goldfish_win=stat([g["round"] for g in gf if g["finished"] and g["winner"] == deck]), goldfish_games=len(gf),
        first_attempt=stat([min(a["round"] for a in t) for t in tries if t]), win=stat([a["round"] for a in mine if a["outcome"] == "finished"]),
        attempts=len(mine), finished=ends["finished"], stopped=ends["stopped"], broken_off=ends["broken off"],
        stopped_by=dict(collections.Counter(f"{a['stopper']} ({a['by']})" for a in halted)), reply=count("reply", REPLY, halted),
        setups_stopped=sum(x["deck"] == deck for g in scored for x in g["score"].get("setups", ())),
        guard=count("guard", GUARDED, mine), met=len(met), against_wins=sum(e["outcome"] == "finished" for e in met),
        answers_that_would_stop=used + acts["missed"], used=used, missed=acts["missed"],
        status=count("status", (*STATUS, "another seat stopped it", "ended by itself"), met),
        lack=count("lack", LACK, met), lack_wins=count("lack", LACK, [e for e in met if e["outcome"] == "finished"]),
        spent_earlier=sum(s["deck"] == deck for g in scored for s in g["score"]["spent"]),
        undone=sum(u["deck"] == deck for g in ia for u in g["undone"]),
        own_pact=sum(PACT in str(e["cause"]) and e["cls"] == "own" and e["deck"] == deck for g in ia for e in g.get("losses") or []),
        certain_missed_wins=sum(m["deck"] == deck and m["certain"] and not any(
            a["deck"] == deck and a["round"] == m["round"] for a in (g.get("score") or dict(attempts=()))["attempts"]) for g in ia for m in g["missed"]))


def markdown(cards: dict, games: list[dict]) -> list[str]:
    """The tables of the scorecard and the rows to go to."""
    decks = list(cards)
    words = lambda d: ", ".join(f"{k} {n}" for k, n in d.items()) or "-"
    when = lambda s, of: f"{s['mean']} ({s['n']} of {of})" if s["n"] else f"- (0 of {of})"
    out = ["## Scorecard: interactive games by deck", "", "Counts, not rates: a deck has few seats in a round. Goldfish games appear only in the first line.",
           "", "| | " + " | ".join(decks) + " |", "|---|" + "---|" * len(decks)]
    for label, f in (
            ("**Speed**: goldfish winning round, mean (wins of games)", lambda c: when(c["goldfish_win"], c["goldfish_games"])),
            ("first win attempt, mean round (seats that made one)", lambda c: when(c["first_attempt"], c["seats"])),
            ("win, mean round (seats that won)", lambda c: when(c["win"], c["seats"])),
            ("**Protection**: own attempts", lambda c: c["attempts"]),
            ("finished / stopped / broken off by itself", lambda c: f"{c['finished']} / {c['stopped']} / {c['broken_off']}"),
            ("stopped by", lambda c: words(c["stopped_by"])),
            ("set-ups for a later turn that were countered (no attempts)", lambda c: c["setups_stopped"]),
            ("its own answer to the stop", lambda c: words(c["reply"])),
            ("protection at the attempt", lambda c: words(c["guard"])),
            ("**Disruption**: opponents' attempts met (that won)", lambda c: f"{c['met']} ({c['against_wins']})"),
            ("held an answer that would stop it: used / missed", lambda c: f"{c['answers_that_would_stop']}: {c['used']} / {c['missed']}"),
            ("what it did about them", lambda c: words(c["status"])),
            ("where it did nothing: what it had (all / against wins)", lambda c: ", ".join(
                f"{k} {n} / {c['lack_wins'].get(k, 0)}" for k, n in c["lack"].items()) or "-"),
            ("answers spent earlier, a win came later (candidates)", lambda c: c["spent_earlier"]),
            ("**Own faults**: undone casts", lambda c: c["undone"]),
            ("lost to its own Pact", lambda c: c["own_pact"]),
            ("certain missed wins, in rounds without an attempt", lambda c: c["certain_missed_wins"])):
        out.append(f"| {label} | " + " | ".join(str(f(cards[d])) for d in decks) + " |")
    out += ["", "Rows below are lines of `decisions/seatN.jsonl`, counted from 1.", ""]

    def table(title, head, rows):
        out.extend([f"### {title} ({len(rows)})", ""] + (["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *(
            "| " + " | ".join(str("-" if x in (None, "") else x).replace("|", "/") for x in r) + " |" for r in rows)] if rows else ["None."]) + [""])
    scored = [(g["cell"] + (f" #{g['k'] + 1}" if g.get("k") else ""), g["score"]) for g in games if g.get("score")]
    head = ("game", "deck", "row", "round", "answer", "at what", "against")
    pick = lambda *status: [(c, e["deck"], f"s{e['seat']}:{e['row'] or '-'}", e["round"], e["answer"], e["why"], e["against"])
                            for c, s in scored for e in s["met"] if e["status"] in status]
    table("Missed: a legal, payable answer that would have stopped the winner", head, pick("missed"))
    table("Used, but it did not stop the win", head, pick("did not stop it", "used, beaten"))
    table("Cannot tell", head, pick("cannot tell"))
    table("Held, not payable at the win", head, pick("held, not payable"))
    table("Nothing done about an attempt: what the seat had", ("game", "deck", "seat", "round", "had", "cards", "against", "how the attempt ended"),
          [(c, e["deck"], f"s{e['seat']}", e["round"], e["lack"], ", ".join(e["lack_cards"]), e["against"], e["status"] if e["outcome"] != "finished" else "won")
           for c, s in scored for e in s["met"] if e.get("lack")])
    table("Own attempts that did not win", ("game", "deck", "row", "round", "end", "own answer to the stop", "protection"),
          [(c, a["deck"], f"s{a['seat']}:{a['row']}", a["round"], a["outcome"] + (f": {a['stopper']} ({a['by']}) on {a['stopped_card']}" if a["outcome"] == "stopped" else ""),
            (a.get("reply") or "") + (f": {', '.join(a['reply_cards'])}" if a.get("reply_cards") else ""),
            a["guard"] + (f": {', '.join(a['guard_cards'])}" if a["guard_cards"] else "")) for c, s in scored for a in s["attempts"] if a["outcome"] != "finished"])
    table("Set-ups for a later turn that were countered", ("game", "deck", "row", "round", "card", "by"),
          [(c, x["deck"], f"s{x['seat']}:{x['row']}", x["round"], x["card"], f"{x['stopper']} ({x['by']})") for c, s in scored for x in s.get("setups", ())])
    table("Answers spent earlier while a win came later: candidates for a reviewer's judgement, not faults",
          ("game", "deck", "row", "round", "answer", "on", "later wanted for"),
          [(c, x["deck"], f"s{x['seat']}:{x['row']}", x["round"], x["answer"], x["on"], x["later"]) for c, s in scored for x in s["spent"]])
    return out
