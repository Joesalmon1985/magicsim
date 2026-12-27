import ast, re, collections, json, hashlib
from pathlib import Path
R=Path("~/Documents/Cursor/CommanderAILab-v11")
A=R/"commander_lab/agents"
FILES=sorted(A.glob("**/*.py")); rel=lambda f:f.relative_to(A).as_posix()
SRC={f:f.read_text(encoding="utf-8") for f in FILES}; T={f:ast.parse(s) for f,s in SRC.items()}
# ---- memory keys
mem=json.load(open("mem.json")); PRE=re.compile(r"^(csi|cedh|sisay|sis|rog|scs|kinnan|breach|cushion|untap)_")
K={k:v for k,v in mem.items() if PRE.match(k)}
stamp=set(); 
for k,v in K.items():
    for f,l in v.get("w",[]):
        seg="\n".join(SRC[A/f].splitlines()[l-1:l+2])
        if re.search(r"turn|now|key|sig",seg): stamp.add(k)
print("MEM prefixed keys",len(K),"written>1mod",sum(len({f for f,_ in v.get('w',[])})>1 for v in K.values()),
 "read outside a writer module",sum(bool({f for f,_ in v.get('r',[])}-{f for f,_ in v.get('w',[])}) for v in K.values() if v.get("w")),
 "ever deleted",sum(bool(v.get("d")) for v in K.values()), "stamped",len(stamp), "neither", sum(1 for k,v in K.items() if v.get("w") and not v.get("d") and k not in stamp))
print("neither:",[ (k,v["w"][0]) for k,v in K.items() if v.get("w") and not v.get("d") and k not in stamp][:80])
# ---- attributes on ctx / view / others set from outside
ctxw=collections.defaultdict(set); ctxr=collections.defaultdict(set); outside=collections.defaultdict(list); viewW=collections.defaultdict(set)
defs={}
for f,t in T.items():
    for c in ast.walk(t):
        if isinstance(c,ast.ClassDef):
            for n in ast.walk(c):
                if isinstance(n,ast.Attribute) and isinstance(n.ctx,ast.Store) and isinstance(n.value,ast.Name) and n.value.id=="self": defs.setdefault(n.attr,set()).add(rel(f))
                if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name): defs.setdefault(n.target.id,set()).add(rel(f))
for f,t in T.items():
    for n in ast.walk(t):
        if isinstance(n,ast.Attribute):
            b=ast.unparse(n.value)
            if isinstance(n.ctx,ast.Store) and not (b=="self"):
                if b in("ctx","c","context") and n.attr!="kind": ctxw[n.attr].add(f"{rel(f)}:{n.lineno}")
                else: outside[f"{b}.{n.attr}"].append(f"{rel(f)}:{n.lineno}")
            elif isinstance(n.ctx,ast.Load) and b in("ctx","c"): ctxr[n.attr].add(rel(f))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in("getattr",) and len(n.args)>1 and ast.unparse(n.args[0])=="ctx" and isinstance(n.args[1],ast.Constant): ctxr[n.args[1].value].add(rel(f))
print("\nCTX attrs written",len(ctxw)); 
for k,v in sorted(ctxw.items()): print("  ",k,len({x.split(':')[0] for x in v}),"writers mods;",len(ctxr.get(k,())),"reader mods",sorted(v)[:3])
own=collections.Counter()
print("\nOUTSIDE writes: player/spec/plan/mem")
for k,v in sorted(outside.items()):
    if re.search(r"player|spec|csi\b|plan|memory|view|valuer|interact|\bmem\b|\bp\.|state",k.split(".")[0]+"."+k): print("  ",k,len(v),v[:3])
# ---- module mutable state
print("\nMODULE state")
glob=[]
for f,t in T.items():
    names={}
    for n in t.body:
        tg=n.targets[0] if isinstance(n,ast.Assign) else n.target if isinstance(n,ast.AnnAssign) else None
        if isinstance(tg,ast.Name) and n.value is not None:
            v=n.value; s=ast.unparse(v)
            if isinstance(v,(ast.Dict,ast.List,ast.Set)) or re.match(r"(dict|list|set|OrderedDict|defaultdict|Counter|collections\.\w+|deque|WeakKeyDictionary|weakref\.\w+)\(",s): names[tg.id]=n.lineno
    mutated=set(); 
    for n in ast.walk(t):
        if isinstance(n,ast.Subscript) and isinstance(n.ctx,(ast.Store,ast.Del)) and isinstance(n.value,ast.Name) and n.value.id in names: mutated.add(n.value.id)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id in names and n.func.attr in("append","add","update","setdefault","pop","clear","popitem","extend","move_to_end"): mutated.add(n.func.value.id)
        if isinstance(n,ast.Global):
            for x in n.names: mutated.add(x); names.setdefault(x,n.lineno)
    for m in sorted(mutated): glob.append((rel(f),m,names[m]))
    glob+= []
print(len(glob),glob)
lru=[(rel(f),n.name,n.lineno) for f,t in T.items() for n in ast.walk(t) if isinstance(n,ast.FunctionDef) and any("cache" in ast.unparse(d) for d in n.decorator_list)]
print("lru_cache functions",len(lru))
idc=[(rel(f),i+1) for f,s in SRC.items() for i,l in enumerate(s.splitlines()) if re.search(r"\bid\((ctx|view|self|s|v)\)",l)]
print("caches keyed by id()",len(idc),idc[:30])
