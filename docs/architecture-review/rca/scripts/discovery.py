"""Of the plays that won recorded games, which does the new model list, and which may its win search use? python discovery.py <open or closed>. Read only; XMage accepted every one of these plays."""
import collections,json,sys,time
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
R,HALF=Path('../CommanderAILab-rounds/runs'),(sys.argv[1] if len(sys.argv)==2 else 'open'); sys.argv=['x','runs','x','1','1']
def one(o):
    from find_or_value import pilot
    from scripts.pair_digest import choice
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.model.actions import Wishes,actions
    from commander_lab.pilot.model.state import Kind
    import commander_lab.pilot.tactics.planner as P
    d=[p.parent for p in (R/f"{o['round']}-{o['cell']}").glob('20*/game.json')][-1]; g=json.loads((d/'game.json').read_text(encoding='utf-8')); s=int(g['winner_seat']); q,me=pilot(d,s)
    X=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]; T=X[-1]['turn']; C=collections.Counter(); miss=collections.Counter(); hid=collections.Counter(); seen=set(); EX=[]; t0=time.time()
    for r in X:
        x=q.memory.see(request(r),frozenset())
        if r['turn']!=T or r['active_player']!=me['name'] or r['is_pass'] or not r['message'].startswith('Play spells') or x.stack or time.time()-t0>25: continue
        c=choice(r)
        if c in('no','yes') or c.startswith('mana:'): continue
        how,_,name=c.partition(' ')
        if (c,len(x.hand),len(x.me.battlefield)) in seen: continue
        seen.add((c,len(x.hand),len(x.me.battlefield)))
        kinds={'cast':(Kind.CAST,),'land':(Kind.LAND,),'activate':(Kind.ACTIVATE,Kind.MANA,Kind.CAST)}.get(how)
        if kinds is None: continue
        A={(a.kind,a.source.name) for a in actions(x,Wishes(wants=frozenset(x.unseen),payments=1)) if a.source}
        if how=='activate' and any(t.card.name==name and t.card.mana_abilities and not any(not a.is_mana for a in t.card.abilities) for t in x.me.battlefield): continue
        C['played']+=1
        if not any((k,name) in A for k in kinds): C['never listed']+=1; miss[c]+=1; EX.append((o['cell'],r['decision_id'][-6:],c,x.pool,sum(not t.tapped for t in x.me.battlefield),str(r['rationale'])[:110])); continue
        rec=[z for z in q.deck.recipes if z.aim!='draw']
        zone=[t for t in (*x.hand,*x.me.battlefield,*x.me.graveyard,*x.me.command) if t.card.name==name][:1]
        if how!='land' and zone and not any(name in g for z in rec for g in z.pieces) and not any(P._helps(zone[0].card,frozenset(n for grp in z.pieces if not P._held(x,z,grp) for n in grp),False,z) for z in rec): C['hidden from every win search']+=1; hid[c]+=1
    return o['name'],C,miss,hid,EX
if __name__=='__main__':
    O=[o for o in json.load(open('docs/architecture-review/rca/missed-wins-split.json')) if o['half']==HALF]
    with ProcessPoolExecutor(5) as ex: Z=list(ex.map(one,O))
    tot=sum((z[1] for z in Z),collections.Counter()); print(HALF,len(O),'winning turns',dict(tot))
    for n in sorted({z[0] for z in Z}): print('  ',n,dict(sum((z[1] for z in Z if z[0]==n),collections.Counter())))
    print('never listed:',sum((z[2] for z in Z),collections.Counter()).most_common(40)); print('hidden:',sum((z[3] for z in Z),collections.Counter()).most_common(45))
    for e in [e for z in Z for e in z[4]][:45]: print('   ',e)
