"""Runs the library of gameplay scenarios: scenarios/regression (format in its README) and the older boards in scenarios/<deck>/.

    python scripts/scenario_suite.py --kind row                    recorded prompts, no engine
    python scripts/scenario_suite.py --deck hashaton --engine      everything of one deck, positions in XMage included
    python scripts/scenario_suite.py --capability lethal_combat    one capability
    python scripts/scenario_suite.py --changed [REF]               scenarios whose own file, rows or watched code differ from REF (HEAD)
    python scripts/scenario_suite.py --engine --record             before a round: everything, and note what changed in history.jsonl
    ... --code COMMIT                                              pilots, scenarios and engine configuration of that commit, from an export

A result is PASS, FAIL, OPEN (fails and is known to), NOT RUN (no engine, the moment did not come about, or the record no longer leads there).
NOT RUN is never a pass. FAIL that passed before is printed first as a REGRESSION; OPEN that passes now is listed so the mark can go.
Exit code 0 only when nothing failed and something ran. Engine kinds need --engine: the coordinating session gives the slot.
"""
from __future__ import annotations

import argparse
import copy
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LIB = ROOT / "scenarios" / "regression"
HOME = Path(os.environ.get("SCENARIO_HOME") or ROOT)        # the work tree, when this runs from an export of a commit (--code)
CODE = os.environ.get("SCENARIO_CODE", "")
RUNS = HOME / "runs"
ROWS_WORKER = "--rows-worker"
HISTORY = HOME / "scenarios" / "regression" / "history.jsonl"
OLD = {"bluefarm": "bluefarm", "hashaton": "hashaton", "kinnan": "kinnan", "kinnan-win": "kinnan", "rogsi": "rogsi", "rogthras": "rogthras",
       "sisay": "sisay", "sisay-win": "sisay"}
DECKS = ("bluefarm", "kinnan", "rogthras", "sisay", "rogsi", "hashaton")
KINDS = ("row", "position", "branch")
NEEDS = ("id", "failure", "capability", "deck", "kind", "know", "intent", "source")
PORT_BASE = 18600


# ---- reading ---------------------------------------------------------------------------------------------------------------------

def read(path: Path) -> dict:
    sc = tomllib.loads(path.read_text(encoding="utf-8"))
    sc["path"] = path.relative_to(ROOT).as_posix()
    return sc


def expand(sc: dict) -> list[dict]:
    """The scenario itself and each variation as a case of its own. A variation says only what differs; `open` is never inherited, and what is
    asked (`answer`, `result`, `needs`) is replaced as a whole."""
    out = [{k: v for k, v in sc.items() if k != "variation"}]
    for v in sc.get("variation") or []:
        c = copy.deepcopy({k: x for k, x in sc.items() if k not in ("variation", "open")})
        c.update({k: x for k, x in v.items() if k != "id"})
        c["id"] = f"{sc['id']}/{v['id']}"
        out.append(c)
    for i, c in enumerate(out):
        if c["kind"] == "position" and c.get("change"):
            c = out[i] = dict(c)
            c["position"] = changed(c["position"], c.pop("change"))
    return out


def changed(position: dict, what: dict) -> dict:
    """The words of scenario_rows.change on an engine position: {seat: {life, library_top, library_size, tap, untap, <zone>_add, <zone>_remove}}."""
    position = copy.deepcopy(position)
    for who, c in what.items():
        p = position.setdefault(who, {})
        for key, v in c.items():
            if key in ("life", "library_top", "library_size"):
                p[key] = v
                continue
            zone, verb = ("tapped", {"tap": "add", "untap": "remove"}[key]) if key in ("tap", "untap") else key.rsplit("_", 1)
            cards = p.setdefault(zone, [])
            for name in v:
                if verb == "add":
                    cards.append(name)
                else:
                    assert name in cards, f"{who} has no {name} in {zone}"
                    cards.remove(name)
                    if zone == "battlefield" and name in p.get("tapped", []):
                        p["tapped"].remove(name)
    return position


