"""Read-only cutover audit. Never assigns a delivery month to an old position."""
import argparse, hashlib, json, math
from datetime import datetime
from pathlib import Path
from month_data import ASSETS, CFG, TZ
from allocation_clock import freeze_timely, session_next


def same(a,b):
    return all(isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x) for x in (a,b)) and abs(a-b)<.01


def audit(snap,archive,monthly,day):
    b=snap['paper_trading']; stamp=b['updated_at']
    issues=[]; capital={}; sides={}
    def require(ok,why):
        if not ok: issues.append(why)
    def idx(rows,k):
        out={x[k]:x for x in rows}
        require(len(out)==len(rows),'存在重复账户或合约代码')
        return out
    ts=datetime.fromisoformat(stamp)
    require(ts.tzinfo and ts.astimezone(TZ).date().isoformat()==day and
            session_next(day) and freeze_timely(day,session_next(day),ts,list(ASSETS.values())),'快照不是该日可封存时段')
    require(archive.get('updated_at')==stamp and snap.get('generated_at')==stamp,'行情、展示账本与历史总账版本不一致')
    for k in ('started_at','daily_history','positions','strategies','allocation_status'):
        require(b.get(k)==archive.get(k),'总账与页面不一致：'+k)
    hist=b['daily_history'][-1] if b.get('daily_history') else {}
    main=(b.get('strategies') or [{}])[0]
    history=archive.get('position_changes')
    require(isinstance(history,list) and b.get('history_count')==len(history) and main.get('trades',-1)>=len(history),
            '组合成交历史不完整或版本不一致')
    require(hist.get('date')==day and same(main.get('equity'),hist.get('equity')) and (hist.get('equity') or 0)>0,'组合缺同日可核验权益')
    capital['portfolio']=main.get('equity')
    by=idx(snap['assets'],'symbol')
    pos=idx(b['positions'],'symbol')
    pool={a['symbol'] for a in ASSETS.values() if a['id'] in CFG['paper_asset_ids']}
    require(set(pos)==pool,'组合候选池持仓行不全')
    for s,p in pos.items():
        a=by.get(s,{})
        require(isinstance(p.get('signed_lots'),int),'组合手数待核：'+s)
        if p.get('signed_lots'):
            require(a.get('daily_date')==day and (p.get('bar_time') or '')[:19]==day+' 15:00:00'
                    and same(p.get('current_price'),a.get('daily_close')),'组合持仓收盘估值未核齐：'+s)
        require(not p.get('stop_exit_scheduled'),'组合止损退出尚未完成：'+s)
    pending=b.get('allocation_status',{}).get('pending_by_symbol',{})
    require(isinstance(b.get('allocation_status',{}).get('pending_by_symbol'),dict),'旧账未提供完整的待执行清单')
    pending=pending if isinstance(pending,dict) else {}
    for s in set(pending)|set(pos):
        for o in (pending.get(s),(pos.get(s) or {}).get('frozen_plan')):
            if o:
                require((o.get('execution_date') or '')>day and not o.get('requires_review') and not o.get('stop_exit'),
                        '旧计划到期或退出待核：'+s)
    singles=idx(b['individual_forced']['accounts'],'symbol')
    ah=idx(archive.get('individual_forced',{}).get('accounts',[]),'symbol')
    require(set(singles)==set(ah)=={a['symbol'] for a in ASSETS.values()},'逐品种账户登记不全')
    for r,a in ASSETS.items():
        s=a['symbol']; i=singles.get(s,{})
        h=(i.get('history') or [{}])[-1]; archived=(ah.get(s,{}).get('history') or [{}])[-1]
        settled=h.get('completion')=='confirmed' or (h.get('completion')=='confirmed_open_exit' and
                h.get('event')=='hard_stop_exit' and i.get('signed_lots')==0 and h.get('lots')==0)
        require(i.get('confirmed_date')==day and h.get('date')==day and settled
                and same(i.get('equity'),h.get('equity')) and (i.get('equity') or 0)>0 and h==archived
                and h.get('side') in (-1,0,1) and isinstance(h.get('lots'),int) and h['side']*h['lots']==i.get('signed_lots'),
                '独立盘未核齐：'+s+'（最近确认 '+str(i.get('confirmed_date') or '无')+'）')
        require(not i.get('stop_breached') and not h.get('stop_signal'),'独立盘止损退出待核：'+s)
        capital[r]=i.get('equity');sides[r]=i.get('side')
    seals=monthly.get('seals') or []
    require(monthly.get('asof')==day and seals and seals[-1][0]==day,'缺同交易日分月封存')
    cov=monthly.get('coverage',{}).get('strict',{}).get('model',{})
    require(cov.get('required')==cov.get('ready')==len(pool) and not cov.get('missing'),'分月组合收盘输入未齐')
    require(all(monthly.get('issues',{}).get(r)=='已确认' for r in ASSETS),'分月逐品种收盘输入未齐')
    # Future ordinary orders remain in the archived old phase; they are never copied as fills.
    return dict(status='blocked' if issues else 'eligible',day=day,source_time=stamp,issues=list(dict.fromkeys(issues)),
                capital=capital,previous_side=sides,archived_future_orders=[s for s,v in pending.items() if (v.get('execution_date') or '')>day],
                old_fill_count=len(archive.get('position_changes',[])),transition_pnl=0,transition_fee=0)


def verified(directory,day):
    docs=[];hashes={}
    for name in ('latest.json','paper-history.json','month-shadow-data.json'):
        raw=(directory/name).read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        docs.append(json.loads(raw))
    return {**audit(*docs,day),'sha256':hashes}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('day')
    args=p.parse_args();print(json.dumps(verified(args.directory,args.day),ensure_ascii=False,indent=2))
