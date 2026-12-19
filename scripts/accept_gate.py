"""12-game goldfish acceptance helper (methodology v4, docs/briefs/training-methodology-v4.md section 3).

Replays the same goldfish games of one round layout on two builds and compares them with scripts/gate_compare.py:

    .venv\\Scripts\\python.exe scripts\\accept_gate.py --round tr-r08 --seed 1725 --number 8 ^
        --old-tree ..\\CommanderAILab-accOld --old-label tp-b9 --new-tree ..\\CommanderAILab-accNew --new-label tp-b10 ^
        [--targets Sisay] [--explained Kinnan:median] [--dry-run]

THE GAMES. The 12 goldfish games of a 24-game v4 round (`--size 24`, the default): gf-seen-single (3), gf-fresh-single (3),
gf-seen-dup (3 pairings) and gf-fresh-dup (3 pairings), with the round's seed and number, so a candidate is judged on the
very deals the accepted build played (or would play) in that round. `--cells` replaces the cell/group list (any cell ids or
group names `train_round.py --only` takes); `--size 48` takes the old layout's gf cells; `--games` keeps only those game
indices in the comparison (pairs are keyed by cell and index).

THE RUNS. Each build is a git worktree detached at its tag (given by path; the tool refuses a dirty or untagged tree unless
--no-tree-check). train_round.py (this checkout's layout code) is run with `--build-root <tree>`, round ids
`<round>-acc-<label>`, PYTHONHASHSEED=0 (deterministic replay, docs/performance/p9-reproducibility.md) and distinct port
bases (default 23000 and 26100: the bridge and health ranges follow `port % 1000`, so the two builds' sims use interleaved
offsets 0/200/400/600 and 100/300/500/700 and cannot meet). The two builds run in parallel (`--sequential` to run one
after the other, e.g. while other agents use the engine). Each tree's runs/ folder receives its own run.

THE RULES (parameters; defaults in brackets). Under deterministic replay the old build should replay itself, so any change
is the candidate's doing:
  * completeness: at least --min-pairs [12] decided pairs and no game-seed mismatch, else INCOMPLETE (exit 2);
  * per deck, wins may drop by at most --max-win-loss [0] and the median winning own turn may rise by at most
    --max-median-slower [0] turns (a deck with no wins in the new build but wins in the old fails the median too);
  * every --targets deck (the fix's decks) must not lose wins nor get slower (the same rules at zero tolerance) and, with
    --require-target-improvement, must win more games or win with a lower median or more wins by an earlier turn;
  * `--explained deck[:wins|median]` marks a failed rule as explained by the overseer (reported EXPLAINED, not FAIL).
The result is advisory: the overseer decides the final acceptance after reading the printed per-deck and per-game tables
(and the gate_compare report written next to them). Exit code: 0 pass, 1 fail, 2 incomplete or not runnable.
--dry-run prints every command and the rules and runs nothing (no git, no engine, no file written).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

GF_GROUPS_V4 = ["gf-seen-single", "gf-fresh-single", "gf-seen-dup", "gf-fresh-dup"]
GF_GROUPS_V3 = ["gf-seen-single", "gf-fresh-single", "gf-seen-dup", "gf-fresh-dup"]
SIMS_PER_BUILD = 4            # concurrent sims a build uses at --max-games 4 (single cell = 1 sim, dup = 1 sim each)


def slug(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9._]+", "-", label).strip("-")


def round_id(base: str, label: str) -> str:
    return f"{base}-acc-{slug(label)}"


def port_offsets(base: int, sims: int = SIMS_PER_BUILD) -> set[int]:
    return {(base + 200 * i) % 1000 for i in range(sims)}


def check_port_bases(old: int, new: int) -> str | None:
    """None when the two builds' sims cannot share a bridge or health port range, else the problem."""
    a, b = port_offsets(old), port_offsets(new)
    for x in a:
        for y in b:
            if min((x - y) % 1000, (y - x) % 1000) < 100:
                return (f"port bases {old} and {new}: offsets {sorted(a)} and {sorted(b)} (port % 1000) come within 100 "
                        f"of each other; choose bases whose offsets interleave, e.g. 23000 and 26100")
    return None


