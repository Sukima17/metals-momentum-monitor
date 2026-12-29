"""One exchange-month position per product. All prices here are raw, never synthetic."""
import math
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from month_data import cleanbar
from allocation_clock import session_next
from domestic_sessions import session_day
from month_route import has_open,eligible

def book(seed):
    return dict(initial=seed,equity=seed,reference_equity=seed,reference_marks={},positions={},pending={},fills=[],rolls=[],waits=[],stops=[],curve=[],
                jump=0.,extra=0.,roll_fees=0.,roll_slip=0.,last_day=None,cooldown={},valid=True)
def direction(q):return (q>0)-(q<0)
def freeze(b,r,day,month,lots,reason,atr=None,stop_multiple=2.,stop_exit=False):
    due=session_next(day)
    if not due or (not month and lots):return
    existing=b['pending'].get(r)
    # Keep both original legs and date in a waiting transfer. Confirmed stop overrides it.
    if existing and not stop_exit:
        protected=existing.get('stop_exit') or (existing['lots']*lots>0 and existing['month']==month and existing['lots']==lots)
        if protected:return
    b['pending'][r]=dict(signal=day,due=due,month=month,lots=int(lots),reason=reason,
                         atr=atr,multiple=stop_multiple,stop_exit=stop_exit)
def opening(contract,delta,chain,quotes,strict,day):
    bar=chain.get(contract,{})
    if strict:
        q=quotes.get(contract) or {}
        # Input is the exchange's matched opening auction or a verified opening quote,
        # not an arbitrary intraday tick or an untimed daily OHLC.
        if q.get('trade_date')!=day or q.get('event')!='session_open' or not q.get('source'):return None
        try:
            stamp=datetime.fromisoformat(q['timestamp'])
            if stamp.tzinfo is None:return None
            received=datetime.fromisoformat(q['observed_at'])
            if received.tzinfo is None or not 0<=(received-stamp).total_seconds()<=30:return None
            local=stamp.astimezone(ZoneInfo('Asia/Shanghai'))
            # Accept documented opening-session prints only; Friday night belongs to Monday.
            root=contract.rstrip('0123456789')
            if not (local.hour in (9,21) and local.minute==0 and local.second<=5 and
                    day and session_day(local,root)==day):return None
        except (KeyError,ValueError,TypeError):return None
        k='ask' if delta>0 else 'bid'
        ref=q.get(k);size=q.get(k+'_qty')
        if not all(isinstance(x,(float,int)) and math.isfinite(x) and x>0 for x in (ref,size)) or size<abs(delta):return None
        if not (0<(q.get('bid') or 0)<=(q.get('ask') or 0)):return None
        return (ref,stamp.isoformat(),q['source'])
    # Only the recorded open enters the indicative simulation; T+1 high/low/volume
    # cannot decide whether an opening trade would have filled. Strict requires quotes.
    if not has_open(bar):return None
    return (bar['open'],day,'分月日开盘参考，未验证同步及深度')
