"""What a tournament (train_round.py --layout eval60) shows, alone and against its frozen arms, with the noise beside it.

    python scripts/tournament.py ev-1 [--old ev-1-old] [--lone-new ev-1-lone-new] [--lone-old ev-1-lone-old] [--runs-dir DIR] [--out page.md]
    python scripts/tournament.py --commands ev-1 --seed 1761 --number 23 --frozen r18

The arms play the same deals in the same seats:

    ev-1            all four seats today's pilots                       60 games
    --old           all four seats the frozen build                     60 games
    --lone-new      one of today's pilots against three frozen ones     30 of those deals
    --lone-old      one frozen pilot against three of today's           the same 30 deals, the same odd seat

What each can show. At a table of equals somebody wins, so ``ev-1`` and ``--old`` say how the decks share the wins and how fast, never
that the pilots got better. The mixed tables do: in ``--lone-new`` one seat of an ``--old`` game changes from old to new, in
``--lone-old`` one seat of an ``ev-1`` game from new to old. So every mixed game has a twin with the same deal, and 60 pairs answer one
question: does the seat win more often with the new pilot? The two pairs of one deal are not independent, so the test is made on deals.

Writes runs/<round>/stats/tournament.json; the page goes to stdout or --out.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

GAME_MIN = 4.0           # an interactive game, and the games at once: the estimate --commands prints
AT_ONCE = 3
ARMS = (("new", "all today's"), ("old", "all frozen"), ("lone_new", "one new, three old"), ("lone_old", "one old, three new"))


# ---------------------------------------------------------------- figures

def interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% Wilson interval of k wins in n games."""
    if not n:
        return 0.0, 1.0
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def sign_test(up: int, down: int) -> float:
    """The chance of a split at least this uneven when neither side is better (exact, two-sided)."""
    n, k = up + down, max(up, down)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2**n) if n else 1.0


def share(k: int, n: int) -> str:
    lo, hi = interval(k, n)
    return f"{k} of {n} ({100 * k / n:.0f}%, {100 * lo:.0f}-{100 * hi:.0f}%)" if n else "0 of 0"


# ---------------------------------------------------------------- reading

