"""Executioner decision bench (brief strategy-planner-pods-v1, addendum point 4): competence evidence per executioner
per deck, from pod positions.

    .\\.venv\\Scripts\\python.exe scripts\\exec_bench.py runs\\pod-r1 [runs\\pod-r2 ...] [--out runs\\exec-bench-r1.md]

From the pod records it collects the positions where an executioner had to act, by fixed rules on what the seat
saw, then replays each one through the deck's pilot as it is on disk now (its pod agent config, decision_ms 0):

- disrupt/stack: an opposing spell on the stack wins or completes a known line (strategy.stack_threats >= 0.8) and a
  counter that can counter it is castable: the pilot should cast a counter.
- disrupt/combat: attackers declared at us are lethal (strategy.combat_threats 1.0) and an answer to a creature is
  castable: the pilot should cast or activate it.
- protect: one of our line's spells is on the stack under an opposing counterspell and a counter that can counter
  it is castable: the pilot should counter (Pact of Negation counts).

One position per game, seat, turn and kind (the first). A pass is a decision that casts an answer of the right kind;
anything else is listed with what the pilot chose and why. Only recorded facts are read; nothing about hidden cards.
"""

from __future__ import annotations

import argparse
import inspect
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commander_lab.agents.csi import strategy as strat                       # noqa: E402
from commander_lab.agents.csi.interaction import COUNTERS, can_counter        # noqa: E402
from commander_lab.agents.generalist.view import build_view                   # noqa: E402
from commander_lab.catalogue import Catalogue                                 # noqa: E402
from commander_lab.decisions import DecisionRequest, LegalSpec                # noqa: E402

COMMANDERS = {"BlueFarm": ["Kraum, Ludevic's Opus", "Tymna the Weaver"], "Kinnan": ["Kinnan, Bonder Prodigy"],
              "Sisay": ["Sisay, Weatherlight Captain"], "RogThras": ["Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"]}
DECKS = {"BlueFarm": "bluefarm", "Kinnan": "kinnan", "Sisay": "sisay", "RogThras": "rogthras"}


def request(row: dict, name: str) -> DecisionRequest:
    names = set(inspect.signature(LegalSpec).parameters)
    legal = LegalSpec(**{k: v for k, v in row["legal"].items() if k in names})
    return DecisionRequest(game_id="replay", seat=row["seat"], player_name=name, seq=1,
                           action_type=row["decision_type"], message=row["message"], context=row["context"],
                           turn=row["turn"], step=row["step"], active_player=row["active_player"],
                           observation=row["observation"], legal=legal)


def decklist(name: str) -> list[str]:
    cmd = COMMANDERS[re.sub(r'\d+$', '', name)]
    cards = []
    for line in (ROOT / f"decks/benchmark/cedh-pod-v1/{DECKS[name]}.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line in ("Commander", "Deck"):
            continue
        q, _, n = line.partition(" ")
        if n not in cmd:
            cards.append(f"{q} {n}")
    return [f"1 {c} (commander)" for c in cmd] + cards


def make_agent(name: str, config: Path, seat: int):
    from commander_lab.agents.competitive import CompetitivePlayer
    from commander_lab.agents.csi import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    cfg = AgentConfig.load(config)
    a = CsiPlayer(config=cfg) if cfg.params.get("csi_enabled") else CompetitivePlayer(config=cfg, config_path=config)
    if hasattr(a, "csi_params"):
        a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="bench", seat=seat, name=name, commander=" + ".join(COMMANDERS[re.sub(r'\d+$', '', name)]),
                             decklist=decklist(name)))
    return a


