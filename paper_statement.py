"""Publish a lifetime statement in the original UI schema, without changing either ledger."""
import argparse,json,math
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from month_data import ASSETS,read_archive,cleanbar
from momentum_monitor import atomic_json

def rate(n,d):return 100*n/d if n is not None and d else None
def close(x,y):return x is not None and y is not None and abs(x-y)<.01
def linked_curve(old,b,seed,day,details=()):
    if not old or not b['curve'] or old[-1]['date']!=day or b['curve'][0]['date']!=day or not (
        close(old[-1]['equity'],b['initial']) and close(b['initial'],b['curve'][0]['equity'])):
        raise ValueError('unreconciled equity handoff')
    out=deepcopy(old);peak=max([seed]+[v['equity'] for v in old if v['equity'] is not None])
    fees=defaultdict(float);meta={r['date']:r for r in details}
    for f in b['fills']:fees[f['date']]+=f['fee']+f['slippage']
    for v in b['curve'][1:]:
        dt=v['date'];assert dt>out[-1]['date']
        eq=v['equity'];prev=out[-1]['equity'];daily=eq-prev if eq is not None and prev is not None else None
        if eq is not None:peak=max(peak,eq)
        total=eq-seed if eq is not None else None
        out.append({**meta.get(dt,{}),'date':dt,'equity':eq,'daily_pnl':daily,'daily_return_pct':rate(daily,prev),
                    'cumulative_pnl':total,'cumulative_return_pct':rate(total,seed),
                    'drawdown_pct':rate(eq-peak,peak) if eq is not None else None,'costs':fees[dt],
                    'provisional_equity':v.get('provisional_equity')})
    return out

def product_pnl(b,r,mult):
    # Futures cashflows: signed fills and end mark. Fill prices ALREADY include adverse slippage.
    legs=[f for f in b['fills'] if f['root']==r]
    pos=b['positions'].get(r)
    if pos and not b['valid']:return None
    initial=b.get('opening_inventory',{}).get(r,{'qty':0,'mark':0})
    if initial['qty']+sum(f['change'] for f in legs)!=(pos['qty'] if pos else 0):raise ValueError('unreconciled contract lots')
    return math.fsum([-initial['qty']*initial['mark']*mult]+[-f['change']*f['fill']*mult-f['fee'] for f in legs]+([pos['qty']*pos['mark']*mult] if pos else []))

def stoprows(b):
    out=[]
    for s in reversed(b['stops']):
        a=ASSETS[s['root']];qty=b.get('opening_inventory',{}).get(s['root'],{}).get('qty',0)+sum(f['change'] for f in b['fills'] if f['root']==s['root'] and f['date']<=s['date'])
        out.append(dict(**s,time=s['date']+'T15:00:00+08:00',asset_id=a['id'],asset=a['name'],symbol=a['symbol'],
            lots=abs(qty),side=(qty>0)-(qty<0),confirmed_close=s['close'],stop_price=s['line'],observed_price=s['close'],
            mode='close_confirmed_pending_exit',note=(s['contract'] or '旧仓月份待核')+' 确认收盘触发；成交另查下一可执行开盘'))
    return out

