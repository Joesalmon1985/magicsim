"""Own turns: what could be cast and was not, per kind; paired by deal and deck. Read only."""
import json,glob,re,collections,statistics as st,sys
from concurrent.futures import ProcessPoolExecutor
T={'Demonic Tutor','Vampiric Tutor','Mystical Tutor','Imperial Seal','Grim Tutor','Diabolic Intent','Enlightened Tutor','Worldly Tutor','Gamble','Beseech the Mirror','Chord of Calling','Finale of Devastation',"Green Sun's Zenith",'Eldritch Evolution','Intuition','Entomb','Personal Tutor','Trophy Mage','Eladamri\'s Call','Survival of the Fittest','Wishclaw Talisman','Tainted Pact','Demonic Consultation','Natural Order','Crop Rotation','Neoform','Lim-Dul\'s Vault','Lim-Dûl\'s Vault'}
D={'Rhystic Study','Mystic Remora','Esper Sentinel','Necropotence','Ad Nauseam','Wheel of Fortune','Windfall','Timetwister','Brainstorm','Ponder','Preordain','Gitaxian Probe','Night\'s Whisper','Sylvan Library','The One Ring','Careful Study','Faithless Looting','Frantic Search','Jeska\'s Will','Tymna the Weaver','Kraum, Ludevic\'s Opus','Thrasios, Triton Hero','Consecrated Sphinx','Faerie Mastermind','Orcish Bowmasters','Echo of Eons','Notion Thief','Peer into the Abyss'}
seats={(r['run'],r['name']):r for r in json.load(open(sys.argv[1]))}
def one(f):
    f=f.replace('\\','/'); run=f.split('tr-r25-')[1].split('/')[0]; out=[]; own=0; last=None; cur=None; turns=[]
    for l in open(f,encoding='utf-8'):
        if '"GAME_SELECT"' not in l: continue
        r=json.loads(l)
        if r['active_player']!=r['player']: continue
        if r['turn']!=last: last=r['turn']; own+=1; cur=dict(own=own,cast=set(),can={},why={},hand=0); turns.append(cur)
        if 'MAIN' not in (r['step'] or ''): continue
        me=[b for b in r['observation']['board'] if b.get('is_you')][0]
        hand=[c.get('name') for c in me.get('hand')or[]]; cur['hand']=len(hand); cur['h']=hand; cur['land']=sum('Land' in str(c) for c in [])
        L=r['legal'].get('plays') or r['legal'].get('choices') or r['legal'].get('options') or []
        names={(c.get('name') or '') for c in L if isinstance(c,dict)}; cur['last']=names&set(hand); cur['why']=(r.get('rationale')or'')[:120]
        for n in cur['last']: cur['can'][n]=1
    who=json.loads(open(f,encoding='utf-8').readline())['player']
    for t in turns: t['run']=run; t['who']=who; t['last']=sorted(t.get('last',[])); t['can']=sorted(t['can']); t['cast']=[]
    return turns
if __name__=='__main__':
    F=glob.glob('runs/tr-r25-ia-*/*/decisions/seat*.jsonl')
    with ProcessPoolExecutor(3) as ex: R=[t for x in ex.map(one,F) for t in x]
    json.dump(R,open(sys.argv[2],'w'))
    for t in R: s=seats.get((t['run'],t['who'])); t['kind']=s['kind'] if s else None; t['final']=s and t['own']==s['own_turns'] and s['won']
    def row(name,S):
        print(name)
        for lo,hi in((1,1),(2,2),(3,3),(4,4),(5,6),(7,99)):
            o=[]
            for k in('new','old'):
                q=[t for t in R if t['kind']==k and lo<=t['own']<=hi and not t['final']]
                could=[t for t in q if set(t['can'])&S]; left=[t for t in q if set(t['last'])&S]
                o.append(f"{k}: turns {len(q)}, castable {len(could)}, still in hand and castable at the end {len(left)} ({100*len(left)/max(1,len(could)):.0f}%), hand {st.mean(t['hand'] for t in q):.1f}")
            print('  own',lo,hi,' | '.join(o))
    row('tutors',T); row('draw and engines',D)
    for k in('new','old'):
        c=collections.Counter(n for t in R if t['kind']==k and not t['final'] for n in set(t['last'])&(T|D)); h=collections.Counter(n for t in R if t['kind']==k and not t['final'] for n in set(t.get('h',[]))&(T|D)); print(k,'left castable:',c.most_common(16)); print(k,'in hand at end:',h.most_common(16))