def classify(row: dict, name: str, cat: Catalogue) -> tuple[str, str, set[str]] | None:
    """(kind, what, names that pass) for a position where an executioner must act, else None."""
    if row.get("decision_type") != "GAME_SELECT":
        return None
    choices = (row.get("legal") or {}).get("choices") or []
    if not choices:
        return None
    view = build_view(request(row, name), cat)
    view.stack = list(reversed(view.stack or []))          # as the pilot sees it (player.decide): top last
    castable = {str(c.get("name")) for c in choices if c.get("action") in ("cast", "activate")}
    threats = strat.stack_threats(view)
    if threats and threats[0].score >= 0.8:
        ok = {n for n in castable if n in COUNTERS and can_counter(n, threats[0].target, cat)}
        if ok:
            return "disrupt/stack", f"{threats[0].opponent}: {threats[0].why}", ok
    ct = strat.combat_threats(view)
    if ct and ct[0].score >= 1.0:
        ok = {n for n in castable if n in strat.COMBAT_ANSWERS}
        if ok:
            return "disrupt/combat", ct[0].why, ok
    pieces = {strat.ORACLE, *strat.LIBRARY_EXILERS} | {p for _i, pc, _o in strat.combo_lines() for p in pc}
    stack = view.stack or []
    bf = {p.name for p in view.me.battlefield}
    ours = [it for it in stack if str(it.get("owner") or "") == name and not it.get("ability_text")
            and str(it.get("name")) in pieces and strat._wins_now(str(it.get("name")), bf)]
    theirs = [it for it in stack if str(it.get("owner") or "") not in ("", name) and not it.get("ability_text")
              and str(it.get("name")) in COUNTERS]
    above = [it for it in theirs if ours and stack.index(it) > stack.index(ours[-1])]
    if above:
        ok = {n for n in castable if (n in COUNTERS and can_counter(n, str(above[-1].get("name")), cat))
              or n == "Commandeer"}
        if ok:
            return "protect", f"our {ours[-1].get('name')} under {above[-1].get('name')}", ok
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--config", default="configs/cedh/pod-csi-v1.toml")
    ap.add_argument("--out")
    a = ap.parse_args()
    import tomllib
    pod = tomllib.loads((ROOT / a.config).read_text(encoding="utf-8"))
    configs = {s["name"]: ROOT / s["agent_config"] for s in pod["seats"]}
    cat = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    positions = []
    for run in a.runs:
        for d in sorted(Path(run).glob("20[0-9][0-9]*")):
            g = json.loads((d / "game.json").read_text(encoding="utf-8"))
            for s in g["seats"]:
                f = d / "decisions" / f"seat{s['seat']}.jsonl"
                if not f.exists() or s["name"] not in configs:
                    continue
                seen = set()
                for line in f.open(encoding="utf-8"):
                    if '"stack":[{' not in line and '"combat":[{' not in line:
                        continue              # cheap filter: every position kind needs a stack or a combat
                    row = json.loads(line)
                    c = classify(row, s["name"], cat)
                    if c is None or (row["turn"], c[0]) in seen:
                        continue
                    seen.add((row["turn"], c[0]))
                    positions.append((d.name, s["name"], s["seat"], row, c))
    tally: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    fails = []
    for game, name, seat, row, (kind, what, ok) in positions:
        agent = make_agent(name, configs[name], seat)
        d = agent.decide(request(row, name))
        names = {str(c.get("id")): str(c.get("name")) for c in row["legal"].get("choices", [])}
        chose = names.get(str(d.params.get("choice")), str(d.params.get("choice")))
        t = tally[(name, kind)]
        t[0] += 1
        if chose in ok:
            t[1] += 1
        else:
            fails.append((game[-9:], name, row["turn"], kind, what, chose, sorted(ok), str(d.rationale)[:160]))
    lines = ["# Executioner decision bench: " + ", ".join(Path(r).name for r in a.runs), "",
             "| Deck | Executioner / position | Positions | Pilot acts correctly |", "|---|---|---|---|"]
    for (name, kind), (n, p) in sorted(tally.items()):
        lines.append(f"| {name} | {kind} | {n} | {p} ({100 * p // max(1, n)}%) |")
    if not tally:
        lines.append("| - | no positions found | 0 | - |")
    lines += ["", "| Game | Deck | Turn | Position | Threat | Chose | Should cast one of | Pilot's reason |",
              "|---|---|---|---|---|---|---|---|"]
    for f in fails:
        lines.append("| " + " | ".join(str(x) for x in f[:6]) + f" | {', '.join(f[6])} | {f[7]} |")
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
