"""What today's new pilot weighs at one recorded moment: every plan with its numbers and its worth for strategy.
python ask.py <runs> <run folder without the date> <seat> <turn> [k-th question of our main phase in that turn, 0 first]. Read only."""
import json,sys
A=sys.argv[:]; sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
from pathlib import Path
from find_or_value import pilot
from tests.laws.adapter_pilot import request
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.strategy import choose,worth
d=sorted((Path(A[1])/A[2]).glob('20*/game.json'))[-1].parent; s=int(A[3]); turn=int(A[4]); k=int(A[5]) if len(A)>5 else 0; q,_=pilot(d,s)
for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
    r=json.loads(l); x=q.memory.see(request(r),frozenset())
    if r['turn']==turn and x.main_phase and not x.stack and r['message'].startswith('Play'):
        if k==0: break
        k-=1
print('hand',[t.card.name for t in x.hand],'| board',[t.card.name+('*' if t.tapped else '') for t in x.me.battlefield],'| life',x.me.life,'pool',x.pool,'| then:',r['rationale'][:80]); 
print('theirs',[(o.name,o.life,o.hand_size,[t.card.name for t in o.battlefield if t.card.static or t.card.triggers][:7]) for o in x.others])
P=plans(x,q.deck); i=choose(P,q.weights,.5,q.aim)
for j,p in enumerate(P):
    f=p.features; print('>' if i==j else ' ',round(worth(p,q.weights),2),p.aim.value,p.name,[str(a)[:46] for a in p.steps if a.source][:7],{k:round(v,2) for k,v in f.terms().items() if v})
