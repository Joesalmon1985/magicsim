"""Line coverage by sys.monitoring: each line reports once, then is switched off."""
import sys, os, pickle, atexit
LINES = {}
MON = sys.monitoring
TOOL = 3
def start():
    MON.use_tool_id(TOOL, "review2")
    def line(code, n):
        f = code.co_filename.replace("\\", "/")
        i = f.find("commander_lab/")
        if i >= 0:
            LINES.setdefault(f[i:], set()).add(n)
        return MON.DISABLE
    MON.register_callback(TOOL, MON.events.LINE, line)
    MON.set_events(TOOL, MON.events.LINE)
def save(path):
    with open(path, "wb") as f:
        pickle.dump(LINES, f)
