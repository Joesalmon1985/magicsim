"""Which cards does one kind of pilot play that the other leaves in hand? For each deck and card: seats that held it on an own turn, the part that
ever cast or used it, and how many own turns it lay in hand. python cards_used.py <runs> <rounds> [least seats]. Read only."""
import json,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path(sys.argv[1])
def one(a):
    d,s,name,kind=a; held=collections.Counter(); used=collections.Counter(); seen=set(); acts=collections.Counter(); turns=set()
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        if '"message": "Play' not in l and '"message":"Play' not in l: continue
        r=json.loads(l); mine=r['active_player']==name
        me=next((p for p in r['observation'].get('board') or [] if 'hand' in p),None)
        if me is None: continue
        hand={c['id']:c['name'] for c in me['hand'] if 'id' in c}
        if mine and r['turn'] not in turns: turns.add(r['turn']); [held.update([n]) for n in set(hand.values())]
        key=str((r['decision'] or {}).get('choice') or ''); key=key.replace('mana:','')
        if not r['is_pass'] and key:
            n=hand.get(key)
            if n: used[n]+=1
            else:
                n=next((c['name'] for z in ('battlefield','command_zone','graveyard') for c in me.get(z) or [] if c.get('id')==key),None)
                if n: acts[n]+=1
    return kind,name,held,used,acts,len(turns)
if __name__=='__main__':
    J=[]
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s],c['pilots'][s]) for s in range(4) if c['pilots'][s] in ('new','old')]
    A=collections.defaultdict(lambda:[0,0,0]); B=collections.defaultdict(lambda:[0,0]); N=collections.Counter(); T=collections.Counter()
    with ProcessPoolExecutor(4) as ex:
        for k,n,h,u,a,t in ex.map(one,J,chunksize=4):
            N[k,n]+=1; T[k,n]+=t
            for c in set(h)|set(u): A[n,c,k][0]+=1; A[n,c,k][1]+=bool(u[c]); A[n,c,k][2]+=h[c]
            for c in a: B[n,c,k][0]+=1; B[n,c,k][1]+=a[c]
    least=int(sys.argv[3]) if len(sys.argv)>3 else 5
    for n in sorted({n for _,n in N}):
        print(f"\n== {n}: seats old {N['old',n]} new {N['new',n]}, own turns per seat {T['old',n]/N['old',n]:.1f} / {T['new',n]/N['new',n]:.1f}")
        rows=[]
        for c in {c for m,c,_ in A if m==n}:
            o,w=A[n,c,'old'],A[n,c,'new']
            if o[0]>=least and w[0]>=least: rows.append((o[1]/o[0]-w[1]/w[0],c,o,w))
        rows.sort(); f=lambda r:f"{r[1]} {r[2][1]}/{r[2][0]}:{r[3][1]}/{r[3][0]}"
        print('played more by OLD:',' | '.join(f(r) for r in rows[::-1][:13] if r[0]>.12)); print('played more by NEW:',' | '.join(f(r) for r in rows[:7] if r[0]<-.12))
        ab=sorted(((B[n,c,'old'][0]/N['old',n]-B[n,c,'new'][0]/N['new',n],c,B[n,c,'old'],B[n,c,'new']) for c in {c for m,c,_ in B if m==n}),reverse=True)
        print('abilities used in more games by OLD:',' | '.join(f"{c} {o[0]}:{w[0]}" for d,c,o,w in ab[:8] if d>.05),'  by NEW:',' | '.join(f"{c} {o[0]}:{w[0]}" for d,c,o,w in ab[::-1][:5] if d<-.05))
