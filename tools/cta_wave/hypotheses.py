"""P5/P6. All hypothesis prices are frozen at the origin, separately from subsequent labels."""
from engine import *
from bisect import bisect_left,bisect_right
from collections import defaultdict

from datetime import datetime
import itertools
RATIOS=(.236,.382,.5,.618,.786)
CODES=('II_III','B','Reversal','Range')
NAMES=('二浪后续推','B浪延伸','趋势反转','区间整理')
VERSION56='structure-1'
def mm(x):
    return 1 if x>0 else (-1 if x<0 else 0)
def signature(data):
    return data['o'][0],data['e'][0],data['level']
def price(x,tick,side,strict=False):
    if x<=0:return None
    y=grid(round(x,9),tick,side,strict)
    return y if y>0 else None
def create(bars,i,st,piv,pdays,loc,tick,vol):
    d,p=bars[i]
    k=2 if st[2] else 1
    if k==2:
        current=st[2];ps=piv[2];count=current['n'];prior=current['phase']=='two'
        oa,ea=(ps[count-2],ps[count-1]) if prior else (ps[count-1],current['ext'])
        # A very old extreme or passage back through the origin retires the major hypothesis.
        if i-loc[ea[0]]>126 or any((u-oa[1])*(ea[1]-oa[1])<=0 for _,u in bars[loc[ea[0]]:i+1]):k=1
    if not st[k]:return None
    g=st[k];n=g['n'];v=piv[k]
    # Prefer the full drive when an outside move is now retracing within its origin.
    full=(g['phase']=='two')
    o,e=(v[n-2][:2],v[n-1][:2]) if full else (v[n-1][:2],g['ext'])
    od,op=o;ed,ep=e;ei=loc[ed]
    c=mm(op-ep);a=abs(ep-op)
    if a<=2*tick or not c:return None
    frac=lambda u:c*(u-ep)/a
    r=frac(p)
    if r<0 or r>=1:return None
    peak=max(bars[ei:i+1],key=lambda x:x[1]*c)
    high=frac(peak[1])
    if high>=1:return None
    # Every pivot used below must already be known by this close.
    low=price(ep,tick,-c,True);stop=price(op,tick,c)
    if not low or not stop:return None
    mag=lambda u:ep+c*u*a
    ladder=[price(mag(u),tick,c) for u in RATIOS]
    ext=[price(peak[1]-c*u*a,tick,-c) for u in (1,1.618)]
    bstart=price(peak[1],tick,c,True)
    rev=price(mag(.618),tick,c)
    btrig=max([bstart,ladder[0]],key=lambda x:x*c) if bstart else None
    bnext=next((x for x in ladder[1:] if btrig and c*(x-btrig)>0),None)
    if bnext is None or c*(stop-bnext)<=0:btrig=bnext=None
    rev=min([stop,max([rev,bstart],key=lambda x:x*c)],key=lambda x:x*c) if bstart else None
    if btrig and rev==btrig:rev=next((x for x in [*ladder,stop] if c*(x-btrig)>0),None)
    revgoal=stop if rev!=stop else price(mag(1.272),tick,c)
    if not revgoal:rev=None
    band=[price(p*math.exp(h*1.5*vol),tick,h) for h in [-1,1]]
    if not all(band):return None
    # A terminal five must consist of actual, confirmed, adjacent sub-pivots.
    five=None;confirmed=False
    for j in range(k):
        if not st[j]:continue
        lim=st[j]['n'];idx=bisect_left(pdays[j],ed,0,lim)
        if idx>=lim or pdays[j][idx]!=ed:continue
        confirmed=True
        if idx>=5 and pdays[j][idx-5]>=od:
            z=piv[j][idx-5:idx+1]
            if '12345' in paths([Point(t,know,x,0,None,0,0) for t,x,know in z]):
                five=z[0][0];break
    m=st[1];sub=st[0]
    count=bisect_right(pdays[0],d,0,sub['n'])-bisect_right(pdays[0],ed,0,sub['n']) if sub else 0
    recent=piv[0][max(0,sub['n']-3):sub['n']] if sub else []
    stronger=bool(len(recent)==3 and recent[0][0]>=ed and sub['dir']==c and c*(recent[-1][1]-recent[0][1])>0)
    base=n-3 if full else n-2
    broke=base>=0 and (ep-v[base][1])*c<0
    mid=bool(m and m['dir']==c)
    fast=bool(sub and sub['dir']==c)
    move=math.log(p/bars[i-5][1])/vol
    m20=math.log(p/bars[i-20][1])/vol
    z=[x[1] for x in bars[i-9:i+1]]
    fading=c*math.log(peak[1]/p)>=vol
    rules=[
      [broke,bool(five),.236<=high<=.786,fading,bool(sub and not fast)],
      [confirmed,0<high<=.618,fast,mid,count>=2],
      [bool(five),stronger,mid,high>=.382,c*move>=2],
      [abs(move)<1,abs(m20)<2,count>=2,mid!=fast,math.log(max(z)/min(z))<3*vol]]
    score=[sum(bool(u) for u in xs) for xs in rules]
    # Require a measurable correction before labelling a new wave III.
    active=[high>=.10 and ext[0] is not None and (ext[0]-low)*c<0,bool(btrig),bool(rev),True]
    best=max(t if ok else -1 for t,ok in zip(score,active))
    top=[j for j,x in enumerate(score) if x==best and active[j] and x>=3]
    reason=[sum(1<<j for j,u in enumerate(t) if u) for t in rules]
    prices=[[low,stop,ext[0]],[btrig,low,bnext],[rev,low,revgoal],[*band,None]]
    for j,(yes,no,goal) in enumerate(prices[:3]):
        if not active[j]:continue
        s=-c if j==0 else c
        assert s*(yes-p)>0 and s*(no-p)<0 and s*(goal-yes)>0,(d,p,tick,prices,j)
    feat=[min(2.,r*3),min(2.,high*2),min(2.,a/(p*vol*10)),min(2.,(i-ei)/15),int(mid),int(fast),min(2,max(-2,c*move/3)),*[x*.32 for x in score]]
    return dict(level=k,o=o,e=e,peak=peak,full=full,c=c,r=round(r,5),max=round(high,5),age=i-ei,mid=mid,
      five=five,confirmed=confirmed,sc=score,active=active,bits=reason,top=top,pr=prices,lad=ladder,ext=ext,feature=feat)
