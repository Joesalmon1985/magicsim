"""The same position at the start of own turn 3, played by either pilot: what each does with the turn, and how the game went on. Read only.
   python same_turn.py <runs folder> [<out.json>]   -> figures on the screen, all turns in the file"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parent),'.']
import twins
from scripts.pair_digest import choice
def name(c): return c.get('name') if isinstance(c,dict) else c
def seat(a):
    d,s,me_=a; own=0; last=None; f=d/'decisions'/f'seat{s}.jsonl'; out={}
    g=json.loads((d/'game.json').read_text(encoding='utf-8'))
    for l in f.open(encoding='utf-8') if f.exists() else ():
        r=json.loads(l)
        if r['active_player']==me_ and r['turn']!=last:
            last=r['turn']; own+=1
            me=next((p for p in r['observation'].get('board',[]) if p.get('is_you')),{})
            hand=sorted(name(c) for c in r['observation'].get('hand') or me.get('hand') or [])
            field=sorted(name(c) for c in me.get('battlefield',[]))
            out[own]=dict(turn=r['turn'],hand=hand,field=field,life=me.get('life'),lib=me.get('library_size'),plays=[],said=[])
        if own and r['active_player']==me_ and r['turn']==last:
            c=choice(r)
            if r['message'].startswith('Play') and not r['is_pass']: out[own]['plays'].append(c[:90]); 
            elif not r['message'].startswith('Play') and ('search' in r['message'].lower() or 'library' in r['message'].lower()): out[own]['plays'].append('  finds '+c[:60])
            w=str(r.get('rationale') or '')[:110]
            if r['message'].startswith('Play') and w and (not out[own]['said'] or out[own]['said'][-1]!=w): out[own]['said'].append(w)
    return dict(turns=out,winner=g.get('winner'),won=g.get('winner')==me_,end=g.get('turns') or g.get('final_turn'),ms=0)
if __name__=='__main__':
    J=[];key=[]
    for c,(r,i),o in twins.pairs():
        for s in range(4):
            for w,d in(('swap',twins.folder('tr-s01',c['id'])),('twin',twins.folder(r,i))):
                k={'new':'old','old':'new'}[o[s]] if w=='swap' else o[s]; J.append((d,s,c['seat_names'][s])); key.append((c['id'],s,c['seat_names'][s],k))
    with ProcessPoolExecutor(2) as ex: O=dict(zip(key,ex.map(seat,J,chunksize=8)))
    S=[]
    for (i,s,n,k),v in O.items():
        if k!='new': continue
        w=O[(i,s,n,'old')]; a,b=v['turns'].get(3),w['turns'].get(3)
        if not a or not b: continue
        same=all(a[x]==b[x] for x in('hand','field','life','lib'))
        S.append(dict(cell=i,seat=s,deck=n,same=same,new=a,old=b,new4=v['turns'].get(4),old4=w['turns'].get(4),new_won=v['won'],old_won=w['won']))
    Path(sys.argv[2] if len(sys.argv)>2 else 'runs/same_turn.json').write_text(json.dumps(S,indent=0),encoding='utf-8')
    E=[x for x in S if x['same']]; print('matched seats',len(S),'with the same position at own turn 3',len(E))
    n=lambda t,w:sum(p.lower().startswith(w) for p in t['plays'])
    for d in sorted({x['deck'] for x in E})+['all']:
        Y=[x for x in E if d in(x['deck'],'all')]; m=len(Y)
        print(f'{d:10} {m:3}',*(f"{w}: {sum(n(x['new'],w) for x in Y)/m:.2f} / {sum(n(x['old'],w) for x in Y)/m:.2f}" for w in('cast','activate','  finds')),'won',sum(x['new_won'] for x in Y),'/',sum(x['old_won'] for x in Y),'nothing cast',sum(not n(x['new'],'cast') for x in Y),'/',sum(not n(x['old'],'cast') for x in Y))