def problems(sc: dict) -> list[str]:
    """What a scenario file lacks (the test suite asks this of every file)."""
    bad = [f"no {k}" for k in NEEDS if not sc.get(k)]
    if bad:
        return bad
    if sc["kind"] not in KINDS:
        bad.append(f"kind {sc['kind']}")
    if sc["deck"] not in DECKS:
        bad.append(f"deck {sc['deck']}")
    if not sc.get("variation"):
        bad.append("no [[variation]]")
    for c in expand(sc):
        if c["kind"] == "row" and not (c.get("rows") and c.get("answer")):
            bad.append(f"{c['id']}: a row needs [rows] and [answer]")
        if c["kind"] == "position" and not (c.get("position") and c.get("expect")):
            bad.append(f"{c['id']}: a position needs [position.<seat>] and expect")
        if c["kind"] == "branch" and not (c.get("branch") and c.get("result")):
            bad.append(f"{c['id']}: a branch needs [branch] and [result]")
        if c.get("expect") == "happened" and not c.get("result"):
            bad.append(f"{c['id']}: expect = \"happened\" needs [result]")
        if "open" in c and not str(c["open"]).strip():
            bad.append(f"{c['id']}: open without a reason")
    return bad


def library() -> list[dict]:
    return [c for p in sorted(LIB.glob("*.toml")) for c in expand(read(p))]


def old_boards() -> list[dict]:
    out = []
    for folder, deck in OLD.items():
        for p in sorted((ROOT / "scenarios" / folder).glob("*.toml")):
            sc = read(p)
            sc.update(id=f"{folder}/{sc.get('id') or p.stem}", deck=deck, kind="position", old=True, capability=sc.get("capability") or f"line:{sc.get('line')}")
            sc.setdefault("mode", "gf")
            out.append(sc)
    for p in sorted((ROOT / "scenarios" / "skip").glob("*.toml")):
        sc = read(p)
        out.append(dict(sc, id=f"skip/{p.stem}", deck=sc["pilot"].lower(), kind="skip", old=True, capability="skips"))
    return out


# ---- choosing --------------------------------------------------------------------------------------------------------------------

def _git(*args: str) -> list[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()


def changed_files(ref: str) -> set[str]:
    return set(_git("diff", "--name-only", ref)) | set(_git("ls-files", "--others", "--exclude-standard"))


def touched(c: dict, files: set[str]) -> bool:
    """Its own file, its rows, or code it watches: `code` holds patterns below commander_lab/agents (default: any of csi/)."""
    own = {c["path"]} | ({f"scenarios/regression/rows/{c['rows']['file']}.json"} if c.get("rows") else set())
    return bool(own & files) or any(fnmatch.fnmatch(f, f"commander_lab/agents/{pat}") for f in files for pat in c.get("code") or ["csi/*"])


def choose(cases: list[dict], a: argparse.Namespace) -> list[dict]:
    if a.deck:
        cases = [c for c in cases if c["deck"] in a.deck.split(",")]
    if a.capability:
        cases = [c for c in cases if c["capability"] in a.capability.split(",")]
    if a.kind:
        cases = [c for c in cases if c["kind"] in a.kind.split(",")]
    if a.only:
        cases = [c for c in cases if any(x in c["id"] for x in a.only.split(","))]
    if a.changed is not None:
        files = changed_files(a.changed)
        cases = [c for c in cases if touched(c, files)]
    return cases


# ---- running -----------------------------------------------------------------------------------------------------------------------

def judge_rows(cases: list[dict]) -> dict[str, tuple[str, str]]:
    import scenario_rows
    out = {}
    for c in cases:
        try:
            out[c["id"]] = scenario_rows.judge(c)
        except Exception as e:                    # noqa: BLE001 (a pilot that breaks has failed the scenario, the rest still runs)
            out[c["id"]] = ("FAIL", f"{type(e).__name__}: {e}")
    return out


def batches(cases: list[dict], most: int = 12) -> list[list[dict]]:
    """One deck at a time and not too many: each batch gets a process of its own, so the pilots' caches do not add up beside a round."""
    by: dict[str, list[dict]] = {}
    for c in cases:
        by.setdefault(c["deck"], []).append(c)
    return [v[i:i + most] for _, v in sorted(by.items()) for i in range(0, len(v), most)]


def run_rows(cases: list[dict]) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    for some in batches(cases):
        t0 = time.time()
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), ROWS_WORKER], input=json.dumps(some), capture_output=True, text=True, encoding="utf-8",
                           cwd=ROOT)
        try:
            got = json.loads(p.stdout.splitlines()[-1])
        except (IndexError, ValueError):
            got = {"results": {c["id"]: ("NOT RUN", f"the process ended with {p.returncode}: {p.stderr.strip()[-200:]}") for c in some}, "mb": 0}
        out |= {k: tuple(v) for k, v in got["results"].items()}
        print(f"{len(out)}/{len(cases)} {some[0]['deck']}: {len(some)} in {time.time() - t0:.0f} s, at most {got['mb']} MB", file=sys.stderr, flush=True)
    return out


