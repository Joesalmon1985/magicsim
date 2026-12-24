"""What happened in a game that was played for a scenario, read from the engine's own log (server_game_events.jsonl), and whether that is what the
scenario asks for. What a pilot said about its plan is not read here.

    python scripts/scenario_facts.py runs/<run>/<game> [from-seq]          the facts, for writing a [result]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CARD = r"(?P<{0}>[^\[\]]+?) \[(?P<{0}_id>[0-9a-f]{{3}})\]"
CAST = re.compile(r"^(?P<who>\S+) casts " + CARD.format("card") + r"(?P<rest>.*)$")
COUNTERED = re.compile("^" + CARD.format("card") + " is countered by " + CARD.format("by"))
PUTS = re.compile(r"^(?P<who>\S+) puts " + CARD.format("card") + r" from (?P<a>[\w ]+?) (?:onto|into|to) (?:the |their |its owner's )?(?P<z>[\w ]+?)(?: \(source.*)?$")
DIED = re.compile("^" + CARD.format("card") + " died")
ACT = re.compile(r"^(?P<who>\S+) activates: (?P<text>.*)$")
OUT = re.compile(r"^(?P<who>\S+) has lost the game")
SHUFFLE = re.compile(r"^(?P<who>\S+)'s library is shuffled")
TOPPED = re.compile(r"^(?P<who>\S+) puts a card from library to the top of their library")
HIT = re.compile(r"^(?P<who>\S+) loses (?P<n>\d+) life at combat from " + CARD.format("card"))
ATTACK = re.compile(r"^(?P<who>\S+) attacks (?P<at>\S+) with (?P<n>\d+)")
NAMED = re.compile(r"(?:^|, |and )?(.+?) \[([0-9a-f]{3})\]")


def facts(game: Path, since: int = 0, until: int | None = None) -> dict:
    """``until``: the log from there on is left out (a game that was cut off ends with everybody conceding)."""
    out: dict = {"cast": [], "countered": [], "activated": [], "moved": [], "died": [], "out": [], "shuffled": [], "topped": [], "combat": [], "attacks": [],
                 "turn": 0, "turns": [], "winner": None, "board": {}, "life": {}, "hand": {}}
    owner: dict[str, str] = {}
    state = None
    p = game / "privileged" / "server_game_events.jsonl"
    with p.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if until is not None and (r.get("seq") or 0) >= until:
                break
            state = r.get("state") or state
            kind, seq = r.get("type"), r.get("seq") or 0
            if kind == "turn_change":
                out["turn"] = r.get("turn") or 0
                if seq >= since:
                    out["turns"].append((seq, r.get("turn"), r.get("active_player")))
            elif kind == "game_end":
                out["winner"], out["life"] = r.get("winner"), dict(r.get("life_totals") or {})
            if kind != "game_action":
                continue
            m, t = r["message"], out["turn"]
            c = CAST.match(m)
            if c:
                owner[c["card_id"]] = c["who"]
            if seq < since:
                continue
            if c:
                at = c["rest"].partition(" targeting ")[2]
                out["cast"].append({"seq": seq, "turn": t, "who": c["who"], "card": c["card"], "id": c["card_id"],
                                    "at": [n for n, _ in NAMED.findall(at)] or ([at.partition(" from ")[0]] if at else [])})
            elif x := COUNTERED.match(m):
                out["countered"].append({"seq": seq, "turn": t, "card": x["card"], "who": owner.get(x["card_id"]), "by": x["by"], "by_who": owner.get(x["by_id"])})
            elif x := ACT.match(m):
                out["activated"].append({"seq": seq, "turn": t, "who": x["who"], "card": re.sub(r" \[[0-9a-f]{3}\].*$", "", x["text"].rpartition(" from ")[2])})
            elif x := PUTS.match(m):
                out["moved"].append({"seq": seq, "turn": t, "who": x["who"], "card": x["card"], "from": x["a"].strip(), "to": x["z"].strip().lower()})
            elif x := DIED.match(m):
                out["died"].append({"seq": seq, "turn": t, "card": x["card"]})
            elif x := OUT.match(m):
                out["out"].append({"seq": seq, "turn": t, "who": x["who"]})
            elif x := SHUFFLE.match(m):
                out["shuffled"].append({"seq": seq, "turn": t, "who": x["who"]})
            elif x := TOPPED.match(m):
                out["topped"].append({"seq": seq, "turn": t, "who": x["who"]})
            elif x := HIT.match(m):
                out["combat"].append({"seq": seq, "turn": t, "who": x["who"], "n": int(x["n"]), "card": x["card"]})
            elif x := ATTACK.match(m):
                out["attacks"].append({"seq": seq, "turn": t, "who": x["who"], "at": x["at"], "n": int(x["n"])})
    for q in (state or {}).get("players") or []:
        out["board"][q["name"]] = [c.get("name") for c in q.get("battlefield") or []]
        out["hand"][q["name"]] = [c.get("name") for c in q.get("hand") or []]
        out["life"].setdefault(q["name"], q.get("life"))
    return out


def _pairs(v) -> list[tuple[str | None, str]]:
    """'Card' (anybody's) or 'Seat: Card'."""
    out = []
    for x in v if isinstance(v, list) else [v]:
        who, sep, card = str(x).partition(": ")
        out.append((who, card) if sep and " " not in who else (None, str(x)))
    return out


def failed(f: dict, want: dict) -> list[str]:
    """What of `want` did not happen. The words are listed in scenarios/regression/README.md."""
    bad = []

    def among(rows, who, card, key="card"):
        return [r for r in rows if r[key] == card and who in (None, r.get("who"))]

    for word, v in want.items():
        neg, base = word.startswith("not_"), word.removeprefix("not_")
        if base in ("cast", "countered", "activated"):
            for who, card in _pairs(v):
                if bool(among(f[base], who, card)) == neg:
                    bad.append(f"{who + ': ' if who else ''}{card} was {'' if neg else 'not '}{base}")
        elif base == "cast_at":                  # ["Red Elemental Blast -> Kinnan, Bonder Prodigy"]
            for who, x in _pairs(v):
                card, _, at = x.partition(" -> ")
                if any(at in r["at"] for r in among(f["cast"], who, card)) == neg:
                    bad.append(f"{card} was {'' if neg else 'not '}cast at {at}")
        elif base == "resolved":                 # cast and not countered
            for who, card in _pairs(v):
                ok = any(m["from"] == "stack" for m in among(f["moved"], who, card)) and not among(f["countered"], who, card)
                if ok == neg:
                    bad.append(f"{card} did {'' if neg else 'not '}resolve")
        elif base == "on_battlefield":
            for who, card in _pairs(v):
                if any(card in b for n, b in f["board"].items() if who in (None, n)) == neg:
                    bad.append(f"{card} is {'' if neg else 'not '}on the battlefield at the end")
        elif base == "in_hand":
            for who, card in _pairs(v):
                if any(card in b for n, b in f["hand"].items() if who in (None, n)) == neg:
                    bad.append(f"{card} is {'' if neg else 'not '}in hand at the end")
        elif base == "had":                      # it came to the hand or was used: drawn and not lost on the way
            for who, card in _pairs(v):
                got = any(card in b for n, b in f["hand"].items() if who in (None, n)) or among(f["cast"], who, card)
                if bool(got) == neg:
                    bad.append(f"{card} was {'' if neg else 'never '}had")
        elif base == "countered_own":            # [seat]: a spell of its own countered by another of its own
            for who in v:
                own = [c for c in f["countered"] if c["who"] == who == c["by_who"]]
                if bool(own) == neg:
                    bad.append(f"{who} {'countered its own ' + own[0]['card'] if neg else 'countered no spell of its own'}")
        elif base == "attacked":                 # ["RogSi -> Hashaton"]
            for x in v:
                who, _, at = x.partition(" -> ")
                if any(a["who"] == who and a["at"] == at for a in f["attacks"]) == neg:
                    bad.append(f"{who} did {'' if neg else 'not '}attack {at}")
        elif base == "any_of":                   # one of these groups of wishes holds
            each = [failed(f, w) for w in v]
            if any(not x for x in each) == neg:
                bad.append("any of them" if neg else " / ".join("; ".join(x) for x in each))
        elif base == "topped":
            bad += [f"{who} put {'a' if neg else 'no'} card on top of the library" for who in v if any(x["who"] == who for x in f["topped"]) == neg]
        elif base == "top_kept":                 # after a card was put on top of the library no shuffle until the seat's next turn
            for who in v:
                last = max([x["seq"] for x in f["topped"] if x["who"] == who], default=None)
                if last is None:
                    bad.append(f"{who} put no card on top of the library")
                    continue
                turn = min([q for q, _n, a in f["turns"] if q > last and a == who], default=float("inf"))
                lost = any(last < x["seq"] < turn for x in f["shuffled"] if x["who"] == who)
                if lost != neg:
                    bad.append(f"{who} {'shuffled' if lost else 'did not shuffle'} its library after a card was put on top")
        elif base == "alive":
            for who in v:
                if (who not in [o["who"] for o in f["out"]] and f["winner"] in (None, who)) == neg:
                    bad.append(f"{who} is {'alive' if neg else 'out'}")
        elif word == "won":
            if f["winner"] != v:
                bad.append(f"winner {f['winner']}")
        elif word == "not_won":
            if f["winner"] in (v if isinstance(v, list) else [v]):
                bad.append(f"{f['winner']} won")
        elif word == "life_min":
            bad += [f"{who} at {f['life'].get(who)} life, under {n}" for who, n in v.items() if (f["life"].get(who) or 0) < n]
        elif word in ("times_max", "times_min"):  # {"Card" or "Seat: Card": n} casts and activations
            for x, n in v.items():
                who, card = _pairs(x)[0]
                k = len(among(f["cast"], who, card)) + len(among(f["activated"], who, card))
                if k > n if word == "times_max" else k < n:
                    bad.append(f"{card} used {k} times, {'more' if word == 'times_max' else 'fewer'} than {n}")
        else:
            raise ValueError(f"unknown word in [result]: {word}")
    return bad


def verdict(game: Path, sc: dict, since: int = 0, until: int | None = None) -> tuple[str, str]:
    """(PASS | FAIL | NOT RUN, why): `needs` first (did the situation come about at all?), then `result`."""
    f = facts(game, since, until)
    missing = failed(f, sc.get("needs") or {})
    if missing:
        return "NOT RUN", f"the situation did not come about: {'; '.join(missing)}"
    bad = failed(f, sc["result"])
    return ("FAIL", "; ".join(bad)) if bad else ("PASS", "as asked")


def main() -> None:
    f = facts(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    for k, v in f.items():
        if isinstance(v, list):
            print(f"{k}:")
            for x in v:
                print("   ", x)
        else:
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()
