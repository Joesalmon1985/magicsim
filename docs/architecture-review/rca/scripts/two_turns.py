"""Every distinct way to play this turn, each followed by the pilot's own look at next turn (known cards only): is there one that sets up a win the pilot did not choose?
python two_turns.py <runs> <rounds> <positions per deck> <seconds> <out.json> [new|old]: seats of that kind. Read only."""
import json,sys,collections,time,random
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.'); sys.path.insert(0,str(Path(__file__).parent))
R=Path(sys.argv[1]); N=int(sys.argv[3]); SEC=float(sys.argv[4]); KIND=sys.argv[6] if len(sys.argv)>6 else 'new'
from find_or_value import pilot,every,words
def one(a):
    d,s,T=a
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import plans,ahead
    from commander_lab.pilot.tactics.planner import _Then
    from commander_lab.pilot.tactics.plan import Aim
    from commander_lab.pilot.strategy.choose import choose
    q,me=pilot(d,s); own=0;last=None
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==me['name'] and r['turn']!=last: own+=1; last=r['turn']
        x=q.memory.see(request(r),frozenset())
        if own>T: return None
        if own==T and r['active_player']==me['name'] and r['message'].startswith('Play spells') and x.main_phase and not x.stack: break
    else: return None
    o=plans(x,q.deck); p=o[choose(o,q.weights,0.0)]; base=dict(game=d.parent.name,seat=s,name=me['name'],own=own,aim=p.aim.value,steps=words(p.steps),hand=[h.card.name for h in x.hand])
    if p.after.won: return base|dict(win=True)
    E,whole=every(x,q.deck,SEC/4); t=time.perf_counter(); finds=_Then(frozenset()); best=(0.0,'');n=0; win=max((z.chance for _,z in E if z.won),default=0)
    for st,z in sorted(E,key=lambda e:-len(e[0])):
        if time.perf_counter()-t>SEC: whole=False; break
        if z.over or z.stopped: continue
        n+=1; c=ahead.chance(z,q.deck,finds)
        if c>best[0]+1e-6: best=(c,words(st))
    return base|dict(win=False,mine=p.features.wins_next,offered=max(z.features.wins_next for z in o),best=best[0],best_steps=best[1],ends=n,whole=whole,win_now=win)
if __name__=='__main__':
    rng=random.Random(11); by=collections.defaultdict(list)
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            g=[p.parent for p in (R/f"{rnd}-{c['id']}").glob('20*/game.json')]
            for s,n in enumerate(c['seat_names']):
                if g and c['pilots'][s].endswith(KIND): by[n].append((g[-1],s))
    J=[(*rng.choice(by[n]),2+i%4) for n in sorted(by) for i in range(N)]
    with ProcessPoolExecutor(4) as ex: O=[o for o in ex.map(one,J) if o]
    Path(sys.argv[5]).write_text(json.dumps(O),encoding='utf-8'); D=[o for o in O if not o['win']]
    print('positions',len(O),'win now planned',len(O)-len(D),'| of the rest',len(D),'searched whole',sum(o['whole'] for o in D),'; a win now it did not see',sum(o['win_now']>0 for o in D))
    print('some turn sets up a win for next turn:',sum(o['best']>0 for o in D),'; the pilot chose one:',sum(o['mine']>0 for o in D),'; offered but not chosen',sum(o['offered']>0 and o['mine']==0 for o in D),'; exists, not offered',sum(o['best']>0 and o['offered']==0 for o in D),'; better by .1 than the best offered',sum(o['best']>o['offered']+.1 for o in D))
    for o in sorted(D,key=lambda o:o['mine']-o['best'])[:12]: print(f"{o['game'][:22]} {o['name']} T{o['own']} mine {o['mine']:.2f} offered {o['offered']:.2f} best {o['best']:.2f} | planned {o['steps'][:110]} | better {o['best_steps'][:190]}")
