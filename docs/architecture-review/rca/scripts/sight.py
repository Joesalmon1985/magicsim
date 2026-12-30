"""Does each kind see the wins of the other, from the start of the winning turn? python sight.py <shoes.json> <out.json> new|old [factor]
new: old pilots' wins given to the new planner, its limits times <factor>. old: the new pilots' wins given to the old pilot (its own words say whether it commits to a win). Read only."""
import json,sys,collections,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.'); R=Path('runs')
ENG=('endless','deck in hand','all it can find')
def one(a):
    o,who,f=a
    from scripts.relay_check import make
    from commander_lab.players.base import SeatInfo
    from tests.laws.adapter_pilot import request
    from scripts.train_round import NEW_PILOT,AGENT
    d=[p.parent for p in (R/f"{o['round']}-{o['cell']}").glob('20*/game.json')][-1]; m=json.loads((d/'game.json').read_text(encoding='utf-8')); s=o['seat']; me=m['seats'][s]
    info=SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":x['name'],"commander":x['commander']} for x in m['seats'] if x['seat']!=s],choice_seed='x')
    rows=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]; T=rows[-1]['turn']
    first=next((i for i,r in enumerate(rows) if r['turn']==T and r['active_player']==me['name'] and r['message'].startswith('Play spells') and not r['observation'].get('stack')),None)
    out=dict(round=o['round'],cell=o['cell'],name=o['name'],kind=o['kind'],did=str(rows[first]['rationale'])[:170] if first is not None else '')
    if first is None: return out|dict(sees='no prompt')
    t=time.perf_counter()
    if who=='new':
        import commander_lab.pilot.tactics.planner as P
        if f>1:
            real=P.search
            def wide(start,goal,*,nodes=P.NODES,tries=P.TRIES,lines=6): return real(start,goal,nodes=nodes*f,tries=tries*f,lines=lines)
            P.search=wide
        from commander_lab.pilot.strategy import choose
        p=make(NEW_PILOT); p.on_game_start(info); q=p.pilot
        for r in rows[:first+1]: x=q.memory.see(request(r),frozenset())
        z=P.plans(x,q.deck); c=z[choose(z,q.weights,0.0)]; w=[p for p in z if p.after.won]
        return out|dict(sees='win' if w else 'engine' if any(e in c.name for e in ENG) else 'loop set-up' if c.aim.value!='hold' and c.name not in('a good turn','a land') else 'nothing',pick=c.name,cut=sorted(map(str,x.memo.get('cut') or ())),sec=time.perf_counter()-t)
    from commander_lab.players.relay import watch
    p=make(AGENT['ia',o['name']]); p.on_game_start(info)
    if hasattr(p,'on_engine'): p.on_engine(convoke=True)
    for r in rows[:first]: 
        try: watch(p,request(r))
        except Exception as e: return out|dict(sees='error',err=repr(e)[:200])
    a=p.decide(request(rows[first])); w=str(getattr(a,'rationale',a))
    return out|dict(sees='win' if '[win]' in w else 'set-up' if '[set-up]' in w else 'nothing',pick=w[:200],sec=time.perf_counter()-t)
if __name__=='__main__':
    O=json.load(open(sys.argv[1],encoding='utf-8')); who=sys.argv[3]; f=int(sys.argv[4]) if len(sys.argv)>4 else 1
    J=[(o,who,f) for o in O if o['own_win'] and o['kind'].split('>')[0 if o['own_turns']<3 else -1]!=who]
    with ProcessPoolExecutor(5) as ex: X=list(ex.map(one,J))
    Path(sys.argv[2]).write_text(json.dumps(X),encoding='utf-8')
    C=lambda r:'committed' if '[win]' in r['did'] and ('committed' in r['did'] or 'verified' in r['did']) else 'other win talk' if '[win]' in r['did'] else 'none'
    print(who,'x',f,'in the seats of the others:',collections.Counter(x['sees'] for x in X)); print(collections.Counter((C(x),x['sees']) for x in X) if who=='new' else collections.Counter((x['did'].split('(')[0].strip()[:34],x['sees']) for x in X))
    print(collections.Counter((x['name'],x['sees']) for x in X if x['sees'] in('nothing','error'))); print([x.get('err') for x in X if x.get('err')][:2]); print('seconds: median',sorted(x.get('sec',0) for x in X)[len(X)//2],'max',max(x.get('sec',0) for x in X))
