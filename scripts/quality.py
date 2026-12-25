"""Decision quality of every seat of a round, one line an item; METHOD.md, section 2.

Called by round_stats.py, which feeds each decision row once: `Seat` keeps the few things of a row the metrics need, `items` turns one game
into items, `tally` counts them by mode and deck, `markdown` prints one table a mode. The definitions are in METRICS below.
"""
from __future__ import annotations

import collections
import json
import re
import statistics

import kept_promises
import scorecard
import self_losses
from commander_lab.agents.competitive import roles

_DECODE = json.JSONDecoder().raw_decode


def cut(raw: bytes) -> bytes:
    """A row of a decision log without its last key, the copy of the next prompt, which no check reads (about half of the row)."""
    k = raw.rfind(b',"next_observation":{')
    return raw[:k] + b"}" if k > 0 else raw


def part(plan: str, key: str):
    """One key of the pilot's plan note, read without parsing the rest of it."""
    k = plan.find(f'"{key}":')
    if k < 0:
        return None
    try:
        return _DECODE(plan, k + len(key) + 3)[0]
    except ValueError:                                     # a note cut short
        return None


class Seat:
    """The rows of one seat, reduced to what the metrics read."""
    def __init__(self, me: str, seat: int):
        self.me, self.seat, self.rows = me, seat, []

    def see(self, row: dict, i: int) -> None:
        obs, legal, d = row.get("observation") or {}, row.get("legal") or {}, row.get("decision") or {}
        mine = next((b for b in obs.get("board") or [] if b.get("is_you")), {})
        choices = legal.get("choices") or []
        picked = next((c for c in choices if str(c.get("id", c.get("index"))) == str(d.get("choice"))), None) if not row.get("is_pass") else None
        plan = row.get("plan") or ""
        plan = plan if isinstance(plan, str) else json.dumps(plan, separators=(",", ":"))
        name = lambda x: x if isinstance(x, str) else x.get("name")                     # noqa: E731
        strategy = part(plan, "strategy") or {}
        r = dict(i=i, seq=row.get("game_seq", i), turn=row.get("turn"), step=row.get("step"), active=row.get("active_player"),
                 kind=row.get("decision_type"), message=(row.get("message") or "")[:160], passed=bool(row.get("is_pass")), choice=d.get("choice"),
                 amount=d.get("amount"), mana_plan=d.get("mana_plan"), accepted=row.get("accepted"), invalid=len(row.get("invalid_attempts") or []),
                 source=row.get("source"), why=(row.get("rationale") or "")[:500], life=mine.get("life"), library=mine.get("library_size"),
                 hand=[name(x) for x in mine.get("hand") or obs.get("your_hand") or []], pool=dict(mine.get("mana_pool") or {}),
                 land_drops=obs.get("land_drops_used"),
                 stack=[(x.get("owner"), str(x.get("source_card") or x.get("name")), bool(x.get("ability_text")), [str(t.get("name")) for t in x.get("targets") or []])
                        for x in obs.get("stack") or []],
                 picked=picked and {k: picked.get(k) for k in ("id", "index", "name", "action", "controller", "description", "playable_abilities", "mana_cost") if picked.get(k) is not None},
                 offered=[(c.get("action"), c.get("name"), c.get("id")) for c in choices] if row.get("decision_type") == "GAME_SELECT" else
                         [(c.get("controller"), c.get("name") or c.get("description"), c.get("id")) for c in choices[:40]],
                 untapped=[p.get("name") for p in mine.get("battlefield") or [] if not p.get("tapped") and not p.get("summoning_sick")
                           and "add {" in " ".join(map(str, p.get("rules") or ["add {"])).lower()],
                 board=[(p.get("id"), p.get("name")) for p in mine.get("battlefield") or []],
                 found=part(plan, "win_found"), rolled_back=part(plan, "rolled_back"), turn_plan=part(plan, "turn_plan"), committed=part(plan, "committed_win"),
                 strategy=(strategy.get("name"), strategy.get("reason")), clock=[(c.get("seat"), c.get("turns")) for c in part(plan, "clock") or []])
        self.rows.append(r)


# ---------------------------------------------------------------- the metrics

SURE, MAYBE = "confirmed", "suspected"
SEARCH_SAYS = re.compile(r"\[csi\] verified win \(")                      # the search's own words, for a win played without a recorded plan
MODEL_FAULT = re.compile(r"payment or engine refused|not offered|does not offer|no longer pay|no longer carries|did not arrive|library is empty", re.I)
ON_ODDS = re.compile(r"ad_nauseam|\d+%|risk", re.I)                    # a win this turn that rests on the cards still to be drawn
PLAYED = ("cast", "activate", "land")
TOPPED = re.compile(r"^(\S+) puts a card from library to the top of their library \(source: " + scorecard.OBJ + r"\)")
SHUFFLED = re.compile(r"^(\S+)'s library is shuffled \(source: " + scorecard.OBJ + r"\)")
UNCOUNTERED = re.compile(r"^" + scorecard.OBJ + r" could not be countered by " + scorecard.OBJ)
X_ZERO = re.compile(r"^(\S+) announces a value of 0 for \{X\} \(source: " + scorecard.OBJ + r"\)")
HAND_SIZE = re.compile(r"^(\S+) discards down to (\d+) hand cards")
GONE = re.compile(r"^\S+ (?:moves|puts) " + scorecard.OBJ + r" from battlefield .*\(source: " + scorecard.OBJ + r"\)")
LIFE = self_losses.LIFE
MEANT = re.compile(r"\b(?:to bounce|to destroy|to exile|remove|answer|counter|removal .+? on) (.+?)(?: \((?:public|value)| now\b| with )")
BOOKKEEPING = re.compile(r"\[staple\] value of the specialists[^;]*; ")      # a note on which module speaks, no reason
COST = re.compile(r"\bblue cards?\b|to sacrifice|to exile|to discard|from your hand", re.I)


