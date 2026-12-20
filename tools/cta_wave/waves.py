"""Streaming endpoint counts. Dates are local market session labels, not common UTC instants."""
from dataclasses import dataclass
from datetime import date
from collections import deque
from math import log,sqrt
@dataclass(frozen=True,slots=True)
class Point:
    event:str
    known:str
    px:float
    side:int    # next leg: 1 from a low, -1 from a high
    rsi:float|None
    age0:int
    barrier:float

def paths(a):
    # Only trailing, fully confirmed endpoints are eligible. No internal subdivisions assumed.
    candidates=[]
    def impulse(p,k):
        sign=1 if p[1].px>p[0].px else -1
        v=[x.px*sign for x in p]
        if not v[0]<v[2]<v[1]:return False
        if k==2:return .236<=(v[1]-v[2])/(v[1]-v[0])<=.886
        if v[3]<=v[1]:return False
        if k==3:return True
        if v[4]<=v[1]:return False
        if k==4:return True
        return v[5]>v[3] and v[3]-v[2]>=min(v[1]-v[0],v[5]-v[4])
    def corr(p):
        d=1 if p[1].px>p[0].px else -1
        v=[x.px*d for x in p]
        return (len(p)<3 or v[0]<v[2]<v[1]) and (len(p)<4 or v[3]>v[1])
    for k in (8,7,6,5,4,3,2):
        if len(a)<=k:continue
        p=a[-k-1:]
        if k==3 and len(a)>=7:
            # Four preceding pivots end in two rising highs and lows, or the mirror.
            d=1 if p[0].px>p[1].px else -1
            if (a[-4].px-a[-6].px)*d>0 and (a[-5].px-a[-7].px)*d>0 and corr(p):
                candidates.append('ABC')
        if impulse(p,k) and (k<=5 or corr(p[5:])):
            candidates.append('12345ABC'[:k])
    return tuple(candidates)

@dataclass(frozen=True,slots=True)
class State:
    primary:str=''
    alt:str=''
    side:int=0
    qualified:int=0
    divergence:bool=False
    event:str=''
    known:str=''
    extreme:float|None=None
    age:int|None=None
    rsi:float|None=None
    prev_rsi:float|None=None
    invalid:bool=False
    def mask(self,w,side):
        if not side:return 0
        b=self.side==side
        c=b and self.qualified==side
        return 1+2*b+4*c+8*(c and self.divergence)+16*(c and w.qualified==side)
    def compact(self):
        return [self.primary,self.alt,self.side,self.qualified,int(self.divergence),self.event,self.known,self.extreme,self.age,
                round(self.rsi,2) if self.rsi is not None else None,round(self.prev_rsi,2) if self.prev_rsi is not None else None,int(self.invalid)]

class Swings:
    def __init__(self,window=20,scale=1.5):
        self.lag=window;self.scale=scale
        self.ret=deque(maxlen=window);self.prev=None;self.seq=0
        self.gain=self.loss=0.
        self.mode=0;self.low=self.high=None
        self.points=[];self.labels=();self.invalid=False
    def push(self,day,px,seen):
        assert seen>=day and px>0
        self.seq+=1
        if self.prev is None:self.prev=px;return State()
        ch=px-self.prev; self.ret.append(log(px/self.prev)**2); self.prev=px
        n=self.seq-1
        if n<=14:
            self.gain+=max(ch,0)/14; self.loss+=max(-ch,0)/14
        else:
            self.gain=(self.gain*13+max(ch,0))/14; self.loss=(self.loss*13+max(-ch,0))/14
        rsi=100*self.gain/(self.gain+self.loss) if n>=14 and self.gain+self.loss>0 else None
        if len(self.ret)<self.lag:return State()
        threshold=max(.005,self.scale*sqrt(sum(self.ret)/self.lag))
        candidate=(day,px,rsi,threshold)
        if self.mode>=0 and (not self.high or px>self.high[1]):self.high=candidate
        if self.mode<=0 and (not self.low or px<self.low[1]):self.low=candidate
        if self.points and (px-self.points[-1].px)*self.points[-1].side<0:self.invalid=True
        sign=0
        if self.mode>=0 and log(self.high[1]/px)>=self.high[3]:sign=-1
        elif self.mode<=0 and log(px/self.low[1])>=self.low[3]:sign=1
        if sign:
            e,p,r,b=self.low if sign>0 else self.high
            assert e<day and (not self.points or (self.points[-1].side!=sign and self.points[-1].event<e))
            self.points.append(Point(e,seen,p,sign,r,self.seq,b))
            self.mode=sign;self.high=self.low=candidate;self.invalid=False
            self.labels=paths(self.points[-9:])
        if not self.points:return State()
        x=self.points[-1];old=self.points[-3] if len(self.points)>=3 else None
        age=self.seq-x.age0
        side=x.side if age<=10 and not self.invalid else 0
        div=bool(old and old.rsi is not None and x.rsi is not None and (x.px-old.px)*x.side<0 and (x.rsi-old.rsi)*x.side>0)
        main,alt=(self.labels+('',''))[:2]
        return State(main,alt,side,side if main and main[-1] in '245C' else 0,div,x.event,x.known,x.px,age,x.rsi,old.rsi if old else None,self.invalid)

def stream(rows):
    daily,weekly=Swings(),Swings(8,1.15)
    wk=None;last=None;w=State()
    for day,p in rows:
        now=date.fromisoformat(day).isocalendar()[:2]
        if wk and now!=wk:
            w=weekly.push(*last,day)
        wk=now;last=(day,p)
        d=daily.push(day,p,day)
        yield day,d,w,daily.points[-1] if d.known==day else None,weekly.points[-1] if w.known==day else None
