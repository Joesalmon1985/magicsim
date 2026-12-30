"""Own turns of a new pilot at whose start a win by chance is on offer: is it taken, and how did the game end? With today's planner on the
recorded positions. Read only.   python declined.py <rounds> [workers]"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
ARGS=sys.argv[1:]; sys.argv=['x','runs','x','1','1']; R=Path('../CommanderAILab-rounds/runs')
def one(a):
    r,i,s,name=a
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics.planner import plans
    from commander_lab.pilot.strategy import choose
    from commander_lab.pilot.strategy.choose import worth
    ds=[p.parent for p in (R/f'{r}-{i}').glob('20*/game.json')]
    if not ds: return []
    d=ds[-1]; g=json.loads((d/'game.json').read_text(encoding='utf-8')); f=d/'decisions'/f'seat{s}.jsonl'
    if g['status']!='completed' or not f.exists(): return []
    q,me=pilot(d,s); out=[]; last=None
    for l in f.open(encoding='utf-8'):
        x=json.loads(l); y=q.memory.see(request(x),frozenset())
        if x['active_player']!=name or x['turn']==last or not x['message'].startswith('Play spells') or y.stack: continue
        last=x['turn']
        z=plans(y,q.deck); k=choose(z,q.weights,0.0); w=max(range(len(z)),key=lambda j:z[j].features.wins)
        out.append((r,i,name,last,round(z[w].features.wins,3),round(z[k].features.wins,3),z[w].name,z[k].name,round(worth(z[w],q.weights),1),round(worth(z[k],q.weights),1),g.get('winner')==name,g.get('turns')))
    return out
if __name__=='__main__':
    J=[]
    for r in ARGS[0].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']=='ia': J+=[(r,c['id'],s,n) for s,n in enumerate(c['seat_names']) if c['pilots'][s].split('>')[-1].split('@')[0]=='new']
    with ProcessPoolExecutor(int(ARGS[1]) if len(ARGS)>1 else 3) as ex: X=[x for o in ex.map(one,J,chunksize=2) for x in o]
    print('seats',len(J),'own turns',len(X)); lot=lambda p:'0' if p==0 else '<.3' if p<.3 else '.3-.6' if p<.6 else '.6-.95' if p<.95 else '1'
    C=collections.defaultdict(collections.Counter)
    for x in X: C[lot(x[4])]['taken' if x[5]>=x[4]-.01 else 'declined, '+('won' if x[10] else 'lost')]+=1
    for k in ('0','<.3','.3-.6','.6-.95','1'): print(k,dict(C[k]))
    for x in X:
        if x[4]>=.3 and x[5]<x[4]-.01: print(x)
