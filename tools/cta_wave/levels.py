"""Read-only wave scenarios. Active counts use only pivots already confirmed at this close."""
from decimal import Decimal as Dec, ROUND_CEILING, ROUND_FLOOR
from datetime import date
from collections import Counter
from math import isfinite
from waves import Swings,State

def D(x):
    return Dec(str(x))

def grid(price,tick,side,strict):
    # first quotation beyond the pivot (strict), or at least at the threshold
    q=D(price)/D(tick)
    direction=ROUND_FLOOR if (side>0)==strict else ROUND_CEILING
    units=q.to_integral_value(rounding=direction)+(side if strict else 0)
    return float(units*D(tick))

def hypothesis(seq,pts,bars,tick):
    last,prev=pts[-1],pts[-2]
    side=last.side
    end=seq[-1]
    z=D(last.px);u=D(prev.px)
    # Unknown subwaves: confirm a pre-defined price condition for the NEXT leg.
    # A pullback does not by itself certify that any wave has ended.
    guard=None
    if end in '3A':
        retrace=D('.236' if end=='3' else '.382')
        yes=grid(z+(u-z)*retrace,tick,side,False)
        guard=grid(pts[-3].px if end=='3' else prev.px,tick,side,False)
    else:
        yes=grid(u,tick,side,True)
    no=grid(z,tick,-side,True)
    assert (yes-no)*side>0
    seen=bars[last.age0-1:]
    assert seen[0][1]==last.known
    hit=next((at for d,at,p,_ in seen if (p-yes)*side>=0),None)
    invalid=next((at for d,at,p,_ in seen if (p-no)*side<=0 or guard is not None and (p-guard)*side>=0),None)
    if invalid and hit and hit>=invalid:hit=None
    # No valid price if the prospective retracement would already violate its boundary.
    if guard is not None and (yes-guard)*side>=0:yes=None
    return [seq,side,yes,no,guard,hit,invalid]

def cases(st,pts,bars,tick,weekly):
    if len(bars)<2:return []
    if st.primary and st.side:
        main=hypothesis(st.primary,pts,bars,tick)
        if st.alt:
            alt=hypothesis(st.alt,pts,bars,tick)
        else:
            # Competing break of the latest swing. No fabricated Elliott labels.
            limit=main[2] if main[2] is not None else main[4]
            expired=next((at for d,at,p,_ in bars[pts[-1].age0-1:] if (p-limit)*main[1]>=0),None)
            alt=['EXT',-main[1],main[3],limit,None,None,expired]
        return [main,alt]
    # No trustworthy live count. Keep both boundaries explicitly non-Elliott.
    recent=[r[2] for r in bars[-(8 if weekly else 20):]]
    hi=grid(max(recent),tick,1,True);lo=grid(min(recent),tick,-1,True)
    return [['BOX',1,hi,lo,None,None,None],['BOX',-1,lo,hi,None,None,None]]

class Tape:
    def __init__(self,tick,weekly=False):
        self.tick=tick;self.weekly=weekly
        self.engine=Swings(8,1.15) if weekly else Swings()
        self.state=State();self.bars=[];self.points=[];self.cur=None
    def update(self,day,c,known):
        g=self.engine
        st=self.state=g.push(day,c,known)
        osc=100*g.gain/(g.gain+g.loss) if g.seq>=15 and g.gain+g.loss>0 else None
        self.bars.append([day,known,c,round(osc,3) if osc is not None else None])
        if st.known==known:
            p=g.points[-1]
            assert p.event<known and p.event<day
            self.points.append([p.event,p.known,p.px,p.side,round(p.rsi,3) if p.rsi!=None else None])
        if known>='2026' or self.weekly:
            self.cur={'d':day,'a':known,'p':c,'m':st.primary,'b':st.alt,'s':st.side,
                'q':st.qualified,'v':st.side if st.divergence else 0,'age':st.age,
                'x':st.invalid,'cs':cases(st,g.points,self.bars,self.tick,self.weekly)}
    def data(self):
        # Include enough pre-2026 history to show the oldest visible count.
        start=next((i for i,r in enumerate(self.bars) if r[1]>='2026'),len(self.bars))
        left=max(0,start-(160 if self.weekly else 440))
        keep=next((i for i,r in enumerate(self.points) if r[1]>=self.bars[left][0]),len(self.points)) if self.bars else 0
        return [self.bars[left:],self.points[max(0,keep-9):]]

def simulate(prices,tick):
    d=Tape(tick);w=Tape(tick,True)
    prev=None;last=None;daily={};weekly={}
    for day,px in prices:
        assert isfinite(px) and px>0 and (not last or last[0]<day)
        week=date.fromisoformat(day).isocalendar()[:2]
        if prev and week!=prev:
            w.update(*last,day)
            if day>='2026':weekly[day]=w.cur
        prev=week;last=(day,px)
        d.update(day,px,day)
        if day>='2026':
            if w.cur:weekly[w.cur['a']]=w.cur
            daily[day]=[d.cur,w.cur['a'] if w.cur else None]
    if weekly:
        assert all(not a or a in weekly for _,a in daily.values())
    return dict(r=daily,w=weekly,frame=[d.data(),w.data()],tick=tick)

def consensus(d,w):
    if not d or not w or not d['s'] or not w['s']:return 'wait'
    if d['s']!=w['s']:return 'split'
    if d['q'] and d['q']==w['q']:return 'up' if d['q']==1 else 'down'
    return 'align'
