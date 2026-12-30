"""One short file per seat whose first difference is a new and an old pilot in exactly the same position (same_start.py): the position, then the next three own turns of both.
python twin_digest.py <runs folder> <twin rounds> <out folder>. Read only."""
import json,sys,re,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
H=Path(__file__).parent
for p in(str(H),str(H.parents[1]/'v12/scripts'),'.'): sys.path.insert(0,p)
from strict import key
from scripts.pair_digest import choice,side
from twins import folder,R,pairs
def rows(d,s): return [json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]
def text(r):
    b=r['observation']['board']; me=next(p for p in b if p.get('is_you'))
    return ['Hand: '+', '.join(c['name'] for c in me.get('hand',[]))]+['  '+('(YOU) ' if p.get('is_you') else '')+side(p)+(f"; graveyard: {', '.join(c['name'] for c in p.get('graveyard',[])[-14:])}" if p.get('graveyard') else '') for p in b]
def story(X,i,name,g,seat):
    out=[f"Result: {'WON' if g['winner_seat'] is not None and int(g['winner_seat'])==seat else 'lost to '+str(g['winner'])}, game lasted {g['turns']} turns"]; own=0;last=None;turn=None;rep=0;prev=''
    for k,r in enumerate(X):
        mine=r['active_player']==name
        if mine and r['turn']!=last: last=r['turn']; own+=1; new=True
        else: new=False
        if k<i: first=own; continue
        if own>first+3: out.append('(later turns left out)'); break
        if new and k>i: out+=[f"-- own turn {own} (T{r['turn']}) begins; life {[(p['name'],p['life']) for p in r['observation']['board']]}",*text(r)[:1],text(r)[1+next(n for n,p in enumerate(r['observation']['board']) if p.get('is_you'))]]
        c=choice(r); m=r['message']
        if r['is_pass'] and not(mine and m.startswith('Play spells') and 'MAIN' in str(r['step'])) or c in('no','None','') or c.startswith('mana:') or re.search(r'Pay|mana ability',m): continue
        l=f"{m[:46]} -> {c[:90]}"
        if l==prev or re.sub(r'\d','',l)==re.sub(r'\d','',prev): rep+=1; continue
        prev=l; out.append(f"  #{k}{'' if mine else ' ('+r['active_player']+' turn)'} {l} -- {re.sub(chr(10),' ',str(r['rationale']))[:150]}")
        if len(out)>85: out.append('(cut)'); break
    return out
def one(j):
    c,k,o,s,out=j; name=c['seat_names'][s]; ds,dt=folder('tr-s01',c['id']),folder(*k); X,Y=rows(ds,s),rows(dt,s); own=0;last=None
    for i,(p,q) in enumerate(zip(X,Y)):
        if p['active_player']==name and p['turn']!=last: own+=1; last=p['turn']
        kp,kq=key(p),key(q)
        if any(kp[z]!=kq[z] for z in kp) or p['message']!=q['message']: return None
        if choice(p)!=choice(q):
            if own<3: return ('EARLY',c['id'],name)
            G=[json.loads((d/'game.json').read_text(encoding='utf-8')) for d in(ds,dt)]
            sw='new' if o[s]=='old' else 'old'; V={sw:(X,G[0],p),o[s]:(Y,G[1],q)}
            opts=[str(z.get('name') or z.get('text') or '') for z in (p['legal'] or {}).get('choices',[]) or [] if isinstance(z,dict)]
            L=[f"# {name}, deal {c['deal']}, table {'/'.join(c['seat_names'])}, own turn {own}",'','## The shared position (identical in both games)',f"{p['context']} | {p['message'][:120]}",*text(p),'Options: '+', '.join(dict.fromkeys(opts))[:600]]
            for z in('new','old'): L+=['',f"## {z.upper()} pilot: chose {choice(V[z][2])[:100]} -- {str(V[z][2]['rationale'])[:300]}",*story(V[z][0],i,name,V[z][1],s)]
            f=Path(out)/f"{c['id']}-{name}.md"; f.write_text('\n'.join(L),encoding='utf-8'); return (f.name,f.stat().st_size//1000)
if __name__=='__main__':
    out=Path(sys.argv[3]); out.mkdir(parents=True,exist_ok=True)
    J=[(c,k,o,s,str(out)) for c,k,o in pairs() for s in range(4)]
    with ProcessPoolExecutor(4) as ex: O=[x for x in ex.map(one,J,chunksize=6) if x]
    print(len(O),'files, kB in all',sum(x[1] for x in O if isinstance(x[1],int)),[x for x in O if x[0]=='EARLY'])
