"""The process behind a frozen seat: loads the pilots of an export and answers one JSON line for each line it reads.

Started by commander_lab/agents/frozen.py as a file, not as a module: this file is today's, every other lab module it imports
is the export's own. So it uses only what the older builds have too. It ends when its input is closed.
"""

import dataclasses
import json
import os
import sys
import traceback


def known(cls, d, unread):
    """``d`` without the fields this build does not have; their names go to ``unread``."""
    names = {f.name for f in dataclasses.fields(cls)}
    unread.update(f"{cls.__name__}.{k}" for k in d if k not in names)
    return {k: v for k, v in d.items() if k in names}


class Seat:
    def __init__(self, root, m):
        from pathlib import Path

        import commander_lab
        if Path(commander_lab.__file__).resolve().parents[1] != Path(root).resolve():
            raise RuntimeError(f"loaded {commander_lab.__file__}, not the export {root}")
        from commander_lab.config import SeatConfig
        from commander_lab.factory import make_player

        self.unread = set()
        seat = known(SeatConfig, m["seat"], self.unread)
        seat["deck"], seat["agent_config"] = Path(seat["deck"]), Path(root) / seat["agent_config"]
        self.player = make_player(None, SeatConfig(**seat), m["index"], Path(m["dir"]), m["seed"])
        self.board = self.req = self.skip = None

    def request(self, m):
        from commander_lab.decisions import DecisionRequest, LegalSpec

        d = m["req"]
        if d is None:
            return self.req
        obs = d["observation"]
        if "board" in obs:
            if obs["board"] == {"same": True}:       # the very board of the prompt before, as in one process
                obs["board"] = self.board
            else:
                self.board = obs["board"]
        d["legal"] = LegalSpec(**known(LegalSpec, d["legal"], self.unread))
        self.req = DecisionRequest(**known(DecisionRequest, d, self.unread))
        return self.req

    def answer(self, m):
        op, p = m["op"], self.player
        if op == "describe":
            return p.describe()
        if op == "start":
            from commander_lab.players.base import SeatInfo
            p.on_game_start(SeatInfo(**known(SeatInfo, m["info"], self.unread)))
        elif op == "engine":
            if hasattr(p, "on_engine"):
                p.on_engine(**m["abilities"])
        elif op == "prompt":
            req = self.request(m)
            if hasattr(p, "on_prompt"):
                p.on_prompt(req)
        elif op == "decide":
            from commander_lab.deterministic import try_resolve
            req = self.request(m)
            dec = None if hasattr(p, "wants_empty") and p.wants_empty(req) else try_resolve(req)
            return dataclasses.asdict(dec if dec is not None else p.decide(req))
        elif op == "skip_for":
            self.skip = p.skip_for(self.request(m)) if hasattr(p, "skip_for") else None
            return None if self.skip is None else {"mode": self.skip.mode, "params": self.skip.params(), "reason": self.skip.reason()}
        elif op == "on_skip":
            p.on_skip(self.request(m), self.skip)
        elif op == "rejected":
            from commander_lab.decisions import Decision
            req, dec = self.request(m), Decision(**known(Decision, m["decision"], self.unread))
            p.on_rejected(req, dec, m["reason"])
            if m["revise"] and hasattr(p, "revise"):
                dec.invalid_attempts.append({"params": dec.params, "reason": f"engine: {m['reason'][:300]}"})
                try:
                    new = p.revise(req, dec, m["reason"])
                except Exception:                    # the seat controller of every build falls back here
                    traceback.print_exc()
                    new = None
                return None if new is None else dataclasses.asdict(new)
        elif op == "end":
            p.on_game_end(m["result"])
            return {"stats": p.game_stats() if hasattr(p, "game_stats") else {}, "unread": sorted(self.unread)}
        else:
            raise ValueError(f"unknown request {op!r}")
        return None


def main():
    root = sys.argv[1]
    sys.path[0] = root                               # not this file's folder: the export's package and nothing else of ours
    out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr                          # a stray print is not an answer
    sys.stdin.reconfigure(encoding="utf-8")
    seat = None
    for line in sys.stdin:
        m = json.loads(line)
        try:
            if m["op"] == "new":
                seat = Seat(root, m)
                res = {"ok": None}
            else:
                res = {"ok": seat.answer(m)}
            text = json.dumps(res, default=str)
        except Exception as exc:
            traceback.print_exc()
            text = json.dumps({"raised": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-2000:]})
        out.write(text + "\n")


if __name__ == "__main__":
    main()
