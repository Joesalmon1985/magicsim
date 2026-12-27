import json,pickle,sys,collections,os
fn=json.load(open("fn.json")); cov=[pickle.load(open(f"cov-{t}.pkl","rb")) for t in sys.argv[1:]]
def grp(f):
    b=f.split("/")
    if b[0]!="csi": return b[0] if len(b)>1 else "agents/*.py"
    if b[1]=="interact": return "csi/interact"
    m=b[1]
    if m in("rogthras.py",) : return "csi RogThras"
    if m.startswith("sis"): return "csi Sisay"
    if m.startswith("kinnan"): return "csi Kinnan"
    if m.startswith(("bf_",)): return "csi Blue Farm"
    if m.startswith(("rog_","turbo")): return "csi RogSi"
    if m.startswith("hashaton"): return "csi Hashaton"
    if m.startswith(("win_","enters_exec","coordinator","plan")): return "csi win search/exec/planner"
    if m in("specialist.py","player.py"): return "csi "+m
    if m in("payment.py","resources.py","ledger.py","pact.py","convoke.py","tax_ways.py","extra_cost.py","colour_pay.py"): return "csi payment"
    return "csi other"
# only body lines of own function (exclude nested: use innermost)
import ast
root="~/Documents/Cursor/CommanderAILab-v11/commander_lab/agents/"
G=collections.defaultdict(lambda:[0,0,0,0]); M=collections.defaultdict(lambda:[0,0]); dead=[]
for f,q,a,b in fn:
    if "/" in q: pass
    src=T=None
    ran=False
    for c in cov:
        L=c.get("commander_lab/agents/"+f,())
        # lines after the def line and signature
        if any(a<n<=b for n in L): ran=True
    n=b-a+1; g=grp(f); G[g][0]+=1; G[g][1]+=n; M[f][1]+=n
    if not ran: G[g][2]+=1; G[g][3]+=n; M[f][0]+=n; dead.append((n,f,q))
for g,v in sorted(G.items(),key=lambda x:-x[1][1]): print(f"{g:32} fn {v[0]:5} loc {v[1]:6} never-run fn {v[2]:5} loc {v[3]:6} {v[3]/v[1]:.0%}")
s=[sum(v[i] for v in G.values()) for i in range(4)]; print("ALL",s)
all=set(f for f,*_ in fn); nl=[f for f in all if not any(("commander_lab/agents/"+f) in c for c in cov)]
print("modules never loaded",sorted(nl)); print("modules with no function run",sorted(f for f,v in M.items() if v[0]==v[1]))
dead.sort(reverse=True); print(dead[:25])
