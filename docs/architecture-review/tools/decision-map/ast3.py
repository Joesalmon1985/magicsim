import ast, re, collections, json, hashlib
from pathlib import Path
R=Path("~/Documents/Cursor/CommanderAILab-v11"); A=R/"commander_lab/agents"
FILES=sorted(A.glob("**/*.py")); rel=lambda f:f.relative_to(A).as_posix()
SRC={f:f.read_text(encoding="utf-8") for f in FILES}; T={f:ast.parse(s) for f,s in SRC.items()}
FN={}
for f,t in T.items():
    st=[]
    def walk(n,q):
        for c in ast.iter_child_nodes(n):
            if isinstance(c,(ast.FunctionDef,ast.ClassDef)):
                if isinstance(c,ast.FunctionDef): FN[(rel(f),".".join(q+[c.name]))]=c
                walk(c,q+[c.name])
            else: walk(c,q)
    walk(t,[])
print("functions",len(FN))
# text reads
reason=[]
RX=re.compile(r"\b(reason|rationale|explanation|\.why|\.obstacle|\.label\(\))")
for f,t in T.items():
    for n in ast.walk(t):
        hit=None
        if isinstance(n,ast.Compare) and any(isinstance(o,(ast.In,ast.NotIn,ast.Eq,ast.NotEq)) for o in n.ops):
            s=ast.unparse(n); 
            side=[ast.unparse(x) for x in [n.left,*n.comparators]]
            tgt=[x for x in side if re.search(r"(^|\.|\b)(reason|rationale|explanation|why)\b|\.get\('reason'\)|\.label\(\)|\['reason'\]",x) and not x.startswith("'")]
            strs=any(isinstance(y,ast.Constant) and isinstance(y.value,str) for x in [n.left,*n.comparators] for y in ast.walk(x)) or any(isinstance(o,(ast.In,ast.NotIn)) for o in n.ops)
            if tgt and strs: hit=s
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute):
            s=ast.unparse(n)
            if n.func.attr in("search","match","findall","fullmatch","finditer","sub") and any(re.search(r"\b(reason|rationale|explanation|why|said)\b|\.label\(\)",ast.unparse(a)) for a in n.args): hit=s
            if n.func.attr in("startswith","endswith","split","find","partition") and re.search(r"\b(reason|rationale|explanation|why)\b|\.label\(\)",ast.unparse(n.func.value)): hit=s
        if hit: reason.append((rel(f),n.lineno,hit[:150]))
reason=sorted(set(reason))
print("REASON reads",len(reason)); 
for r in reason: print("  ",*r)
# prompt message matching
msg=collections.Counter()
for f,t in T.items():
    for n in ast.walk(t):
        if isinstance(n,ast.Constant) or not isinstance(n,(ast.Call,ast.Compare)): continue
        s=ast.unparse(n)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in("search","match","fullmatch","startswith","findall") and re.search(r"\b(msg|message)\b",s): msg[rel(f)]+=1
        if isinstance(n,ast.Compare) and isinstance(n.ops[0],(ast.In,ast.NotIn)) and re.search(r"\b(msg|message)\b",ast.unparse(n.comparators[0])): msg[rel(f)]+=1
print("PROMPT text matches",sum(msg.values()),"in",len(msg),"modules",msg.most_common(12))