def train_round_cmd(py: str, a, tree: Path, label: str, port_base: int, cells: list[str]) -> list[str]:
    cmd = [py, str(HERE / "train_round.py"), "--build-root", str(tree), "--round", round_id(a.round, label),
           "--seed", str(a.seed), "--number", str(a.number), "--size", str(a.size), "--only", ",".join(cells),
           "--port-base", str(port_base), "--max-games", str(a.max_games)]
    if a.eval:
        cmd.append("--eval")
    return cmd


def gate_cmd(py: str, a) -> list[str]:
    return [py, str(HERE / "gate_compare.py"), "--old", str(a.old_tree / "runs" / round_id(a.round, a.old_label)),
            "--new", str(a.new_tree / "runs" / round_id(a.round, a.new_label)), "--mode", "gf"]


def shell(cmd: list[str]) -> str:
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)


# ---------------------------------------------------------------- the rules (pure; tested without games)

DEFAULT_RULES = {"min_pairs": 12, "max_win_loss": 0, "max_median_slower": 0.0, "targets": [], "explained": [],
                 "require_target_improvement": False}


def _explained(rules: dict, deck: str, kind: str) -> bool:
    return any(e == deck or e == f"{deck}:{kind}" for e in rules.get("explained", []))


def evaluate(rep: dict, rules: dict | None = None) -> dict:
    """rep is gate_compare.build()'s report. Returns {"verdict": pass|fail|incomplete, "checks": [...], "decks": {...}}."""
    r = dict(DEFAULT_RULES, **(rules or {}))
    info = rep["pairing"]
    checks: list[dict] = []

    def add(name: str, status: str, detail: str):
        checks.append({"check": name, "status": status, "detail": detail})

    if info["compared"] < r["min_pairs"]:
        add("completeness", "incomplete", f"{info['compared']} decided pairs, need {r['min_pairs']} "
            f"({len(info['undecided_in_one_build'])} undecided in one build, {info['not_in_new']} missing from new, "
            f"{info['not_in_old']} missing from old)")
    else:
        add("completeness", "pass", f"{info['compared']} decided pairs")
    if info["seed_mismatch"]:
        add("same deals", "incomplete", f"game-seed mismatch in {info['seed_mismatch']}: not the same deals")
    else:
        add("same deals", "pass", "game seeds equal in every pair")
    old, new = rep["decks"]["old"], rep["decks"]["new"]
    decks: dict = {}
    for d in sorted(set(old) | set(new)):
        o, n = old.get(d), new.get(d)
        if not (o and n):
            continue
        lost = o["wins"] - n["wins"]
        mo, mn = o["median"], n["median"]
        slower = None
        if mo is not None:
            slower = (float("inf") if mn is None else mn - mo)
        target = d in r["targets"]
        tol_w = 0 if target else r["max_win_loss"]
        tol_m = 0 if target else r["max_median_slower"]
        decks[d] = {"seats": n["seats"], "wins_old": o["wins"], "wins_new": n["wins"], "turns_old": o["turns"],
                    "turns_new": n["turns"], "median_old": mo, "median_new": mn, "target": target}
        wst = "pass" if lost <= tol_w else ("explained" if _explained(r, d, "wins") else "fail")
        add(f"{d} wins", wst, f"{o['wins']} -> {n['wins']} (lost {max(lost, 0)}, allowed {tol_w})")
        if slower is None:
            add(f"{d} median", "pass", "no wins in the old build: nothing to be slower than")
        else:
            mst = "pass" if slower <= tol_m else ("explained" if _explained(r, d, "median") else "fail")
            add(f"{d} median", mst, f"{mo} -> {mn if mn is not None else 'no wins'} (allowed +{tol_m})")
        if target and r["require_target_improvement"]:
            earlier = n["wins"] >= o["wins"] and sorted(n["turns"]) < sorted(o["turns"])
            better = n["wins"] > o["wins"] or (mn is not None and (mo is None or mn < mo)) or earlier
            add(f"{d} target improves", "pass" if better else ("explained" if _explained(r, d, "improve") else "fail"),
                f"wins {o['wins']} -> {n['wins']}, median {mo} -> {mn}")
    for t in r["targets"]:
        if t not in decks:
            add(f"{t} target", "incomplete", "deck is not in the compared games")
    bad_games = [g for g in rep["games"] if g["result"] in ("slower", "different winner")]
    add("games slower or won by another deck (information)", "info",
        "; ".join(f"{g['cell']}#{g['game_index']}: {g['result']} ({g['old_winner']} T{g['old_own_turn']} -> "
                  f"{g['new_winner']} T{g['new_own_turn']})" for g in bad_games) or "none")
    sm = rep.get("summary", {})
    add("replay determinism (information)", "info",
        f"{sm.get('identical_decisions', 0)} pairs with identical decision streams, {sm.get('diverged', 0)} diverged")
    st = {c["status"] for c in checks}
    verdict = "incomplete" if "incomplete" in st else ("fail" if "fail" in st else "pass")
    return {"verdict": verdict, "rules": r, "checks": checks, "decks": decks}


