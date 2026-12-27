exec(open("ast3.py").read().split("# text reads")[0])
# rec sites
S=collections.Counter(); lv=collections.Counter(); byfn=collections.defaultdict(set); mod=collections.defaultdict(collections.Counter)
for (f,q),n in FN.items():
    for c in ast.walk(n):
        if isinstance(c,ast.Call) and (isinstance(c.func,ast.Attribute) and c.func.attr=="rec" or isinstance(c.func,ast.Name) and c.func.id in("rec","Recommendation") or isinstance(c.func,ast.Attribute) and c.func.attr=="Recommendation"):
            a=c.args[1] if len(c.args)>1 else next((k.value for k in c.keywords if k.arg=="score"),None)
            if a is None: continue
            s=ast.unparse(a); sign="veto" if s.startswith("-") else "for"
            l=next((ast.unparse(k.value) for k in c.keywords if k.arg=="csi_level"),"-")
            act=ast.unparse(c.args[0]) if c.args else ""
            S[(f.split("/")[0],sign)]+=1; lv[(sign,l)]+=1; byfn[(f.split("/")[0] if "interact" not in f else "interact",sign)].add((f,q)); mod[f][sign]+=1
print(dict(S)); print({k:len(v) for k,v in byfn.items()}); print(lv.most_common(30))
print(sorted(((f,dict(c)) for f,c in mod.items()),key=lambda x:-sum(x[1].values()))[:25], len(mod))
W=collections.Counter()
for f,s in SRC.items():
    for i,l in enumerate(s.splitlines()):
        if re.search(r"[\"']mana_plan[\"']\]?\s*[:=](?!=)|mana_plan\s*=(?!=)",l): W[rel(f)]+=1
print("places that write mana_plan",sum(W.values()),len(W),W)