def load(runs: Path, rid: str) -> dict:
    """An arm: {"manifest", "games": cell -> {deck by seat, builds, winner deck or None, turns, minutes}, "problems"}."""
    man = json.loads((runs / rid / "manifest.json").read_text(encoding="utf-8"))
    if man.get("layout") != "eval60":
        raise SystemExit(f"{rid} is not a tournament (layout {man.get('layout')})")
    games, problems = {}, []
    for g in man["games"]:
        builds = g.get("seat_builds") or [None] * 4
        found = []
        for d in sorted((runs / g["run_id"]).glob("20*")):
            try:
                rec = json.loads((d / "game.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if rec.get("finished_at"):
                found.append((d, rec))
        if not found:
            problems.append(f"{g['cell']}: not played")
            continue
        d, rec = found[-1]
        if rec.get("status") != "completed":
            problems.append(f"{g['cell']}: {rec.get('status')} ({rec.get('termination_reason')})")
            continue
        if rec.get("game_seed") != g["game_seed"] or [s["name"] for s in rec["seats"]] != g["seats"]:
            problems.append(f"{g['cell']}: not the deal or the seats of the manifest; left out")
            continue
        try:
            stats = json.loads((d / "agents.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            stats = {}
        played = [(stats.get(str(i)) or {}).get("build") for i in range(4)]
        if any(builds) and any((played[i] != b) if b else not str(played[i]).startswith("this tree") for i, b in enumerate(builds)):
            problems.append(f"{g['cell']}: played by {played}, not by {builds}; left out")
            continue
        w = rec.get("winner_seat")
        games[g["cell"]] = {"seed": g["game_seed"], "decks": list(g["seats"]), "builds": builds, "odd": g.get("odd_seat"),
                            "winner": w, "turns": rec.get("turns"), "min": ((rec.get("perf") or {}).get("active_s") or 0) / 60,
                            "app": rec.get("app_version")}
    return {"id": rid, "manifest": man, "games": games, "problems": problems}


def deck_table(games: dict) -> dict:
    """Wins and games by deck, in all, by seat and by set of decks."""
    out: dict = {"deck": {}, "seat": {}, "set": {}, "deck_seat": {}}

    def add(kind: str, key: str, won: bool) -> None:
        c = out[kind].setdefault(key, [0, 0])
        c[0] += won
        c[1] += 1
    for g in games.values():
        for s, d in enumerate(g["decks"]):
            won = g["winner"] == s
            add("deck", d, won)
            add("seat", str(s + 1), won)
            add("deck_seat", f"{d} {s + 1}", won)
            add("set", " + ".join(sorted(g["decks"])) + " | " + d, won)
    return out


def twins(lone: dict, base: dict, sign: int) -> list[dict]:
    """The odd seat of each mixed game beside the same seat of the same deal in ``base``. ``sign`` 1: the odd pilot is the new
    one; -1: the old one. ``gain``: 1 when only the new pilot won that seat, -1 when only the old one did, else 0."""
    out = []
    for cell, g in lone["games"].items():
        b = base["games"].get(cell)
        if b is None:
            continue
        if (b["seed"], b["decks"]) != (g["seed"], g["decks"]):
            raise SystemExit(f"{cell}: {lone['id']} and {base['id']} did not play the same deal")
        s = g["odd"]
        out.append({"cell": cell, "deck": g["decks"][s], "seat": s + 1, "odd_won": g["winner"] == s, "base_won": b["winner"] == s,
                    "gain": sign * ((g["winner"] == s) - (b["winner"] == s))})
    return out


def judge(pairs: list[dict]) -> dict:
    """Pairs, and the test on deals: a deal counts once, by the sum of its pairs."""
    by_deal: Counter = Counter()
    for p in pairs:
        by_deal[p["cell"]] += p["gain"]
    up, down = sum(v > 0 for v in by_deal.values()), sum(v < 0 for v in by_deal.values())
    new = sum((p["odd_won"] if p["sign"] == 1 else p["base_won"]) for p in pairs)
    old = sum((p["base_won"] if p["sign"] == 1 else p["odd_won"]) for p in pairs)
    return {"pairs": len(pairs), "new_wins": new, "old_wins": old, "only_new": sum(p["gain"] > 0 for p in pairs),
            "only_old": sum(p["gain"] < 0 for p in pairs), "deals": len(by_deal), "deals_new": up, "deals_old": down, "p": sign_test(up, down)}


def analyse(arms: dict[str, dict | None]) -> dict:
    out: dict = {"arms": {}, "mixed": None}
    for key, _ in ARMS:
        a = arms.get(key)
        if a is None:
            continue
        g = a["games"]
        turns = [x["turns"] for x in g.values() if x["turns"]]
        out["arms"][key] = {"round": a["id"], "planned": len(a["manifest"]["games"]), "played": len(g), "problems": a["problems"],
                            "no_winner": sum(x["winner"] is None for x in g.values()), "turns_median": median(turns) if turns else None,
                            "minutes_a_game": round(mean([x["min"] for x in g.values()]), 1) if g else None,
                            "builds": sorted({x["app"] for x in g.values() if x["app"]}), **deck_table(g)}
    for key, sign in (("lone_new", 1), ("lone_old", -1)):
        if arms.get(key):
            g = arms[key]["games"]
            out["arms"][key]["odd"] = [sum(x["winner"] == x["odd"] for x in g.values()), len(g)]
    pairs = []
    for key, base, sign in (("lone_new", "old", 1), ("lone_old", "new", -1)):
        if arms.get(key) and arms.get(base):
            pairs += [dict(p, sign=sign, arm=key) for p in twins(arms[key], arms[base], sign)]
    if pairs:
        out["mixed"] = {"all": judge(pairs), "by_arm": {k: judge([p for p in pairs if p["arm"] == k]) for k in sorted({p["arm"] for p in pairs})},
                        "by_deck": {d: judge([p for p in pairs if p["deck"] == d]) for d in sorted({p["deck"] for p in pairs})}, "pairs": pairs}
    if arms.get("new") and arms.get("old"):
        a, b, same = arms["new"]["games"], arms["old"]["games"], {}
        for c in sorted(set(a) & set(b)):
            if (a[c]["seed"], a[c]["decks"]) != (b[c]["seed"], b[c]["decks"]):
                raise SystemExit(f"{c}: the two arms did not play the same deal")
            for s, d in enumerate(a[c]["decks"]):
                k = same.setdefault(d, [0, 0, 0, 0])            # won in both, only with new pilots, only with old ones, in neither
                x, y = a[c]["winner"] == s, b[c]["winner"] == s
                k[0 if x and y else 1 if x else 2 if y else 3] += 1
        out["same_deals"] = same
        turns = [(a[c]["turns"], b[c]["turns"]) for c in set(a) & set(b) if a[c]["turns"] and b[c]["turns"]]
        out["turns"] = {"deals": len(turns), "new_faster": sum(x < y for x, y in turns), "old_faster": sum(x > y for x, y in turns),
                        "p": sign_test(sum(x < y for x, y in turns), sum(x > y for x, y in turns))}
    return out


# ---------------------------------------------------------------- the page

def page(res: dict, seed_note: str = "") -> str:
    out = [f"# Tournament {res['arms']['new']['round']}", ""]
    if seed_note:
        out += [seed_note, ""]
    out += ["Percentages carry their 95% interval. An even share at a table of four is 25%.", "",
            "| arm | round | finished | no winner | median last turn | minutes a game |", "|---|---|---|---|---|---|"]
    for key, name in ARMS:
        a = res["arms"].get(key)
        if a:
            out.append(f"| {name} | {a['round']} | {a['played']} of {a['planned']} | {a['no_winner']} | {a['turns_median']} | {a['minutes_a_game']} |")
    for a in res["arms"].values():
        if a["problems"]:
            out += ["", f"Left out of {a['round']}: " + "; ".join(a["problems"])]
    trees = sorted({b for k, x in res["arms"].items() if k != "old" for b in x["builds"]})
    if len(trees) > 1:
        out += ["", f"WARNING: today's pilots were not the same in every arm ({', '.join(trees)}); the pairs below compare more than one change."]
    m = res["mixed"]
    out += ["", "## Is the new pilot better?", ""]
    if m:
        j = m["all"]
        out += [f"The same seat of the same deal, once with the new pilot and once with the old one, everything else equal: {j['pairs']} pairs on "
                f"{j['deals']} deals.", "",
                f"- New pilot won the seat in {share(j['new_wins'], j['pairs'])}, old pilot in {share(j['old_wins'], j['pairs'])}.",
                f"- Only the new one won: {j['only_new']}; only the old one: {j['only_old']}. By deal: {j['deals_new']} for the new, {j['deals_old']} "
                f"for the old; a split this uneven comes by chance with probability {j['p']:.2f}.",
                f"- **{verdict(j)}**", "",
                "| | pairs | new won | old won | only new | only old | chance |", "|---|---|---|---|---|---|---|"]
        names = dict(ARMS)
        for k, x in [(names[k], x) for k, x in m["by_arm"].items()] + list(m["by_deck"].items()):
            out.append(f"| {k} | {x['pairs']} | {x['new_wins']} | {x['old_wins']} | {x['only_new']} | {x['only_old']} | {x['p']:.2f} |")
        out += ["", "The rows by deck have about ten pairs each: they point at games to read, they prove nothing."]
    else:
        out.append("Not answered: no mixed tables with their all-old or all-new twins were given. Wins at a table of equals cannot show it.")
    for key in ("lone_new", "lone_old"):
        if key in res["arms"]:
            k, n = res["arms"][key]["odd"]
            out += ["", f"{dict(ARMS)[key]}: the odd pilot won {share(k, n)} against 25%."]
    out += ["", "## How the decks share the wins", "", "| deck | " + " | ".join(n for k, n in ARMS[:2] if k in res["arms"]) + " |",
            "|---|" + "---|" * sum(k in res["arms"] for k, _ in ARMS[:2])]
    for d in sorted(res["arms"]["new"]["deck"]):
        out.append(f"| {d} | " + " | ".join(share(*res["arms"][k]["deck"].get(d, (0, 0))) for k, _ in ARMS[:2] if k in res["arms"]) + " |")
    if "same_deals" in res:
        out += ["", "The same deals, all new against all old. This shows a shift between decks, not better play.", "",
                "| deck | won in both | only with new pilots | only with old ones | in neither | chance |", "|---|---|---|---|---|---|"]
        for d, (a, b, c, e) in sorted(res["same_deals"].items()):
            out.append(f"| {d} | {a} | {b} | {c} | {e} | {sign_test(b, c):.2f} |")
        t = res["turns"]
        out += ["", f"Length of the game: the new pilots' ended in an earlier turn on {t['new_faster']} of {t['deals']} deals, the old ones' on "
                f"{t['old_faster']} (chance {t['p']:.2f})."]
    new = res["arms"]["new"]
    out += ["", "## By seat (today's pilots)", "", "| | seat 1 | seat 2 | seat 3 | seat 4 |", "|---|---|---|---|---|",
            "| all decks | " + " | ".join(share(*new["seat"].get(str(s), (0, 0))) for s in range(1, 5)) + " |"]
    for d in sorted(new["deck"]):
        out.append(f"| {d} | " + " | ".join("{} of {}".format(*new["deck_seat"].get(f"{d} {s}", (0, 0))) for s in range(1, 5)) + " |")
    out += ["", "## By set of decks (today's pilots)", "", "Wins in the set's four games; four games decide nothing.", "", "| set | wins |", "|---|---|"]
    sets: dict[str, list[str]] = {}
    for key, (k, _) in sorted(new["set"].items()):
        name, d = key.split(" | ")
        sets.setdefault(name, []).append(f"{d} {k}")
    out += [f"| {k} | {', '.join(v)} |" for k, v in sets.items()]
    lo, hi = interval(15, 60)
    out += ["", "## How much noise there is", "",
            f"- A deck has 40 games in an arm. A true share of 25% shows as anything from {100 * interval(10, 40)[0]:.0f}% to {100 * interval(10, 40)[1]:.0f}%; "
            "two decks whose intervals overlap widely are not told apart.",
            f"- 60 pairs: a pilot that wins 25% shows as {100 * lo:.0f}% to {100 * hi:.0f}%. Only a large gain can be proved here; a small one needs several "
            "tournaments, and their pairs may be added up when the frozen build is the same.",
            "- Six decks and four seats give many comparisons: one in twenty looks remarkable by chance alone.",
            "- A win says nothing about how well it was played; the decision-quality figures are in the scorecard."]
    return "\n".join(out) + "\n"


def verdict(j: dict) -> str:
    if j["p"] < 0.05:
        return f"The {'new' if j['deals_new'] > j['deals_old'] else 'old'} pilot is better on these deals, beyond what chance explains."
    lead = j["deals_new"] - j["deals_old"]
    return "Not decided: " + ("no lead" if not lead else f"the {'new' if lead > 0 else 'old'} pilot leads by {abs(lead)} deals") + ", which chance explains well enough."


def commands(rid: str, seed: int, number: int, frozen: str, at_once: int) -> str:
    base = f".venv/Scripts/python scripts/train_round.py --seed {seed} --number {number} --layout eval60 --max-games {at_once}"
    rows, total = [], 0.0
    for name, games, extra in ((rid, 60, ""), (f"{rid}-old", 60, f" --frozen {frozen}"), (f"{rid}-lone-new", 30, f" --frozen {frozen} --odd new"),
                               (f"{rid}-lone-old", 30, f" --frozen {frozen} --odd old")):
        t = games * GAME_MIN / at_once
        total += t
        rows.append(f"{base} --round {name}{extra}      # {games} games, about {t:.0f} min")
    rows += [f"# all four arms: about {total / 60:.1f} h at {at_once} games at once and {GAME_MIN:g} min a game (an estimate, not measured)",
             f".venv/Scripts/python scripts/tournament.py {rid} --old {rid}-old --lone-new {rid}-lone-new --lone-old {rid}-lone-old"]
    return "\n".join(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--old", help="the round with the frozen build in all seats")
    ap.add_argument("--lone-new", help="the round with one new pilot against three old ones")
    ap.add_argument("--lone-old", help="the round with one old pilot against three new ones")
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path, help="write the page here instead of stdout")
    ap.add_argument("--commands", action="store_true", help="print how to play the four arms, and how long each takes; read nothing")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--number", type=int)
    ap.add_argument("--frozen")
    ap.add_argument("--at-once", type=int, default=AT_ONCE)
    a = ap.parse_args()
    if a.commands:
        if None in (a.seed, a.number, a.frozen):
            raise SystemExit("--commands needs --seed, --number and --frozen")
        print(commands(a.round, a.seed, a.number, a.frozen, a.at_once))
        return 0
    arms = {"new": load(a.runs_dir, a.round)}
    for key, rid in (("old", a.old), ("lone_new", a.lone_new), ("lone_old", a.lone_old)):
        if not rid:
            continue
        arms[key] = load(a.runs_dir, rid)
        man, odd = arms[key]["manifest"], {"old": None, "lone_new": "new", "lone_old": "old"}[key]
        if man["seed"] != arms["new"]["manifest"]["seed"] or not man.get("frozen") or man.get("odd") != odd:
            raise SystemExit(f"{rid} is not the {dict(ARMS)[key]!r} arm of {a.round} (seed {man['seed']}, frozen {man.get('frozen')}, odd {man.get('odd')})")
    if arms["new"]["manifest"].get("frozen"):
        raise SystemExit(f"{a.round} was played by the frozen build {arms['new']['manifest']['frozen']}")
    if len({x["manifest"]["frozen"] for k, x in arms.items() if k != "new"}) > 1:
        raise SystemExit("the arms were played by different frozen builds")
    if not arms["new"]["games"]:
        raise SystemExit(f"no finished game in {a.round}: {'; '.join(arms['new']['problems'][:3])}")
    from commander_lab.held_out import register

    seed = arms["new"]["manifest"]["seed"]
    spent = any(r.spent for r in register() if seed in r.seeds)
    note = f"Seed {seed}" + (" was already spent when this page was made: no measure of unseen deals." if spent else
                             ", unseen until now. Once this page has been read for fixes, mark the seed spent in docs/cedh/seeds.md.")
    if len(arms) > 1:
        note += f" Frozen build: {next(x['manifest']['frozen'] for k, x in arms.items() if k != 'new')}."
    res = analyse(arms)
    stats = a.runs_dir / a.round / "stats"
    stats.mkdir(exist_ok=True)
    (stats / "tournament.json").write_text(json.dumps({"seed": seed, "spent": spent, **res}, indent=1), encoding="utf-8")
    text = page(res, note)
    if a.out:
        a.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
