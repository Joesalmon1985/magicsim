"""One position, several mana models: do they agree on what can be paid? Recorded games, asked again without an engine.

    python scripts/arch_payers.py ../CommanderAILab-perfbase/runs/tr-r22-ia-fresh-0* [--procs 3] [--show 30] [--only-played]

At every priority prompt of ours each spell the engine offers to cast is put to the pilots' own models: ``shared``
(resources.pay), ``card`` (model.pay on the planner's state), ``search`` (win_search on its position), ``reference``
(competitive.mana). Counted: how often each says it can be paid, and every pair that disagrees. The cost asked is the
offered card's printed cost with the offer's own price where it names one; cards with X, or an alternative cost of their own,
are left out, because the models are not asked the same question there.

The pilot does not decide again: its position is made as ``decide`` makes it, and stopped before the planners (``Seen``). Deciding
was what made the first version run for many minutes (six games hold 480 s of recorded decisions, RogSi's 330 s of them), and a memo
kept by ``id(ctx)`` gave a later prompt the mana of an earlier one. What only a decision writes to the memory (mana kept for creatures'
abilities) is therefore missing; the spells cast this turn are counted from the recorded answers.

What the engine did: a spell the pilot sent is ``undone`` when the bridge says so (observation.cancelled) and ``paid`` otherwise.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
MODELS = ("shared", "card", "search", "reference")
OTHER_PRICE = re.compile(r"rather than pay|without paying|costs? .{0,20}less|convoke|affinity|delve|kicker|overload|evoke|dash")


class Seen(Exception):
    """The position, before anything is planned on it."""


def ask(player, ctx, c: dict, memo: dict) -> dict:
    from commander_lab.agents.csi import model, payment, resources, state, win_search
    from commander_lab.agents.csi.specialist import _commander_cost
    from commander_lab.agents.csi.player import pool
    name, cost = str(c.get("name")), str(c.get("mana_cost") or "").split("{*}")[0]        # its first face
    card = payment._card(ctx, name) or {"name": name}
    legend = "legendary" in str(card.get("supertypes") or "").lower()
    out = {}

    def put(k, f):
        try:
            out[k] = bool(f())
        except Exception as e:  # noqa: BLE001 - a model that cannot say is counted as such
            out[k] = f"error {type(e).__name__}: {str(e)[:60]}"
    if not memo:                                        # one prompt's positions, whatever is offered at it
        memo["read"] = resources.read(ctx, hand=True, relic=True)
        memo["card"] = state.build_state(ctx, player.deck_cards, player.commander_names, tuple(player.csi_top), pool(ctx))
        memo["search"] = win_search.position(ctx, player.deck_cards, player.commander_names, commander_cost=_commander_cost, goldfish=player.goldfish)
    put("shared", lambda: resources.payable(cost, payment.legal_sources(ctx, card, [s for s in memo["read"] if s.name != name]), payment.spell_pool(ctx), legendary=legend,
                                            life=ctx.view.me.life))
    # a card in hand that is mana itself (a spirit guide) is no source for its own cast: the planners never ask that
    own = model.replace(memo["card"], sources=tuple(s for s in memo["card"].sources if s.name != name))
    put("card", lambda: model.pay(own, model.parse(cost)))
    put("search", lambda: win_search._pays(memo["search"], cost, legendary=legend))
    put("reference", lambda: (ctx.cedh.mana_now or ctx.cedh.mana).can_pay(cost, legendary=legend))
    return out


def _chosen_land(p, row: dict) -> None:
    """The land that Wild Growth was put on, as the pilot's own answer would have noted it (rogthras.py: ``grown``)."""
    d = row.get("decision") or {}
    if row.get("decision_type") == "GAME_TARGET" and any(x.get("name") == "Wild Growth" for x in (row.get("observation") or {}).get("stack") or []) and d.get("choice"):
        p.memory.__dict__.setdefault("rog_lines", {}).setdefault("grown", {})["Wild Growth"] = str(d["choice"])


