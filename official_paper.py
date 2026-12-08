"""One public book of record. The strict MODEL book is the only executable month ledger."""
import argparse, json, os, shutil, subprocess
from datetime import datetime
from pathlib import Path
from month_data import ASSETS,CFG,HERE,TZ
from month_shadow import run
from paper_transition import audit
from allocation_clock import session_next,freeze_timely
from momentum_monitor import atomic_json


def read(p): return json.loads(p.read_bytes())
def sign(n):return (n>0)-(n<0)
def summary(b):
    # Invalid marks are null, not flat or zero PnL.
    eq=b['equity'] if b['valid'] else None
    peak=b['initial'];dd=0.
    for row in b['curve']:
        n=row['equity']
        if n is not None:
            peak=max(peak,n);dd=min(dd,n/peak-1)
    return dict(equity=eq,return_pct=(eq/b['initial']-1)*100 if eq is not None else None,
                initial_cash=b['initial'],max_drawdown_pct=100*dd)


def legs(b):
    carried=b.get('opening_inventory',{})
    held={r:x['qty'] for r,x in carried.items()};entry={r:[x['entry'],x['entry_time'],x['month']] for r,x in carried.items()};events=[]
    for t in b['fills']:
        r=t['root'];a=ASSETS[r];delta=t['change'];q=held.get(r,0);after=q+delta;px=t['fill']
        if q==0 or q*after<0:entry[r]=[px,t['date'],t['contract']]
        elif q*delta>0:
            if entry[r][2]!=t['contract']:raise ValueError('months mixed in one position')
            if entry[r][0] is not None:entry[r][0]=(abs(q)*entry[r][0]+abs(delta)*px)/abs(after)
        elif not after:entry.pop(r,None)
        held[r]=after
        events.append(dict(**t,asset=a['name'],asset_id=a['id'],symbol=a['symbol'],strategy_key='allocation_portfolio_v1',
            time=t['quote_time'],execution_date=t['date'],signal_date=t['signal'],from_lots=q,to_lots=after,
            price=px,fill_basis='contract_open',allocation_reason=t['action']+' '+t['contract']+'：'+t['reason'],
            costs_cny=t['fee']+t['slippage']))
    if {k:v for k,v in held.items() if v}!={k:p['qty'] for k,p in b['positions'].items()}:raise ValueError('fill/position mismatch')
    return events,entry


