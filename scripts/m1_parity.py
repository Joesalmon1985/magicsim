"""M1 parity probe (docs/cedh/architecture/AUDIT.md section 4 M1): the payment answers of every payer, on recorded rows.

For sampled priority rows of recorded games, rebuild the seat's context (the pilot's own CsiPlayer, aborted right after
the context is built) and ask each payment implementation the same questions:

  sd      sisay_dev units now: is each probe cost payable (exact unit matching)?
  search  sisay_dev.search_payment: the {W}{U}{B}{R}{G} plan (Sisay seats)
  opt     optional_pay: untapped total, and whether paying {4} keeps the planned plays
  colour  colour_pay.rest_payable: for each untapped source and colour, are the rest of three probe costs payable?
  rog     rogthras.pay: each probe cost's plan
  abil    payment.ability_plan: the plan for each offered activated ability
  untap   the Kinnan monolith untap plan for {3} and {4} (Kinnan seats)
  conv    sisay_convert._pay on a fresh simulation for {1}{B}{R}, {W}{U}{B}{R}{G} and {3}

Record the answers at one commit (--record), re-run at another (--check FILE): every row whose answers differ is
printed with both answers, for the migration's "the old and new code answer recorded rows the same way".

    python scripts\\m1_parity.py --runs runs\\tr-m1-s0-gf-seen-single --record runs\\m1-parity-s0.json
    python scripts\\m1_parity.py --runs runs\\tr-m1-s0-gf-seen-single --check runs\\m1-parity-s0.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROBES = ["{W}{U}{B}{R}{G}", "{1}{B}{R}", "{3}", "{G}{U}", "{1}{G}{G}", "{U}{U}", "{2}{B}{B}", "{1}{U}", "{4}"]


class _Got(Exception):
    pass


def _deck(agent_info: dict) -> str:
    return str(agent_info.get("deck") or "")


def contexts(game: Path, every: int):
    """(key, ctx) for every ``every``-th priority row of each seat of ``game``."""
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    agents = json.loads((game / "agents.json").read_text(encoding="utf-8"))
    for seat_file in sorted((game / "decisions").glob("seat*.jsonl")):
        seat = seat_file.stem[4:]
        info = (agents.get(seat) or {}).get("agent") or {}
        deck = _deck(info)
        cfg = ROOT / "configs/agents" / f"{info.get('agent')}.toml"
        if not deck or not cfg.exists():
            continue
        a = CsiPlayer(config=AgentConfig.load(cfg))
        rows = [json.loads(x) for x in seat_file.read_text(encoding="utf-8").splitlines() if x.strip()]
        cmd, decklist = deck_lines(deck)
        a.on_game_start(SeatInfo(game_id="p", seat=int(seat), name=rows[0]["player"], commander=" + ".join(cmd),
                                 decklist=decklist))
        n = 0
        for i, row in enumerate(rows, 1):
            if row.get("decision_type") != "GAME_SELECT" or not (row.get("legal") or {}).get("choices"):
                continue
            n += 1
            if n % every:
                continue
            req = _replay(row)
            req.player_name = row["player"]
            got = {}
            real = a._plan_execute

            def spy(ctx, kind, _g=got):
                _g["ctx"] = ctx
                raise _Got()
            a._plan_execute = spy
            try:
                a.decide(req)
            except _Got:
                pass
            except Exception:  # noqa: BLE001 - a row the pilot cannot rebuild: skipped
                pass
            finally:
                a._plan_execute = real
            if "ctx" in got and got["ctx"].kind == "priority":
                yield f"{game.name}/s{seat}/{i}", deck, got["ctx"]


def _safe(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001 - an error is an answer too
        return f"error:{type(e).__name__}"


def answers(ctx, deck: str) -> dict:
    from commander_lab.agents.csi import colour_pay, optional_pay, payment, rogthras, sisay_convert as sc
    from commander_lab.agents.csi import sisay_dev as sd
    out: dict = {}
    units = _safe(lambda: sd.units_now(ctx))
    if isinstance(units, list):
        out["sd"] = {c: sd.pay(tuple(units), *sd.parse_cost(c)) is not None for c in PROBES}
    else:
        out["sd"] = units
    if deck == "sisay":
        def _search():
            p = sd.search_payment(ctx, sd.read_board(ctx))
            return list(p) if p else None
        out["search"] = _safe(_search)
        out["conv"] = _safe(lambda: _conv(ctx, sc))
    out["opt"] = _safe(lambda: [optional_pay.untapped_total(ctx), optional_pay.check(ctx, 4)[0]])
    col: dict = {}
    for perm in ctx.view.me.battlefield:
        if perm.tapped:
            continue
        for c in sorted(_safe(lambda: colour_pay.source_colours(ctx, perm)) or []):
            for need in (["W", "U", "B", "R", "G"], ["G", "W"], ["B", "R"]):
                if c in need:
                    col[f"{perm.id}:{c}:{''.join(need)}"] = _safe(
                        lambda: colour_pay.rest_payable(ctx, need, c, perm.name))
    out["colour"] = col

    def _rog():
        b = rogthras.read_board(ctx, 999)
        res = {}
        for c in PROBES:
            p = rogthras.pay(b, c)
            res[c] = p.plan if p else None
        return res
    out["rog"] = _safe(_rog)
    st = getattr(ctx, "cedh", None)
    ab: dict = {}
    if st is not None:
        from commander_lab.agents.generalist.core import choice_key
        for ch in ctx.choices:
            act = _safe(lambda: payment.activated(ctx, {"choice": choice_key(ch)}))
            if act and not isinstance(act, str):
                _c, cost, perm = act
                ab[str(choice_key(ch))] = _safe(lambda: payment.ability_plan(ctx, st, cost, perm))
    out["abil"] = ab
    if deck == "kinnan":
        from commander_lab.agents.csi.specialist import CsiSpecialist
        out["untap"] = {str(n): _safe(lambda: CsiSpecialist._untap_plan_from(None, ctx, n, set(), {}, False, att))
                        for n in (3, 4) for att in (False,)}
    return out


def _conv(ctx, sc):
    from collections import Counter
    m = sc.read_model(ctx, 999)
    res = {}
    for colours, generic in (("BR", 1), ("WUBRG", 0), ("", 3)):
        st = sc.Sim(Counter(m.pool), {s.pid for s in m.sources if s.tapped}, m.doom)
        p = sc._pay(m, st, colours, generic, sc._keep(st, m))
        res[f"{colours}+{generic}"] = None if p is None else [list(p[0]), [str(t) for t in p[1]]]
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, nargs="+", required=True, help="run folders holding game folders")
    ap.add_argument("--every", type=int, default=6, help="every n-th priority row of a seat")
    ap.add_argument("--record", type=Path)
    ap.add_argument("--check", type=Path)
    a = ap.parse_args()
    got: dict = {}
    for run in a.runs:
        for game in sorted(p for p in run.iterdir() if (p / "decisions").is_dir()):
            for key, deck, ctx in contexts(game, a.every):
                got[key] = answers(ctx, deck)
    print(f"{len(got)} rows probed")
    if a.record:
        a.record.write_text(json.dumps(got, indent=0, sort_keys=True), encoding="utf-8")
    if a.check:
        old = json.loads(a.check.read_text(encoding="utf-8"))
        diffs = 0
        for key in sorted(set(old) | set(got)):
            o, n = old.get(key), got.get(key)
            if o == n:
                continue
            for part in sorted(set(o or {}) | set(n or {})):
                po, pn = (o or {}).get(part), (n or {}).get(part)
                if po == pn:
                    continue
                if isinstance(po, dict) and isinstance(pn, dict):
                    for k in sorted(set(po) | set(pn)):
                        if po.get(k) != pn.get(k):
                            diffs += 1
                            print(f"{key} {part} {k}: old={po.get(k)!r} new={pn.get(k)!r}")
                else:
                    diffs += 1
                    print(f"{key} {part}: old={po!r} new={pn!r}")
        print(f"{diffs} differing answers")
        return 1 if diffs else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
