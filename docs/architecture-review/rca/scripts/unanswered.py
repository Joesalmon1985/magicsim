"""The turn a game was lost: was an answer on offer against the winner's objects, and was it used? By kind of pilot. Read only.
   python unanswered.py <runs folder> [rounds]"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parent),'.']
R=Path(sys.argv[1]) if len(sys.argv)>1 else Path('runs'); T=(sys.argv[2] if len(sys.argv)>2 else 'tr-r25,tr-s01,tr-s03').split(',')
COUNTERS=set("""Force of Will|Force of Negation|Fierce Guardianship|Pact of Negation|Swan Song|Mental Misstep|Flusterstorm|An Offer You Can't Refuse|Mindbreak Trap|Flare of Denial|Pyroblast|Red Elemental Blast|Deflecting Swat|Commandeer|Misdirection|Spell Pierce|Mana Drain|Counterspell|Dovin's Veto|Silence|Orim's Chant|Snap|Tishana's Tidebinder|Trickbind|Stern Scolding|Miscast|Abrupt Decay|Louisoix's Sacrifice|Delay|Muddle the Mixture|Veil of Summer|Subtlety|Endurance|Consign to Memory|Borne Upon a Wind|Swords to Plowshares|Chain of Vapor""".split('|'))-{'Borne Upon a Wind','Veil of Summer','Snap'}
def game(a):
    r,c=a; ds=[p.parent for p in (R/f"{r}-{c['id']}").glob('20*/game.json')]; out=[]
    for d in ds[-1:]:
        g=json.loads((d/'game.json').read_text(encoding='utf-8')); w=g.get('winner')
        if g['status']!='completed' or not w: return out
        ws=int(g['winner_seat']); L=[json.loads(l) for l in open(d/'decisions'/f'seat{ws}.jsonl',encoding='utf-8')]; last=L[-1]['turn']
        for s,name in enumerate(c['seat_names']):
            f=d/'decisions'/f'seat{s}.jsonl'
            if s==ws or not f.exists(): continue
            p=c['pilots'][s]; p=p.split('>')[-1].split('@')[0]; seen=[];used=[]; there=False
            for l in f.open(encoding='utf-8'):
                x=json.loads(l)
                if x['turn']!=last or x['active_player']!=w: continue
                there=True
                if x['turn']==last and x['message'].startswith('Play'):
                    st=x['observation'].get('stack') or []
                    if not st: continue
                    top=st[0]; own=(top.get('controller') or top.get('owner')) if isinstance(top,dict) else None
                    ch=(x['legal'] or {}).get('choices',[]); offer={k.get('name') for k in ch if k.get('action')=='cast'}&COUNTERS; ids={k.get('id'):k.get('name') for k in ch}
                    pick=ids.get(x['decision'].get('choice')) if isinstance(x['decision'],dict) else None
                    if offer:
                        seen.append((x['decision_id'][-5:],top.get('name') if isinstance(top,dict) else top,own,sorted(offer),pick,str(x['rationale'])[:140]))
                        if pick in offer: used.append(pick)
            if there: out.append((p,r,c['id'],name,w,bool(seen),bool(used),seen))
    return out
if __name__=='__main__':
    J=[(r,c) for r in T for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    with ProcessPoolExecutor(3) as ex: X=[x for o in ex.map(game,J,chunksize=4) for x in o]
    for k in('new','old'):
        Y=[x for x in X if x[0]==k]; o=[x for x in Y if x[5]]; u=[x for x in o if x[6]]
        print(k,'losing seats there',len(Y),'| an answer on offer',len(o),f'{len(o)/max(1,len(Y)):.0%}','| used at least one',len(u),f'{len(u)/max(1,len(o)):.0%}','| none',len(o)-len(u))
    json.dump(X,open('unanswered.json','w') if False else open(Path(sys.argv[3]) if len(sys.argv)>3 else Path('nul'),'w'))
    print(collections.Counter(n for x in X if x[0]=='new' and x[5] and not x[6] for n in {n for q in x[7] for n in q[3]}).most_common(12))
    for x in [x for x in X if x[0]=='new' and x[5] and not x[6]][:12]: print(x[1:5],x[7][-1])
