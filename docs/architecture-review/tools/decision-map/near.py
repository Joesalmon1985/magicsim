exec(open("ast3.py").read().split("# text reads")[0])
import itertools, difflib
# near duplicates: normalised token multiset jaccard on functions of >=6 lines
import io, tokenize, builtins
tok={}
for k,n in FN.items():
    L=n.end_lineno-n.lineno+1
    if L<6: continue
    d=ast.dump(n); parts=re.findall(r"attr='(\w+)'|value='?([^',)]{2,40})|(\bIf|For|Compare|BoolOp|Call|ListComp|GeneratorExp|DictComp|Return|While|Subscript|IfExp|Lambda|Assign)\(",d)
    seq=[a or b or c for a,b,c in parts]; sh={tuple(seq[i:i+5]) for i in range(len(seq)-4)}
    if len(sh)>25: tok[k]=(sh,L)
inv=collections.defaultdict(list)
for k,(s,_) in tok.items():
    for x in s: inv[x].append(k)
pair=collections.Counter()
for x,v in inv.items():
    if 1<len(v)<=60:
        for a,b in itertools.combinations(v,2): pair[(a,b)]+=1
out=[]
for (a,b),c in pair.items():
    j=c/len(tok[a][0]|tok[b][0]); m=c/min(len(tok[a][0]),len(tok[b][0]))
    if (j>=.33) and not(a[0]==b[0] and (a[1].startswith(b[1]) or b[1].startswith(a[1]))): out.append((round(j,2),tok[a][1],tok[b][1],a,b))
out.sort(key=lambda x:-x[0]); print("near dup pairs jaccard>=.33:",len(out)," lines (smaller side)",sum(min(o[1],o[2]) for o in out)); [print("  ",o) for o in out[:45]]
# docs/comment share
tl=cm=dc=bl=0; bymod={}
for f,s in SRC.items():
    ls=s.splitlines(); dl=set()
    for n in ast.walk(T[f]):
        if isinstance(n,(ast.Module,ast.FunctionDef,ast.ClassDef)) and n.body and isinstance(n.body[0],ast.Expr) and isinstance(n.body[0].value,ast.Constant) and isinstance(n.body[0].value.value,str): dl|=set(range(n.body[0].lineno,n.body[0].end_lineno+1))
    c=sum(1 for i,l in enumerate(ls,1) if l.strip().startswith("#") and i not in dl); b=sum(1 for i,l in enumerate(ls,1) if not l.strip() and i not in dl)
    tl+=len(ls);cm+=c;dc+=len(dl);bl+=b; bymod[rel(f)]=(len(ls),len(ls)-c-b-len(dl))
print("lines",tl,"comment",cm,"docstring",dc,"blank",bl,"code",tl-cm-dc-bl); json.dump(bymod,open("loc.json","w"))
print("csi code",sum(v[1] for k,v in bymod.items() if k.startswith("csi/")),"interact",sum(v[1] for k,v in bymod.items() if "interact" in k))
long=sum(1 for s in SRC.values() for l in s.splitlines() if len(l)>140); print("lines >140 chars",long)