def one(job: tuple[str, int, int, bool]) -> tuple:
    from agent_replay import request_from_row
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state
    from commander_lab.agents.csi import work
    from commander_lab.agents.csi.player import CsiPlayer, pool
    from pilot_replay import build_player
    gdir, i, turns, played = Path(job[0]), job[1], job[2], job[3]
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    s, t0 = game["seats"][i], time.perf_counter()
    n, pairs, said, engine, shows = Counter(), Counter(), Counter(), Counter(), []
    met: set = set()
    fresh_process_state()
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                             deck_name=s.get("deck_name") or "", opponents=[{"name": o["name"], "commander": o.get("commander")}
                                                                            for j, o in enumerate(game["seats"]) if j != i]))

    def stop(self, ctx, *a, **k):
        raise Seen(ctx)
    old, CsiPlayer._committed_win = CsiPlayer._committed_win, stop
    try:
        rows = [json.loads(line) for line in open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8")]
        for at, row in enumerate(rows):
            if turns and (row.get("turn") or 0) > turns:
                break
            req = request_from_row(row)
            p.on_prompt(req)
            _chosen_land(p, row)
            casts = [c for c in (row.get("legal") or {}).get("choices") or [] if isinstance(c, dict) and c.get("action") == "cast" and c.get("mana_cost")]
            sent = str((row.get("decision") or {}).get("choice") or "")
            if row.get("decision_type") != "GAME_SELECT" or not casts or len(casts) > 60:
                continue
            try:
                p.decide(req)
                continue
            except Seen as e:
                ctx = e.args[0]
            work.begin(ctx.view)
            memo: dict = {}
            up = ", ".join(sorted(q.name for q in ctx.view.me.battlefield if not q.tapped))
            for c in ctx.choices:
                cost, mine = str(c.get("mana_cost") or ""), str(c.get("id")) == sent
                if c.get("action") != "cast" or not cost or "{X}" in cost or played and not mine:
                    continue
                if OTHER_PRICE.search(" ".join(str(r) for r in (ctx.catalogue.get(str(c.get("name"))) or {}).get("rules") or []).lower()):
                    continue
                if not mine and (key := (row["turn"], str(c.get("id")), up, str(pool(ctx)))) in met:
                    continue                            # the same card on the same mana is one question, however often the engine offers it
                if not mine:
                    met.add(key)
                got = ask(p, ctx, c, memo)
                n[s["name"]] += 1
                for k, v in got.items():
                    said[(s["name"], k, v if isinstance(v, bool) else v[:40])] += 1
                ok = {k: v for k, v in got.items() if isinstance(v, bool)}
                did = ""
                if mine:
                    # said at the next prompts, until we are asked to play something again
                    did = "paid"
                    for later in rows[at + 1:at + 12]:
                        un = (later.get("observation") or {}).get("cancelled")
                        if isinstance(un, dict) and str(un.get("id")) == sent:
                            did = "undone"
                        if un or later.get("decision_type") == "GAME_SELECT":
                            break
                    for k, v in ok.items():
                        engine[(k, v, did)] += 1
                if len(set(ok.values())) > 1 or did == "undone" or did and not all(ok.values()):
                    if len(set(ok.values())) > 1:
                        pairs[(s["name"], " ".join(k for k in MODELS if ok.get(k)) + " yes")] += 1
                    shows.append({"game": gdir.parent.name, "seat": s["name"], "row": at + 1, "turn": row["turn"], "card": c["name"], "cost": cost, "yes": [k for k in MODELS if ok.get(k)],
                                  "engine": did, "sent": (row.get("decision") or {}).get("mana_plan") if mine else None, "pool": dict(pool(ctx)),
                                  "untapped": up, "hand": len(ctx.view.hand), "life": ctx.view.me.life})
            if any(str(c.get("id")) == sent for c in casts):
                p._count_cast(ctx, next(str(c.get("name")) for c in casts if str(c.get("id")) == sent))
    finally:
        CsiPlayer._committed_win = old
    return n, pairs, said, engine, shows, round(time.perf_counter() - t0, 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--turns", type=int, default=0, help="stop each seat after this turn")
    ap.add_argument("--only-played", action="store_true", help="only the spells the pilot sent: the engine's answer is known for those")
    ap.add_argument("--json", type=Path, help="every disagreement, one a line")
    a = ap.parse_args()
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    games = [str(Path(g).parent) for pat in a.runs for g in sorted(glob.glob(f"{pat}/2*/game.json"))]
    N, P, S, E, W, t0 = Counter(), Counter(), Counter(), Counter(), [], time.perf_counter()
    with ProcessPoolExecutor(a.procs) as ex:
        for f in as_completed([ex.submit(one, (g, i, a.turns, a.only_played)) for g in games for i in range(4)]):
            n, p, s, e, w, took = f.result()
            N, P, S, E = N + n, P + p, S + s, E + e
            W += w
            print(f"{time.perf_counter() - t0:5.0f} s", dict(n), took, file=sys.stderr, flush=True)
    for d in sorted(N):
        dis = sum(v for (x, _), v in P.items() if x == d)
        print(f"{d}: {N[d]} questions, the models disagree on {dis} ({100 * dis / N[d]:.1f}%)")
        for (x, k), v in P.most_common():
            if x == d:
                print(f"    {v:5} {k}")
        for (x, k, v), c in sorted(S.items(), key=str):
            if x == d and not isinstance(v, bool):
                print(f"    {c:5} {k}: {v}")
    print("sent spells, what a model said and what the engine did:")
    for k in MODELS:
        print(f"    {k:9} " + ", ".join(f"{'yes' if v else 'no'}/{did} {E[(k, v, did)]}" for v in (True, False) for did in ("paid", "undone")))
    if a.json:
        a.json.write_text("\n".join(json.dumps(w) for w in W), encoding="utf-8")
    if a.show:
        print("\n".join(json.dumps(w) for w in W[:: max(1, len(W) // a.show)][: a.show]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
