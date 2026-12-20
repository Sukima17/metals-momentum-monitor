"""Read-only, close-based nested wave experiment. Stored dates are market session labels."""
import csv,json,hashlib,math,statistics,os
from pathlib import Path
from collections import deque
from datetime import date
from levels import grid,simulate,consensus
from waves import Point,paths
import numpy as np

K=80
MULT=(1.5,6,12)
H=(5,10,20)
VERSION='nested-1'
def serial(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def read(p):return Path(p).read_text('utf8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def snapshot(path='site/cta-insights-data.js'):
    lines=read(path).strip().splitlines()
    assert [x.split('=',1)[0].strip() for x in lines]==['window.CTA_SNAPSHOT','window.CTA_RESEARCH']
    s,r=[json.loads(x.split('=',1)[1].strip().rstrip(';')) for x in lines]
    assert s['built']==r['priceBuilt']
    return s,r
def export(name,h,rows):
    with open(name+'.csv','w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(h.split());w.writerows(rows)
def cross(v):
    if len(v)<4:return False
    a,b,c,d=[x[1] for x in v[-4:]]
    return (d-c)*(d-b)>0 and (d-c)*(c-a)<0
def phase(pts,ex,s):
    if not pts:return 'waiting'
    if cross(pts) and (ex-pts[-2][1])*s<0:return 'two'
    if cross(pts[:-1]) and (pts[-1][1]-pts[-3][1])*s>0:
        return 'three' if (ex-pts[-2][1])*s>0 else 'test'
    if cross(pts+[['',ex]]):return 'first'
    return 'swing'
class Degree:
    def __init__(self,m,child):
        self.m=m;self.child=child;self.pts=[];self.s=0
        self.hi=self.lo=None;self.locked=set()
    def push(self,d,p,i,risk):
        bar=(d,p,risk*self.m)
        if self.s>=0 and (not self.hi or self.hi[1]<p):self.hi=bar
        if self.s<=0 and (not self.lo or self.lo[1]>p):self.lo=bar
        if self.s>=0 and math.log(self.hi[1]/p)>=self.hi[2]:s=-1
        elif self.s<=0 and math.log(p/self.lo[1])>=self.lo[2]:s=1
        else:return
        e,c,_=self.lo if s>0 else self.hi
        if self.child and (e,s) not in self.child.locked:return
        assert e<d and (not self.pts or self.pts[-1][0]<e)
        self.pts.append([e,c,d,i]);self.locked.add((e,s))
        self.s=s;self.hi=self.lo=bar
    def state(self,i,p,tick):
        if not self.s:return None
        s=self.s
        d,e,r=self.hi if s>0 else self.lo
        stop=grid(e*math.exp(-s*r),tick,-s,False)
        cont=grid(e,tick,s,True)
        assert (stop-p)*s<0 and (cont-p)*s>0
        return dict(n=len(self.pts),dir=s,ext=[d,e],cut=round(r*100,3),
            hi=max(stop,cont),lo=min(stop,cont),phase=phase(self.pts,e,s))
    def features(self,i,p):
        if not self.s:return [0]*4
        s=self.s;d,e,r=self.hi if s>0 else self.lo
        x=self.pts[-1]
        return [.65*s,s*min(1.5,abs(math.log(e/x[1]))/(3*r)),.65*s*abs(math.log(e/p))/r,.45*min(1,(i-x[3])/30)]
def scan(series,tick,start,step_only=True,states_from='2022'):
    stack=[]
    for m in MULT:stack.append(Degree(m,stack[-1] if stack else None))
    swing=deque(maxlen=60);rms=deque(maxlen=20)
    result=[];j=0
    for i,(d,p) in enumerate(series):
        if not i:continue
        assert series[i-1][0]<d and p>0
        ret=math.log(p/series[i-1][1]);swing.append(abs(ret));rms.append(ret*ret)
        if i<20:continue
        risk=max(.005,1.4826*statistics.median(swing))
        for g in stack:g.push(d,p,i,risk)
        if d<'2017':continue
        step=j%20==0;j+=1
        if not step and d<start and step_only:continue
        vol=max(.0025,math.sqrt(sum(rms)/20))
        def clip(x):return min(2.,max(-2.,x))
        f=[clip(math.log(p/series[i-k][1])/(vol*math.sqrt(k))) for k in (5,20)]
        f+=[clip(math.log(vol/.015))]
        for g in stack:f+=g.features(i,p)
        states=[g.state(i,p,tick) for g in stack] if d>=states_from else []
        result.append((i,d,p,vol,f,states,step))
    return result,[[v[:3] for v in g.pts] for g in stack]
def nested(pivots):
    out=[]
    for child,parent in zip(pivots,pivots[1:]):
        idx={p[0]:j for j,p in enumerate(child)}
        assert all(child[idx[x[0]]][2]<=x[2] for x in parent)
        seg=[]
        for a,b in zip(parent,parent[1:]):
            pieces=child[idx[a[0]]:idx[b[0]]+1]
            assert pieces[0][:2]==a[:2] and pieces[-1][:2]==b[:2]
            def match(xs):
                p=[Point(d,k,c,0,None,0,0) for d,c,k in xs]
                return '12345' in paths(p)
            endings=[q[0] for j,q in enumerate(pieces[:-5]) if j==len(pieces)-6 and match(pieces[j:])]
            seg.append([len(pieces)-1,endings[0] if endings else None])
        out.append(seg)
    return out
def gates(state,price,vol,tick):
    if state:return [state['hi'],state['lo']]
    return [grid(price*math.exp(2*vol),tick,1,False),grid(price*math.exp(-2*vol),tick,-1,False)]
def touch(mat,b):
    up=mat>=b[0];down=mat<=b[1]
    i=np.where(up.any(1),up.argmax(1),99);j=np.where(down.any(1),down.argmax(1),99)
    return np.sign(j-i)
def freq(cl):
    return [int((cl==i).sum()) for i in (0,1,-1)]
def nearest(train,query,n):
    dist=np.sum((train[:,:n]-query[:n])**2,axis=1)
    sub=np.argpartition(dist,K-1)[:K]
    # Stable ties across newly appended snapshots.
    edge=dist[sub].max()
    ids=np.flatnonzero(dist<=edge)
    return ids[np.argsort(dist[ids],kind='stable')[:K]]
def predict(mat,ctrl,b):
    med=np.percentile(mat[:,[4,9,19]],[10,50,90],axis=0).T
    control=np.median(ctrl[:,[4,9,19]],axis=0)
    stats=[]
    for j,h in enumerate(H):
        probs=freq(touch(mat[:,:h],b));base=freq(touch(ctrl[:,:h],b))
        stats.append([*[round(float(z),7) for z in med[j]],round(float(control[j]),7),probs,base])
    groups=touch(mat[:,:5],b);curves=[]
    for side in (0,1,-1):
        cohort=mat[groups==side]
        if len(cohort)<8:curves.append(None);continue
        curves.append(np.round(np.median(cohort,axis=0),6).tolist())
    return dict(b=b,t=stats,lines=curves)
def score(q,future,h):
    j=H.index(h)
    lo,mid,hi,basic,counts,ctrl=q['t'][j];p=q['p'];a=future[-1][1]
    realized=int(touch(np.array([[z[1] for z in future]]),q['b'])[0])
    obs=(0,1,-1).index(realized)
    return [future[-1][0],h,p,a,lo,mid,hi,basic,obs,int(np.argmax(counts)),int(np.argmax(ctrl)),*q['b']]
def valid(future,origin,h):
    return len(future)==h and (date.fromisoformat(future[-1][0])-date.fromisoformat(origin)).days<={5:18,10:27,20:43}[h]
def assemble(s,r,hist,archive):
    pool=[];todo={};series={};markets={};brief={};daily={}
    for a in s['assets']:
        sym=a['symbol'];tick=r['assets'][sym]['tick'];assert tick>0
        start=a['history'][0]['date'];book=dict(hist['warm'][sym])
        for d,v in archive.get(sym,{}).items():
            if d<start:book[d]=v
        obs={x['date']:x['close'] for x in a['history']}
        assert len(obs)==len(a['history']) and list(obs)==sorted(obs) and all(c>0 for c in obs.values())
        book.update(obs);bars=series[sym]=sorted(book.items())
        rows,pivots=scan(bars,tick,start)
        assert len([x for x in rows if x[1] in obs])==len(obs)
        tape=simulate(bars,tick)
        segments=nested(pivots)
        markets[sym]=dict(pivots=pivots,segments=segments,prices=bars,rows={},weekly=tape['w'],test=[])
        brief[sym]=dict(name=hist['names'][sym]['name'],rows={})
        for i,d,p,vol,f,st,step in rows:
            fut=bars[i+1:i+21]
            if step and valid(fut,d,20):pool.append((sym,d,fut[-1][0],f,np.log(np.array([z[1] for z in fut])/p)/vol))
            if d<'2022':continue
            if d in obs:
                today,wdate=tape['r'][d];week=tape['w'].get(wdate)
                brief[sym]['rows'][d]=[[[g['dir'],g['phase']] if g else None for g in st],consensus(today,week),today['v']]
                markets[sym]['rows'][d]=dict(g=st,day=today,w=wdate)
            if d in obs or (step and len(fut)>=5):
                todo.setdefault(int(d[:4]),[]).append((sym,d,p,vol,f,st,step,fut,tick))
    audits=[];peers=[];tests=[];latest=[]
    for year,requests in sorted(todo.items()):
        train=[x for x in pool if x[2]<str(year)]
        assert len(train)>=K
        X=np.array([x[3] for x in train]);Y=np.array([x[4] for x in train])
        audits.append([year,len(X),max(x[2] for x in train)])
        for sym,d,p,vol,f,st,step,fut,tick in requests:
            ids=nearest(X,np.array(f),len(f));base=nearest(X,np.array(f),3)
            assert max(train[i][2] for i in [*ids,*base])<d
            q=predict(p*np.exp(vol*Y[ids]),p*np.exp(vol*Y[base]),gates(st[1],p,vol,tick))
            q.update(p=p,n=len({train[j][0] for j in ids}))
            doc=markets[sym]
            if d in doc['rows']:
                doc['rows'][d]['q']=q
                if not fut:
                    for j in ids:peers.append([sym,d,*train[j][:3]])
                    for h,t in zip(H,q['t']):latest.append([sym,d,p,*q['b'],h,*t[:4],*t[4],q['n']])
                    daily[sym]=[d,q,st]
            if step:
                for h in H:
                    if not valid(fut[:h],d,h):continue
                    line=[d,*score(q,fut[:h],h)]
                    tests.append([sym,*line]);doc['test'].append(line)
    assert daily.keys()==markets.keys()
    return markets,brief,series,daily,audits,peers,tests,latest
