"""Every card of the six decks alone in hand, with mana for it, the commander in play and an opponent with a board: is it in any plan of our main
phase? Counterspells and other answers are for the other players' turn and are listed apart. python never_cast.py [deck ...]. Asks the planner only."""
import sys,collections; sys.path[:0]=['.','tests/pilot','docs/architecture-review/rca/coverage']
from concurrent.futures import ProcessPoolExecutor
LISTS={"BlueFarm":"cedh-pod-v1/bluefarm","RogSi":"cedh-six-v1/rogsi","Hashaton":"cedh-six-v1/hashaton","Kinnan":"cedh-pod-v1/kinnan","RogThras":"cedh-pod-v1/rogthras","Sisay":"cedh-pod-v1/sisay"}
LANDS=["Command Tower","City of Brass","Mana Confluence","Exotic Orchard","Ancient Tomb","Forbidden Orchard"]
def one(a):
    from pathlib import Path; from commander_lab.pilot.cards import find; from commander_lab.pilot.decks import DECKS; from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.model.actions import Wishes,actions; from commander_lab.pilot.model.state import Side,State,Thing; from commander_lab.pilot.cards.generic import catalogue
    deck,card=a; D=next(d for d in DECKS if d.name.replace(" ","")==deck); L=[l[2:].strip() for l in (Path('decks/benchmark')/f'{LISTS[deck]}.txt').read_text(encoding='utf-8').splitlines() if l.startswith('1 ')]
    ids=iter(range(1,999)); T=lambda n,**k: Thing(f'p{next(ids)}',find(n),commander=n in D.commanders,**k)
    field=(*(T(n) for n in LANDS),*(T(n) for n in sorted(D.commanders))); grave=tuple(T(n) for n in ("Dark Ritual","Thassa's Oracle") if n in L and n!=card)
    unseen=frozenset(L)-{card}-{t.card.name for t in (*field,*grave)}-D.commanders; hand=(T(card),T("Force of Will"))
    me=Side("me",35,2,len(unseen),field,grave,id="me"); o=tuple(Side(f"o{i}",35,4,80,tuple(T(n) for n in (("Rhystic Study","Birds of Paradise","Sol Ring","Tundra") if i==0 else ("Tundra",))),id=f"o{i}") for i in range(3))
    s=State(me,hand,o,round=4,active="me",colours=find(sorted(D.commanders)[0]) and {"BlueFarm":"WUBR","RogSi":"UBR","Hashaton":"WUB","Kinnan":"GU","RogThras":"GUR","Sisay":"WUBRG"}[deck],unseen=unseen)
    can=[a for a in actions(s,Wishes()) if a.source and a.source.name==card]; ps=plans(s,D); used=any(a.source and a.source.name==card for p in ps for a in p.steps)
    c=find(card); return deck,card,'land' if c.is_land and not c.cost else 'never listed' if not can else 'planned' if used else 'in no plan',sorted(c.types),(catalogue().get(card,{}).get('rules') or [''])[0][:110],bool(c.cast or c.abilities or c.triggers or c.static or c.enters)
if __name__=='__main__':
    from pathlib import Path
    J=[(d,l[2:].strip()) for d in (sys.argv[1:] or LISTS) for l in (Path('decks/benchmark')/f'{LISTS[d]}.txt').read_text(encoding='utf-8').splitlines() if l.startswith('1 ')]
    with ProcessPoolExecutor(5) as ex: O=list(ex.map(one,J,chunksize=8))
    print(collections.Counter((o[0],o[2]) for o in O))
    S=collections.defaultdict(list)
    for o in O:
        if o[2] in('in no plan','never listed'): S[o[2],'instant' if o[3]==['Instant'] else 'other',o[1]].append(o)
    for k in sorted(S,key=lambda k:(k[1]!='other',k[0],k[2])): o=S[k][0]; print(k[0],'|',k[2],'|',','.join(x[0] for x in S[k]),'|','' if o[5] else 'NOT MODELLED','|',','.join(o[3]),'|',o[4])
