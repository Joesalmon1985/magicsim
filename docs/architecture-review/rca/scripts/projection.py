"""Does the model foresee what XMage does? The new pilot notes 'new plan, since ...' when a position is not the one its step led to.
Whether an opponent had a hand in it is read from the server's own log (every cast, ability, trigger and answer of every seat) between our step
and that moment. An empty stack proves nothing: what they did may have resolved already. python projection.py <runs> <rounds>. Read only."""
import json,sys,collections,re
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path(sys.argv[1])
def events(d,name):
    """seq of everything another seat did: an answer that is not 'no', a play, a trigger of theirs."""
    out=[]; f=d/'privileged'/'server_game_events.jsonl'
    if not f.exists(): return None
    names=[s['name'] for s in json.loads((d/'game.json').read_text(encoding='utf-8'))['seats'] if s['name']!=name]
    theirs=re.compile('^(?:'+'|'.join(map(re.escape,names))+r')(?: casts | activates| - .* triggers| puts | sacrifice| discards| draws| pays| exiles)')
    for l in f.open(encoding='utf-8'):
        if '"game_action"' not in l and '"decision"' not in l: continue
        e=json.loads(l)
        if e['type']=='game_action' and theirs.match(e['message']): out.append((e['seq'],e['message'][:90]))
        elif e['type']=='decision' and e.get('player') in names and (e.get('response') or {}).get('value') is not False: out.append((e['seq'],f"{e['player']}: {e.get('message','')[:50]} -> {str(e['response'])[:50]}"))
    return out
def one(a):
    d,s,name=a; ex=[]; prev=None; steps=0; at=0; ev=None
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); w=str(r['rationale'] or '')
        if 'csi:' in w or 'L6 ' in w: prev=None; at=r['game_seq']; continue
        if re.search(r'\(\d+ of \d+\)',w) and not r['is_pass']: steps+=1
        m=re.search(r'new plan, since (.*)',w)
        if m:
            what=' + '.join(sorted({p.split(':')[0].strip() for p in m[1].split(';')}))[:46] if 'not offered' not in m[1] and 'undone' not in m[1] else m[1].split(':')[0]
            if ev is None: ev=events(d,name)
            who='log missing' if ev is None else 'others acted' if (did:=[t for q,t in ev if at<q<=r['game_seq']]) else 'nobody else acted'
            ex.append((who,what,prev,m[1][:170],did[:2] if ev is not None and who=='others acted' else '',[x.get('name') for x in r['observation'].get('stack',[])],d.parent.name,int(r['decision_id'][-5:]),name))
        if r['message'].startswith('Play'):
            at=r['game_seq']
            if not r['is_pass']: prev=re.sub(r'^.*?: ','',w)[:80]
    return steps,ex
if __name__=='__main__':
    J=[]
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if 'new' in c['pilots'][s]]
    with ProcessPoolExecutor(4) as ex: O=list(ex.map(one,J,chunksize=4))
    E=[e for o in O for e in o[1]]
    print('plays carried out',sum(o[0] for o in O),'| positions not as foreseen',len(E)); print(collections.Counter(e[0] for e in E))
    print('empty stack, yet others acted:',sum(e[0]=='others acted' and not e[5] for e in E),'of',sum(not e[5] for e in E),'with an empty stack')
    q=[e for e in E if e[0]=='nobody else acted']; print('OURS ALONE by kind',collections.Counter(e[1] for e in q).most_common(12))
    print('games with one',len({e[6] for e in q})); print(collections.Counter((e[6][:40],e[1]) for e in q).most_common(5))
    print('by play'); [print('  ',n,k) for k,n in collections.Counter((re.sub(r"\W+",' ',str(e[2]))[:36],e[1]) for e in q).most_common(28)]
    for e in E: 
        if e[0]=='others acted' and not e[5]: print('e.g.',e[1:]); break
