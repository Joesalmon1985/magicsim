import sys,json,time,collections; sys.path.insert(0,'.'); S0='.'; sys.path.insert(0,S0); sys.path.insert(0,'../CommanderAILab-v11/docs/architecture-review/rca/scripts')
from pathlib import Path; from concurrent.futures import ProcessPoolExecutor
ARGS=sys.argv[1:]; sys.argv=['x','runs','x','1','1']; R=Path('../CommanderAILab-rounds/runs')
def one(a):
    o,mode,f=a
    from find_or_value import pilot,words
    from tests.laws.adapter_pilot import request
    import commander_lab.pilot.tactics.planner as P
    if mode=='float': import proto; proto.on(f)
    from commander_lab.pilot.strategy import choose
    d=[p.parent for p in (R/f"{o['round']}-{o['cell']}").glob('20*/game.json')][-1]; g=json.loads((d/'game.json').read_text(encoding='utf-8')); s=int(g['winner_seat']); q,me=pilot(d,s)
    X=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]; T=X[-1]['turn']
    for r in X:
        x=q.memory.see(request(r),frozenset())
        if r['turn']==T and r['active_player']==me['name'] and r['message'].startswith('Play spells') and not x.stack: break
    t=time.perf_counter()
    try: z=P.plans(x,q.deck)
    except Exception as e: return o|dict(now='error '+repr(e)[:200],sec=0,pick='',steps='')
    c=z[choose(z,q.weights,0.0)]; w=[p for p in z if p.after.won]
    return o|dict(now='win' if w else 'engine' if any(e in c.name for e in('endless','all it can find')) else 'loop set-up' if c.aim.value!='hold' and c.name not in('a good turn','a land') else 'nothing',pick=c.name,steps=words(c.steps)[:300],sec=time.perf_counter()-t)
if __name__=='__main__':
    O=[o for o in json.load(open('docs/architecture-review/rca/missed-wins-split.json')) if o['half']==ARGS[0] and (ARGS[3]=='all' or o['name'] in ARGS[3].split(','))]
    with ProcessPoolExecutor(4) as ex: X=list(ex.map(one,[(o,ARGS[1],int(ARGS[2])) for o in O]))
    print(ARGS,len(X),'before',collections.Counter(x['before'] for x in X),'now',collections.Counter(x['now'][:40] for x in X),'sec median',round(sorted(x['sec'] for x in X)[len(X)//2],2),'max',round(max(x['sec'] for x in X),1))
    for x in X:
        if x['now']!=x['before']: print('  ',x['cell'],x['name'],x['before'],'->',x['now'],'|',x['pick'],'|',x['steps'][:260])
