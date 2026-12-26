"""Who decides? A count over recorded games, per deck: deciding level and adviser, the part that acted, committed plans,
prompts answered by another adviser than the one that began the action, what became of the targets our plays were chosen for
(kept, replanned with its reason, ignored: csi/bound.py), undone casts, and time. Rows without an adviser (the only legal answer, a skip,
a pass with nothing to play) are counted apart: nobody decided them.

    python scripts/arch_measure.py ../CommanderAILab-perfbase/runs/tr-r22-ia-* [--json out.json]

Reads the decision records only; no engine. One line per deck and one table per question (docs/cedh/architecture/REVIEW-2026-12.md).
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def one(path: str) -> dict:
    c: dict = defaultdict(Counter)
    lat: list = []
    began = None                                    # (adviser that began the action on the stack, card)
    deck = ""
    last = None
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        deck = r["player"]
        try:
            p = json.loads(r["plan"]) if isinstance(r.get("plan"), str) else r.get("plan") or {}
        except ValueError:
            p = {"cut": 1}
        kind = p.get("kind") or r["decision_type"]
        lat.append((float(r.get("latency_ms") or 0), kind))
        c["source"][r.get("source")] += 1
        c["kind"][kind] += 1
        c["keys"].update(p.keys())
        for x in p.get("intent") or []:
            if x.get("made"):
                c["aim"]["made"] += 1
                c["aim"]["with a target"] += bool(x.get("target"))
            for what in ("kept", "replanned", "against", "unanswered"):
                if what in x:
                    c["aim"][{"against": "ignored"}.get(what, what)] += 1
                    if what == "replanned":
                        c["replanned"][x[what]] += 1
                    c["aim"]["kept over another answer"] += what == "kept" and "over" in x
        if not p.get("lead") and not p.get("turn_plan") and not p.get("cut"):
            c["no adviser"][r.get("source")] += 1
            continue
        lead = p.get("lead") or ("plan" if p.get("turn_plan") else "?")
        lvl = min((x.get("level", 9) for x in p.get("contributions") or [] if x.get("score", 0) > 0), default=0)
        if kind == "priority" and not r.get("is_pass"):
            c["act_level"][lvl] += 1
            c["act_lead"][lead] += 1
            c["act_part"][(p.get("controller") or {}).get("chose", "-")] += 1
            advs = {x["specialist"] for x in p.get("contributions") or [] if x.get("score", 0) > 0}
            c["act_layer"]["csi" if "csi" in advs or not advs else "reference only"] += 1
            key = (r["turn"], r["step"], json.dumps(r["decision"].get("choice")))
            if key == last:
                c["again"]["the same action again in the same step"] += 1
            last = key
            began = lead
        elif kind not in ("priority", "attackers", "attack_target", "blockers") and began:      # combat is a decision of its own
            c["prompt"]["same adviser" if lead == began else "another adviser"] += 1
            c["prompt_by"][f"{kind}:{lead}"] += 1
        if r.get("invalid_attempts"):
            c["trouble"]["refused by the engine"] += 1
        if not r.get("accepted", True):
            c["trouble"]["not accepted"] += 1
    return {"deck": deck, "c": {k: dict(v) for k, v in c.items()}, "lat": lat}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    files = [f for pat in a.runs for f in glob.glob(f"{pat}/2*/decisions/seat*.jsonl")]
    by: dict = defaultdict(lambda: defaultdict(Counter))
    lat: dict = defaultdict(list)
    n: Counter = Counter()
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(one, files, chunksize=4):
            n[r["deck"]] += 1
            lat[r["deck"]] += r["lat"]
            for k, v in r["c"].items():
                by[k][r["deck"]].update({str(x): y for x, y in v.items()})
    print(f"{len(files)} seats", dict(n))
    for k in ("act_layer", "act_level", "act_part", "act_lead", "prompt", "prompt_by", "aim", "replanned", "no adviser", "source", "trouble", "again", "keys"):
        print(f"\n== {k}")
        for d in sorted(n):
            t = sum(by[k][d].values()) or 1
            print(f"  {d:10}", ", ".join(f"{x} {y} ({100 * y / t:.0f}%)" for x, y in by[k][d].most_common(14)))
    print("\n== latency ms: median, 95%, 99%, max, total s a seat")
    for d in sorted(n):
        v = sorted(x for x, _ in lat[d])
        print(f"  {d:10}", *(round(v[min(len(v) - 1, int(q * len(v)))]) for q in (.5, .95, .99, 1)), round(sum(v) / 1000 / n[d], 1))
    if a.json:
        a.json.write_text(json.dumps({"seats": n, "counts": by}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
