"""Seats alive on own turn t in both games of a pair from the same start: who wins on turns 3 and 4, how, and what the other kind did there. Read only."""
import json,sys,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); sys.path.insert(0,'.')
from twins import folder,R,pairs
from hazard import game
from scripts.pair_digest import choice
import re
def plays(d,s,name,lo=3,hi=4):
    own=0;last=None;out=collections.defaultdict(list)
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==name and r['turn']!=last: last=r['turn']; own+=1
        if own>hi: break
        if own>=lo and r['active_player']==name and r['message'].startswith('Play spells') and not r['is_pass']:
            c=choice(r); out[own].append(c)
    return out
if __name__=='__main__':
    n=collections.Counter()
    for c,k,o in pairs():
        ds,dt=folder('tr-s01',c['id']),folder(*k); gs,gt=game(ds),game(dt)
        for s in range(4):
            nm=c['seat_names'][s]; old,new=((ds,gs),(dt,gt)) if o[s]=='new' else ((dt,gt),(ds,gs))
            for kind,(d,g),(e,h) in(('old',old,new),('new',new,old)):
                if g[0] is not None and int(g[0])==s and g[1][nm] in(3,4):
                    a,b=plays(d,s,nm),plays(e,s,nm); same=a[3]==b[3]
                    n[kind,g[1][nm],'same turn 3' if same else 'other turn 3','other also won then' if h[0] is not None and int(h[0])==s and h[1][nm]<=g[1][nm] else 'other seat won before' if h[1][nm]<g[1][nm] else 'other played on']+=1
                    if g[1][nm]==4:
                        print(f"## {c['id']} {nm}: {kind} won on turn 4; the other: {'won' if h[0] is not None and int(h[0])==s else 'lost'} (its turns {h[1][nm]})")
                        for q,z in((kind,a),('other',b)):
                            for t in(3,4): print('   ',q,t,'; '.join(re.sub(r'activate ([^,;]*): .*',r'act \1',x)[:44] for x in z[t][:22]),f'(+{len(z[t])-22})' if len(z[t])>22 else '')
    for k,v in sorted(n.items()): print(v,k)
