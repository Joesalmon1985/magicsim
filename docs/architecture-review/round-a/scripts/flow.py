"""Median cards seen and permanents, paired seats (same deal and deck, new and old), turns before the winning one only."""
import json,sys,statistics as st,collections,math
R=json.load(open(sys.argv[1])); P=collections.defaultdict(dict)
for r in R: P[(r['run'][:-2],r['name'])][r['kind']]=r
print(len(P),'pairs')
def show(t,f,sel=lambda n,o:True):
    d=[];a=[];b=[]
    for p in P.values():
        n,o=p['new'],p['old']; T=str(t)
        if T in n['own'] and T in o['own'] and not(n['won'] and n['own_turns']==t) and not(o['won'] and o['own_turns']==t) and n['own'][T]['lib']>40 and o['own'][T]['lib']>40:
            x,y=f(n['own'][T]),f(o['own'][T]); a.append(x);b.append(y);d.append(x-y)
    return f"{st.mean(a):.2f}/{st.mean(b):.2f} (diff {st.mean(d):+.2f} se {st.stdev(d)/math.sqrt(len(d)):.2f}, n {len(d)})"
for t in range(1,7):
    print('own turn',t); 
    for name,f in(('cards gone from library',lambda x:99-x['lib']),('hand',lambda x:x['hand']),('permanents',lambda x:x['perm']),('creatures',lambda x:x['cre']),('life',lambda x:x['life'])): print('   ',name,show(t,f))
w=lambda k:[r for r in R if r['kind']==k]
for k in('new','old'): print(k,'own turns played, mean',st.mean(r['own_turns'] for r in w(k)))
# does the gap depend on who opens / seat order, and on the deals the old side won early
