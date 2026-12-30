"""From the same position at own turn 3: what does each kind of pilot make of it? Read only.
A swap game and its twin (same deal, seats, opening pilots) are alike up to the handover; from there on each seat is played by the other kind.
   python twins.py <runs folder> [twin rounds, comma separated]
Figures are new minus old in the same seat of the same deal, at the start of the seat's own turn 3 (must be 0), 4, 5, 6, 7. Error: by games, not seats."""
import json,sys,collections,statistics as st
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
from scripts.pair_digest import choice
R=Path(sys.argv[1]) if len(sys.argv)>1 else Path('runs'); T=(sys.argv[2] if len(sys.argv)>2 else 'tr-r25,tr-s03').split(',')
def folder(r,i):
    d=[p.parent for p in (R/f'{r}-{i}').glob('20*/game.json') if json.loads(p.read_text(encoding='utf-8')).get('status')=='completed']
    return d[-1] if d else None
LANDY=('land','Land')
def known(c):
    from commander_lab.pilot.cards import find
    try: return find(str(c.get('name')).split(' // ')[0])
    except Exception: return None
def island(c): return bool((k:=known(c)) and k.is_land)
def isbeast(c): return bool((k:=known(c)) and k.is_creature)
def seat(a):
    d,s,name=a; own=0;last=None;at={};n=collections.Counter()
    f=d/'decisions'/f'seat{s}.jsonl'
    for l in f.open(encoding='utf-8') if f.exists() else ():                      # dead before its first decision: no turns
        r=json.loads(l)
        if r['active_player']==name and r['turn']!=last:
            last=r['turn']; own+=1
            b=r['observation'].get('board',[]); me=next((p for p in b if p.get('is_you')),None)
            if me:
                bf=me.get('battlefield',[])
                at[own]=dict(lands=sum(map(island,bf)),nonland=sum(not island(c) for c in bf),beasts=sum(map(isbeast,bf)),hand=me['hand_size'],seen=-me['library_size'],life=me['life'],graveyard=len(me.get('graveyard',[])),
                    foes_nonland=sum(sum(not island(c) for c in p.get('battlefield',[])) for p in b if not p.get('is_you'))/3,foes_life=sum(p['life'] for p in b if not p.get('is_you'))/3,**{k:n[k] for k in('casts','own_casts','activations','searches','passes_with_play')})
        m=r['message']; c=choice(r); 
        if m.startswith('Play spells'):
            if c.startswith('cast'): n['casts']+=1; n['own_casts']+=r['active_player']==name
            elif c.startswith('activate'): n['activations']+=1
            elif r['is_pass'] and r['active_player']==name and len((r['legal'] or {}).get('choices') or [])>0 and 'MAIN' in str(r['step']).upper(): n['passes_with_play']+=1
        elif 'library' in m.lower() or 'search' in m.lower(): n['searches']+=1
    return at
def pairs():
    L=lambda r:[c for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    A={(c['game_seed'],tuple(c['seat_names']),tuple(c['pilots'])):(r,c['id']) for r in T if (R/r/'manifest.json').exists() for c in L(r)}
    for c in L('tr-s01'):
        o=tuple(p.split('>')[0] for p in c['pilots']); k=(c['game_seed'],tuple(c['seat_names']),o)
        if k in A and folder('tr-s01',c['id']) and folder(*A[k]): yield c,A[k],o
if __name__=='__main__':
    P=list(pairs()); J=[]; key=[]
    for c,(r,i),o in P:
        for s in range(4):
            for w,d in(('swap',folder('tr-s01',c['id'])),('twin',folder(r,i))):
                kind={'new':'old','old':'new'}[o[s]] if w=='swap' else o[s]; J.append((d,s,c['seat_names'][s])); key.append((c['id'],s,c['seat_names'][s],kind))
    with ProcessPoolExecutor(4) as ex: O=dict(zip(key,ex.map(seat,J,chunksize=8)))
    print('pairs of games',len(P)); F=['lands','nonland','beasts','hand','seen','life','graveyard','casts','own_casts','activations','searches','passes_with_play','foes_nonland','foes_life']
    print(f"{'new minus old':18}"+''.join(f'   turn {t:<14}' for t in(3,4,5,6,7)))
    for f in F:
        row=f'{f:18}'
        for t in(3,4,5,6,7):
            g=collections.defaultdict(list); ns=[];os_=[]
            for (i,s,n,k),v in O.items():
                if k!='new': continue
                w=O[(i,s,n,'old')]
                if t in v and t in w: g[i].append(v[t][f]-w[t][f]); ns.append(v[t][f]); os_.append(w[t][f])
            m=[sum(x) for x in g.values()]; N=sum(map(len,g.values()))
            if N<8: row+=f"{'-':>18}"; continue
            mean=sum(m)/N; se=(sum((sum(x)-mean*len(x))**2 for x in g.values()))**.5/N
            row+=f'  {mean:+6.2f}±{se:4.2f} ({st.mean(os_):4.1f})'
        print(row)
    print('seats alive in both',{t:sum(1 for (i,s,n,k),v in O.items() if k=='new' and t in v and t in O[(i,s,n,'old')]) for t in(3,4,5,6,7)})
