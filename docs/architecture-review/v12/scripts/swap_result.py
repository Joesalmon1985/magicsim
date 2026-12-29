"""Result of the swap test, by the rule fixed in SWAP.md. Read only: python swap_result.py <runs folder>"""
import json,sys,collections
from pathlib import Path
R=Path(sys.argv[1]); W=collections.Counter(); D=collections.defaultdict(collections.Counter); G=collections.defaultdict(collections.Counter); early=collections.Counter(); deal=collections.defaultdict(list); n=0; T=collections.defaultdict(list); missing=[]
for c in json.loads((R/'tr-s01/manifest.json').read_text(encoding='utf-8'))['cells']:
    g=[p for p in (R/f"tr-s01-{c['id']}").glob('20*/game.json')] if (R/f"tr-s01-{c['id']}").exists() else []
    g=[x for x in (json.loads(p.read_text(encoding='utf-8')) for p in g) if x.get('status')=='completed']
    if not g: missing.append(c['id']); continue
    g=g[-1]; n+=1; w=g['winner_seat']
    if w is None: W['draw']+=1; continue
    w=int(w); k=c['pilots'][w]; W[k]+=1; D[c['seat_names'][w]][k]+=1; G[c['group']][k]+=1; deal[c['deal']].append(k); T[k].append(g['turns'])
    d=next(p.parent for p in (R/f"tr-s01-{c['id']}").glob('20*/game.json')); a=json.loads((d/'agents.json').read_text(encoding='utf-8'))
    any_=[bool((v or {}).get('relay')) for v in a.values()]; early['nobody changed' if not any(any_) else 'winner had not changed' if not (a.get(str(w)) or {}).get('relay') else 'winner had changed',k]+=1
print('games',n,'missing',missing); print('wins',dict(W)); print('winner changed pilot?',{' / '.join(k):v for k,v in early.items()})
print('per deck',{k:dict(v) for k,v in sorted(D.items())}); print('known and unseen deals',{k:dict(v) for k,v in G.items()})
both={k:v for k,v in deal.items() if len(v)==2}; print('deals won twice by the same kind',collections.Counter(v[0] for v in both.values() if v[0]==v[1]),'split',sum(v[0]!=v[1] for v in both.values()))
print('median turn of the win',{k:sorted(v)[len(v)//2] for k,v in T.items()})
