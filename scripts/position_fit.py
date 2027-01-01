"""How much each thing on the table says about who wins: a plain logistic fit, by hand so that nothing need be installed. A third of the deals
is kept back to compare the sets of features. It tells what goes with winning, not what causes it: who is ahead has more of everything, so
weights are taken from it at the low end and then tried in matched games.

    python scripts/position_fit.py runs/positions.json
"""
import math
import json
import sys

rows=json.load(open(sys.argv[1])); cap=lambda x,c:min(x,c)
def feats(r):
    m,f=r['me'],r['foes']; L=max(1,min(m['life'],60)); P=[cap(x['power'],60) for x in f]; inc=sum(P)
    return dict(my_hand=cap(m['hand'],10),my_mana=cap(m['mana'],15),my_other=cap(m['other'],12),my_power=cap(m['power'],40),my_crs=cap(m['crs'],15),my_life=L,foes=len(f),
      their_hand=sum(cap(x['hand'],10) for x in f),their_mana=sum(cap(x['mana'],15) for x in f),their_other=sum(cap(x['other'],12) for x in f),their_crs=sum(cap(x['crs'],15) for x in f),their_power=inc,their_life=sum(cap(x['life'],60) for x in f),
      strongest=max(P,default=0),clock=min(2.0,inc/L))
def solve(A,b):
    n=len(b); M=[A[i][:]+[b[i]] for i in range(n)]
    for i in range(n):
        p=max(range(i,n),key=lambda k:abs(M[k][i])); M[i],M[p]=M[p],M[i]
        for k in range(n):
            if k!=i:
                q=M[k][i]/M[i][i]
                for j in range(i,n+1): M[k][j]-=q*M[i][j]
    return [M[i][n]/M[i][i] for i in range(n)]
def fit(R,names,l2=3.0):
    X=[[1.0]+[feats(r)[n] for n in names] for r in R]; y=[r['win'] for r in R]; k=len(names)+1; w=[0.0]*k
    for it in range(12):
        H=[[l2*(i==j and i>0)*0.01 for j in range(k)] for i in range(k)]; g=[-l2*0.01*w[i]*(i>0) for i in range(k)]
        for x,t in zip(X,y):
            z=sum(a*b for a,b in zip(w,x)); p=1/(1+math.exp(-max(-30,min(30,z)))); q=p*(1-p)
            for i in range(k):
                g[i]+=(t-p)*x[i]; xi=x[i]*q
                for j in range(k): H[i][j]+=xi*x[j]
        d=solve(H,g); w=[a+b for a,b in zip(w,d)]
        if max(map(abs,d))<1e-5: break
    return w
def ll(R,names,w):
    s=0
    for r in R:
        f=feats(r); z=w[0]+sum(w[i+1]*f[n] for i,n in enumerate(names)); p=1/(1+math.exp(-z)); s+=math.log(max(1e-9,p if r['win'] else 1-p))
    return s/len(R)
deal=lambda r:r['g'][:r['g'].rfind('-')].split('-p1-')[1]
base=['my_hand','my_mana','my_other','my_power','my_crs','my_life','foes','their_hand','their_mana','their_other','their_life']
for lo,hi in ((3,5),(6,10)):
    R=[r for r in rows if lo<=r['t']<=hi]; A=[r for r in R if hash(deal(r))%3]; B=[r for r in R if not hash(deal(r))%3]
    print('== rounds',lo,hi,len(R),'won %.2f'%(sum(r['win'] for r in R)/len(R)))
    for name,names in (('without',base),('power',base+['their_power','their_crs']),('power+strongest',base+['their_power','their_crs','strongest']),('clock',base+['their_crs','clock']),('both',base+['their_power','their_crs','strongest','clock'])):
        w=fit(A,names); print(name,'held-out %.4f'%ll(B,names,w)); w=fit(R,names); u=w[1+names.index('my_hand')]; print('   ',{n:round(w[i+1],3) for i,n in enumerate(names)})