def project(report,boundary,old_history):
    phase=report['phase'];day,stamp=report['seals'][-1];pool=report['pool']
    books={k:v['books']['model'] for k,v in report['results']['strict'].items()}
    if set(books)!={'portfolio',*ASSETS} or any(b['initial']!=phase['capital'][k] for k,b in books.items()):
        raise ValueError('cash bridge/account coverage mismatch')
    old=boundary['paper_trading'];primary=books['portfolio'];events,entry=legs(primary)
    def row(r,b,basis):
        a=ASSETS[r];p=b['positions'].get(r,{});o=b['pending'].get(r);q=p.get('qty',0);mark=p.get('mark')
        ref=basis.get(r,[None,None,None]); mult=a['multiplier']
        if q and ref[2]!=p['month']:raise ValueError('entry contract mismatch')
        mtm=(mark-ref[0])*q*mult if q and b['valid'] and ref[0] is not None else None if q else 0
        value=abs(q)*mult*mark if q and b['valid'] else None if q else 0
        margin=None if value is None else value*a['sim_margin_rate']
        target=o['lots'] if o else None;frozen=None
        if o:
            frozen=dict(target_lots=target,signal_date=o['signal'],execution_date=o['due'],contract=o['month'],
                        reason=o['reason'],stop_exit=o['stop_exit'])
        return dict(asset_id=a['id'],asset=a['name'],short_name=a['short_name'],symbol=a['symbol'],contract=p.get('month'),
              signed_lots=q,side=sign(q),lots=abs(q),book_entry_price=ref[0],entry_price=ref[0],entry_time=ref[1],
              current_price=mark if b['valid'] else None,live_price=mark if b['valid'] else None,mark_price=mark if b['valid'] else None,
              unrealized_cny=mtm,holding_pnl_cny=mtm,notional_cny=value,margin_occupied_cny=margin,
              margin_usage_pct=100*margin/b['equity'] if margin is not None and b['valid'] and b['equity']>0 else None,
              contract_atr=report.get('held_month_atr',{}).get(p.get('month')),
              carry_unmapped=bool(p.get('unmapped')),provisional_mark=p.get('provisional_mark'),provisional_pnl=p.get('provisional_pnl'),
              valuation_basis=(b.get('opening_inventory',{}).get(r,{}) if p.get('unmapped') else {}).get('basis_field'),
              stop_price=p.get('stop'),stop_status=((p.get('month') or '承接旧仓·月份待核')+' · '+('待退出，未成交' if o and o['stop_exit'] else '收盘监控')) if q else '空仓',
              stop_exit_scheduled=bool(o and o['stop_exit']),frozen_plan=frozen,next_target_lots=target,
              next_signal_date=o['signal'] if o else None,next_action_reason=o['reason'] if o else '无新冻结计划',
              bar_time=day,live_source='承接旧账估值，不是已核分月报价' if p.get('unmapped') else '具体月份确认收盘，不是盘中成交')
    positions=[row(r,primary,entry) for r in pool];accounts=[]
    original_capital={'portfolio':old['initial_cash'],**{r:old['individual_forced']['initial_cash_per_asset'] for r in ASSETS}}
    for r in ASSETS:
        b=books[r];ev,ep=legs(b);p=row(r,b,ep);o=b['pending'].get(r);s=summary(b)
        daily=[];prior=b['initial'];held=b.get('opening_inventory',{}).get(r,{}).get('qty',0);events_by_day={}
        for leg in ev:events_by_day.setdefault(leg['date'],[]).append(leg)
        for c in b['curve']:
            for t in events_by_day.get(c['date'],[]):held=t['to_lots']
            eq=c['equity'];delta=eq-prior if eq is not None and prior is not None else None
            daily.append(dict(date=c['date'],equity=eq,lots=abs(held),side=sign(held),daily_pnl=delta,
                 daily_return_pct=100*delta/prior if delta is not None and prior else None,cumulative_pnl=eq-b['initial'] if eq is not None else None,
                 cumulative_return_pct=100*(eq/b['initial']-1) if eq is not None else None,event='分月收盘盯市'))
            prior=eq
        accounts.append(dict(**p,**s,confirmed_date=day,live_equity=s['equity'],live_return_pct=s['return_pct'],
               pending_side=sign(o['lots']) if o else None,pending_lots=abs(o['lots']) if o else None,
               pending_reason=o['reason'] if o else None,history=daily,trades=len(ev),total_costs=sum(t['costs_cny'] for t in ev),
               historical_pnl_cny=s['equity']-s['initial_cash'] if b['valid'] else None,
               stop_policy='具体月份收盘确认，下一可执行开盘退出',margin_note='按该品种模拟保证金率；账户金额为分月阶段确认收盘权益'))
    strat={**summary(primary),'key':'allocation_portfolio_v1','name':'择优组合 · 分月阶段','trades':len(events),
           'active_positions':len(primary['positions']),'long_positions':sum(p['side']>0 for p in positions),
           'short_positions':sum(p['side']<0 for p in positions)}
    for a in accounts:
        a['provisional_equity']=books[a['symbol'][:-1]]['curve'][-1].get('provisional_equity')
    strat['provisional_equity']=primary['curve'][-1].get('provisional_equity')
    history=[dict(date=p['date'],equity=p['equity']) for p in primary['curve']]
    paper=dict(phase='delivery_month',phase_date=phase['day'],mode=old['mode'],started_at=report['seals'][0][1],
          updated_at=stamp,scope=old['scope'],initial_cash=primary['initial'],strategies=[strat],positions=positions,
          daily_history=history,recent_changes=list(reversed(events))[:30],history_count=len(events),history_url='paper-history.json',
          individual_forced=dict(accounts=accounts,recent_changes=[],started_at=report['seals'][0][1],name='逐品种盘 · 分月阶段'),
          stop_events=primary['stops'],allocation_status={'as_of':day},allocation_method='原选向与仓控；分月真实开盘报价取证、收盘核算')
    old_events=old_history['position_changes']
    paper['history_count']+=len(old_events)
    archive={**paper,'original_capital':original_capital,'position_changes':list(reversed(events))+old_events,'rolls':primary['rolls'],'individual_books':{r:books[r] for r in ASSETS},
             'portfolio_book':primary,'transition':phase}
    return paper,archive


