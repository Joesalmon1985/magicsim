"""The ledger of distinct failures: check it, write its page, take in what reviewers found.

    python scripts/failures.py                                    check data/training/failures.json, write docs/cedh/training/FAILURES.md
    python scripts/failures.py --check                            check only, the page included; exit code 1 when something is wrong
    python scripts/failures.py --add ROUND FILE [...] [--write]   findings of reviewers (one JSON object a line); without --write only shown

A finding is {cell, seat, deck, question, turn, rows, sure, class, failure, title, capability}: ``failure`` is a ledger id, "new", or null for
"nothing to improve". Rows are 1-based lines of decisions/seatN.jsonl. ``"works": true`` says that a fix was seen to work in that game.

A known failure gets the place added. A fixed one seen again is opened again, but only when the build that played the round held every commit of the
fix. New ones with the same title become one entry; one marked "unsure" is listed and not entered.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data/training/failures.json"
PAGE = ROOT / "docs/cedh/training/FAILURES.md"

CLASSES = {"engine": "Engine or bridge", "game_state": "Game-state representation", "card_specialist": "Card specialist", "deck_planner": "Deck planner",
           "shared_planner": "Shared planner", "execution": "Execution", "threat_assessment": "Threat assessment", "resources": "Resource management"}
CAPABILITIES = {
    "bind_execution": "what was decided holds through the prompts that follow: steps, mode, target, payment",
    "validate_action": "an action that cannot do its job, or undoes our own, is not taken",
    "complete_combination": "a combination that is there is seen, with its outlet and its finish",
    "win_planning": "a win within reach is found and counted rightly",
    "reserve_means": "later steps keep their mana, colours, cards and shields",
    "win_protection": "our win is shielded before it starts and defended when answered",
    "answer_choice": "the right answer, at the right moment, at the right object",
    "find_answer": "an answer not in hand is looked for in time",
    "threat_clock": "how near an opponent is to winning, and through what",
    "combat_and_life": "lethal attacks, blocks, and life that must be left",
    "table_politics": "what our play gives the other players: cards, tutors, freedom from a lock",
    "mana_payment": "what can be paid, and with which sources",
    "development": "the order of lands, rocks, commander and set-up plays",
    "tutor_choice": "what a search takes",
    "card_given_up": "what is discarded, exiled, bottomed or sacrificed",
    "borrowed_cards": "cards of other players, or from odd zones, cast for a purpose",
    "card_role": "what a card is for",
    "engine_bridge": "the engine asks, shows and accepts what the rules allow",
}
# the eight causes of docs/briefs/pilot-architecture-v9.md, section 7: where the repair belongs, not where the mistake showed
CAUSES = {"knowledge": "1 missing or incorrect card knowledge", "state": "2 incorrect state representation", "accounting": "3 incorrect resource accounting",
          "evaluation": "4 incorrect evaluation", "strategy": "5 poor strategic selection", "planning": "6 planning failure", "execution": "7 execution failure",
          "conflict": "8 conflict between components"}
STATUS = {"open": "Open", "in_work": "In work", "fixed": "Fixed", "accepted_limit": "Accepted limit", "no_mistake": "No mistake"}
COST = {"decided": "decided a game, or lost a win", "tempo": "cost a turn, a card or an answer", "small": "small"}
SEEN = re.compile(r"^(tr-[rv]\w+) ((?:ia|gf|ev|play)-?[\w-]*) s([0-3])(?: r(\d+)(?:-(\d+))?)?$")
NEEDS = ("id", "title", "class", "capability", "decks", "first_seen", "seen", "status", "commits", "scenarios", "note")


def load(path: Path = LEDGER) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(led: dict, path: Path = LEDGER) -> None:
    Path(path).write_text(json.dumps(led, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def problems(led: dict, root: Path = ROOT) -> list[str]:
    out, ids = [], [e.get("id") for e in led["failures"]]
    for i, e in enumerate(led["failures"], 1):
        who = e.get("id") or f"entry {i}"
        out += [f"{who}: no {k}" for k in NEEDS if k not in e]
        if e.get("id") != f"F-{i:03d}":
            out.append(f"{who}: expected F-{i:03d}; ids are given once, in order, and never used again")
        for key, known in (("class", CLASSES), ("capability", CAPABILITIES), ("status", STATUS), ("cost", COST), ("cause", CAUSES)):
            if e.get(key) not in known and (key not in ("cost", "cause") or key in e):
                out.append(f"{who}: {key} {e.get(key)!r} is none of {', '.join(known)}")
        out += [f"{who}: place not readable: {s!r}" for s in e.get("seen") or [] if not SEEN.match(s)]
        if not e.get("seen"):
            out.append(f"{who}: seen nowhere")
        if e.get("status") == "fixed" and e.get("class") != "engine" and not (e.get("commits") and (e.get("tests") or e.get("scenarios"))):
            out.append(f"{who}: fixed needs a commit and a test or scenario")
        if e.get("status") in ("open", "in_work") and "cause" not in e:
            out.append(f"{who}: open needs a cause")
        if e.get("status") == "no_mistake" and not e.get("note"):
            out.append(f"{who}: no_mistake needs the evidence in its note")
        out += [f"{who}: no file {p}" for p in (e.get("tests") or []) + (e.get("scenarios") or []) if not (root / p).exists()]
        out += [f"{who}: note names {r}, which does not exist" for r in re.findall(r"F-\d{3}\b", e.get("note") or "") if r not in ids]
    titles = collections.Counter(e.get("title") for e in led["failures"])
    return out + [f"two entries are called {t!r}" for t, n in titles.items() if n > 1]


def place(cell: str, seat: int, rows: list, round_id: str) -> str:
    rows = sorted(int(r) for r in rows or [])
    return f"{round_id} {cell} s{seat}" + (f" r{rows[0]}" + (f"-{rows[-1]}" if rows[-1] != rows[0] else "") if rows else "")


def games(e: dict) -> list[str]:
    """The games an entry was seen in, each once."""
    return list(dict.fromkeys(" ".join(s.split()[:2]) for s in e["seen"]))


def _short(text: str) -> str:
    return re.sub(r"\btr-r", "r", text)


def page(led: dict) -> str:
    rank = {k: i for i, k in enumerate(COST)}

    def order(e):
        return rank.get(e.get("cost"), 9), -len(games(e)), e["id"]

    all_ = led["failures"]
    played = [e for e in all_ if e["status"] == "fixed" and str(e.get("played") or "").startswith("yes")]
    waiting = [e for e in all_ if e["status"] == "fixed" and e not in played]
    parts = [("Open", [e for e in all_ if e["status"] == "open"]), ("In work", [e for e in all_ if e["status"] == "in_work"]),
             ("Fixed with a test, not yet seen to work in a played game", waiting), ("Fixed and seen to work in a played game", played),
             ("Accepted limits", [e for e in all_ if e["status"] == "accepted_limit"]),
             ("Examined, no mistake", [e for e in all_ if e["status"] == "no_mistake"])]
    out = ["# Distinct failures", "",
           "Generated by `scripts/failures.py` from `data/training/failures.json`; change the ledger, not this page. One entry for each distinct underlying "
           "failure, not for each time it happened (`METHOD.md`, section 3). These ids are not those of `FINDINGS.md`, whose older F-numbers are another list.", "",
           "\"Cost\" is the most it did in any game: " + "; ".join(f"**{k}** = {v}" for k, v in COST.items()) + ". Places are round, cell, seat and row (1-based lines of "
           "`decisions/seatN.jsonl`). A test on a recorded row is not proof that a game goes better: only the fourth table has that.", "",
           "| class | open | in work | fixed, not seen in play | fixed, seen in play | accepted | no mistake |", "|---|---|---|---|---|---|---|"]
    for c, name in CLASSES.items():
        out.append(f"| {name} | " + " | ".join(str(sum(e["class"] == c for e in es)) for _, es in parts) + " |")
    out.append("| **all** | " + " | ".join(str(len(es)) for _, es in parts) + " |")
    for title, es in parts:
        out += ["", f"## {title} ({len(es)})", ""]
        if not es:
            out.append("None.")
            continue
        fixed = es[0]["status"] == "fixed"
        out += [f"| id | failure | class, capability | decks | games | seen | {'commits; seen in play' if fixed else 'note'} | cost |", "|---|---|---|---|---|---|---|---|"]
        for e in sorted(es, key=order):
            where = "; ".join(_short(s) for s in e["seen"][:3]) + (f"; {len(e['seen']) - 3} more" if len(e["seen"]) > 3 else "")
            last = "; ".join(x for x in (" ".join(e["commits"]), _short(str(e.get("played") or "")), e["note"] if e["class"] == "engine" else "") if x) if fixed else _short(e["note"])
            cells = [e["id"], e["title"], f"{e['class']}, {e['capability']}", ", ".join(e["decks"]), str(len(games(e))), where, last, e.get("cost") or ""]
            out.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    causes = [e for e in all_ if e.get("cause")]
    out += ["", "## Causes", "", "Where the repair belongs (brief v9, section 7). Sorted so far: every open entry and the ones seen most often.", "",
            "| cause | open | settled | places seen |", "|---|---|---|---|"]
    out += [f"| {v} | {sum(e['cause'] == k and e['status'] in ('open', 'in_work') for e in causes)} | {sum(e['cause'] == k and e['status'] not in ('open', 'in_work') for e in causes)} | "
            f"{sum(len(e['seen']) for e in causes if e['cause'] == k)} |" for k, v in CAUSES.items()]
    out += ["", "## Capabilities", ""] + [f"* `{k}`: {v} ({sum(e['capability'] == k and e['status'] in ('open', 'in_work') for e in all_)} open or in work)"
                                         for k, v in CAPABILITIES.items()]
    return "\n".join(out) + "\n"


def in_build(commit: str, build: str) -> bool | None:
    """Whether the build holds the commit; None when git cannot say."""
    r = subprocess.run(["git", "merge-base", "--is-ancestor", commit, build], cwd=ROOT, capture_output=True)
    return {0: True, 1: False}.get(r.returncode)


def reopens(e: dict, build: str | None, holds=in_build) -> bool:
    return bool(e["status"] == "fixed" and e["commits"] and build and all(holds(c, build) for c in e["commits"]))


def add(led: dict, round_id: str, findings: list[dict], holds=in_build) -> list[str]:
    """Take findings into the ledger; what was done, in words."""
    by_id = {e["id"]: e for e in led["failures"]}
    by_title = {e["title"].strip().lower(): e for e in led["failures"]}
    done, nothing = [], 0
    for f in findings:
        ref, title = f.get("failure"), (f.get("title") or "").strip()
        if ref in (None, "", "none"):
            nothing += 1
            continue
        at = place(f["cell"], f["seat"], f.get("rows"), round_id)
        e = by_id.get(ref) or (by_title.get(title.lower()) if ref == "new" else None)
        if e is None and ref != "new":
            done.append(f"NOT TAKEN {at}: {ref} is not in the ledger")
            continue
        if f.get("works"):
            if e:
                e["played"] = f"yes: {at}"
                done.append(f"{e['id']} seen to work: {at}")
            continue
        if e is None:
            if str(f.get("sure") or "").lower().startswith("unsure"):
                done.append(f"unsure, not entered: {at}: {title}")
                continue
            if f.get("class") not in CLASSES or f.get("capability") not in CAPABILITIES or not title:
                done.append(f"NOT TAKEN {at}: a new failure needs a title, a known class and a known capability ({title!r}, {f.get('class')!r}, {f.get('capability')!r})")
                continue
            e = {"id": f"F-{len(led['failures']) + 1:03d}", "title": title, "class": f["class"], "capability": f["capability"], "decks": [f["deck"]],
                 "first_seen": round_id, "seen": [at], "status": "open", "commits": [], "tests": [], "scenarios": [], "played": "", "cost": "tempo", "note": "",
                 **({"cause": f["cause"]} if f.get("cause") in CAUSES else {})}
            led["failures"].append(e)
            by_id[e["id"]] = by_title[title.lower()] = e
            done.append(f"{e['id']} new: {title} ({at})")
            continue
        if at in e["seen"]:
            continue
        e["seen"].append(at)
        if f.get("deck") and f["deck"] not in e["decks"]:
            e["decks"].append(f["deck"])
        game = f["cell"].split("-")[0]
        build = ((led.get("rounds") or {}).get(round_id) or {}).get(game)
        again = ""
        if reopens(e, build, holds):
            e["status"], e["played"] = "open", f"no: seen again at {at} on {build}, which has the fix"
            again = ", OPENED AGAIN"
        elif e["status"] == "no_mistake":
            e["status"], again = "open", ", OPENED AGAIN: it was judged no mistake before, read the note"
        elif e["status"] == "fixed":
            again = ", the fix was not in that build" if build else ", build of the round not known: decide by hand"
        done.append(f"{e['id']} seen again: {at}{again}")
    return done + ([f"{nothing} seats or questions with nothing to improve"] if nothing else [])


def read_findings(paths: list[Path]) -> tuple[list[dict], list[str]]:
    out, bad = [], []
    for p in paths:
        for i, line in enumerate(Path(p).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                f = json.loads(line)
                if f.get("failure") not in (None, "", "none") and not {"cell", "seat", "deck"} <= set(f):
                    raise ValueError("cell, seat and deck are needed")
                out.append(f)
            except (ValueError, AttributeError) as err:
                bad.append(f"{p}:{i}: {err}")
    return out, bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--add", nargs="+", metavar=("ROUND", "FILE"))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    led = load()
    if a.add:
        found, bad = read_findings([Path(p) for p in a.add[1:]])
        print("\n".join(bad + add(led, a.add[0], found)))
        if not a.write:
            print("nothing written (--write does)")
            return 1 if bad else 0
        if not problems(led):
            dump(led)
    wrong = problems(led)
    if a.check and not wrong and (not PAGE.exists() or PAGE.read_text(encoding="utf-8") != page(led)):
        wrong = ["FAILURES.md is not the page of this ledger: run scripts/failures.py"]
    if wrong:
        print("\n".join(wrong))
        return 1
    if not a.check:
        PAGE.write_text(page(led), encoding="utf-8", newline="\n")
    print(f"{len(led['failures'])} failures:", ", ".join(f"{n} {s}" for s, n in collections.Counter(e["status"] for e in led["failures"]).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
