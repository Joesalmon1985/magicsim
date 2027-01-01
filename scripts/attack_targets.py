"""Whom we attack and who attacks us, from the records of a round: by rank of power, of untapped creatures and of life, and how much goes at who wins in the end.

    python scripts/attack_targets.py tr-w01d9:L
"""
import json,sys,glob,collections,os
from concurrent.futures import ProcessPoolExecutor
R='runs/'
def num(x):
    try: return max(0,int(x))
    except: return 0
def one(g):
    g=g.replace('\\','/'); d=json.load(open(g,encoding='utf-8')); run=g.split('/')[-3]; me=run.split('-',4)[-1].rsplit('-',1)[0]; w=d.get('winner')
    if d.get('status')!='completed': return None
    out=[]; 
    for s in d['seats']:
        f=g.replace('game.json',f"decisions/seat{s['seat']}.jsonl")
        if not os.path.exists(f): continue
        for l in open(f,encoding='utf-8'):
            if 'battle to attack' not in l: continue
            x=json.loads(l)
            if 'battle to attack' not in x['message']: continue
            b=x['observation']['board']; opp=[p for p in b if not p.get('is_you') and (p.get('life') or 0)>0]
            if len(opp)<2: continue
            pw={p['name']:sum(num(c.get('power')) for c in p.get('battlefield') or () if c.get('power') is not None) for p in opp}
            wl={p['name']:sum(1 for c in p.get('battlefield') or () if c.get('power') is not None and not c.get('tapped')) for p in opp}
            to=next((c['name'] for c in x['legal']['choices'] if c['id']==x['decision'].get('choice')),None)
            if to not in pw: continue
            out.append((s['name']==me,x['turn'],to==w,w in pw,sorted(pw,key=lambda n:-pw[n]).index(to),len(opp),to==me,me in pw, w==me, sorted(wl,key=lambda n:wl[n]).index(to), sorted(opp,key=lambda p:p['life']).index(next(p for p in opp if p['name']==to)), w==s['name']))
    return out
if __name__=='__main__':
    for a in sys.argv[1:]:
        r,v=a.split(':'); gs=glob.glob(R+r+'-p1-*-'+v+'/2*/game.json')
        with ProcessPoolExecutor(6) as ex: z=[y for x in ex.map(one,gs) if x for y in x]
        for who in (True,False):
            for lo,hi in ((1,5),(6,8),(9,99)):
                t=[y for y in z if y[0]==who and lo<=y[1]<=hi and y[5]==3]; 
                if not t: continue
                l=[y for y in t if y[3] and not y[11]]
                print('we ' if who else 'others','turn',lo,hi,'attacks',len(t),'by power rank',*(f'{sum(y[4]==k for y in t)/len(t):.2f}' for k in range(3)),'| fewest walls rank',*(f'{sum(y[9]==k for y in t)/len(t):.2f}' for k in range(3)),'| lowest life',*(f'{sum(y[10]==k for y in t)/len(t):.2f}' for k in range(3)),'| at later winner (lost games)',f'{sum(y[2] for y in l)/max(1,len(l)):.2f} of {len(l)}', '' if who else f"| at us {sum(y[6] for y in t if y[7])/max(1,sum(y[7] for y in t)):.2f}")