def step(b,day,pools,specs,quotes=None,strict=True,stage_stops=True,caps=None,carry_marks=None):
    if b['last_day']==day:return
    if b['last_day'] and b['last_day']>day:raise ValueError('out-of-order book')
    b['valid']=True;quotes=quotes or {};estimates=[];other_marks_ok=True
    for r in sorted(set(b['positions'])|set(b['pending'])):
        p=b['positions'].get(r);order=b['pending'].get(r);bars=pools.get(r,{})
        old=p['month'] if p else None;oq=p['qty'] if p else 0
        rq=oq;rmark=b['reference_marks'].get(r,p['mark'] if p else None)
        m=specs[r]['multiplier'];tick=specs[r]['tick'];fee=specs[r]['fee'];slip=specs[r]['slip']*tick
        if p and p.get('unmapped'):
            original=b['opening_inventory'][r];obs=(carry_marks or {}).get(r,{})
            px=obs.get(original['basis_field']) if obs.get('day')==day and obs.get('symbol')==original['symbol'] else None
            pnl=(px-original['mark'])*oq*m if isinstance(px,(int,float)) and math.isfinite(px) and px>0 else None
            p.update(provisional_mark=px if pnl is not None else None,provisional_day=day,provisional_pnl=pnl)
            estimates.append(pnl);b['valid']=False
            if order and order['due']<=day:
                b['waits'].append(dict(id=r+':carry:'+day,date=day,root=r,old=None,new=order['month'],old_lots=oq,
                    target=order['lots'],status='旧仓月份待核',reason='不能把旧仓当零手，或用目标月替代旧月成交'))
            close=obs.get('daily_close') if pnl is not None else None
            if (stage_stops and isinstance(close,(float,int)) and math.isfinite(close) and close>0 and p.get('stop') is not None
                and (close-p['stop'])*direction(oq)<=0 and not (order or {}).get('stop_exit')):
                freeze(b,r,day,None,0,'原口径确认收盘越线；旧月待核，不虚构退出',stop_exit=True)
                b['stops'].append(dict(date=day,root=r,contract=None,close=close,line=p['stop'],carry_stop=True))
            continue  # no leg, fee, stop fill, or cash posting at a proxy price
        def mark(px):
            if p:
                b['equity']+=p['qty']*m*(px-p['mark']);p['mark']=px
        if order and day>=order['due']:
            # A deferred order cannot open a month already ruled out at the last close.
            prev=datetime.fromisoformat(day).date()-timedelta(days=1)
            for _ in range(20):
                if session_next(prev.isoformat())==day:break
                prev-=timedelta(days=1)
            if order['lots'] and not eligible(order['month'],prev.isoformat(),caps or {}):
                b['waits'].append(dict(id=r+':'+order['signal'],date=day,signal=order['signal'],due=order['due'],
                    root=r,old=old,new=order['month'],old_lots=oq,target=order['lots'],status='撤销过期目标',reason='新腿超过可用窗口；未产生虚拟成交'))
                del b['pending'][r];order=None
        if order and day>=order['due']:
            nq=order['lots'];new=order['month'] if nq else None
            transfer=bool(old and new and old!=new)
            legs=([(old,-oq),(new,nq)] if transfer else [(new or old,nq-oq)] if nq!=oq else [])
            ready=False;prices=[]
            # Try only predeclared opening slots, in time order; never search for the best price.
            slots=[quotes[t] for t in sorted(quotes)] if strict and legs else [{}]
            for slot in slots:
                prices=[opening(s,d,bars,slot,strict,day) for s,d in legs]
                if all(prices) and (len(prices)<2 or prices[0][1]==prices[1][1]):
                    ready=True;break
            key=f"{r}:{order['signal']}:{old or '-'}>{new or '-'}:{nq}"
            if not ready:
                b['waits'].append(dict(id=key,date=day,signal=order['signal'],due=order['due'],root=r,old=old,new=new,
                                       old_lots=oq,target=nq,status='待移仓' if transfer else '待执行',
                                       reason='缺同一开盘时点、足量的可靠腿报价' if strict else '缺可核验的分月日开盘'))
            else:
                if p and prices:mark(prices[0][0])
                fees=slips=spread_cost=0.
                mids=[]
                for i,((s,d),(px,stamp,source)) in enumerate(zip(legs,prices)):
                    fill=px+direction(d)*slip
                    mid=(slot[s]['ask']+slot[s]['bid'])/2 if strict else px
                    mids.append(mid);cross=d*m*(px-mid);spread_cost+=cross
                    fee_i=abs(d)*fill*m*fee;slip_i=abs(d)*m*slip
                    fees+=fee_i;slips+=slip_i
                    b['fills'].append(dict(id=key+'/'+str(i),date=day,signal=order['signal'],due=order['due'],
                         root=r,contract=s,change=d,ref=px,fill=px+direction(d)*slip,quote_time=stamp,source=source,
                         fee=fee_i,slippage=slip_i,half_spread_cost=cross,mid=mid,action=('移仓平旧' if i==0 else '移仓开新') if transfer else '收盘止损退出' if order['stop_exit'] else '开仓' if not oq else '平仓' if not nq else '调仓',reason=order['reason']))
                b['equity']-=fees+slips
                if legs:
                    net=nq-oq;refpx=prices[0][0]
                    if transfer:refpx=(slot[new]['ask' if net>0 else 'bid'] if strict and net else mids[-1])
                    if oq:b['reference_equity']+=oq*m*(refpx-rmark)
                    b['reference_equity']-=abs(net)*m*((refpx+direction(net)*slip)*fee+slip)
                    rmark=refpx;rq=nq
                    if not nq:b['reference_marks'].pop(r,None)
                    else:b['reference_marks'][r]=rmark
                if transfer:
                    po,pn=prices[0][0],prices[1][0]
                    jump=oq*m*(mids[1]-mids[0]);net=nq-oq
                    proxy_px=slot[new]['ask' if net>0 else 'bid'] if strict and net else mids[1]
                    net_cost=abs(net)*m*((proxy_px+direction(net)*slip)*fee+slip+abs(proxy_px-mids[1]))
                    extra=fees+slips+spread_cost-net_cost;b['jump']+=jump;b['extra']+=extra
                    b['roll_fees']+=fees;b['roll_slip']+=slips
                    b['rolls'].append(dict(id=key,date=day,signal=order['signal'],due=order['due'],root=r,old=old,new=new,
                        old_lots=oq,new_lots=nq,old_open=po,new_open=pn,old_fill=po+direction(-oq)*slip,
                        new_fill=pn+direction(nq)*slip,fee=fees,slippage=slips,half_spread_cost=spread_cost,extra_cost=extra,jump=jump,reason=order['reason']))
                if not nq:
                    p=None;b['positions'].pop(r,None)
                    if order['stop_exit']:b['cooldown'][r]=day
                elif legs:
                    last=prices[-1][0]
                    kept=p['stop'] if p and oq*nq>0 else None
                    if transfer and kept is not None:kept+=last-prices[0][0] # carry same cash-risk distance
                    initial=last-direction(nq)*order['multiple']*order['atr'] if order['atr'] else None
                    p=dict(month=new,qty=nq,mark=last,stop=kept if kept is not None else initial)
                    b['positions'][r]=p
                del b['pending'][r]
        if p:
            row=bars.get(p['month']) or {};close=row.get('close')
            if not isinstance(close,(int,float)) or not math.isfinite(close) or close<=0 or not cleanbar(row):
                b['valid']=False;other_marks_ok=False;continue  # stale mark kept as stale, never impute a new NAV
            mark(close)
            b['reference_equity']+=rq*m*(close-rmark);b['reference_marks'][r]=close
            if stage_stops and p['stop'] is not None and (close-p['stop'])*direction(p['qty'])<=0:
                if not (b['pending'].get(r) or {}).get('stop_exit'):
                    freeze(b,r,day,p['month'],0,'本分月确认收盘越过止损线；先退出，不开新月',stop_exit=True)
                    b['stops'].append(dict(date=day,root=r,contract=p['month'],close=close,line=p['stop']))
    b['last_day']=day
    b['curve'].append(dict(date=day,equity=b['equity'] if b['valid'] else None,jump=b['jump'],extra=b['extra']))
    if estimates:
        b['curve'][-1]['provisional_equity']=b['equity']+sum(estimates) if other_marks_ok and None not in estimates else None
def trail(b,r,chain,atr,multiple):
    p=b['positions'].get(r)
    if not p or not atr or not cleanbar(chain.get(p['month'])) or (b['pending'].get(r) or {}).get('stop_exit'):return
    close=chain[p['month']]['close'];line=close-direction(p['qty'])*multiple*atr
    p['stop']=line if p['stop'] is None else (max if p['qty']>0 else min)(p['stop'],line)
def attribution(control,model):
    if not all(b['valid'] for b in (control,model)):return None
    ref=control['reference_equity']
    if abs(ref-control['equity']-control['jump']-control['extra'])>0.01:
        raise ValueError('三账归因不平，不能展示')
    return dict(reference=ref,control=control['equity'],model=model['equity'],remove_jump=-control['jump'],
                roll_friction=-control['extra'],signal_stop=model['equity']-control['equity'],difference=model['equity']-ref)
