"""Calibrate the goldfish keep plan's mulligan values (migration step MK, csi/handplan.py).

For each deck, random hands are drawn from the decklist (a seeded shuffle) and valued with ``handplan.hand_turns``;
a hand of k < 7 cards is a random seven with its London bottom chosen by ``handplan.bottom`` (the same evaluation
the pilot uses). The values are the expected own turn of the deck's goal under the keep policy that compares a hand
with the mulligan:

    V(4)     = E[U(h4)]                         (the floor keeps every four-card hand)
    V(k)     = E[U(h_k) if T(h_k) <= V(k-1) + margin else V(k-1)]     for k = 5, 6
    V(paid7) = the same with h7 and V(6)       (the second seven; its mulligan goes to six)
    V(free7) = the same with h7 and V(paid7)   (the first seven: the free mulligan)

T is the estimate the pilot sees (its bottom is chosen by it); U is the same hand valued over independent draws
(``salt="value"``), so that choosing the best bottom or the keep by a noisy estimate does not make the mulligan look
better than it is (the winner's curse).

The table is written to data/csi/keep-plan-table.json under "values" (keys "4", "5", "6", "paid7", "free7"), with
the sample size and the spread of T per size.

    python scripts/keep_plan_table.py [--decks bluefarm,kinnan,rogthras,sisay] [--hands 150] [--jobs 12]
    python scripts/keep_plan_table.py --from-samples --margin 0.25 --card 0.3   (values only, from the saved samples)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DECKS = ("bluefarm", "kinnan", "rogthras", "sisay")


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
            (cmd if sec == "Commander" else cards).extend([m.group(2)] * int(m.group(1)))
    return cards, cmd


def sample(deck: str, hands: int, seed: int) -> dict:
    """Raw samples for one deck and one seed: per hand size, the pilot's estimate T and the independent U."""
    from commander_lab.catalogue import Catalogue
    from commander_lab.agents.csi import handplan as H
    cat = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    cards, cmd = deck_lists(deck)
    plan = H.DeckPlan(cat, cards, cmd)
    rng = H._Shuffler(seed + sum(map(ord, deck)))
    t0 = time.time()
    T: dict[str, list[float]] = {"7": [], "6": [], "5": [], "4": []}
    U: dict[str, list[float]] = {"7": [], "6": [], "5": [], "4": []}
    for _ in range(hands):
        for k in (7, 6, 5, 4):
            lib = list(plan.cards)
            rng.shuffle(lib)
            seven = lib[:7]
            hand = list(seven)
            if k < 7:
                for c in H.bottom(plan, seven, 7 - k):
                    hand.remove(c)
            T[str(k)].append(H.hand_turns(plan, hand).turn)              # what the pilot sees (and bottoms by)
            U[str(k)].append(H.hand_turns(plan, hand, salt="value").turn)  # independent draws: no winner's curse
    return {"deck": deck, "seed": seed, "T": T, "U": U, "seconds": round(time.time() - t0, 1)}


def values(T: dict, U: dict, margin: float, card: float, free_margin: float | None = None) -> dict:
    """The policy's values from raw samples (see the module docstring); ``card`` turns per card under seven are
    added to every estimate (handplan.CARD_COST: the cards a first engine still needs for the win)."""
    def adj(k: str, xs: list[float]) -> list[float]:
        return [x + card * (7 - int(k)) for x in xs]

    def policy(k: str, nxt: float, m: float = margin) -> float:
        t, u = adj(k, T[k]), adj(k, U[k])
        return sum((b if a <= nxt + m else nxt) for a, b in zip(t, u)) / len(t)
    v4 = sum(adj("4", U["4"])) / len(U["4"])
    v5 = policy("5", v4)
    v6 = policy("6", v5)
    p7 = policy("7", v6)
    f7 = policy("7", p7, margin if free_margin is None else free_margin)
    return {"4": round(v4, 3), "5": round(v5, 3), "6": round(v6, 3), "paid7": round(p7, 3), "free7": round(f7, 3)}


def spread(xs: list[float]) -> dict:
    s = sorted(xs)
    return {"mean": round(sum(s) / len(s), 3), "p25": s[len(s) // 4], "median": s[len(s) // 2], "p75": s[3 * len(s) // 4]}


def main() -> int:
    from commander_lab.agents.csi.handplan import CARD_COST
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks", default=",".join(DECKS))
    ap.add_argument("--hands", type=int, default=150, help="random hands per size and deck")
    ap.add_argument("--chunks", type=int, default=3, help="processes per deck (hands are split between them)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--margin", type=float, default=0.25, help="csi_keep_plan_margin the policy is valued with")
    ap.add_argument("--free-margin", type=float, default=None, help="the free seven's margin (handplan.FREE_MARGIN)")
    ap.add_argument("--card", type=float, default=CARD_COST, help="turns per card under seven (handplan.CARD_COST)")
    ap.add_argument("--from-samples", action="store_true", help="recompute the values from the saved samples only")
    ap.add_argument("--out", default=str(ROOT / "data/csi/keep-plan-table.json"))
    ap.add_argument("--samples", default=str(ROOT / "data/csi/keep-plan-samples.json"))
    a = ap.parse_args()
    decks = [d for d in a.decks.split(",") if d]
    spath = Path(a.samples)
    raw = json.loads(spath.read_text(encoding="utf-8")) if spath.exists() else {}
    if not a.from_samples:
        per = -(-a.hands // a.chunks)
        jobs = [(d, per, a.seed + 1000 * i) for d in decks for i in range(a.chunks)]
        with ProcessPoolExecutor(max_workers=a.jobs) as ex:
            res = list(ex.map(sample, *zip(*jobs)))
        for d in decks:
            mine = [r for r in res if r["deck"] == d]
            raw[d] = {"T": {k: [x for r in mine for x in r["T"][k]] for k in ("7", "6", "5", "4")},
                      "U": {k: [x for r in mine for x in r["U"][k]] for k in ("7", "6", "5", "4")},
                      "seeds": [r["seed"] for r in mine], "seconds": max(r["seconds"] for r in mine)}
        spath.write_text(json.dumps(raw) + "\n", encoding="utf-8")
    out_path = Path(a.out)
    old = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    out = {"schema": "commander-lab/keep-plan-table/v1",
           "note": "scripts/keep_plan_table.py: expected own turn of each deck's goal (csi/handplan.py) under the "
                   "keep policy; 'values' are the mulligan's value from each hand size (raw samples: "
                   "keep-plan-samples.json)",
           "values": dict(old.get("values", {})), "detail": dict(old.get("detail", {}))}
    for d in decks:
        r = raw[d]
        fm = a.free_margin
        if fm is None:
            from commander_lab.agents.csi.handplan import FREE_MARGIN as fm
        out["values"][d] = values(r["T"], r["U"], a.margin, a.card, fm)
        out["detail"][d] = {"U": {k: spread(v) for k, v in r["U"].items()}, "hands": len(r["U"]["7"]),
                            "seeds": r["seeds"], "margin": a.margin, "card": a.card}
        print(d, out["values"][d], out["detail"][d]["U"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