def enrich_position(row,b,r,chains):
    a=ASSETS[r];qty=row['signed_lots'];px=row['mark_price'];line=row['stop_price'];m=a['multiplier'];mr=a['sim_margin_rate']
    equity=b['equity'] if b['valid'] else None;v=row['notional_cny']
    row.update(contract_multiplier=m,margin_rate_pct=mr*100,notional_exposure_pct=rate(v,equity),
               leverage_multiple=v/equity if v is not None and equity else None,
               stop_distance_pct=rate((px-line)*row['side'],px) if qty and line and px else None,
               stop_risk_cny=abs(qty)*m*max(0,(px-line)*row['side']) if qty and line and px else None,
               unrealized_pct=rate(row['holding_pnl_cny'],v),intraday_pnl=None,
               trial_reason='正式分月账未另记盘中试算，不用主连代算',allocation_reason='旧仓承接 · 月份待核' if row.get('carry_unmapped') else row.get('contract') or '当前无分月成交持仓')
    plan=row.get('frozen_plan')
    if not plan:return
    dt=plan['signal_date'];s=plan['contract'];lots=plan['target_lots']
    cash=next((p['equity'] for p in b['curve'] if p['date']==dt),None)
    bar=chains.get(dt,{}).get(r,{}).get(s)
    if not lots:row['next_budget_pct']=0
    elif cleanbar(bar) and cash:
        row['next_budget_pct']=rate(abs(lots)*m*bar['close']*mr,cash)
    row['next_action_reason']=('旧仓月份未核，不可重复开仓；' if row.get('carry_unmapped') else '')+f"{s or '旧月待核'} · {plan['execution_date']} · {plan['reason']}"

def individual_events(b,r):
    a=ASSETS[r];qty=b.get('opening_inventory',{}).get(r,{}).get('qty',0);out=[]
    for f in b['fills']:
        before=qty;qty+=f['change']
        out.append(dict(time=f['quote_time'],date=f['date'],asset=a['name'],asset_id=a['id'],symbol=a['symbol'],
                        from_lots=before,to_lots=qty,price=f['fill'],reason=f['action'],contract=f['contract'],
                        direction_reason=f"{f['contract']} · {f['reason']}；手续费 {f['fee']:.2f}，滑点 {f['slippage']:.2f} 元"))
    return out

def roll_rows(b):
    # These are annotations of the same ledger events, never extra cash debits.
    done=[{**x,'status':'已移仓'} for x in b['rolls']]
    wait=[x for x in b['waits'] if x.get('status')=='待移仓']
    return sorted(done+wait,key=lambda x:x['date'],reverse=True)

