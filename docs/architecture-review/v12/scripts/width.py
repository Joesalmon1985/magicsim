"""How wide, deep and dear is an open search of single plays in one turn? Starts of own turns 1 to 6 from recorded four-player games, all six decks.
python width.py <runs folder> <round> <positions per deck> <seconds each>. Read only. One step = one play of ours, resolved (nobody answers)."""
import json,sys,collections,time,random,statistics as st
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
R=Path(sys.argv[1]); RND=sys.argv[2]; N=int(sys.argv[3]); SEC=float(sys.argv[4])
def settle(s):
    from commander_lab.pilot.model.apply import apply
    from commander_lab.pilot.model.state import PASS
    for _ in range(12):
        if not s.stack or s.over or s.stopped: break
        s=apply(s,PASS)
    return s
def spread(x,deck,payments,sec):
    from commander_lab.pilot.model.apply import apply
    from commander_lab.pilot.model.actions import actions,Wishes
    from commander_lab.pilot.model.state import Kind
    from commander_lab.pilot.tactics.wanted import wanted
    seen={x.key}; layer=[x]; out=[]; t0=time.perf_counter(); tried=0; cut=False; ends=0; gen=0.0
    for depth in range(1,13):
        nxt=[]; raw=0; widths=[]; names=[]
        for s in layer:
            if time.perf_counter()-t0>sec: cut=True; break
            t=time.perf_counter(); w=Wishes(wants=wanted(s,deck),payments=payments); A=[a for a in actions(s,w) if a.kind is not Kind.PASS]; gen+=time.perf_counter()-t
            widths.append(len(A)); names.append(len({(a.kind,a.source.name if a.source else '',a.ability) for a in A})); fresh=0
            for a in A:
                if time.perf_counter()-t0>sec: cut=True; break
                y=settle(apply(s,a)); tried+=1; raw+=1
                if y.key in seen: continue
                seen.add(y.key); fresh+=1
                if not (y.over or y.stopped): nxt.append(y)
                else: ends+=1
            if cut: break
        if widths: out.append(dict(depth=depth,nodes=len(layer),width=st.mean(widths),widest=max(widths),names=st.mean(names),new=len(nxt),raw=raw))
        layer=nxt
        if cut or not layer: break
    s=time.perf_counter()-t0
    return dict(layers=out,distinct=len(seen),tried=tried,sec=s,gen=gen,whole=not cut,ends=ends)
def one(a):
    d,s,want=a
    from scripts.relay_check import make
    from commander_lab.players.base import SeatInfo
    from tests.laws.adapter_pilot import request
    from scripts.train_round import NEW_PILOT
    from commander_lab.pilot.tactics import plans
    m=json.loads((d/'game.json').read_text(encoding='utf-8')); me=m['seats'][s]
    p=make(NEW_PILOT); p.on_game_start(SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":o['name'],"commander":o['commander']} for o in m['seats'] if o['seat']!=s],choice_seed='x')); q=p.pilot
    own=0;last=None
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==me['name'] and r['turn']!=last: own+=1; last=r['turn']
        x=q.memory.see(request(r),frozenset())
        if own==want and r['active_player']==me['name'] and r['message'].startswith('Play spells') and x.main_phase and not x.stack:
            t=time.perf_counter(); o=plans(x,q.deck); now=time.perf_counter()-t
            return dict(name=me['name'],own=own,hand=len(x.hand),board=len(x.me.battlefield),planner_ms=now*1000,p1=spread(x,q.deck,1,SEC),p3=spread(x,q.deck,3,SEC),game=d.parent.name)
        if own>want: return None
if __name__=='__main__':
    rng=random.Random(20261230); C=[c for c in json.loads((R/RND/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']; J=[]
    by=collections.defaultdict(list)
    for c in C:
        g=[p.parent for p in (R/f"{RND}-{c['id']}").glob('20*/game.json')]
        for s,n in enumerate(c['seat_names']): by[n].append((g[-1],s))
    for n in sorted(by):
        for i in range(N): J.append((*rng.choice(by[n]),1+i%6))
    with ProcessPoolExecutor(4) as ex: O=[o for o in ex.map(one,J) if o]
    Path(sys.argv[5]).write_text(json.dumps(O),encoding='utf-8') if len(sys.argv)>5 else None
    q=lambda v,p:sorted(v)[min(len(v)-1,int(len(v)*p))]
    print('positions',len(O),collections.Counter(o['name'] for o in O)); print('planner now ms: median',round(q([o['planner_ms'] for o in O],.5)),'95%',round(q([o['planner_ms'] for o in O],.95)))
    for k,t in(('p1','one payment per play'),('p3','three payments')):
        w=[o[k]['whole'] for o in O]; print(f'== {t}: whole turn seen in {sum(w)} of {len(w)} within {SEC} s; ms per play tried',round(1000*sum(o[k]['sec'] for o in O)/max(1,sum(o[k]['tried'] for o in O)),2),'of which listing plays',f"{100*sum(o[k]['gen'] for o in O)/sum(o[k]['sec'] for o in O):.0f}%")
        for d in range(1,9):
            L=[l for o in O for l in o[k]['layers'] if l['depth']==d]
            if L: print(f"  depth {d}: positions {len(L)}; plays per state median {q([l['width'] for l in L],.5):.1f} 95% {q([l['width'] for l in L],.95):.0f} (names {q([l['names'] for l in L],.5):.1f}); states here median {q([l['nodes'] for l in L],.5)} 95% {q([l['nodes'] for l in L],.95)}; tried that led to a new state {100*sum(l['new'] for l in L)/max(1,sum(l['raw'] for l in L)):.0f}%")
        for T in range(1,7):
            v=[o for o in O if o['own']==T]; 
            if v: print(f"  own turn {T}: n {len(v)}, whole {sum(o[k]['whole'] for o in v)}, distinct states median {q([o[k]['distinct'] for o in v],.5)} 95% {q([o[k]['distinct'] for o in v],.95)}, seconds median {q([o[k]['sec'] for o in v],.5):.2f}")
        print('  whole by deck',{n:f"{sum(o[k]['whole'] for o in O if o['name']==n)}/{sum(o['name']==n for o in O)}" for n in sorted(by)})
