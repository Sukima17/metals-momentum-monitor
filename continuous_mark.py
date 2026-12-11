"""Evidence and independent acceptance checks for the continuous simulated accounts."""
import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo
from allocation_clock import freeze_timely, session_next, exact_bar, positive

ROOT=Path(__file__).resolve().parent
TZ=ZoneInfo('Asia/Shanghai'); GAP='2026-12-10'
def require(v,s):
    if not v:raise ValueError(s)
def approved():return json.loads((ROOT/'data/continuous-mark-20261210.json').read_bytes())
def cents(v):return Decimal(str(v)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
def raw_bar(folder,symbol,tf,key,now):
    data=json.loads((folder/(symbol+'_'+tf+'.json')).read_bytes())
    stamp=datetime.fromisoformat(data['retrieved_at'])
    require(data['symbol']==symbol and stamp.tzinfo and
            datetime.fromisoformat(key[:10]+'T15:05:00+08:00')<=stamp<=now,'未核实的行情源或收盘时点 '+symbol)
    rows=[x for x in data['bars'] if x['datetime']==key]
    require(len(rows)==1,'缺唯一的 '+key+' '+symbol+' '+tf)
    return rows[0],stamp

def mark_snapshot(day,cfg,market,raw,now=None):
    """Use only dated observed prices, never current intraday prices or strategy defaults as settlement."""
    now=now or datetime.now(TZ);assets=[];seen=[]
    spec=approved() if day==GAP else None
    for a in cfg['assets']:
        s=a['symbol'];end=day+' 15:00:00'
        if spec:
            v=spec['rows'][s];op,hi,lo,cl=v['ohlc'];settle=v['settle'];last=v['close_1500'];seen.append(datetime.fromisoformat(spec['observed']))
        else:
            d,t=raw_bar(raw,s,'daily',day,now);f,u=raw_bar(raw,s,'5m',end,now)
            op,hi,lo,cl=[d[k] for k in ('open','high','low','close')];settle=d.get('settle');last=f.get('close');seen.extend((t,u))
        require(all(map(positive,(op,hi,lo,cl,last,settle))) and lo<=min(op,cl)<=max(op,cl)<=hi,'无可靠收盘或结算 '+s)
        web=next((x for x in market.get('assets',[]) if x.get('symbol')==s),{})
        bar=exact_bar(web,day) if web else None
        if bar:require(tuple(bar[k] for k in ('open','high','low','close'))==(op,hi,lo,cl),'确认K与原始日线不一致 '+s)
        if cl!=last:
            # A minute feed's final print can differ from the completed daily bar.
            # Require the matching published daily OHLC; an unfinished intraday bar cannot settle the book.
            live=web.get('live_daily') or {}
            complete=(web.get('daily_date','')>day or
                      (live.get('confirmed_date')==day and live.get('status')=='closed' and
                       live.get('source_mode')=='provider_completed_daily' and live.get('provisional') is False))
            require(bar and complete and lo<=last<=hi,'末笔与日线不同且未核齐确认日K '+s)
        assets.append(dict(a,daily_date=day,daily_open=op,daily_close=cl,daily_settle=settle,price=cl,last_5m_close=last,
                           bar_time=end,daily_candles=[dict(date=day,open=op,high=hi,low=lo,close=cl)],
                           live_daily=dict(date=day,confirmed_date=day,close=cl,high=hi,low=lo,status='closed',provisional=False)))
    observed=max(seen);require(observed<=now,'行情尚未观测到')
    # Effective time is not a claim that an order existed then. Record ingestion/seal time separately.
    return dict(generated_at=day+'T15:05:00+08:00',prices_observed_at=observed.isoformat(timespec='seconds'),assets=assets)

def authorize(head,p,accounts,due,cfg):
    any_orders=p['pending_targets'] or any(a.get('pending_lots') is not None or a.get('stop_exit_pending') for a in accounts.values())
    if not any_orders:return
    at=head.get('frozen_at')
    require(head.get('stage')=='frozen' and at and session_next(head['day'])==due and
            freeze_timely(head['day'],due,datetime.fromisoformat(at),cfg['assets']),'缺少在截止时间前封存的指令')
    require(all(o.get('recorded_at')==at for o in p['pending_targets'].values()) and
            all(a.get('pending_recorded_at')==at for a in accounts.values() if a.get('pending_lots') is not None or a.get('stop_exit_pending')),
            '订单与冻结凭据不匹配')

def verify_approved(prior,hist,paper):
    spec=approved(); expected=spec['portfolio']; p=hist['daily_history'][-1]
    require(hist['book_day']==GAP and hist['daily_history'][:-1]==prior['daily_history'] and
            hist['position_changes']==prior['position_changes'] and hist['history_count']==prior['history_count']==387,'既有组合成交或权益历史被改动')
    require(p['date']==GAP and cents(p['equity'])==cents(expected['end']) and cents(p['daily_pnl'])==cents(expected['pnl'])
            and p['costs']==0 and cents(prior['daily_history'][-1]['equity'])==cents(expected['start']),'组合未与批准结果核平')
    for k in ('positions','daily_history','individual_forced'):require(paper[k]==hist[k],'两份公开账不一致 '+k)
    require({v['symbol']:v['signed_lots'] for v in hist['positions']}=={s:r['portfolio_qty'] for s,r in spec['rows'].items() if r['portfolio_qty'] is not None}
            and all(not v.get('frozen_plan') for v in hist['positions']),'组合持仓或下期目标有变')
    old={r['symbol']:r for r in prior['individual_forced']['accounts']};rows=hist['individual_forced']['accounts']
    require(len(rows)==20 and set(old)=={r['symbol'] for r in rows}==set(spec['rows']),'独立账户覆盖不足')
    for r in rows:
        s=r['symbol'];v=spec['rows'][s];prev=old[s];point=r['history'][-1]
        require(r['confirmed_date']==point['date']==GAP and cents(prev['equity'])==cents(v['prior']) and
                cents(r['equity'])==cents(v['end']) and cents(r['daily_pnl'])==cents(v['pnl']) and r['signed_lots']==v['qty']==prev['signed_lots']
                and r['trades']==prev['trades'] and r['total_costs']==prev['total_costs'] and point['costs']==0 and
                r['history'][:-1]==prev['history'][-len(r['history'][:-1]):] and r.get('pending_lots') is None and not r.get('frozen_plan'),s+' 未与批准的独立账核平')
