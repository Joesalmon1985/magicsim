"""Round tr-r25: how new and old pilots differ in play, from the engine's own log. Read only."""
import json,glob,re,sys,collections,statistics as st
from concurrent.futures import ProcessPoolExecutor
runs=sys.argv[1]
tag=lambda s: re.sub(r' \[[0-9a-f]{3}\]','',re.sub(r'<[^>]+>','',s or ''))
FREE={'Force of Will','Force of Negation','Fierce Guardianship','Deflecting Swat','Daze','Mental Misstep','Commandeer','Misdirection','Pact of Negation','Swan Song','An Offer You Can\'t Refuse','Spell Pierce','Flusterstorm','Mindbreak Trap','Counterspell','Mana Drain','Dispel','Red Elemental Blast','Pyroblast','Flare of Denial','Stern Scolding','Miscast','Delay','Subtlety','Muddle the Mixture','Strix Serenade','Snuff Out'}
def one(run):
    g=[p for p in glob.glob(run+'/*/') if glob.glob(p+'agents.json')]
    if not g: return []
    g=g[0]; d=json.load(open(g+'game.json',encoding='utf-8')); names={s['name']:s['seat'] for s in d['seats']}
    ag=json.load(open(g+'agents.json',encoding='utf-8')); kind={}
    for n,s in names.items():
        a=json.dumps(ag.get(str(s),{})); kind[n]='old' if '"kind"' in a and ('csi' in a or 'competitive' in a) else 'new'
    P={n:dict(run=run.replace('\\','/').split('tr-r25-')[1],name=n,kind=kind[n],won=d['winner']==n,turns=d['turns'],out=(d.get('elimination_order')or[]).index(n)+1 if n in (d.get('elimination_order')or[]) else 0,own={},casts=collections.Counter(),counters=0,stopped_us=0,first_cmd=None,on_others=0,attacks=0) for n in names}
    own=collections.Counter(); lastturn=None; cur=None
    for l in open(g+'privileged/game_events.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['type']=='state_snapshot':
            t,a=r.get('turn'),r.get('active_player')
            if a in P and (t,a)!=lastturn: own[a]+=1; lastturn=(t,a)
            cur=a
            for p in r['players']:
                if p['name']!=a or p['name'] not in P: continue
                bf=p.get('battlefield',[]); lands=sum('Land' in (c.get('typeLine')or'') for c in bf)
                P[a]['own'][own[a]]=dict(lands=lands,perm=len(bf),art=sum('Artifact' in (c.get('typeLine')or'') for c in bf),cre=sum('Creature' in (c.get('typeLine')or'') for c in bf),hand=p.get('hand_count',0),lib=p.get('library_count',0),life=p.get('life',0))
        elif r['type']=='game_action':
            m=tag(r['message']); k=re.match(r'(\w+) casts (.+?)(?: using.*?| without.*?)?(?: targeting (.*?))? from (\w+)',m)
            if k and k[1] in P:
                w=P[k[1]]; w['casts'][own[k[1]] if cur==k[1] else 'other']+=1
                if k[2] in FREE:
                    w['counters']+=1; w['on_others']+= cur!=k[1]
                if k[4]=='command' and w['first_cmd'] is None and 'Rograkh' not in k[2]: w['first_cmd']=own[k[1]]
    out=[]
    for w in P.values(): w['own_turns']=own[w['name']]; w['casts']={str(a):b for a,b in w['casts'].items()}; out.append(w)
    return out
if __name__=='__main__':
    R=sorted(glob.glob(runs+'/tr-r25-ia-*'))
    with ProcessPoolExecutor(4) as ex: rows=[x for y in ex.map(one,R) for x in y]
    json.dump(rows,open(sys.argv[2],'w'))
    for k in('new','old'):
        w=[r for r in rows if r['kind']==k]; print('==',k,len(w),'won',sum(r['won'] for r in w),'win own turn',sorted(r['own_turns'] for r in w if r['won']),'first out',sum(r['out']==1 for r in w))
        for t in range(1,7):
            q=[r['own'][t] for r in w if t in r['own']]
            c=[r['casts'].get(str(t),0) for r in w if t in r['own']]
            print(' own turn',t,'n',len(q),*(f"{f} {st.mean(x[f] for x in q):.2f}" for f in('lands','art','cre','perm','hand','lib','life')),f'casts {st.mean(c):.2f}')
        print(' counters cast per game %.2f, on others turns %.2f, casts off turn %.2f, commander first own turn median %s, never %d'%(st.mean(r['counters'] for r in w),st.mean(r['on_others'] for r in w),st.mean(r['casts'].get('other',0) for r in w),st.median([r['first_cmd'] for r in w if r['first_cmd']]or[0]),sum(r['first_cmd'] is None for r in w)))
