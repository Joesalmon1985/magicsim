import ast,pickle,sys,collections
sys.argv=sys.argv
from importlib import util
import json,glob
cov=[pickle.load(open(f"cov-{t}.pkl","rb")) for t in sys.argv[1:]]
root="~/Documents/Cursor/CommanderAILab-v11/commander_lab/agents/"
tot=run=0;tests=0
for f in glob.glob(root+"**/*.py",recursive=True):
    f=f.replace("\\","/"); r="commander_lab/agents/"+f[len(root):]
    st={n.lineno for n in ast.walk(ast.parse(open(f,encoding="utf-8").read())) if isinstance(n,ast.stmt)}
    L=set().union(*(c.get(r,set()) for c in cov)); tot+=len(st); run+=len(st&L)
print("statement lines",tot,"run",run,f"{run/tot:.0%}")