def rows_worker() -> None:
    """The process of one batch: cases as JSON on stdin, the results as the last line of stdout."""
    import psutil
    res = judge_rows(json.loads(sys.stdin.read()))
    m = psutil.Process().memory_info()
    print("\n" + json.dumps({"results": res, "mb": getattr(m, "peak_wset", m.rss) // 2**20}))


def of_games(command: str) -> str:
    """What this command line plays, '' when nothing: the program itself, not a test file whose name ends the same way (test_..._race.py)."""
    for what, words in (("a person's game", r"commander_lab\s+play|race\.py"), ("a round", r"train_round\.py")):
        if re.search(rf"(?:^|[\s\"'\\/])(?:{words})(?=$|[\s\"'])", command):
            return what
    return ""


def busy() -> str:
    """Why no engine game may be started now, '' when it may."""
    if os.name != "nt":
        return ""
    cmd = "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { $_.CommandLine }"
    lines = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True).stdout.splitlines()
    return next((f"{what} is running" for what in map(of_games, lines) if what), "")


def bench_key(c: dict) -> tuple:
    """What one engine run shares: the pilot, its configuration, who sits at the table and how long it is played."""
    seats = tuple(sorted(c["position"])) if not c.get("old") else ()
    return (c["deck"], c.get("mode", "ia"), tuple(c.get("pilots") or ()), int(c.get("turns") or 0), int(c.get("interactions") or 750), seats)


def run_positions(cases: list[dict], label: str, shards: int, port: int = PORT_BASE) -> dict[str, tuple[str, str]]:
    import line_bench as lb
    groups: dict[tuple, list[dict]] = {}
    for c in cases:
        groups.setdefault(bench_key(c), []).append(dict(c, id=c["id"].replace("/", "--")))
    out = {}
    for n, ((deck, mode, pilots, turns, inter, _seats), group) in enumerate(sorted(groups.items())):
        name = f"{label}-{n}-{deck}"
        ready = lb.playable(group, deck)
        if ready:
            lb.run(deck, name, ready, shards, lb.agent_of(deck, mode == "ia"), "full", port, inter, 2 * inter, pilots=pilots, turns=turns)
            for r in lb.summarise(deck, name):
                out[r["id"]] = ("NOT RUN" if r["result"] == "ERROR" else r["result"], f"{r.get('why')} (bench-{name}/{r.get('game', '-')})")
    return {c["id"]: out.get(c["id"].replace("/", "--"), ("NOT RUN", "a card of the position is not in the deck, or no record")) for c in cases}


def run_skips(cases: list[dict], label: str, shards: int, port: int = PORT_BASE) -> dict[str, tuple[str, str]]:
    import skip_bench as sb
    names = {c["id"].split("/", 1)[1] for c in cases}
    scs = [s for s in sb.load(None) if s["id"] in names]
    sb.run(scs, label, port, min(shards, 2))
    return {f"skip/{r['id']}": ("NOT RUN" if r["result"].startswith("ERROR") else r["result"][:4], r["result"]) for r in sb.summarise(scs, label)}


def run_branches(cases: list[dict], label: str, shards: int, port: int = PORT_BASE) -> dict[str, tuple[str, str]]:
    """Moments of recorded games played on by the pilots (scripts/branch_replay.py); the result is judged here."""
    script = HOME / "scripts" / "branch_replay.py"
    if not script.exists():
        return {c["id"]: ("NOT RUN", "scripts/branch_replay.py is not there yet") for c in cases}
    from scenario_facts import verdict
    spec = RUNS / f"scenarios-{label}-branches.json"
    spec.write_text(json.dumps([dict(c["branch"], id=c["id"].replace("/", "--")) for c in cases], indent=1), encoding="utf-8")
    subprocess.run([sys.executable, str(script), "--spec", str(spec), "--label", label, "--port-base", str(port),
                    *(["--code", CODE] if CODE else [])], cwd=HOME, check=False, env={k: v for k, v in os.environ.items() if not k.startswith("SCENARIO_")})
    res = RUNS / f"branch-{label}" / "results.json"
    got = {r["id"]: r for r in json.loads(res.read_text(encoding="utf-8"))} if res.exists() else {}
    out = {}
    for c in cases:
        r = got.get(c["id"].replace("/", "--")) or {"reached": False, "why": "no result"}
        if not r["reached"]:
            out[c["id"]] = ("NOT RUN", r.get("why") or "the moment was not reached")
        else:
            result, why = verdict(RUNS / r["game"], c, r["takeover"]["seq"], (r.get("stopped") or {}).get("seq"))
            out[c["id"]] = (result, f"{why} ({r['game']})")
    return out


# ---- history and table -----------------------------------------------------------------------------------------------------------

def history() -> dict[str, dict]:
    """{id: {last, passed (the build it last passed on), at}} from the noted changes."""
    out: dict[str, dict] = {}
    if HISTORY.exists():
        for line in HISTORY.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                h = out.setdefault(r["id"], {})
                h.update(last=r["now"], at=r["at"], build=r["build"])
                if r["now"] == "PASS":
                    h["passed"] = r["build"]
    return out


def settle(cases: list[dict], raw: dict[str, tuple[str, str]], past: dict[str, dict]) -> list[dict]:
    out = []
    for c in cases:
        result, why = raw.get(c["id"], ("NOT RUN", "no result"))
        before = past.get(c["id"]) or {}
        row = {"id": c["id"], "deck": c["deck"], "kind": c["kind"], "capability": c["capability"], "result": result, "why": why, "before": before.get("last")}
        if result == "FAIL" and before.get("passed"):
            row["note"] = f"REGRESSION: passed on {before['passed']}"
        elif result == "FAIL" and c.get("open"):
            row.update(result="OPEN", note=str(c["open"]))
        elif result == "PASS" and c.get("open"):
            row["note"] = "passes now: take the open mark away"
        out.append(row)
    return out


def build() -> str:
    if CODE:
        return CODE[:7]
    head = (_git("rev-parse", "--short", "HEAD") or ["?"])[0]
    return head + ("+" if _git("status", "--porcelain", "--", "commander_lab", "configs", "data") else "")


def record(rows: list[dict]) -> int:
    """One line for every result that differs from the last one noted. NOT RUN says nothing about the pilots and is not noted."""
    now = [r for r in rows if r["result"] != "NOT RUN" and r["result"] != r["before"]]
    b = build()
    with HISTORY.open("a", encoding="utf-8", newline="\n") as f:
        for r in now:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%d"), "build": b, "id": r["id"], "was": r["before"], "now": r["result"], "why": r["why"][:200]}) + "\n")
    return len(now)


def table(rows: list[dict]) -> str:
    n = {k: sum(r["result"] == k for r in rows) for k in ("PASS", "FAIL", "OPEN", "NOT RUN")}
    ran = len(rows) - n["NOT RUN"]
    out = [f"**{n['PASS']} of {ran} run passed**, {n['FAIL']} failed, {n['OPEN']} open (known), {n['NOT RUN']} NOT RUN", ""]
    for title, pick in (("Passed before, fails now", [r for r in rows if str(r.get("note")).startswith("REGRESSION")]),
                        ("Marked open and passes", [r for r in rows if r["result"] == "PASS" and r.get("note")])):
        if pick:
            out += [f"{title}:"] + [f"- {r['id']}: {r['note']}; {r['why']}"[:500] for r in pick] + [""]
    out += ["| Capability | Deck | Kind | Scenario | Result | Why |", "|---|---|---|---|---|---|"]
    rank = {"FAIL": 0, "OPEN": 1, "NOT RUN": 2, "PASS": 3}
    for r in sorted(rows, key=lambda r: (rank[r["result"]], r["capability"], r["id"])):
        why = (f"{r['note']} | " if r.get("note") else "") + r["why"]
        out.append(f"| {r['capability']} | {r['deck']} | {r['kind']} | {r['id']} | {r['result']} | {why[:300].replace('|', '/')} |")
    return "\n".join(out)


def low_priority() -> None:
    """Below normal for this process and all it starts, and checked: the machine is shared."""
    if os.name != "nt":
        return
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass.argtypes, k.GetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint], [ctypes.c_void_p]
    h = k.GetCurrentProcess()
    k.SetPriorityClass(h, 0x4000)
    assert k.GetPriorityClass(h) == 0x4000, "the low priority did not take"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deck")
    ap.add_argument("--capability")
    ap.add_argument("--kind", help="row, position, branch, skip (comma-separated)")
    ap.add_argument("--only", help="parts of scenario ids")
    ap.add_argument("--changed", nargs="?", const="HEAD", help="only what differs from this commit (default HEAD) or watches code that does")
    ap.add_argument("--new", action="store_true", help="scenarios/regression only, without the older boards")
    ap.add_argument("--engine", action="store_true", help="play the engine kinds in XMage (only with the slot)")
    ap.add_argument("--shards", type=int, default=2, help="games at once, never more than the memory allows")
    ap.add_argument("--port-base", type=int, default=PORT_BASE)
    ap.add_argument("--record", action="store_true", help="note changed results in history.jsonl")
    ap.add_argument("--label", default=time.strftime("sc%m%d-%H%M"))
    ap.add_argument("--code", metavar="COMMIT", help="run from an export of this commit, not from the work tree")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.code:
        from commander_lab.exports import export_build, full_hash
        dest = export_build(a.code, engine=a.engine)
        (dest / "runs").mkdir(exist_ok=True)              # its positions are played and kept there
        i = next(i for i, x in enumerate(sys.argv) if x.startswith("--code"))
        rest = sys.argv[1:i] + sys.argv[i + (1 if "=" in sys.argv[i] else 2):]
        return subprocess.call([sys.executable, str(dest / "scripts" / "scenario_suite.py"), *rest], cwd=dest,
                               env=dict(os.environ, SCENARIO_HOME=str(ROOT), SCENARIO_CODE=full_hash(a.code)))
    if os.environ.get("PYTHONHASHSEED") != "0" or os.environ.get("COMMANDER_LAB_DETERMINISTIC") != "1":
        return subprocess.call([sys.executable, *sys.argv], env=dict(os.environ, PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1"))
    low_priority()
    cases = choose(library() + ([] if a.new else old_boards()), a)
    if a.list:
        for c in cases:
            print(f"{c['capability']:28} {c['deck']:9} {c['kind']:9} {c['id']}{'  OPEN' if c.get('open') else ''}")
        print(len(cases))
        return 0
    raw = run_rows([c for c in cases if c["kind"] == "row"])
    engine = [c for c in cases if c["kind"] != "row"]
    why = ("needs --engine" if not a.engine else busy()) if engine else ""
    if why:
        raw.update({c["id"]: ("NOT RUN", why) for c in engine})
    else:
        for kind, go in (("position", run_positions), ("skip", run_skips), ("branch", run_branches)):
            some = [c for c in engine if c["kind"] == kind]
            if some:
                raw.update(go(some, a.label, a.shards, a.port_base))
    rows = settle(cases, raw, history())
    text = table(rows)
    out = RUNS / f"scenarios-{a.label}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text(text + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(text)
    if a.record:
        print(f"{record(rows)} changed results noted in {HISTORY.relative_to(HOME).as_posix()}")
    return 1 if any(r["result"] == "FAIL" for r in rows) or not any(r["result"] != "NOT RUN" for r in rows) else 0


if __name__ == "__main__":
    if sys.argv[1:] == [ROWS_WORKER]:
        rows_worker()
        raise SystemExit(0)
    raise SystemExit(main())