def outcome(h,z,fut):
    yes,no,goal=z['pr'][h];c=z['c'];s=-c if not h else c
    if not z['active'][h]:return None
    if h==3:
        fail=next((i for i,x in enumerate(fut,1) if x<=yes or x>=no),0)
        return [5 if not fail or fail>5 else 0,0 if fail else len(fut),fail]
    first=0
    for i,x in enumerate(fut,1):
        if (x-no)*s<=0:return [first,0,i]
        if (x-yes)*s>=0:first=first or i
        if (x-goal)*s>=0:return [first,i,0]
    return [first,0,0]
def fibtest(z,tick,fut):
    # Use the same starts and require room for a fixed five-close outcome for every variant.
    c=z['c'];e=z['e'][1];a=abs(z['o'][1]-e)
    results=[]
    for j,u in enumerate((*RATIOS,1,1.618)):
        direct=c if j<5 else -c
        if j<5 and z['max']>=u-.03:continue
        if j>=5 and not z['active'][0]:continue
        start=e if j<5 else z['peak'][1]
        levels=[price(start+direct*a*(u+f),tick,direct) for f in (0,-.03,.03)]
        if None in levels or len(set(levels))<3:continue
        barrier=z['pr'][0][0 if j<5 else 1]
        stats=[]
        for y in levels:
            hit=turn=0
            for t,p in enumerate(fut[:15]):
                if direct*(p-barrier)<=0:break
                if direct*(p-y)>=0:
                    hit=t+1;turn=int(direct*(fut[t+5]-p)<0);break
            stats.extend([hit,turn])
        results.append([j,*stats])
    return results
def pct(x):
    return [int(t) for t in np.percentile(x,[25,50,75],method='nearest')] if len(x)>=8 else []
def train_summary(peers,z):
    # Reference waits are only shown for completed events, always alongside their denominator.
    out=[]
    for j in range(4):
        group=[v[5][j] for v in peers if v[5][j] is not None]
        hit=[x[0] for x in group if x[0]]
        goal=[x[1] for x in group if x[1]]
        out.append([len(group),len(hit),pct(hit),len(goal),pct(goal)])
    times=[(x[6],x[7]) for x in peers if x[6] is not None]
    turns=[x for x in times if x[0]]
    return out,[len(times),len(turns),pct([x[0] for x in turns]),pct([x[1] for x in turns])]
def structure_records(k,data,tick):
    bars=data['prices']; start=min(data['rows']);loc={d:i for i,(d,p) in enumerate(bars)}
    rows,piv=scan(bars,tick,start,False,'2017');pdays=[[x[0] for x in ps] for ps in piv]
    pool=[];queries=[];tests=[];fibs=[];prev=None
    for i,d,p,vol,f,st,step in rows:
        if not step and i<loc[start]-1:continue
        z=create(bars,i,st,piv,pdays,loc,tick,vol)
        if not z:prev=None;continue
        feat=z.pop('feature')
        if d in data['rows']:
            if prev:
                z['delta']=[x-y for x,y in zip(z['sc'],prev['sc'])]
                z['reset']=signature(z)!=signature(prev)
            queries.append((k,d,z,feat))
        prev=z
        if not step:continue
        future=bars[i+1:i+21];xs=[x[1] for x in future]
        for h in H:
            if not valid(future[:h],d,h):continue
            seq=[outcome(j,z,xs[:h]) for j in range(4)]
            end=future[h-1][0]
            if d>='2022':
                lead=z['top'][0] if len(z['top'])==1 else -1
                side=0 if lead in [-1,3] else z['c']*(-1 if lead==0 else 1)
                tests.append([k,d,end,h,lead,side,mm(xs[h-1]-p),seq,z['sc'],p,xs[h-1],z['pr'],z['o'][0],z['e'][0]])
            if h==20:
                # Duration is the known date of the next intermediate turn. Never read it in features.
                wait=age=None
                if z['mid'] and st[1]:
                    j=st[1]['n'];wait=age=0
                    if j<len(piv[1]) and piv[1][j][2]<=end:
                        wait=loc[piv[1][j][2]]-i
                        age=wait+z['age']
                        assert 0<wait<=20
                pool.append((k,d,end,feat,p,seq,wait,age))
                if d>='2022':
                    for v in fibtest(z,tick,xs):fibs.append([k,d,end,*v])
    return pool,queries,tests,fibs
