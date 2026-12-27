"""Three properties checked over recorded games (read-only; nothing of the pilot is imported, so it can judge any pilot that writes these records).

    python docs/architecture-review/evidence/check_properties.py [--runs DIR] [--round tr-r24] [--rows] [--json FILE]

P1  payment   Every mana source a payment names is ours, is there, and gives each of its abilities once: a second use needs a second ability
              (a land that can also be sacrificed for mana) or an ability without {T}; a tapped source needs an ability without {T}; floating
              mana that is named floats. (Taking mana from a source costs nothing: what is named there is the colour asked for, and is not checked.)
P2  search    A search of our library that was announced with a card ("cast X -> Y") offers that card when it resolves (else the aim was not eligible), and takes it
              (else the aim was changed between the decision and the prompt).
P3  refusal   A play the engine undid is not sent again with the same payment in the same turn, and a pick that left the same prompt standing over
              the same board is not named again.

A row number is the 1-based line of decisions/seatN.jsonl. P2 reads the pilot's announcement from its text, for lack of a field: see the report.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
import sys
import time
from pathlib import Path

POOL = {"WHITE": "W", "BLUE": "U", "BLACK": "B", "RED": "R", "GREEN": "G", "COLORLESS": "C"}
RUNS = (Path(__file__).resolve().parents[4] / "CommanderAILab-perfbase" / "runs").as_posix()      # the checkout beside this one
PASS = {"no", "yes", "None", "pass"}
NOT_A_SEARCH = re.compile(r"exile|discard|bottom|sacrifice|triggered|top of", re.I)


def field(line: bytes, key: bytes, start: int, end: int) -> bytes:
    i = line.find(key, start, end)
    return b"" if i < 0 else line[i + len(key):line.find(b'"', i + len(key))]


def mine(row: dict) -> dict:
    return next((s for s in row["observation"].get("board") or [] if s.get("is_you")), {})


def mana_abilities(card: dict) -> tuple[int, int]:
    """(abilities that need the tap, abilities that do not) among those that add mana. A card the record gives no text counts as one tap."""
    texts = [r for r in card.get("rules") or [] if re.search(r"\badds? ", r, re.I) and ":" in r]
    free = sum("{T}" not in r.split(":")[0] for r in texts)
    return len(texts) - free, free


def payment(row: dict) -> list[str]:
    me, plan, bad = mine(row), [e for e in str(row["decision"].get("mana_plan") or "").split(",") if e], []
    here = {c["id"]: c for z in ("battlefield", "hand") for c in me.get(z) or [] if c.get("id")}
    uses = collections.Counter(re.sub(r"^convoke:", "", e).split(":")[0] for e in plan if e not in POOL)
    for i, n in uses.items():
        c = here.get(i)
        if c is None:
            bad.append(f"{i} is not on our battlefield or in our hand")
            continue
        tap, free = mana_abilities(c)
        repeats = free and any("{T}" not in r.split(":")[0] and not re.search(r"sacrifice|exile", r.split(":")[0], re.I)
                               for r in c.get("rules") or [] if re.search(r"\badds? ", r, re.I) and ":" in r)
        room = 99 if repeats else (0 if c.get("tapped") else 1) + (1 if free else 0)
        if n > room:
            bad.append(f"{c['name']} ({'tapped' if c.get('tapped') else 'untapped'}) is named {n} times")
    pick = str(row["decision"].get("choice"))
    source = here.get(pick)
    takes_mana = pick.startswith("mana:") or bool(source and source in (me.get("battlefield") or []) and not source.get("tapped") and mana_abilities(source)[0])
    if plan and all(e in POOL for e in plan) and not takes_mana:
        pool = me.get("mana_pool") or {}
        want = collections.Counter(POOL[e] for e in plan)
        short = {k: (n, pool.get(k, 0)) for k, n in want.items() if n > int(pool.get(k, 0) or 0)}
        if short:
            bad.append(f"floating mana named, not there (named, floats): {short}")
    return bad


def announced(why: str, card: str) -> str:
    m = re.search(re.escape(card) + r"(?: X=\d+)? -> ([^;()\[\]:+]+)", why)
    return m[1].strip().rstrip(".") if m else ""


def check(path: str, n: collections.Counter, found: list) -> None:
    cell, seat = Path(path).parts[-4], Path(path).stem[4:]
    aims: dict[str, tuple[int, str, int]] = {}
    sent: dict[tuple, list] = {}                     # (turn, card id) -> [(row, plan)] that the engine undid
    last_play = last_pick = None

    def say(p, row, what):
        found.append(dict(property=p, cell=cell, seat=seat, row=row, what=what))
    with open(path, "rb") as fh:
        for i, line in enumerate(fh, 1):
            n["decisions"] += 1
            o = line.find(b',"observation":')
            q = line.find(b',"decision":{')
            g = line.find(b',"legal":{', o, q)
            kind = field(line, b'"decision_type":"', 200, o)
            end = line.find(b',"is_pass"', q)
            said = json.loads(line[q + 12:end])
            pick = str(said.get("choice"))
            select = kind == b"GAME_SELECT"
            obs = line[o:g]
            if select and b'"cancelled":{' in obs:
                c = json.loads(line)["observation"]["cancelled"]
                if last_play and str(c.get("id")) == last_play[1]:
                    row0, cid, plan, turn = last_play
                    n["P3 undone plays"] += 1
                    sent.setdefault((turn, cid), []).append((row0, plan))
            if select:
                last_play = None
            if select and pick not in PASS:
                row = json.loads(line)
                turn, plan = row["turn"], str(said.get("mana_plan"))
                n["P3 plays"] += 1
                before = [r for r, p in sent.get((turn, pick), []) if p == plan]
                name = next((c.get("name") for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick)
                if before:
                    say("P3", i, f"{name} with {plan} again, undone at row {before[-1]}")
                last_play = (i, pick, plan, turn)
                if said.get("mana_plan"):
                    n["P1 payments"] += 1
                    for b in payment(row):
                        say("P1", i, f"{name}: {b} [{plan[:80]}]")
                to = announced(row.get("rationale") or "", name)
                aims.pop(name, None)
                card = next((c for z in ("hand", "battlefield", "graveyard") for c in mine(row).get(z) or [] if c.get("id") == pick), {})
                if to and not to.startswith("pile") and "earch your library" in " ".join(card.get("rules") or []):
                    aims[name] = (i, to, turn)
            elif kind == b"GAME_TARGET":
                now = (line[line.find(b'"message":', 200, o):o], line[o:q], said)
                if last_pick and now == last_pick and pick not in PASS:
                    say("P3", i, f"the same pick {pick} at an unchanged prompt")
                n["P3 picks"] += pick not in PASS
                last_pick = now
                if not aims or b'"target_type":"card"' not in line[g:q]:
                    continue
                row = json.loads(line)
                if NOT_A_SEARCH.search(row["message"]):
                    continue
                stack = [s.get("name") for s in row["observation"].get("stack") or []]
                name = stack[0] if stack else None                 # the top of the stack stands first in the record
                if name not in aims or aims[name][2] != row["turn"]:
                    continue
                at, to, _t = aims.pop(name)
                offered = {str(c.get("id", c.get("index"))): c["name"] for c in row["legal"].get("choices") or []}
                want = next((x for x in sorted(set(offered.values()), key=len, reverse=True) if to.startswith(x)), None)
                n["P2 announced searches"] += 1
                got = offered.get(pick, pick)
                if want is None:
                    say("P2", i, f"{name} was sent for {to} (row {at}), which is not offered; took {got}")
                elif got != want:
                    say("P2", i, f"{name} was sent for {want} (row {at}) and took {got}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", default=RUNS)
    ap.add_argument("--round", default="tr-r24")
    ap.add_argument("--rows", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    t, n, found = time.monotonic(), collections.Counter(), []
    files = sorted(glob.glob(f"{a.runs}/{a.round}-*/20*/decisions/seat*.jsonl"))
    if not files:
        print("no decision log read")
        return 2
    for f in files:
        check(f, n, found)
    print(f"{len(files)} seats, {time.monotonic() - t:.0f} s:", dict(n))
    print("violations:", dict(collections.Counter(v["property"] for v in found)))
    if a.rows:
        for v in found:
            print(v["property"], v["cell"], "s" + v["seat"], "row", v["row"], "|", v["what"])
    if a.json:
        Path(a.json).write_text(json.dumps(found, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
