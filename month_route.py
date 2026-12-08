"""Causal month routing. Dates are exchange trading dates, never calendar month-end fills."""
import calendar, re
from collections import defaultdict
from datetime import date,timedelta
from allocation_clock import HOLIDAYS,session_next
from month_data import cleanbar
def has_open(b):return bool(b and isinstance(b.get('open'),(int,float)) and 0<b['open']<float('inf'))

def month_no(sym,day):
    digits=re.search(r'(\d{3,4})$',sym)
    if not digits:return 0
    raw=digits[1];mm=int(raw[-2:]);y=int(raw[:-2])
    if not 1<=mm<=12:return 0
    if len(raw)==3:
        base=int(day[:4]);y=base//10*10+y
        if y<base-1:y+=10
    else:y+=2000
    return y*12+mm
def eligible(sym,day,caps):
    d=date.fromisoformat(day);left=month_no(sym,day)-(d.year*12+d.month)
    # Internal no-delivery rule inspired by NHCI 2025, deliberately earlier than delivery.
    # caps: optional per-account/broker earlier hard-exit plan date (already buffered).
    if caps.get(sym) and day>=caps[sym]:return False
    if left<2 or d.year not in HOLIDAYS:return False
    if left>2:return True
    last=calendar.monthrange(d.year,d.month)[1]
    remaining=[i for i in range(d.day,last+1) if
               date(d.year,d.month,i).weekday()<5 and f'{d.month:02}-{i:02}' not in HOLIDAYS[d.year]]
    return len(remaining)>6
def candidate(chain,held,day,caps):
    qualified=[s for s,b in chain.items() if eligible(s,day,caps) and cleanbar(b) and
               b.get('hold') and b['hold']>0 and (not held or month_no(s,day)>=month_no(held,day))]
    if not qualified:return None
    return min(qualified,key=lambda s:(-chain[s]['hold'],-chain[s]['volume'],month_no(s,day)))
def routes(chains,caps=None):
    caps=caps or {};states={};daily={};events=[]
    for day,pools in sorted(chains.items()):
        today=daily[day]={}
        for root,chain in pools.items():
            st=states.setdefault(root,dict(active=None,plan=None,chall=None,n=0,seen=None,scale=1,segment=0))
            if st['seen'] and session_next(st['seen'])!=day:
                # Coverage gaps invalidate a consecutive streak and continuity of the signal series.
                st['n']=0;st['chall']=None;st['segment']+=1
            st['seen']=day
            old=st['active'];plan=st['plan'];bridge=None;waiting=None
            if plan and day>=plan['due']:
                new=plan['to'];nb=chain.get(new);ob=chain.get(old)
                if has_open(nb) and (not old or has_open(ob)):
                    if old:
                        st['scale']*=ob['open']/nb['open'];bridge=(old,new,ob['open'],nb['open'])
                    st['active']=new;st['plan']=None
                    events.append(dict(root=root,signal=plan['date'],date=day,old=old,new=new,reason=plan['reason'],
                                       prior_open=ob['open'] if old else None,new_open=nb['open'],
                                       kind='信号序列切换' if old else '信号序列启用'))
                else:waiting='缺少桥接开盘；保留旧映射'
            active=st['active'];best=candidate(chain,active,day,caps)
            cause=None;target=active
            if not st['plan']:
                if not active:
                    if best:cause='首次冻结：可用月中持仓量最大';target=best
                elif not eligible(active,day,caps):
                    if best:cause='已到内部强制展期窗口或更早账户截止';target=best
                    else:waiting='到限、无合格后月：禁止续仓，退出单列'
                elif (best and best!=active and chain.get(active,{}).get('hold') is not None and
                      chain.get(active,{}).get('volume') is not None and
                      chain[best]['hold']>chain[active]['hold'] and chain[best]['volume']>=0.5*chain[active]['volume']):
                    st['n']=st['n']+1 if st['chall']==best else 1;st['chall']=best
                    if st['n']>=3:cause='同一远月连续3个收盘持仓量领先，且每日成交量不低于旧月50%';target=best
                else:st['chall']=None;st['n']=0
                if cause and session_next(day):
                    st['plan']={'from':active,'to':target,'date':day,'due':session_next(day),'reason':cause,
                                'oi':chain[target].get('hold'),'volume':chain[target].get('volume')}
                    st['n']=0;st['chall']=None
            today[root]=dict(active=active,scale=st['scale'],segment=st['segment'],bridge=bridge,
                             plan=dict(st['plan']) if st['plan'] else None,waiting=waiting,
                             exit_only=bool(active and not eligible(active,day,caps) and not st['plan']))
    return daily,events
