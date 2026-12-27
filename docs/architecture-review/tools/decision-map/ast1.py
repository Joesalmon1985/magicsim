import ast, re, collections, json
from pathlib import Path
ROOT=Path("~/Documents/Cursor/CommanderAILab-v11/commander_lab")
FILES=sorted(ROOT.glob("agents/**/*.py"))
rel=lambda f:f.relative_to(ROOT/"agents").as_posix()
T={f:ast.parse(f.read_text(encoding="utf-8")) for f in FILES}
out={}
# --- memory.__dict__ keys
consts=collections.defaultdict(dict)   # module -> const name -> str
for f,t in T.items():
    for n in t.body:
        if isinstance(n,(ast.Assign,)):
            tg=n.targets[0]
            if isinstance(tg,ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str): consts[rel(f)][tg.id]=n.value.value
            if isinstance(tg,ast.Tuple) and isinstance(n.value,ast.Tuple):
                for a,b in zip(tg.elts,n.value.elts):
                    if isinstance(a,ast.Name) and isinstance(b,ast.Constant) and isinstance(b.value,str): consts[rel(f)][a.id]=b.value
bystem={}
for f in FILES: bystem.setdefault(f.stem,[]).append(rel(f))
mem=collections.defaultdict(lambda:collections.defaultdict(list))
def is_memdict(n, alias):
    if isinstance(n,ast.Attribute) and n.attr=="__dict__":
        s=ast.unparse(n.value); return "memory" in s or s in("m","mem") 
    return isinstance(n,ast.Name) and n.id in alias
def key(n,f):
    if isinstance(n,ast.Constant) and isinstance(n.value,str): return n.value
    if isinstance(n,ast.Name):
        if n.id in consts[f]: return consts[f][n.id]
        for g,c in consts.items():
            if n.id in c and n.id.isupper(): return c[n.id]
    if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name):
        for g in bystem.get(n.value.id,[]):
            if n.attr in consts[g]: return consts[g][n.attr]
        if n.value.id=="CO" : return consts["csi/coordinator.py"].get(n.attr)
    return "?"+ast.unparse(n) if n is not None else None
ctxattr=collections.defaultdict(lambda:collections.defaultdict(list))
for f,t in T.items():
    r=rel(f)
    for fn in [n for n in ast.walk(t) if isinstance(n,(ast.FunctionDef,))]:
        alias=set()
        for n in ast.walk(fn):
            if isinstance(n,ast.Assign):
                pairs=[(tg,n.value) for tg in n.targets]
                for tg,v in list(pairs):
                    if isinstance(tg,ast.Tuple) and isinstance(v,ast.Tuple): pairs+=list(zip(tg.elts,v.elts))
                for tg,v in pairs:
                    s=ast.unparse(v)
                    if isinstance(tg,ast.Name) and (re.fullmatch(r"[\w.]*memory\.__dict__",s) or s in("memory.__dict__","_mem(ctx)") and r!="csi/coordinator.py" and "pace" not in r): alias.add(tg.id)
        fn._alias=alias
    seen=set()
    for fn in [n for n in ast.walk(t) if isinstance(n,ast.FunctionDef)]:
        alias=fn._alias
        for n in ast.walk(fn):
            if id(n) in seen: continue
            if isinstance(n,ast.Subscript) and is_memdict(n.value,alias):
                k=key(n.slice,r); mode="w" if isinstance(n.ctx,ast.Store) else "d" if isinstance(n.ctx,ast.Del) else "r"
                mem[k][mode].append((r,n.lineno)); seen.add(id(n))
            elif isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and is_memdict(n.func.value,alias) and n.args:
                k=key(n.args[0],r); a=n.func.attr
                m={"get":"r","pop":"d","setdefault":"w"}.get(a)
                if m: mem[k][m].append((r,n.lineno)); seen.add(id(n))
            elif isinstance(n,ast.Compare) and isinstance(n.ops[0],(ast.In,ast.NotIn)) and is_memdict(n.comparators[0],alias):
                mem[key(n.left,r)]["r"].append((r,n.lineno)); seen.add(id(n))
json.dump({k:{m:v for m,v in d.items()} for k,d in mem.items() if k},open("mem.json","w"),indent=0)
print("memory keys",len(mem))
rows=[]
for k,d in mem.items():
    wm={f for f,_ in d.get("w",[])}|set(); 
    rows.append((len(wm),len({f for f,_ in d.get("r",[])}),len(d.get("w",[])),len(d.get("r",[])),len(d.get("d",[])),k,sorted(wm)))
rows.sort(key=lambda x:(-x[0],-x[1]))
print("written by >1 module",sum(r[0]>1 for r in rows)," never deleted",sum(r[4]==0 for r in rows), "written never read",[r[5] for r in rows if r[3]==0 and r[2]])
for r in rows: print(r)
