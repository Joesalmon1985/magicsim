"""What does today's new pilot leave in hand with the mana to cast it? Each own main phase (first question of the turn) of the new-pilot seats of
recorded games: the plan chosen is played in the model; what is not an answer and can still be cast after it, one card at a time, was left.
python left_in_hand.py <runs> <rounds> <out.json> [every n-th game]. Read only; the planner is asked, nothing is played on."""
import json,sys,collections,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
A=sys.argv[:]; R=Path(A[1]); sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import plans,facts
    from commander_lab.pilot.tactics.value import value
    from commander_lab.pilot.model.actions import Wishes,actions
    from commander_lab.pilot.model.apply import apply,settle
    from commander_lab.pilot.strategy import choose
    d,s,name=a; out=[]; seen=set(); q,_=pilot(d,s)
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset())
        if r['active_player']!=name or r['turn'] in seen or not r['message'].startswith('Play spells') or x.stack or not x.main_phase: continue
        seen.add(r['turn'])
        try:
            now,said=x,[]
            for _ in range(5):                                        # as the pilot does: after a plan is done it thinks again, until it waits
                P=plans(now,q.deck); best=P[choose(P,q.weights,.5,q.aim)]
                if not any(a.source for a in best.steps): break
                for step in best.steps: now=apply(now,step)
                now=settle(now)
                said+=[best.name]+[str(a)[:50] for a in best.steps if a.source][:8]
                if now.over or now.won or now.stopped or now.fresh: break
        except Exception as e: out.append((name,d.parent.name,r['turn'],'error',repr(e)[:80],[],0)); continue
        if now.won or now.over: continue
        ids={t.id for t in now.hand}; base=value(now,q.deck); left={}
        for c in actions(now,Wishes()):
            if c.source is None or c.source.id not in ids or not str(c).startswith('cast') or facts.answers(next(t.card for t in now.hand if t.id==c.source.id)): continue
            left[c.source.name]=max(left.get(c.source.name,-99),round(value(settle(apply(now,c)),q.deck)-base,2))
        out.append((name,d.parent.name,r['turn'],best.name,said,left,len(now.hand)))
    return out
if __name__=='__main__':
    J=[]; t=time.time()
    for rnd in A[2].split(','):
        cells=[c for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia'][::int(A[4]) if len(A)>4 else 1]
        for c in cells:
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if c['pilots'][s]=='new']
    with ProcessPoolExecutor(4) as ex: O=[x for y in ex.map(one,J) for x in y]
    Path(A[3]).write_text(json.dumps(O),encoding='utf-8')
    print(len(J),'seats',len(O),'turns',round(time.time()-t),'s; errors',sum(o[3]=='error' for o in O))
    C=collections.defaultdict(list); T=collections.Counter(); W=collections.Counter()
    for o in O:
        T[o[0]]+=1; W[o[0]]+=bool(o[5])
        for c,g in (o[5] or {}).items(): C[o[0],c].append(g)
    for n in sorted(T): print(f"{n}: a castable card left in {W[n]} of {T[n]} turns:",' | '.join(f"{c} {len(g)} ({max(g):+.1f})" for (m,c),g in sorted(C.items(),key=lambda k:-len(k[1])) if m==n and len(g)>1))
