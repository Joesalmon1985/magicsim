"""Would today's new pilot play this card? Every recorded own main phase (first question of the turn) of a new-pilot seat of this deck that held it.
python would_play.py <runs> <rounds> <deck> "<card>|<card>". Read only: the game is not played on, only the plans are asked for."""
import json,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
A=sys.argv[:]; R=Path(A[1]); sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.model.actions import Wishes,actions
    d,s,name,cards=a; q=None; out=[]; seen=set()
    rows=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8') if any(c in l for c in cards)]
    if not rows: return out
    q,_=pilot(d,s)
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset())
        if r['active_player']!=name or r['turn'] in seen or not r['message'].startswith('Play spells') or x.stack or not x.main_phase: continue
        seen.add(r['turn']); held=[c for c in cards if any(t.card.name==c for t in x.hand)]
        if not held: continue
        P=plans(x,q.deck); from commander_lab.pilot.strategy import choose
        try: best=P[choose(P,q.weights,.5,q.aim)]
        except Exception: best=P[0]
        for c in held:
            can=any(a.source and a.source.name==c for a in actions(x,Wishes()))
            out.append((c,'cast in the plan chosen' if any(a.source and a.source.name==c for a in best.steps) else 'cast in another plan' if any(a.source and a.source.name==c for p in P for a in p.steps) else 'castable, in no plan' if can else 'not castable',d.parent.name[7:],r['turn'],best.name,[str(a)[:44] for a in best.steps if a.source][:6],[t.card.name for t in x.hand],[t.card.name for t in x.me.battlefield if not t.card.is_land],sum(t.card.is_land for t in x.me.battlefield)))
    return out
if __name__=='__main__':
    J=[]
    for rnd in A[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,A[3],A[4].split('|')) for s in range(4) if c['pilots'][s]=='new' and c['seat_names'][s]==A[3]]
    with ProcessPoolExecutor(4) as ex: O=[x for y in ex.map(one,J) for x in y]
    for c in A[4].split('|'):
        z=[o for o in O if o[0]==c]; print('\n##',c,dict(collections.Counter(o[1] for o in z)))
        for o in [o for o in z if o[1]!='cast in the plan chosen' and o[1]!='not castable'][:3]: print('  ',o[1:])
