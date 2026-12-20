"""Run with Python 3.11+ and NumPy. No account or network inputs."""
from hypotheses import create, outcome, structure_records
from engine import scan, serial, read, json, Path, H, VERSION
from produce import public_closes, roll, VERSION56
from datetime import date,timedelta
import sys

def check():
    warm=public_closes()['warm']
    for key,tick in [('CU0',10),('CAD',.1),('HG',.01)]:
        bars=warm[key]
        def count(prices,n):
            rows,v=scan(prices,tick,'2023',False,'2017')
            days=[[x[0] for x in s] for s in v]
            ix={d:i for i,(d,p) in enumerate(prices)}
            i,d,p,vol,_,st,_=rows[n]
            return i,create(prices,i,st,v,days,ix,tick,vol)
        for end in [-1,-20,-116]:
            i,z=count(bars,end)
            assert z is not None and count(bars[:i+1],-1)[1]==z
    z={'pr':[[90,120,80],[110,90,115],[116,90,120],[95,105,None]],'active':[True]*4,'c':1,
       'sc':[1,3,1,1],'top':[1],'o':['2026-01-01',120],'e':['2026-02-01',91]}
    assert outcome(0,z,[120,89,78])==[0,0,1]
    assert outcome(1,z,[110,90,120])==[1,0,2]
    assert outcome(1,z,[117,90])==[1,1,0]
    assert outcome(3,z,[100]*5+[105])==[5,0,6]
    assert outcome(3,z,[100]*5)==[5,5,0]
    days=[];d=date(2026,12,18)
    while len(days)<21:
        if d.weekday()<5:days.append(d.isoformat())
        d+=timedelta(days=1)
    prices=[(d,100+i) for i,d in enumerate(days)]
    log=dict(markets={},version=[VERSION,VERSION56])
    def run(j):
        q=dict(p=prices[j][1],b=[110,90],t=[[95,102,114,100,[5,60,15],[5,50,25]] for _ in H])
        return roll(log,{'XX':prices[:j+1]},{'XX':[days[j],q,None]},{'XX':{days[j]:z}},'test')
    run(0);result,labels=run(20)
    assert len(result['saved'])==2 and len(result['marks'])==len(labels)==3
    data=serial(log);prices[5]=(days[5],17);run(20)
    assert serial(log)==data
    print('Three copper histories, first-touch rules, frozen calls, revisions, year rollover and 5/10/20 settlement passed.')

if __name__=='__main__':check()
