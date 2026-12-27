import ast, re, collections, json, hashlib, difflib, sys
from pathlib import Path
exec(open("ast3.py").read().split("# text reads")[0])
sys.path.insert(0,str(R))
from commander_lab.catalogue import Catalogue
import inspect, commander_lab.catalogue as CC
try: cat=Catalogue.load()
except Exception:
    import tomllib; d=tomllib.loads((R/"configs/agents/csi-001.toml").read_text(encoding="utf-8")); cat=Catalogue.load(R/d["catalogue"])
names=set()
for at in ("cards","_cards","entries","by_name"):
    v=getattr(cat,at,None)
    if isinstance(v,dict): names={(e.get("name") if isinstance(e,dict) else k) or k for k,e in v.items()}; break
print("catalogue",len(names))
decks=set()
import tomllib
for f in (R).glob("decks/**/*"):
    if f.is_file() and re.search("cedh|kinnan|sisay|rog|blue|hash",f.as_posix().lower()):
        for l in f.read_text(encoding="utf-8",errors="ignore").splitlines():
            m=re.match(r"^(?:SB:\s*)?\d+x?\s+(?:\[[^\]]*\]\s*)?(.+?)\s*$",l)
            if m: decks.add(m[1])
print("deck names",len(decks), len(decks&names))
DATA={"csi/cardfacts.py","csi/knowledge.py","csi/decks.py","competitive/roles.py","staple/registry.py","staple/combos.py","csi/burst.py"}
infn=collections.Counter(); tab=collections.Counter(); occ=collections.Counter(); perfn=collections.defaultdict(set)
for f,t in T.items():
    fnnodes={id(x) for n in ast.walk(t) if isinstance(n,ast.FunctionDef) for x in ast.walk(n)}
    doc={id(n.body[0].value) for n in ast.walk(t) if isinstance(n,(ast.Module,ast.FunctionDef,ast.ClassDef)) and n.body and isinstance(n.body[0],ast.Expr)}
    for n in ast.walk(t):
        if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value in names and id(n) not in doc and len(n.value)>3:
            (infn if id(n) in fnnodes else tab)[rel(f)]+=1; occ[n.value]+=1; perfn[n.value].add(rel(f))
print("card-name literals: in functions",sum(infn.values()),"module-level",sum(tab.values()),"distinct",len(occ), "in >=5 modules",sum(len(v)>=5 for v in perfn.values()))
print(" in functions top",infn.most_common(14)); print(" tables top",tab.most_common(14)); print("cards",[(k,v,len(perfn[k])) for k,v in occ.most_common(20)])
# constants NAME='Card' used by reference
cn=collections.Counter()
for f,t in T.items():
    for n in t.body:
        if isinstance(n,ast.Assign):
            pairs=[(n.targets[0],n.value)]
            if isinstance(n.targets[0],ast.Tuple) and isinstance(n.value,ast.Tuple): pairs=list(zip(n.targets[0].elts,n.value.elts))
            for a,b in pairs:
                if isinstance(b,ast.Constant) and b.value in names: cn[b.value]+=1
print("card-name constants",sum(cn.values()),"defined more than once",[(k,v) for k,v in cn.most_common(25) if v>1])
# F numbers
fn=collections.Counter(); rows=0; lines_with=0
for f,s in SRC.items():
    for l in s.splitlines():
        a=re.findall(r"\bF-\d{3}\b",l); fn.update(a); 
        if a or re.search(r"\btr-(r|v)\d+|\bg\d\d-[0-9a-f]{4}|csi-dev\d+|held-out|gate run|iteration \d+|bench \w+\d",l): lines_with+=1
print("F-numbers",len(fn),"mentions",sum(fn.values()),fn.most_common(15),"lines citing a game/failure",lines_with)
def cites(k,n):
    s=ast.get_source_segment(SRC[A/k[0]],n) or ""; return bool(re.search(r"\bF-\d{3}\b|\btr-(r|v)\d+|csi-dev\d+|held-out|gate run|bench \w+\d|iteration \d+",s))
c=[k for k,n in FN.items() if cites(k,n)]; print("functions citing",len(c),"of",len(FN), "LOC", sum(FN[k].end_lineno-FN[k].lineno+1 for k in c))
# dup
norm=collections.defaultdict(list)
class N(ast.NodeTransformer):
    def visit_Name(self,n): return ast.copy_location(ast.Name("v",n.ctx),n)
    def visit_arg(self,n): n=ast.copy_location(ast.arg("v",None),n); return n
def body(n):
    b=[x for i,x in enumerate(n.body) if not(i==0 and isinstance(x,ast.Expr) and isinstance(x.value,ast.Constant))]
    return b
import copy
for k,n in FN.items():
    b=body(n)
    if n.end_lineno-n.lineno<2 or not b: continue
    norm[hashlib.md5("\n".join(ast.dump(N().visit(copy.deepcopy(x))) for x in b).encode()).hexdigest()].append(k)
ex=[v for v in norm.values() if len(v)>1]
print("exact dup groups (names ignored)",len(ex),"extra copies",sum(len(v)-1 for v in ex)); [print("  ",v) for v in ex[:25]]
same=collections.defaultdict(list)
for k in FN: same[k[1].split(".")[-1]].append(k[0])
sm=[(k,len(set(v))) for k,v in same.items() if len(set(v))>=4 and not k.startswith("__")]
print("same function name in >=4 modules",sorted(sm,key=lambda x:-x[1])[:60])
json.dump([[k[0],k[1],n.lineno,n.end_lineno] for k,n in FN.items()],open("fn.json","w"))
