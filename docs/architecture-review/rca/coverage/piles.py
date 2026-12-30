"""Where a new pilot held a spell whose cards an opponent splits (Intuition, Gifts Ungiven) in its own main phase: what it plays today, what a pile is
worth. python piles.py <runs> <round> <deck> [every n-th]. Read only."""
import json,sys,time
A=sys.argv[:]; sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
from pathlib import Path
from find_or_value import pilot
from tests.laws.adapter_pilot import request
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.strategy import choose,worth
R=Path(A[1]); rnd,deck=A[2:4]; step=int(A[4]) if len(A)>4 else 1; n=0; t0=time.time()
for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
    for g in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]:
        for s in range(4):
            if c['seat_names'][s]!=deck: continue
            q,_=pilot(g.parent,s); seen=set()
            for l in open(g.parent/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
                r=json.loads(l); x=q.memory.see(request(r),frozenset())
                own=r['active_player']==deck and x.main_phase; end=r['step']=='END_TURN' and x.ours_next and r['active_player']!=deck
                if x.stack or not (own or end) or not r['message'].startswith('Play') or (r['turn'],own) in seen or not {'Intuition','Gifts Ungiven'}&{t.card.name for t in x.hand}: continue
                seen.add((r['turn'],own)); n+=1
                if n%step: continue
                t=time.process_time(); P=plans(x,q.deck); p=P[choose(P,q.weights,.5,q.aim)]
                pile=[p for p in P if p.name=='a pile']
                print(c['id'],c.get('pilots',['']*4)[s],r['turn'],'own' if own else 'end','| hand',[t.card.name for t in x.hand],'| then',str(r['rationale'])[:60],'| now',p.name,[str(a)[:60] for a in p.steps if a.source][:4],round(worth(p,q.weights),1),'| pile',[(round(worth(b,q.weights),1),[str(a)[:120] for a in b.steps if a.source][-1:],round(b.features.wins_next,2),round(b.features.wins,2)) for b in pile],round(time.process_time()-t,1),'s',flush=True)