class Game:
    """One game, read once for all metrics; `run` gives the items."""
    def __init__(self, facts: dict):
        self.f, self.g, self.seats, self.decks = facts, facts["game"], facts["seats"], facts["decks"]
        self.events, self.messages = self.g.events, facts["messages"]
        self.out: list[dict] = []
        self.user: dict[str, str] = {}                                   # object -> who last cast or activated it
        for e in self.events:
            if e[1] in ("cast", "activate"):
                self.user[e[4]] = e[2]
        self.spells = {e[4] for e in self.events if e[1] == "cast"}
        self.of = collections.Counter()                                  # (deck, metric) -> its denominator

    def add(self, name, metric, turn, rows, sure, result, note, card=None, **more):
        s = self.seats[name]
        self.out.append(dict(cell=self.f["cell"], k=self.f["k"], seat=s.seat, deck=self.decks[name], mode=self.f["mode"], metric=metric, turn=turn,
                             rows=sorted({r for r in rows if r}), sure=sure, result=result, card=card, note=note, **more))

    def count(self, name, metric, n=1):
        self.of[(self.decks[name], metric)] += n

    def row_at(self, name, seq):
        """The seat's last row at or before a place in the game."""
        return next((r for r in reversed(self.seats[name].rows) if r["seq"] <= seq), None)

    def kinds(self, card) -> set:
        return set((self.g.catalogue.get(card) or {}).get("types") or ())

    def attempts(self, name):
        return [a for a in self.g.attempts if a["name"] == name]

    def run(self) -> tuple[list[dict], dict]:
        for name, s in self.seats.items():
            if not s.rows:
                continue
            known = self.known(name)
            available = self.available(name)
            self.moments(name, available, known)
            self.attempted(name, known)
            self.missed(name, available, known)
            if self.f["mode"] == "ia":
                self.protection(name)
                self.recovery(name)
            self.actions(name)
            self.resources(name)
        self.disruption()
        self.losses()
        self.finish()
        return self.out, {f"{d}|{m}": n for (d, m), n in self.of.items()}

    # ---- the three moments: available, recognised, attempted
    def own_turn(self, name, turn):
        return len({r["turn"] for r in self.seats[name].rows if r["active"] == name and r["turn"] <= turn})

    def available(self, name) -> dict[int, tuple]:
        """round -> (sure, row, what the audit read) of the rounds in which the independent audit finds a win, or in which the seat won."""
        out = {}
        seat = next((s for s in self.f["audited"]["seats"] if s["seat"] == self.seats[name].seat), dict(records=()))
        for rec in seat["records"]:
            if rec["win"]:
                line = rec["first_win"].get("line") or ()
                sure = SURE if rec["certain"] and not rec["weak"] else MAYBE
                out[rec["round"]] = (sure, rec["first_win"]["i"] + 1, line if isinstance(line, str) else " > ".join(map(str, line)))
        if name == self.f["winner"]:
            t = self.f["won_round"]
            a = next((a for a in self.attempts(name) if a["round"] == t), None)
            if out.get(t, (MAYBE,))[0] == MAYBE:
                out[t] = (SURE, a["row"] if a else None, "it won")
        return out

    def known(self, name) -> dict[int, tuple]:
        """round -> (sure, first row, last row, words): the pilot's own records say that it wins this turn. Sure when its search or a committed plan
        says so; not when only its words do, or when that win rests on odds."""
        out: dict[int, tuple] = {}
        for r in self.seats[name].rows:
            plan, line = r["turn_plan"] or {}, r["committed"] or {}
            why = None
            if r["strategy"][0] == "win" and "verified win this turn" in str(r["strategy"][1]):
                why = r["strategy"][1]
            elif plan.get("kind") == "victory":
                why = str(plan.get("objective"))
            elif line and line.get("why") is not None and not re.match(r"a set-up|a look", str(line["why"])) and not str(line.get("event") or "").startswith("committed set-up"):
                why = "committed win: " + str(line.get("why"))[:80]
            elif SEARCH_SAYS.search(r["why"]):
                why = r["why"][:200]
            sure = MAYBE if why is None or ON_ODDS.search(why) else SURE
            if why is None:
                if not kept_promises.promised(r["why"]):
                    continue
                why = r["why"][:120]
            t, was = r["turn"], out.get(r["turn"])
            if was is None or was[0] == MAYBE and sure == SURE:
                out[t] = (sure, r["i"] + 1, r["i"] + 1, why)
            else:
                out[t] = (*was[:2], r["i"] + 1, was[3])
        return out

    def begun(self, a) -> bool:
        """Whether the seat did anything of the line it spoke of: a card of its lines, or a step of the plan it had recorded."""
        pieces, tutors = self.g.lines[a["name"]]
        steps = " ".join(str(x) for r in self.rows_of(a) for p in (r["turn_plan"], r["committed"]) if p for x in (p.get("steps") if isinstance(
            p.get("steps"), list) else p.get("route")) or ())
        return any(e[1] in ("cast", "activate") and e[2] == a["name"] and a["start"] <= e[0] <= a["end"] and (e[3] in pieces | tutors or e[3] in steps)
                   for e in self.events)

    def rows_of(self, a):
        return [r for r in self.seats[a["name"]].rows if r["turn"] == a["round"] and a["turn_start"] <= r["seq"] <= a["end"]]

    def moments(self, name, available, known) -> None:
        tried = {a["round"]: (SURE if a["outcome"] != "broken off" or self.begun(a) else MAYBE, a["row"], a["outcome"]) for a in self.attempts(name)}
        for metric, found, words in (("win_available", available, lambda v: f"by the audit, if nobody answers: {v[2]}" if v[2] != "it won" else "it won"),
                                     ("win_recognised", known, lambda v: v[3]), ("win_attempted", tried, lambda v: v[2])):
            self.count(name, metric)
            sure = min((t for t, v in found.items() if v[0] == SURE), default=None)
            maybe = min((t for t, v in found.items() if v[0] == MAYBE and (sure is None or t < sure)), default=None)
            for t, mark in ((sure, SURE), (maybe, MAYBE)):
                if t is not None:
                    more = dict(rounds=sorted(t for t, v in found.items() if v[2] != "it won")) if metric == "win_available" else {}
                    self.add(name, metric, t, [found[t][1]], mark, "earliest", f"own turn {self.own_turn(name, t)}; {words(found[t])}"[:300],
                             own_turn=self.own_turn(name, t), **more)

    # ---- what became of the attempts
    def attempted(self, name, known) -> None:
        mine = self.attempts(name)
        rounds = {a["round"] for a in mine} | set(known)
        self.count(name, "win_abandoned", len(rounds))
        self.count(name, "win_misverified", len(known))
        for a in mine:
            for metric in ("win_done", "win_disrupted", "attempt_protected"):
                self.count(name, metric)
            t, row = a["round"], a["row"]
            if a["outcome"] == "finished":
                self.add(name, "win_done", t, [row], SURE, "won", "won the game")
            elif a["outcome"] == "stopped":
                sure = SURE if self.shown(a) else MAYBE
                self.add(name, "win_disrupted", t, [row], sure, "stopped", f"{a['stopper']} ({a['by']}) on {'every further spell' if a['stopper'] == a['stopped_card'] else a['stopped_card']}", a["stopper"])
            if self.f["mode"] == "ia" and a["guard"] in ("in play", "cast", "held up"):
                self.add(name, "attempt_protected", t, [row], SURE, a["guard"], ", ".join(a["guard_cards"]), a["guard_cards"][0])
            if a["outcome"] == "broken off":
                self.broken(a, known.get(t))
        for t in sorted(set(known) - {a["round"] for a in mine}):
            if known[t][0] == SURE:
                self.add(name, "win_abandoned", t, known[t][1:3], MAYBE, "recognised, not begun", known[t][3][:200])

    def shown(self, a) -> bool:
        """Whether the engine's own words show the stop."""
        for e in self.events:
            if a["turn_start"] <= e[0] <= a["end"]:
                if e[1] == "countered" and e[2] == a["stopped_card"] and e[4] == a["stopper"]:
                    return True
                if e[1] == "cast" and e[2] == a["by_name"] and e[3] == a["stopper"] and self.g.hush_spell(e[3]) and not self.g.beaten(e):
                    return True
        return any(a["turn_start"] <= q <= a["end"] and (x := GONE.match(m)) and (x[1], x[3]) == (a["stopped_card"], a["stopper"]) for q, m in self.messages)

    def against(self, a) -> str | None:
        """What an opponent did to this seat while the attempt ran."""
        ours = {e[4] for e in self.events if e[1] == "cast" and e[2] == a["name"]}
        for e in self.events:
            if a["start"] <= e[0] <= a["end"]:
                if e[1] == "countered" and e[3] in ours and self.user.get(e[5]) != a["name"]:
                    return f"{e[2]} countered by {e[4]}"
                if e[1] == "cast" and e[2] != a["name"] and (set(e[5]) & ours or self.g.hush_spell(e[3])):
                    return f"{e[3]} ({self.decks.get(e[2], e[2])})"
        return None

    def broken(self, a, known) -> None:
        name, rows = a["name"], [r for r in self.rows_of(a) if r["seq"] >= a["start"]]
        ends = [(r["i"] + 1, str(p["event"])) for r in rows for p in (r["turn_plan"], r["committed"]) if p and "abandoned" in str(p.get("event") or "")]
        steps = [str(x) for r in rows for p in (r["turn_plan"], r["committed"]) if p for x in (p.get("steps") if isinstance(p.get("steps"), list) else
                                                                                             p.get("route")) or ()]
        end = ends[0][0] if ends else None
        plans: list = []                                                     # [objective, first row, last row] of each verified plan, in order
        for r in rows:
            p = r["turn_plan"] or {}
            if p.get("kind") == "victory" and not ON_ODDS.search(str(p.get("objective"))):
                if not plans or plans[-1][0] != p.get("objective"):
                    plans.append([p.get("objective"), r["i"] + 1, r["i"] + 1])
                plans[-1][2] = r["i"] + 1
        off = next((r for r in rows if (end is None or r["i"] + 1 < end) and steps and (
            r["kind"] == "GAME_SELECT" and r["picked"] and r["picked"].get("action") in PLAYED and not any(str(r["picked"].get("name")) in x for x in steps)
            or r["kind"] == "GAME_ASK" and r["choice"] == "yes" and re.search(r"\bpay \{", r["message"], re.I))), None)
        spent = next((r["i"] + 1 for r in rows if "all steps taken" in str((r["turn_plan"] or {}).get("event"))), None)
        did = self.against(a)
        why = ends[0][1] if ends else (known[3] if known else "said so")
        at = [a["row"], end, off and off["i"] + 1]
        if did:
            self.add(name, "win_abandoned", a["round"], at, MAYBE, "after an opposing answer", f"{did}; {why}"[:300])
        elif len(plans) > 1:                                                 # verified, begun, and left for another line
            self.add(name, "win_abandoned", a["round"], [plans[0][1], plans[1][1]], SURE, "left for another line", f"{plans[0][0]}, then {plans[1][0]}"[:300])
            if ends and MODEL_FAULT.search(why):
                self.add(name, "win_misverified", a["round"], [plans[-1][1], end], SURE, "the line did not go through", f"{plans[-1][0]}; {why}"[:300])
        elif spent and known and known[0] == SURE:
            self.add(name, "win_misverified", a["round"], [a["row"], spent], SURE, "all steps taken, no win", known[3][:300])
        elif ends and MODEL_FAULT.search(why) and off is None:
            self.add(name, "win_misverified", a["round"], at, SURE, "the line did not go through", why[:300])
        else:
            sure = SURE if known and known[0] == SURE and self.begun(a) else MAYBE
            left = f"left its line at row {off['i'] + 1} ({(off['picked'] or {}).get('name') or off['message'][:60]}); " if off else ""
            self.add(name, "win_abandoned", a["round"], at, sure, "left its line" if off else "broken off", (left + why)[:300], (off or {}).get("picked") and off["picked"].get("name"))

    def missed(self, name, available, known) -> None:
        self.count(name, "win_missed", len(available))
        tried = {a["round"] for a in self.attempts(name)}
        for t, (sure, row, line) in sorted(available.items()):
            if t not in tried:
                self.add(name, "win_missed", t, [row], sure, "recognised" if t in known else "not seen", f"by the audit, if nobody answers: {line}"[:300])

    # ---- protection, recovery
    def protection(self, name) -> None:
        tried = {a["round"] for a in self.attempts(name)}
        for a in self.attempts(name):
            t, reply = a["round"], a.get("reply")
            if reply in ("used", "payable, not used"):
                self.count(name, "protection")
                what = "taken" if reply == "used" else "missed"
                self.add(name, "protection", t, [a["reply_row"]], SURE, what, f"{', '.join(a['reply_cards'])} against {a['stopper']} on {a['stopped_card']}", a["reply_cards"][0])
            elif a["guard"] == "cast":
                self.count(name, "protection")
                self.add(name, "protection", t, [a["row"]], SURE, "taken", f"cast {', '.join(a['guard_cards'])}", a["guard_cards"][0])
            elif a["guard"] == "payable, not cast":
                self.add(name, "protection", t, [a["row"]], MAYBE, "missed",
                         f"{', '.join(a['guard_cards'])} could be cast before the attempt ({a['outcome']}); whether the mana was to spare is not judged", a["guard_cards"][0])
        pieces, tutors = self.g.lines[name]
        for e in self.g.stops.get(name, ()):                                 # a piece, a tutor or the commander outside an attempt
            if e["round"] in tried or e["kind"] == "lock" or e["card"] not in pieces | tutors or e["card"] in roles.FAST_MANA:
                continue
            got = self.g.reply(name, dict(by=e["by"], stopper=e["stopper"], card=e["card"], row=e["i"]))
            if got["reply"] in ("used", "payable, not used"):
                what = "taken" if got["reply"] == "used" else "missed"
                self.add(name, "protection", e["round"], [got["reply_row"]], MAYBE, what,
                         f"{', '.join(got['reply_cards'])} against {e['stopper']} on {e['card']}, a set-up", got["reply_cards"][0])

    def recovery(self, name) -> None:
        mine = self.attempts(name)
        for a in mine:
            if a["outcome"] != "stopped":
                continue
            later = [r["turn"] for r in self.seats[name].rows if r["active"] == name and r["turn"] > a["round"]]
            if not later:
                self.add(name, "recovery", a["round"], [a["row"]], SURE, "no time", "the game ended, or the seat was out, before its next turn")
                continue
            self.count(name, "recovery")
            after = [b for b in mine if b["round"] > a["round"]]
            what = "won later" if any(b["outcome"] == "finished" for b in after) else "tried again" if after else "still open"
            turns = len({t for t in later if not after or t <= after[0]["round"]})
            self.add(name, "recovery", after[0]["round"] if after else a["round"], [a["row"], after[0]["row"] if after else None], SURE, what,
                     f"stopped in round {a['round']}; " + (f"next attempt {turns} own turn(s) later" if after else f"open after {turns} own turn(s) when the game ended"), own_turns=turns)

    # ---- every action
    def actions(self, name) -> None:
        s = self.seats[name]
        undone = [u for u in self.f["undone"] if u["deck"] == self.decks[name]]
        done = [e for e in self.events if e[1] in ("cast", "activate") and e[2] == name]
        self.count(name, "payment_failed", len(done) + len(undone))
        self.count(name, "wasted_action", len(done) + len(undone))
        for u in undone:
            self.add(name, "payment_failed", u["turn"], [u["row"] + 1], SURE, "undone", f"{u['card']}: begun and undone, the engine found no payment", u["card"])
        self.aims(name, s, done)
        self.waste(name, s, done)
        self.idle_rituals(name, s, done)

    def aims(self, name, s, done) -> None:
        ids = {e[4]: e for e in self.events if e[1] == "cast"}
        self.count(name, "wrong_target_or_mode", sum(e[1] == "cast" and bool(e[5]) for e in done))
        for e in done:                                                       # our own counter at our own spell
            own = next((ids[x] for x in (e[5] if e[1] == "cast" else ()) if x in ids and ids[x][2] == name), None)
            if own and e[3] in scorecard.COUNTER_CARDS and e[3] not in roles.REDIRECTS and "counter target" in self.g.text(e[3]):
                r = self.row_at(name, e[0])
                self.add(name, "wrong_target_or_mode", r and r["turn"], [r and r["i"] + 1], SURE, "at its own spell", f"{e[3]} at its own {own[3]}", e[3])
        for q, m in self.messages:                                           # a counter at a spell that cannot be countered
            if (x := UNCOUNTERED.match(m)) and self.user.get(x[4]) == name:
                r = self.row_at(name, next(e[0] for e in reversed(done) if e[4] == x[4]))
                self.add(name, "wrong_target_or_mode", r and r["turn"], [r and r["i"] + 1], SURE, "at an uncounterable spell", f"{x[3]} at {x[1]}", x[3])
        for k, r in enumerate(s.rows):
            if r["kind"] != "GAME_SELECT" or not r["picked"] or r["picked"].get("action") not in ("cast", "activate"):
                continue
            card, asked = r["picked"].get("name"), []
            for q in s.rows[k + 1:]:
                if q["kind"] == "GAME_SELECT":
                    break
                asked.append(q)
            aim = None if r["passed"] else next((q for q in asked if q["kind"] == "GAME_TARGET" and q["picked"] and any(x[1] == card for x in q["stack"][:1])), None)
            mode = next((q for q in asked if q["message"].startswith("Choose mode") and q["picked"]), None)
            if aim and r["picked"]["action"] == "activate":
                self.count(name, "wrong_target_or_mode")
            first = BOOKKEEPING.sub("", r["why"]).split("; [")[0]             # the reason that led
            text = str(mode["picked"].get("description")) if mode else ""
            if mode and re.search(r"\bcounter", first, re.I) and not re.search(r"\bcounter", text, re.I) and re.search(r"\bcounter", " ".join(
                    str(o[1]) for o in mode["offered"]), re.I):
                self.add(name, "wrong_target_or_mode", r["turn"], [r["i"] + 1, mode["i"] + 1], SURE, "mode against the reason", f"{card}: {first[:120]} -> {text[:60]}", card)
            elif aim and not COST.search(aim["message"]) and "our other counter" not in aim["why"]:
                got = str(aim["picked"].get("name"))
                x = MEANT.search(first)                                      # the leading reason names what the card is cast for
                offered = {str(o[1]) for o in aim["offered"]}
                if x and got != "None" and x[1] not in got and got not in x[1] and (x[1] in offered or first[x.start():].startswith("counter ")):
                    self.add(name, "wrong_target_or_mode", r["turn"], [r["i"] + 1, aim["i"] + 1], MAYBE if got in first else SURE, "target against the reason", f"{card}: cast for {x[1]}, aimed at {got}", card)

    def waste(self, name, s, done) -> None:
        worn: dict = {}                                                      # equipment id -> creature id
        for k, r in enumerate(s.rows):
            here = {x[0] for x in r["board"]}
            worn = {e: c for e, c in worn.items() if c in here and e in here}
            if r["kind"] == "GAME_SELECT" and r["picked"] and any("Equip" in str(x) for x in r["picked"].get("playable_abilities") or ()):
                aim = next((q for q in s.rows[k + 1:k + 4] if q["kind"] == "GAME_TARGET" and q["picked"]), None)
                if aim:
                    gear, creature = r["picked"].get("id"), aim["picked"].get("id")
                    if worn.get(gear) == creature:
                        self.add(name, "wasted_action", r["turn"], [r["i"] + 1], SURE, "equipped again", f"{r['picked'].get('name')} to the {aim['picked'].get('name')} that wears it",
                                 r["picked"].get("name"))
                    worn[gear] = creature
        mine = {e[4]: e for e in done if e[1] == "cast"}
        for e in self.events:                                                # cast into a permanent that counters it
            if e[1] == "countered" and e[3] in mine and re.search(r"whenever .* casts? .*counter (?:that spell|it)\b", self.g.text(e[4]), re.S):
                r = self.row_at(name, mine[e[3]][0])
                self.add(name, "wasted_action", r and r["turn"], [r and r["i"] + 1], SURE, "cast into a permanent that counters it", f"{e[2]} countered by {e[4]} in play", e[2])
        top = None                                                           # (tutor, id, cards in the library, row) of the card we put on top
        for q, m in self.messages:
            if (x := TOPPED.match(m)) and x[1] == name:
                r = next((r for r in s.rows if r["seq"] >= q), None)
                top = r and self.kinds(x[2]) & {"Instant", "Sorcery"} and (x[2], x[3], r["library"], r["i"])
            elif top and (x := SHUFFLED.match(m)) and x[1] == name and x[3] != top[1]:
                begun = max([e[0] for e in done if e[4] == x[3] and e[0] <= q] + [n for n, t in self.messages if n <= q and t.startswith(
                    f"{name} - Ability triggers: ") and f"[{x[3]}]" in t[:120]], default=None)
                r = begun and self.row_at(name, begun)
                if r and (r["i"] < top[3] or (r["library"] or 0) >= (top[2] or 0)):
                    self.add(name, "wasted_action", r["turn"], [top[3], r["i"] + 1], SURE, "card on top shuffled away", f"{top[0]} set the top, {x[2]} shuffled it before the draw", top[0])
                top = None
            elif (x := X_ZERO.match(m)) and x[1] == name and "Sorcery" in self.kinds(x[2]):
                r = self.row_at(name, q)
                self.add(name, "wasted_action", r and r["turn"], [r and r["i"] + 1], MAYBE, "X = 0", f"{x[2]} for X = 0", x[2])

    def idle_rituals(self, name, s, done) -> None:
        """A ritual after which the seat used nothing before its mana was gone."""
        for k, e in enumerate(done):
            if e[1] != "cast" or not self.kinds(e[3]) & {"Instant", "Sorcery"} or not re.search(r"\badd (?:\{|\w+ mana|an amount)", self.g.text(e[3])):
                continue
            until = done[k + 1][0] if k + 1 < len(done) else float("inf")
            at = self.row_at(name, e[0])
            had = [r for r in s.rows if e[0] <= r["seq"] <= until]
            full = next((r for r in had if sum(r["pool"].values()) >= 2), None)
            if at and full and any(r["i"] > full["i"] and not sum(r["pool"].values()) for r in had):
                self.add(name, "wasted_action", at["turn"], [at["i"] + 1], SURE, "ritual, nothing paid", f"{e[3]}: {sum(full['pool'].values())} mana in the pool, all of it gone unused", e[3])

    # ---- mana and cards left over
    def resources(self, name) -> None:
        rows = self.seats[name].rows
        turns = sorted({r["turn"] for r in rows if r["active"] == name})
        self.count(name, "resources", len(turns))
        spilt: dict = {}
        for r, n in zip(rows, rows[1:]):
            lost = sum(r["pool"].values()) - sum(n["pool"].values())
            if r["passed"] and r["kind"] == "GAME_SELECT" and 0 < lost <= 15 and (r["turn"], r["active"], r["step"]) != (n["turn"], n["active"], n["step"]):
                was = spilt.setdefault(r["turn"], [0, []])
                was[0] += lost
                was[1].append(r["i"] + 1)
        for t, (lost, at) in spilt.items():
            self.add(name, "resources", t, at, SURE, "mana lost", f"{lost} mana in the pool emptied unspent", amount=lost)
        for q, m in self.messages:
            if (x := HAND_SIZE.match(m)) and x[1] == name:
                r = self.row_at(name, q)
                self.add(name, "resources", r and r["turn"], [r and r["i"] + 1], SURE, "discarded to hand size", f"down to {x[2]}")
        for t in turns:
            if (name, t) == (self.f["winner"], self.f["won_round"]):
                continue
            last = [r for r in rows if r["turn"] == t and r["active"] == name and r["kind"] == "GAME_SELECT" and r["step"] in ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN") and not r["stack"]]
            if not last or not last[-1]["passed"] or len(last[-1]["untapped"]) < 2:
                continue
            idle = sorted({c for a, c, _ in last[-1]["offered"] if a == "cast" and "Instant" not in ((self.g.catalogue.get(c) or {}).get("types") or ()) and not self.g.is_answer(c)})
            if idle:
                self.add(name, "resources", t, [last[-1]["i"] + 1], MAYBE, "mana idle", f"{len(last[-1]['untapped'])} mana sources untapped at the end, {', '.join(idle)} castable",
                         idle[0], amount=len(last[-1]["untapped"]))

    # ---- what it did about the others
    def disruption(self) -> None:
        name = {v: k for k, v in self.decks.items()}
        seen = set()
        for e in (self.f["score"] or {}).get("met") or ():
            n, st = name[e["deck"]], e["status"]
            what = {"stopped it": "taken", "used, beaten": "used", "did not stop it": "used", "missed": "missed", "cannot tell": "missed"}.get(st)
            if what is None:
                continue
            sure = MAYBE if st == "cannot tell" else SURE
            if sure == SURE:
                self.count(n, "disruption")
            seen.add((n, e["round"]))
            a = next(a for a in self.g.attempts if a["deck"] == e["against"] and a["round"] == e["round"])
            card = e["answer"] or next(iter(e["used"]), None) or (a["stopper"] if a["by"] == e["deck"] else None)
            if e["row"] is None:
                used = next((x for x in reversed(self.events) if x[1] in ("cast", "activate") and x[2] == n and x[3] == card and a["turn_start"] <= x[0] <= a["end"]), None)
                r = used and self.row_at(n, used[0])
                e = dict(e, row=r and r["i"] + 1)
            self.add(n, "disruption", e["round"], [e["row"]], sure, what, f"{st}: {card}{' at ' + e['why'] if st == 'missed' else ' ' + e['why'] if e['why'] else ''}, against {e['against']}", card)
        for e in self.f["disruption"]:                                       # an answer passed on at a line card, outside or before the attempt
            n = name[e["deck"]]
            if e["status"] == "passed" and (n, e["turn"]) not in seen:
                seen.add((n, e["turn"]))
                self.add(n, "disruption", e["turn"], [e["passed_row"] + 1], MAYBE, "missed", f"{', '.join(e['offered'])} passed on at {e['owner_deck']}'s {e['card']}", e["offered"][0])

    # ---- how it ended
    def losses(self) -> None:
        for e in self.f["losses"]:
            n = e["player"]
            self.count(n, "unforced_loss")
            rows = self.seats[n].rows
            t, row = rows[-1]["turn"], [None if e["row"] is None else e["row"] + 1]
            if "last life" in e["cause"] and e["row"] is not None and next((r["turn"] for r in rows if r["i"] == e["row"]), t) != t:      # the card came down rounds ago: its last use ended the game
                row = [rows[-1]["i"] + 1]
            if e["cls"] == self_losses.OWN:
                self.add(n, "unforced_loss", t, row, SURE, "own card", e["cause"], e["card"])
            elif e["cls"] == self_losses.UNKNOWN:
                self.add(n, "unforced_loss", t, row, MAYBE, "cannot tell", e["cause"], e["card"])
            elif self.f["mode"] == "ia" and (paid := self.paid_down(n, rows)):
                self.add(n, "unforced_loss", t, [paid[2]], MAYBE, "paid its life down", f"{paid[0]} life paid to its own cards since its last turn, {paid[1]} left before the others' damage", paid[3])

    def paid_down(self, name, rows):
        """(life paid, life left, row, card) when the seat, since its own last turn began, paid life without which the damage since then would not have killed it. Not for a loop
        of many hits: that goes on until the seat is dead, whatever it paid."""
        mine = [r for r in rows if r["active"] == name]
        start = next((r for r in rows if mine and r["turn"] == mine[-1]["turn"] and r["active"] == name), None)
        if start is None or start["life"] is None:
            return None
        own, other, card, big, seq, hits = 0, 0, None, 0, start["seq"], 0
        for i, (q, m) in enumerate(self.messages):
            if q < start["seq"] or not (x := LIFE.match(m)) or x[1] != name:
                continue
            if self.user.get(x[5], None) == name or not x[3] and x[5] not in self.user:
                own += int(x[2])
                if int(x[2]) >= big:
                    big, card, seq = int(x[2]), x[4], q
            else:
                other, hits = other + int(x[2]), hits + 1
        if own < 3 or hits > 8 or start["life"] - other <= 0 or start["life"] - other - own > 0:
            return None
        r = self.row_at(name, seq)
        return own, start["life"] - own, r and r["i"] + 1, card

    def finish(self) -> None:
        n = self.f["winner"]
        if n is None:
            return
        self.count(n, "alternative_win")
        ends = [e for e in self.f["losses"] if self.seats[e["player"]].rows and self.seats[e["player"]].rows[-1]["turn"] >= self.f["won_round"] - 1]
        won = next((e["card"] for e in ends if " won with " in e["cause"]), None)
        how = won or ("combat" if any(e["cause"].endswith("in combat") for e in ends) else next((e["card"] for e in ends if e["card"]), None) or "not shown")
        if how not in MAIN_FINISH.get(self.decks[n], ()):
            self.add(n, "alternative_win", self.f["won_round"], [], SURE if how != "not shown" else MAYBE, "another finish", f"finished with {how}", how)
        self.how = how


# how each deck's lines normally end; anything else is an alternative win
MAIN_FINISH = {"BlueFarm": ("Thassa's Oracle",), "RogSi": ("Thassa's Oracle",), "Hashaton": ("Thassa's Oracle",), "Kinnan": ("combat",), "RogThras": ("combat",),
               "Sisay": ("Mount Doom",)}


def items(facts: dict) -> tuple[list[dict], dict]:
    """(items, denominators "deck|metric" -> n) of one game."""
    return Game(facts).run()


# ---------------------------------------------------------------- definitions, counts and tables

SAID = "the pilot's own words count as a sign, never as proof"
# metric -> (definition, denominator, confirmed when, suspected when, what the tool cannot see)
METRICS = {
    "win_available": ("Earliest round in which the seat could have won that turn if nobody answered.", "seats",
                      "the win audit is certain, or the seat won in that round", "the audit is only likely, or weak",
                      "wins on odds, loops outside data/combos, wins in the clean-up step; an opponent's answer is not weighed; library order is hindsight"),
    "win_recognised": ("Earliest round in which the pilot's own search or committed plan said it wins this turn.", "seats",
                       "a verified win, a victory plan or a committed win in its notes", f"only its words say so, or the win rests on odds; {SAID}",
                       "a win it played out without a note; set-ups for a later turn are left out"),
    "win_attempted": ("Earliest round in which the seat went for the win.", "seats", "it won, was stopped, or used a card of the line",
                      "only its words show the attempt", "a line that fizzled in silence"),
    "win_done": ("Attempts that won the game.", "attempts (one a seat and round)", "always", "never", "-"),
    "win_disrupted": ("Attempts that an opponent stopped.", "attempts", "the log shows the counter, the removal or the Silence",
                      "the piece went in answer to an opposing card, without a line that says so (exile, a stolen spell)",
                      "taxes and restriction permanents as a stop"),
    "win_abandoned": ("Rounds in which the seat had a win or began one, and left it unfinished with nobody stopping it.", "rounds with a win recognised or attempted",
                      "the plan was verified, begun, and another card was cast out of the line", "it is not shown who or what ended it, or an opponent answered on the way",
                      "whether leaving the line was right"),
    "win_missed": ("Rounds in which the audit finds a win and the seat did not try.", "rounds with a win available", "the audit is certain and not weak",
                   "the audit is only likely, or weak", "most misses: anything the audit does not know; nor whether holding back was wise"),
    "win_misverified": ("Verified wins whose steps ran out or were refused by the engine with no opposing answer.", "rounds with a win recognised",
                        "all steps taken without a win, or a step not offered or not payable", "never", "a wrong win that an opponent answered first"),
    "attempt_protected": ("Attempts with a shield in play, cast before or during, or held up with the mana for it.", "attempts", "always", "never",
                          "whether anybody could have answered at all"),
    "protection": ("Moments to protect the win: a reply to the card that stopped it, or a shield cast first.", "confirmed moments",
                   "taken: the reply or shield was cast; missed: a reply was offered and payable, and passed",
                   "missed: a shield could be cast before going, the mana to spare is not judged; or the thing answered was a set-up",
                   "tutors in play that find the reply; replies with several targets"),
    "disruption": ("Attempts of others at which the seat held an answer that could stop them.", "confirmed moments",
                   "taken: it stopped the attempt; used: cast, beaten or without effect; missed: it would have stopped a win and was passed on (hindsight)",
                   "missed: the effect of the answer cannot be told, or it was passed on at a card of a line outside an attempt",
                   "removal, blockers, tutors for an answer, attacks, and the threat before the attempt"),
    "recovery": ("Stopped attempts after which the seat won or tried again; `still open` and `no time` are no failures.", "stopped attempts with an own turn after them", "always", "never",
                 "whether a new attempt was possible"),
    "unforced_loss": ("Losses the seat brought on itself.", "losses", "its own card or trigger ended its game",
                      "the log does not say enough, or life paid since its last turn made the last blow deadly", "whether it was lost anyway"),
    "payment_failed": ("Casts and activations begun and undone by the engine for want of a payment.", "own casts and activations", "always", "never", "-"),
    "wrong_target_or_mode": ("Targets and modes that contradict the seat's own reason or cannot work.", "own casts and activations with a target",
                             "own spell countered, an uncounterable spell countered, or target or mode against the leading reason",
                             "the reason names both the card it is cast for and the target (Extirpate: whether taking the second stops the first is not judged)",
                             "a poor target that fits a poor reason; a second or third target of one spell; a choice where two advisers disagree counts even if the second was wiser"),
    "wasted_action": ("Actions that could do nothing: equipped again, tutored card shuffled away, cast into a permanent that counters it, a ritual that paid for nothing.",
                      "own casts and activations", "the log or the board shows it", "a scaling spell for X = 0", "actions of small value, clones, imprints, wipes without a plan"),
    "resources": ("Own turns in which mana was lost or cards were discarded to hand size.", "own turns", "mana left the pool unspent, or a discard to hand size",
                  "the turn ended with two or more mana sources untapped and a card castable; holding mana can be right", "life, and mana never made"),
    "alternative_win": ("Wins by another finish than the deck's usual one.", "wins", "the log names the finish", "it does not", "whether the choice was right"),
}
NEEDS_OPPONENTS = ("win_disrupted", "attempt_protected", "protection", "disruption", "recovery", "unforced_loss")
EARLIEST = ("win_available", "win_recognised", "win_attempted")
GOOD = {"protection": ("taken",), "disruption": ("taken",), "recovery": ("won later", "tried again")}      # the results that count as n
ROWS = (("win available, earliest", "win_available", None), ("win recognised, earliest", "win_recognised", None), ("win attempted, earliest", "win_attempted", None),
        ("attempts that won", "win_done", None), ("attempts stopped by others", "win_disrupted", None), ("wins left unfinished", "win_abandoned", None),
        ("wins not tried, by the audit", "win_missed", None),
        ("earlier wins lost, by the reviewers", "win_missed", "reviewed"), ("wins wrongly verified", "win_misverified", None), ("attempts protected", "attempt_protected", None),
        ("protection taken", "protection", "taken"), ("protection missed", "protection", "missed"),
        ("answers that stopped a win", "disruption", "taken"), ("answers used in vain", "disruption", "used"), ("answers missed", "disruption", "missed"),
        ("came back after a stop", "recovery", None), ("unforced losses", "unforced_loss", None), ("payments failed", "payment_failed", None),
        ("wrong target or mode", "wrong_target_or_mode", None), ("wasted actions", "wasted_action", None), ("turns with waste", "resources", None),
        ("another finish", "alternative_win", None))


def reviews(folder) -> list[dict] | None:
    """The certain answers of the reviewers to "could it have won sooner?" (verdicts/findings-*.jsonl); None when nobody has reviewed the round.
    A line that only says a fix worked is none."""
    files = sorted(folder.glob("findings-*.jsonl"))
    lines = [json.loads(x) for f in files for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [x for x in lines if x.get("question") == 1 and x.get("sure") == "certain" and x.get("failure") and not x.get("works")] if files else None


def tally(games: list[dict], reviewed: list[dict] | None = None) -> dict:
    """mode -> deck -> metric -> {n, of, confirmed, suspected}; n is the confirmed ones, the suspected are never in it. Metrics with several results
    have them under `results`, the three earliest moments their median own turn and round. win_missed has `reviewed`: the seats and rounds in
    which a reviewer names a play that costs an earlier win, and those of them in which the audit saw a win."""
    out: dict = {}
    for mode in sorted({g["mode"] for g in games}):
        mine = [g for g in games if g["mode"] == mode]
        found = [x for g in mine for x in g["quality"][0]]
        of: collections.Counter = collections.Counter()
        for g in mine:
            of.update(g["quality"][1])
        for deck in sorted({x.partition("|")[0] for x in of}):
            for metric in METRICS:
                if mode != "ia" and metric in NEEDS_OPPONENTS:
                    continue
                its = [x for x in found if x["deck"] == deck and x["metric"] == metric]
                good = [x for x in its if x["result"] in GOOD[metric]] if metric in GOOD else its
                if metric == "resources":                                # turns, not things lost
                    good = list({(x["cell"], x["k"], x["seat"], x["turn"], x["sure"]): x for x in good}.values())
                n = sum(x["sure"] == SURE for x in good)
                fig = dict(n=n, of=of[f"{deck}|{metric}"], confirmed=n, suspected=len(good) - n)
                if len({x["result"] for x in its}) > 1 or metric in GOOD:
                    fig["results"] = {r: {k: sum(x["result"] == r and x["sure"] == k for x in its) for k in (SURE, MAYBE)} for r in sorted({x["result"] for x in its})}
                if metric in EARLIEST and n:
                    fig |= {f"median_{k}": statistics.median(x[k] for x in good if x["sure"] == SURE) for k in ("own_turn", "turn")}
                if metric == "win_missed" and reviewed is not None:
                    cells = {g["cell"] for g in mine}
                    told = {(x["cell"], x["seat"], x["turn"]) for x in reviewed if x["deck"] == deck and x["cell"] in cells}
                    seen = {(x["cell"], x["seat"], t) for x in found if x["metric"] == "win_available" for t in x.get("rounds", ())}
                    fig["reviewed"] = dict(n=len(told), seen=len(told & seen))
                out.setdefault(mode, {}).setdefault(deck, {})[metric] = fig
    return out


def cell(fig: dict | None, result: str | None) -> str:
    if fig is None:
        return "-"
    if result == "reviewed":
        got = fig.get("reviewed")
        return "not reviewed" if got is None else f"{got['n']}, the audit saw {got['seen']}"
    got = fig if result is None else (fig.get("results") or {}).get(result) or {SURE: 0, MAYBE: 0}
    text = f"{got[SURE]} of {fig['of']}" if fig["of"] else "0 of 0"
    return text + (f", round {fig['median_turn']:g}" if "median_turn" in fig else "") + (f" (+{got[MAYBE]}?)" if got[MAYBE] else "")


def markdown(mode: str, decks: dict) -> list[str]:
    """One table: decks as columns, `n of N` with the suspected ones beside it."""
    out = ["### Decision quality", "", "`n of N` counts what is proved; `(+n?)` is only suspected and never added. A round is the median.",
           "The audit knows only some lines, so its wins not tried are a floor: read them with the reviewers' line below (rounds in which a play cost an earlier win, called certain).", "",
           "| | " + " | ".join(decks) + " |", "|---|" + "---|" * len(decks)]
    return out + [f"| {label} | " + " | ".join(cell(d.get(metric), result) for d in decks.values()) + " |" for label, metric, result in ROWS
                  if mode == "ia" or metric not in NEEDS_OPPONENTS] + [""]


def definitions() -> list[str]:
    return ["## What the decision quality figures mean", "", "| metric | what it counts | of | confirmed when | suspected when | not seen |", "|---|---|---|---|---|---|"] + [
        f"| {k} | " + " | ".join(v) + " |" for k, v in METRICS.items()] + [""]