def compose(p,h,old,chains):
    if p.get('statement_version'):raise ValueError('do not merge a statement into itself')
    p=deepcopy(p);h=deepcopy(h);day=p['phase_date'];b=h['portfolio_book'];seed=old['initial_cash']
    if p['updated_at']!=h['updated_at'] or h['transition']['source_time']!=old['updated_at']:raise ValueError('ledger versions differ')
    oldrows=old['position_changes'];newfills=len(b['fills'])
    if h['position_changes'][newfills:]!=oldrows or len(h['position_changes'])!=len(oldrows)+newfills:raise ValueError('trade history differs')
    p.update(statement_version=1,phase_initial_cash=b['initial'],initial_cash=seed,started_at=old['started_at'],
             rule_changes=old.get('rule_changes',[]),stop_events=stoprows(b)+old['stop_events'])
    curve=linked_curve(old['daily_history'],b,seed,day);p['daily_history']=curve
    oldpos={x['symbol']:x for x in old['positions']};parts=[];eq=b['equity'] if b['valid'] else None
    for row in p['positions']:
        r=row['symbol'][:-1];enrich_position(row,b,r,chains)
        net=product_pnl(b,r,ASSETS[r]['multiplier']);parts.append(net)
        prev=oldpos[row['symbol']]
        row['historical_pnl_cny']=prev['historical_pnl_cny']+net if prev.get('historical_pnl_cny') is not None and net is not None else None
        row['history_started_at']=prev.get('history_started_at')
        stop=next((x for x in p['stop_events'] if x['symbol']==row['symbol'] and x.get('contract')==row.get('contract') and x['date']>=str(row.get('entry_time'))[:10]),None)
        if row['stop_exit_scheduled'] and stop:row['stop_triggered_date']=stop['date']
    if eq is not None and not close(sum(parts),eq-b['initial']):raise ValueError('per-product net P&L does not reconcile')
    st=p['strategies'][0];oldst=old['strategies'][0];occ=sum(r['margin_occupied_cny'] for r in p['positions']) if eq is not None else None
    st.update(name=oldst['name'],initial_cash=seed,equity=eq,return_pct=rate(eq-seed,seed) if eq is not None else None,
              trades=oldst['trades']+newfills,margin_occupied_cny=occ,gross_margin_usage_pct=rate(occ,eq),
              gross_exposure_pct=rate(sum(r['notional_cny'] for r in p['positions']),eq) if eq is not None else None,
              cash_buffer_cny=eq-occ if eq is not None else None,
              max_drawdown_pct=min([oldst['max_drawdown_pct']]+[v['drawdown_pct'] for v in curve if v.get('drawdown_pct') is not None]))
    pending=[r.get('next_budget_pct') for r in p['positions'] if r['frozen_plan']]
    st['pending_margin_usage_pct']=sum(pending) if pending and all(x is not None for x in pending) else None
    p['roll_log']=roll_rows(b)
    p['recent_changes']=h['position_changes'][:30];p['history_count']=len(h['position_changes'])
    orig=old['individual_forced'];ind=p['individual_forced'];singles={x['symbol']:x for x in orig['accounts']}
    ind.update(name=orig['name'],started_at=orig['started_at'],initial_cash_per_asset=orig['initial_cash_per_asset'],
               method='沿用逐品种定向与仓控；分月阶段按所持月份收盘核算，未成交的目标不计持仓。')
    changes=list(orig.get('recent_changes',[]))
    for row in ind['accounts']:
        r=row['symbol'][:-1];b1=h['individual_books'][r];x=singles[row['symbol']];seed1=x['initial_cash'];eq1=row['equity']
        daily=linked_curve(x['history'],b1,seed1,day,row['history']);newret=rate(eq1-seed1,seed1) if eq1 is not None else None
        peak=seed1;dd=x['max_drawdown_pct']
        for v in daily:
            if v['equity'] is not None:
                peak=max(peak,v['equity']);dd=min(dd,rate(v['equity']-peak,peak))
        enrich_position(row,b1,r,chains)
        row['roll_log']=roll_rows(b1)
        row.update(initial_cash=seed1,phase_initial_cash=b1['initial'],history=daily,
                   trades=x['trades']+len(b1['fills']),total_costs=x['total_costs']+row['total_costs'],
                   historical_pnl_cny=eq1-seed1 if eq1 is not None else None,return_pct=newret,live_return_pct=newret,max_drawdown_pct=dd,
                   daily_pnl=daily[-1]['daily_pnl'],daily_return_pct=daily[-1]['daily_return_pct'],
                   stop_events=stoprows(b1)+x.get('stop_events',[]),pending_reason=row['next_action_reason'])
        changes+=individual_events(b1,r)
    ind['recent_changes']=sorted(changes,key=lambda e:e['time'],reverse=True)[:200]
    h.update(p);h['stop_line_history']=old.get('stop_line_history',[])
    return p,h

def export(dist,chains):
    def read(n):return json.loads((dist/n).read_bytes())
    snap=read('latest.json')
    if snap['paper_trading'].get('phase')!='delivery_month':return
    p,h=compose(snap['paper_trading'],read('paper-history.json'),read('paper-history-legacy.json'),chains)
    snap['paper_trading']=p;atomic_json(dist/'paper-history.json',h);atomic_json(dist/'latest.json',snap)
    print('Lifetime presentation:',p['started_at'],p['phase_date'],len(p['daily_history']),p['history_count'],p['strategies'][0]['equity'])

if __name__=='__main__':
    args=argparse.ArgumentParser();args.add_argument('--dist',type=Path,default=Path('dist'));args.add_argument('--archive',type=Path)
    opt=args.parse_args();chains={}
    if opt.archive:
        latest=json.loads((opt.dist/'latest.json').read_bytes())
        chains,_=read_archive(opt.archive,latest['paper_trading']['updated_at'][:10])
    export(opt.dist,chains)