def publish(folder,dist):
    dest=folder/'official';src=dest/'boundary'
    shutil.copyfile(dest/'history.json',dist/'paper-history.json')
    shutil.copyfile(src/'paper-history.json',dist/'paper-history-legacy.json')
    snap=read(dist/'latest.json');snap['paper_trading']=read(dest/'public-paper.json')
    atomic_json(dist/'latest.json',snap)
    corr=dest/'inventory-correction.json'
    atomic_json(dist/'phase-audit.json',{**read(dest/'active.json'),'source_time':snap['paper_trading']['updated_at'],'status':'active',
                **({'inventory_correction':read(corr)} if corr.is_file() else {})})


def refresh(folder,dist,now):
    dest=folder/'official';src=dest/'boundary';active=(dest/'active.json').is_file()
    j=read(dist/'latest.json');h=read(dist/'paper-history.json');m=read(folder/'report.json')
    d=now.date().isoformat();due=session_next(d)
    if not active:
        if j['paper_trading'].get('phase')=='delivery_month':raise ValueError('authoritative phase is missing; refusing rollback')
        proof=audit(j,h,m,d)
        atomic_json(dist/'phase-audit.json',proof)
        if proof['status']!='eligible' or not due or not freeze_timely(d,due,now,list(ASSETS.values())):
            print('Legacy remains sole authority',d,proof['issues']);return
        dest.mkdir(exist_ok=True);src.mkdir(exist_ok=True)
        # These three immutable public records are the entire boundary. Never copy old positions into the new world.
        for name,from_path in [('latest.json',dist/'latest.json'),('paper-history.json',dist/'paper-history.json'),('month-shadow-data.json',folder/'report.json')]:
            shutil.copyfile(from_path,src/name)
        subprocess.run(['node',str(HERE/'tools'/'phase_backup.cjs'),str(HERE/'state'/'paper_portfolio.json'),
                        str(src/'private-legacy.bin'),proof['source_time']],check=True)
        start=d
    else:
        start=read(dest/'active.json')['day']
        if m['asof']!=d or (not due or not freeze_timely(d,due,now,list(ASSETS.values()))) or read(dest/'public-paper.json')['updated_at'][:10]==d:
            publish(folder,dist);return
    subprocess.run(['node',str(HERE/'tools'/'month_vault.cjs'),'unpack',str(folder)],check=True)
    if os.environ.get('MONTH_SHADOW_EVIDENCE')!=str((folder/'evidence').resolve()):raise ValueError('wrong evidence store')
    os.environ['PAPER_PHASE_STORE']=str((dest/'checkpoints').resolve())
    args=argparse.Namespace(archive=folder/'archive',asof=d,vintage=d,start=start,quotes=None,caps=None,fetch=False,
                            seal=True,phase_sources=src,require_complete=not active)
    from carry_handoff import close_marks
    args.carry_marks={d:close_marks(j,d)}
    result=run(args)
    if result['seals'][-1][0]!=d:raise ValueError('no timely real close; will not publish as current')
    paper,archive=project(result,read(src/'latest.json'),read(src/'paper-history.json'))
    if active:
        prior=read(dest/'history.json')
        for prev,new in [(prior['portfolio_book'],archive['portfolio_book'])]+[(v,archive['individual_books'][r]) for r,v in prior['individual_books'].items()]:
            if new['fills'][:len(prev['fills'])]!=prev['fills']:raise ValueError('old forward fills changed')
    atomic_json(dest/'public-paper.json',paper);atomic_json(dest/'history.json',archive)
    if not active:atomic_json(dest/'active.json',result['phase'])
    publish(folder,dist)
    print('Official funded month phase',start,day_label(paper),len(archive['position_changes']))

def day_label(paper):return paper['updated_at'][:10]
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--dist',type=Path,default=HERE/'dist')
    a=p.parse_args();refresh(a.folder.resolve(),a.dist,datetime.now(TZ))
