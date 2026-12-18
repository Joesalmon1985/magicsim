"""Measures the opening-hand decisions recorded by scripts/keep_extract.py and replays the keep rule over them.

    python scripts/keep_replay.py SEATS.json                (prints the tables; no games are run)
"""
from __future__ import annotations

import collections
import json
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from commander_lab.agents.csi.keep import KeepRule  # noqa: E402
from commander_lab.catalogue import Catalogue  # noqa: E402


def deck_lists(deck: str) -> tuple[list[str], list[str]]:
    cards, cmd, sec = [], [], None
    for line in (ROOT / f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line in ("Commander", "Deck"):
            sec = line
            continue
        m = re.match(r"(\d+) (.+)", line)
        if m:
            (cmd if sec == "Commander" else cards).append(m.group(2))
    return cards + cmd, cmd


def rules(catalogue) -> dict[str, KeepRule]:
    out = {}
    for d in ("bluefarm", "kinnan", "rogthras", "sisay"):
        cards, cmd = deck_lists(d)
        out[d] = KeepRule(catalogue, cards, cmd)
    return out


def final_hand(r):
    keeps = [m for m in r["mulls"] if m["answer"] == "no"]
    return keeps[-1] if keeps else None


def main(path: str) -> None:
    cat = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    KR = rules(cat)
    R = json.loads(Path(path).read_text(encoding="utf-8"))
    fm = lambda x: f"{x:.1f}" if x is not None else "-"
    print("== A. kept hands of six or seven cards, by mana lands (rule's count) ==")
    agg = collections.defaultdict(list)
    for r in R:
        k = final_hand(r)
        if not k or len(k["hand"]) < 6:
            continue
        rep = KR[r["deck"]].analyse(k["hand"])
        r["_rep"] = rep
        agg[(r["deck"], min(rep.lands, 4))].append(r)
    print("deck  lands | seats distinct | land2<=T3  land3<=T4 | mv4<=4  mv4 mean | cmd cast | win")
    for key in sorted(agg):
        rs = agg[key]
        dist = len({tuple(sorted(x["mulls"][-1]["hand"])) for x in rs})
        l2 = sum(1 for x in rs if x["land2"] and x["land2"] <= 3) / len(rs)
        l3 = sum(1 for x in rs if x["land3"] and x["land3"] <= 4) / len(rs)
        low = sum(1 for x in rs if x["mv4"] <= 4) / len(rs)
        cm = sum(1 for x in rs if x["cmd_turn"] and x["cmd_turn"] <= 4) / len(rs)
        print(f"{key[0]:9}{key[1]:>3} | {len(rs):4} {dist:4} | {l2:6.0%} {l3:8.0%} | {low:6.0%} {st.mean(x['mv4'] for x in rs):7.1f} | {cm:6.0%} | {sum(x['won'] for x in rs)/len(rs):4.0%}")

    print()
    print("== B. kept hands of six or seven cards, by the rule's verdict (outcomes are the same seat's, never fed to the rule) ==")
    grp = collections.defaultdict(list)
    for r in R:
        k = final_hand(r)
        if not k or len(k["hand"]) < 6:
            continue
        v = KR[r["deck"]].decide(k["hand"])
        grp[(r["deck"], v.level if v and v.mulligan else "ok")].append(r)
    print("deck       verdict   | seats distinct | land2<=T3 land3<=T4 | no spell by T3 | mv4 mean | cmd<=T4 | win")
    for key in sorted(grp):
        rs = grp[key]
        dist = len({tuple(sorted(x["mulls"][-1]["hand"])) for x in rs})
        l2 = sum(1 for x in rs if x["land2"] and x["land2"] <= 3) / len(rs)
        l3 = sum(1 for x in rs if x["land3"] and x["land3"] <= 4) / len(rs)
        low = sum(1 for x in rs if x["casts4"] == 0) / len(rs)
        cm = sum(1 for x in rs if x["cmd_turn"] and x["cmd_turn"] <= 4) / len(rs)
        print(f"{key[0]:9} {key[1]:9} | {len(rs):4} {dist:4} | {l2:6.0%} {l3:8.0%} | {low:8.0%} | {st.mean(x['mv4'] for x in rs):7.1f} | {cm:6.0%} | {sum(x['won'] for x in rs)/len(rs):4.0%}")
    print()
    print("== C. mulligan decisions (every prompt): what was thrown back, and where the seat ended ==")
    mg = collections.defaultdict(list)
    for r in R:
        end = len(final_hand(r)["hand"])
        for m in r["mulls"]:
            if m["answer"] == "yes":
                rep = KR[r["deck"]].analyse(m["hand"])
                mg[(r["deck"], len(m["hand"]), min(rep.lands, 4))].append((end, r["won"], KR[r["deck"]].decide(m["hand"])))
    print("deck       size lands | thrown | ended on (mean) | would the rule have kept it")
    for key in sorted(mg):
        v = mg[key]
        kept = sum(1 for x in v if x[2] is not None and not x[2].mulligan)
        print(f"{key[0]:9} {key[1]:4} {key[2]:5} | {len(v):6} | {st.mean(x[0] for x in v):6.1f} | {kept}")
    print()
    print("== D. replay of every recorded decision (the rule's explicit verdict versus the recorded answer) ==")
    cnt = collections.Counter()
    ex = collections.defaultdict(list)
    for r in R:
        for m in r["mulls"]:
            v = KR[r["deck"]].decide(m["hand"], m["message"].startswith("Mulligan for free"))
            old = m["answer"] == "yes"
            if v is None or v.mulligan == old:
                kind = "unchanged"
            else:
                kind = "keep->mulligan" if v.mulligan else "mulligan->keep"
                ex[(r["deck"], kind)].append((v.level, m["hand"], m["message"][:20]))
            cnt[(r["deck"], kind)] += 1
    for d in ("bluefarm", "kinnan", "rogthras", "sisay"):
        print(d, {k[1]: v for k, v in cnt.items() if k[0] == d}, "total", sum(v for k, v in cnt.items() if k[0] == d))
    levels = collections.Counter((k[0], e[0]) for k, es in ex.items() for e in es)
    print(dict(levels))


if __name__ == "__main__":
    main(sys.argv[1])