def render(rep: dict, res: dict, a=None) -> str:
    L = ["# Goldfish acceptance (12 games, two builds)", ""]
    if a is not None:
        L.append(f"old `{a.old_label}` ({a.old_tree}) vs new `{a.new_label}` ({a.new_tree}); round {a.round} "
                 f"seed {a.seed} number {a.number}")
        L.append("")
    L += ["| deck | wins old -> new | win turns old | win turns new | median old -> new |", "|---|---|---|---|---|"]
    for d, x in res["decks"].items():
        L.append(f"| {d}{' (target)' if x['target'] else ''} | {x['wins_old']}/{x['seats']} -> {x['wins_new']}/{x['seats']} | "
                 f"{x['turns_old']} | {x['turns_new']} | {x['median_old']} -> {x['median_new']} |")
    L += ["", "Pair results:", "", "| cell | idx | old | new | result |", "|---|---|---|---|---|"]
    for g in rep["games"]:
        L.append(f"| {g['cell']} | {g['game_index']} | {g['old_winner']} T{g['old_own_turn']} | "
                 f"{g['new_winner']} T{g['new_own_turn']} | {g['result']} |")
    L += ["", "Rules:", ""]
    for c in res["checks"]:
        L.append(f"- [{c['status'].upper()}] {c['check']}: {c['detail']}")
    L += ["", f"**Summary: {res['verdict'].upper()}** (advisory; the overseer decides the final acceptance).", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- running

def tree_problem(tree: Path, label: str) -> str | None:
    def git(*x: str) -> str:
        return subprocess.run(["git", "-C", str(tree), *x], capture_output=True, text=True).stdout.strip()
    if not tree.exists():
        return f"{tree} does not exist"
    if git("status", "--porcelain", "--untracked-files=no"):
        return f"{tree} has uncommitted changes"
    tags = git("tag", "--points-at", "HEAD").split()
    if label not in tags:
        return f"{tree} HEAD carries tags {tags or 'none'}, not {label!r}"
    if git("symbolic-ref", "-q", "HEAD"):
        return f"{tree} is on a branch; detach it at the tag"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--round", required=True, help="round id the games come from; builds run as <round>-acc-<label>")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--number", type=int, required=True)
    ap.add_argument("--size", type=int, choices=(24, 48), default=24)
    ap.add_argument("--eval", action="store_true", help="use the eval layout's goldfish cells")
    ap.add_argument("--cells", help="comma-separated cell ids or groups (default: the layout's four gf groups)")
    ap.add_argument("--games", help="comma-separated game indices to compare (default all)")
    ap.add_argument("--old-tree", type=lambda p: Path(p).resolve(), required=True)
    ap.add_argument("--new-tree", type=lambda p: Path(p).resolve(), required=True)
    ap.add_argument("--old-label", required=True, help="tag the old tree is detached at, e.g. tp-b9")
    ap.add_argument("--new-label", required=True)
    ap.add_argument("--old-port-base", type=int, default=23000)
    ap.add_argument("--new-port-base", type=int, default=26100)
    ap.add_argument("--max-games", type=int, default=4)
    ap.add_argument("--sequential", action="store_true")
    ap.add_argument("--skip-run", action="store_true", help="compare runs already played")
    ap.add_argument("--no-tree-check", action="store_true")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", type=Path, help="prefix for <out>.md/.json (default: <new-tree>/runs/<round>-accept-<new>-vs-<old>)")
    ap.add_argument("--min-pairs", type=int, default=DEFAULT_RULES["min_pairs"])
    ap.add_argument("--max-win-loss", type=int, default=0)
    ap.add_argument("--max-median-slower", type=float, default=0.0)
    ap.add_argument("--targets", default="", help="comma-separated decks the fix targets")
    ap.add_argument("--require-target-improvement", action="store_true")
    ap.add_argument("--explained", default="", help="comma-separated deck[:wins|median|improve] failures the overseer explained")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cells = [x.strip() for x in a.cells.split(",")] if a.cells else list(GF_GROUPS_V4 if a.size == 24 else GF_GROUPS_V3)
    if a.eval:
        cells = [x.strip() for x in a.cells.split(",")] if a.cells else ["gf-eval-single", "gf-eval-dup"]
    rules = {"min_pairs": a.min_pairs, "max_win_loss": a.max_win_loss, "max_median_slower": a.max_median_slower,
             "targets": [x for x in a.targets.split(",") if x], "explained": [x for x in a.explained.split(",") if x],
             "require_target_improvement": a.require_target_improvement}
    py = a.python
    bad = check_port_bases(a.old_port_base, a.new_port_base)
    if bad:
        print(f"ERROR: {bad}", file=sys.stderr)
        return 2
    cmds = {"old": train_round_cmd(py, a, a.old_tree, a.old_label, a.old_port_base, cells),
            "new": train_round_cmd(py, a, a.new_tree, a.new_label, a.new_port_base, cells)}
    env_note = "PYTHONHASHSEED=0 COMMANDER_LAB_DETERMINISTIC=1"
    if a.dry_run:
        print("DRY RUN: nothing is run, no git, no engine, no file written.\n")
        for side in ("old", "new"):
            tree, label = getattr(a, f"{side}_tree"), getattr(a, f"{side}_label")
            print(f"[{side}] check: {tree} is clean, detached, and HEAD carries tag {label}")
            print(f"[{side}] cwd {HERE.parent}  env {env_note}\n    {shell(cmds[side])}")
        print(f"[order] {'one after the other' if a.sequential else 'in parallel'}")
        print(f"[compare] {shell(gate_cmd(py, a))}")
        print(f"[rules] {json.dumps(rules)}")
        print("The overseer decides the final acceptance.")
        return 0
    if not a.skip_run:
        if not a.no_tree_check:
            for side in ("old", "new"):
                p = tree_problem(getattr(a, f"{side}_tree"), getattr(a, f"{side}_label"))
                if p:
                    print(f"ERROR: {p}", file=sys.stderr)
                    return 2
        # exact replays: fixed string hashing, and no wall-clock limit deciding a game action (commander_lab/replay_mode.py)
        env = dict(os.environ, PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
        procs = []
        for side in ("old", "new"):
            print(f"[{side}] {shell(cmds[side])}", flush=True)
            p = subprocess.Popen(cmds[side], cwd=ROOT, env=env)
            if a.sequential:
                p.wait()
            procs.append((side, p))
        for side, p in procs:
            rc = p.wait()
            if rc:
                print(f"WARNING: the {side} run exited {rc}", file=sys.stderr)
    import gate_compare
    if a.games:
        keep = {int(x) for x in a.games.split(",")}
        orig_load = gate_compare.load_round
        gate_compare.load_round = lambda path: [r for r in orig_load(path) if r.get("game_index") in keep]
    rep = gate_compare.build(a.old_tree / "runs" / round_id(a.round, a.old_label),
                             a.new_tree / "runs" / round_id(a.round, a.new_label), "gf")
    res = evaluate(rep, rules)
    text = render(rep, res, a)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    out = a.out or a.new_tree / "runs" / f"{a.round}-accept-{slug(a.new_label)}-vs-{slug(a.old_label)}"
    out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{out}.md").write_text(gate_compare.markdown(rep) + "\n\n" + text, encoding="utf-8")
    Path(f"{out}.json").write_text(json.dumps({"result": res, "report": rep}, indent=1), encoding="utf-8")
    print(f"written {out}.md and .json")
    return {"pass": 0, "fail": 1, "incomplete": 2}[res["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
