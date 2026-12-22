"""Profile the engine processes of a round that is being played: which Java methods the server, spectator and bridges
spend their time in, by inclusive share. Attaches with the JDK's own flight recorder, so the round needs no special start
and is not disturbed beyond a few percent.

Usage (while `train_round.py --round ID` runs):
    python scripts/profile_live.py ID [--seconds 40] [--top 45]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_jfr as pj  # noqa: E402

ROLES = {"mage.server.Main": "server", "ObserverMain": "spectator", "BridgeClient": "bridge", "MultiSeatBridge": "bridge"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--seconds", type=int, default=40)
    ap.add_argument("--top", type=int, default=45)
    ap.add_argument("--role", default="server", choices=("server", "spectator", "bridge", "all"))
    a = ap.parse_args()
    out = pj.REPO / "runs" / a.round / "jfr"
    out.mkdir(parents=True, exist_ok=True)
    jcmd = pj.jfr_tool().parent / "jcmd.exe"
    if not jcmd.exists():
        jcmd = jcmd.with_suffix("")
    found = []
    for p in psutil.process_iter(["pid", "cmdline", "name"]):
        cmd = " ".join(p.info["cmdline"] or [])
        role = next((r for k, r in ROLES.items() if k in cmd), None) if "java" in (p.info["name"] or "") else None
        if role and a.role in (role, "all") and any(a.round in " ".join(q.cmdline()) for q in p.parents() if "python" in q.name()):
            found.append((role, p.pid))
    for _, pid in found:
        subprocess.run([str(jcmd), str(pid), "JFR.start", "name=live", "settings=profile"], capture_output=True, timeout=60)
    time.sleep(a.seconds if found else 0)
    for role, pid in found:
        f = out / f"{role}-{pid}.jfr"
        subprocess.run([str(jcmd), str(pid), "JFR.dump", "name=live", f"filename={f}"], capture_output=True, timeout=60)
        subprocess.run([str(jcmd), str(pid), "JFR.stop", "name=live"], capture_output=True, timeout=60)
        print(f"== {role} {pid}\n{pj.inclusive(f, pj.jfr_tool(), top=a.top)}")
    return 0 if found else 1


if __name__ == "__main__":
    raise SystemExit(main())
