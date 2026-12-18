"""Date-aware orchestration. Writes only presentation/CI status, never a target or fill."""
import json
import hashlib
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from allocation_clock import HOLIDAYS, session_next

TZ = ZoneInfo('Asia/Shanghai')
CLOSE_SLOTS = {'6 7 * * 1-5','47 7 * * 1-5','23 10 * * 1-5','20 12 * * 1-5'}
OPENS = {'38 0 * * 1-5':'open-day','38 12 * * 1-5':'open-night'}
BASE = 'https://sukima17.github.io/metals-momentum-monitor/'

def trading(d):
    if d.year not in HOLIDAYS:
        raise ValueError('交易日历未维护：'+str(d.year))
    return d.weekday()<5 and d.strftime('%m-%d') not in HOLIDAYS[d.year]

def expected_close(now):
    d=now.date()
    if now.strftime('%H:%M')<'15:05': d-=timedelta(days=1)
    while not trading(d): d-=timedelta(days=1)
    return d.isoformat()

PAYLOADS=('latest.json','paper-history.json','overview-close.json','month-shadow-data.json')
def live_status():
    try:
        def fetch(name):
            req=Request(BASE+name+'?receipt='+str(time.time_ns()),headers={'Cache-Control':'no-cache'})
            with urlopen(req,timeout=12) as response:return response.read()
        doc=json.loads(fetch('refresh-status.json'))
        if not isinstance(doc,dict) or not isinstance(doc.get('sha256'),dict):return {}
        for name in PAYLOADS:
            if hashlib.sha256(fetch(name)).hexdigest()!=doc['sha256'].get(name):return {}
        return doc
    except (OSError,ValueError): return {}  # First release / inaccessible receipt: do not skip.

def outside_slot(now,schedule):
    if not schedule or schedule in OPENS:return False
    if not trading(now.date()) or not '15:05'<=now.strftime('%H:%M')<='20:55':return True
    if schedule in CLOSE_SLOTS:
        minute,hour,*_=schedule.split()
        return (now.hour,now.minute)<(int(hour)+8,int(minute))
    return False

def interest_due(now,proof):
    """Same-day verified prices suffice. OI never authorizes an account write."""
    from refresh_cadence import oi_slot
    slot=oi_slot(now)
    day=now.date().isoformat()
    return bool(slot and proof and proof.get('expected')==proof.get('market_day')==day
                and (proof.get('research',{}).get('source_gaps') or {}).get('品种总持仓')
                and (proof.get('oi_attempt_day')!=day or proof.get('oi_attempt_slot')!=slot))

def prioritize_interest(now,proof):
    # Do not delay a still-recoverable mark/freeze near the execution deadline.
    return interest_due(now,proof) and (proof.get('close_complete') or
            sealed_account_gap(proof,now.date().isoformat()) or now.strftime('%H:%M')>='20:55')

def sealed_account_gap(proof,day):
    # The main book seal is immutable. A rescan cannot repair missing child books.
    receipt=(proof or {}).get('account_receipt') or {}
    return bool(receipt and proof.get('expected')==proof.get('book_day')==proof.get('market_day')==day
                and proof.get('freeze_status')=='frozen'
                and receipt.get('accounts')==23 and receipt.get('marked')==21
                and proof.get('freeze_complete') is False)

def route(now, schedule='', task='auto', proof=None):
    from refresh_cadence import oi_day,oi_slot
    work=OPENS.get(schedule,task); day=now.date().isoformat()
    if work in ('open-day','open-night'):
        return dict(month=work,site='no',day=day,partial='no')
    expected=expected_close(now)
    if task=='oi-early':
        from tools.early_oi import can_overlay
        return dict(month='none',lane='oi',day=expected,partial='no',
                    site='yes' if can_overlay(now,proof) else 'no',reason='oi-early')
    if task=='check-close':
        from tools.close_batch import slot
        from tools.close_clock import ready
        if not slot(now):raise ValueError('仅在交易日 15:05 至 21:00 前核验收盘输入')
        complete=ready(read(Path(__file__).with_name('config.json')),now)
        return dict(month='none',site='no',day=expected,partial='no',
                    reason='verified-inputs' if complete else 'await-source')
    if outside_slot(now,schedule):
        return dict(month='none',site='no',day=expected,partial='no',reason='outside-slot')
    window=trading(now.date()) and '15:05'<=now.strftime('%H:%M')<'20:55'
    retry=schedule in CLOSE_SLOTS or os.environ.get('FROM_CLOCK')=='true'
    # A delayed retry after the deadline checks the last expected close, never backfills it.
    gaps=(proof or {}).get('research',{}).get('source_gaps') or {}
    daily_due=(bool(oi_day(now)) and (not proof or proof.get('expected')!=expected or
               ('品种总持仓' in gaps and proof.get('oi_attempt_slot')!=oi_slot(now))))
    allowed=interest_due(now,proof)
    if task=='oi-only' or (task=='auto' and prioritize_interest(now,proof)):
        return dict(month='none',site='yes' if allowed else 'no',lane='oi',day=expected,partial='no')
    if task=='auto' and sealed_account_gap(proof,day):
        print('::warning::原盘已封存，子账户仍待核；行情重扫不能补账。')
        return dict(month='none',site='no',day=expected,partial='no',reason='account-review')
    sealed=(isinstance(proof,dict) and proof.get('schema')==1 and proof.get('expected')==expected
            and proof.get('close_complete') is True and proof.get('freeze_complete') is not False
            and not (set(gaps)-{'品种总持仓'}) and not daily_due
            and not (window and expected>'2026-12-10' and proof.get('freeze_status')=='no_frozen_target'))
    # Push, schedule and dispatch share this gate. No receipt, previous day or
    # partial daily series cannot serve as confirmation of today's prices.
    if (task in ('auto','research-only') and day==expected and not sealed):
        from tools.close_clock import daily_verified,ready
        cfg=read(Path(__file__).with_name('config.json'))
        if (os.environ.get('CLOSE_BATCH_DIR') or not daily_verified(proof,now,len(cfg['assets']))) and not ready(cfg,now):
            print('正式日线尚未齐备，等待云端时钟下次核对；不扫描、不发布、不写账。')
            return dict(month='none',site='no',day=expected,partial='no',reason='await-source')
    return dict(month='close' if window and not sealed else 'none',
                site='no' if retry and sealed else 'yes',day=expected,
                partial='yes' if window and now.strftime('%H:%M')>='18:23' else 'no')

def read(path):return json.loads(path.read_bytes())

def issue_key(doc):
    """Compare independently hash-verified public batches, not their changing scan time."""
    if not isinstance(doc,dict) or doc.get('schema')!=1:return ''
    stable={k:doc.get(k) for k in ('expected','market_day','month_day','book_day','close_complete','missing','missing_book_days','opening_missing')}
    digests=doc.get('sha256') or {}
    for name in ('paper-history.json','month-shadow-data.json'):
        if len(digests.get(name,''))!=64:return ''
        stable[name]=digests[name]
    return hashlib.sha256(json.dumps(stable,sort_keys=True).encode()).hexdigest()

def quality_state(doc,previous,now):
    # Explicit one-time recovery only. Keep freeze_complete false and preserve the
    # gap in the public receipt. An ordinary refresh can never use this exemption.
    rec=doc.get('account_receipt') or {}
    if (doc.get('intent')=='restore-1216' and doc.get('expected')=='2026-12-16'
        and rec.get('next_session')=='2026-12-17' and rec.get('marked')==23
        and doc.get('freeze_complete') is False and doc.get('close_complete') is True
        and not any(doc.get(k) for k in ('missing','missing_book_days','opening_missing'))
        and doc.get('research',{}).get('research_complete') is True
        and not doc.get('research',{}).get('source_gaps',{}).get('品种总持仓')
        and {k:g['frozen'] for k,g in rec.get('groups',{}).items()}==
            {'original':13,'solo':20,'overview_method_v1':0,'overview_four_v1':0}):
        return 'known-gap'
    if (doc.get('oi_attempt_slot')=='retry' and doc.get('oi_attempt_day')==doc.get('expected')
        and (doc.get('research',{}).get('source_gaps') or {}).get('品种总持仓')):return 'incident'
    if doc.get('freeze_complete') is False:return 'incident'
    if doc.get('research',{}).get('research_complete') is False:return 'incident'
    if (doc.get('intent')=='research-only' and doc.get('research',{}).get('research_complete') is True
        and doc['missing'] and set(doc['missing'])<={'择优组合账本未核齐','21 个主连账户未全部处理当日'}):
        return 'research-only'
    if doc['close_complete'] and not doc.get('opening_missing'):
        return 'historical-gap' if doc.get('missing_book_days') else 'complete'
    # Today's failure, a new gap, and an unverified baseline must still alert.
    if (previous and doc.get('expected') and doc['expected']<now.date().isoformat()
            and doc.get('market_day')==doc['expected'] and issue_key(doc)==previous):
        return 'known-gap'
    return 'incident'

def announce(doc,state):
    reasons=list(doc.get('missing') or [])
    if doc.get('oi_attempt_slot')=='retry' and (roots:=(doc.get('research',{}).get('source_gaps') or {}).get('品种总持仓')):
        reasons.append('晚间补缺后总持仓仍缺：'+','.join(roots))
    if doc.get('freeze_complete') is False:reasons.append('下一交易日的组合或逐品种目标尚未全部冻结')
    if doc.get('missing_book_days'):reasons+=['缺账交易日 '+','.join(doc['missing_book_days'])]
    for slot,roots in (doc.get('opening_missing') or {}).items():reasons+=[slot+'缺开盘凭据 '+','.join(roots)]
    note={'complete':'行情、分月及账户已核齐','historical-gap':'本期核齐，历史缺口保留',
          'known-gap':'网站已发布；上次已报告的历史缺口仍在，不代表成交或补账',
          'research-only':'研究收盘已核齐；只读发布，正式账户仍停留在原确认日',
          'incident':'本次数据未核齐，请检查数据质量任务'}[state]
    print(('::notice::' if state=='complete' else '::warning::')+note+'：'+'；'.join(reasons))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print('**'+note+'**', '；'.join(reasons),sep='\n\n',file=f)

def opening_coverage(month,day,assets):
    """Availability of dated opening evidence, not a claim that size/spread allowed a fill."""
    from move_watch import expected_ends
    date=datetime.fromisoformat(day).date()
    prev=date-timedelta(days=1)
    while not trading(prev):prev-=timedelta(days=1)
    missing={}
    for name,anchor in [('夜盘',prev.strftime('%Y%m%d')+'2100'),('日盘',date.strftime('%Y%m%d')+'0900')]:
        stamp=(prev if name=='夜盘' else date).isoformat()+('T21:00' if name=='夜盘' else 'T09:00')
        absent=[]
        for a in assets:
            r=a['symbol'][:-1]
            if name=='夜盘' and (prev.isoformat()+' 21:05:00') not in expected_ends(prev.isoformat(),day,r):continue
            f=month/'evidence/opening'/day/(r+'-'+anchor+'.json')
            if not f.is_file() or not any(q.get('event')=='session_open' and q.get('trade_date')==day and
                str(q.get('timestamp','')).startswith(stamp) for q in read(f).get('quotes',[])):absent.append(r)
        if absent:missing[name]=absent
    return missing

def account_receipt(paper,day,pool,ids,history=None):
    """Count independently verifiable marks and next-session instructions, including zero lots."""
    from allocation_clock import freeze_timely
    from math import isfinite
    groups={'original':pool,'solo':ids}
    if day>='2026-12-15':
        groups.update(overview_method_v1=pool,overview_four_v1=pool)
    due=session_next(day);stamp=paper.get('frozen_at')
    try:
        at=datetime.fromisoformat(stamp)
        timely=bool(at.tzinfo and due and freeze_timely(day,due,at,[{'exchange':'SHFE'}]))
    except (TypeError,ValueError):timely=False
    def wallet(obj,k):
        return obj if k in ('original','solo') else (obj.get('selective_challengers') or {}).get(k) or {}
    def index(b,k,keys):
        rows=(b.get('individual_forced',{}).get('accounts') if k=='solo' else b.get('positions')) or []
        if len(rows)!=len(keys) or {v.get('asset_id') for v in rows}!=keys:return {}
        return {v['asset_id']:v for v in rows}
    def money(x):return type(x) in (float,int) and isfinite(x)
    reports={}
    for k,keys in groups.items():
        b=wallet(paper,k);ref=wallet(history if history is not None else paper,k)
        items=index(b,k,keys);archive=index(ref,k,keys)
        aligned=paper.get('book_day')==b.get('book_day')==ref.get('book_day')==day
        frozen=aligned and timely and paper.get('freeze_status')=='frozen' and b.get('frozen_at')==ref.get('frozen_at')==stamp and b.get('next_session')==ref.get('next_session')==due
        marked=[];plans=[]
        for i in sorted(keys):
            row=items.get(i);other=archive.get(i)
            if not aligned or not row or not other:continue
            if row.get('signed_lots')==other.get('signed_lots') and type(row.get('signed_lots')) is int:
                if k!='solo' or (row.get('confirmed_date')==other.get('confirmed_date')==day and
                    money(row.get('equity')) and row['equity']==other.get('equity')):marked.append(i)
            plan=row.get('frozen_plan') or {}
            if (frozen and plan==other.get('frozen_plan') and type(plan.get('target_lots')) is int and
                plan.get('signal_date')==day and plan.get('execution_date')==due and plan.get('recorded_at')==stamp):plans.append(i)
        if k!='solo':
            last=(b.get('daily_history') or [{}])[-1];other=(ref.get('daily_history') or [{}])[-1]
            marked=[k] if (len(marked)==len(keys) and last.get('date')==other.get('date')==day and
                money(last.get('equity')) and last['equity']==other.get('equity') and
                (k=='original' or b.get('equity')==ref.get('equity')==last['equity'])) else []
        reports[k]=dict(marked=len(marked),accounts=len(keys) if k=='solo' else 1,
                        missing_marks=sorted((keys if k=='solo' else {k})-set(marked)),
                        frozen=len(plans),targets=len(keys),missing=sorted(keys-set(plans)))
    return dict(day=day,next_session=due,groups=reports,
                **{field:sum(v[field] for v in reports.values()) for field in ('marked','accounts','frozen','targets')})

def frozen_coverage(paper,day,pool,ids):
    if paper.get('phase')!='continuous_main' or day<='2026-12-10':return None
    result=account_receipt(paper,day,pool,ids)
    return result['frozen']==result['targets']

def status(site,month,expected,run):
    market=read(site/'latest.json'); obs=read(site/'overview-close.json')
    h=read(site/'paper-history.json'); p=market['paper_trading']; report=read(month/'report.json')
    config=read(Path(__file__).parent/'config.json')
    ids={a['id'] for a in config['assets']}; pool=set(config['paper_asset_ids'])
    assets={a['id']:a for a in market['assets']}; rows=obs['rows']
    official=p['updated_at'][:10]; missing=[]; days=[a.get('daily_date') for a in assets.values()]
    market_day=max((d for d in days if d),default=None)
    if set(assets)!=ids or any(assets[i].get('status')=='missing' or assets[i].get('daily_date')!=expected for i in ids if i in assets):
        missing.append('品种确认收盘未齐')
    continuous=p.get('phase')=='continuous_main'
    if continuous:
        if not p.get('month_archive_date') or report.get('asof')!=p['month_archive_date']:missing.append('封存的分月账日期不符')
    elif (report.get('asof')!=expected or not any(s[0]==expected for s in report.get('seals',[]))
        or set(report.get('evidence',{})).isdisjoint({expected})):missing.append('当日分月行情未封存')
    else:
        chains=report['evidence'][expected]
        absent=[a['symbol'][:-1] for a in config['assets'] if not (
            (record:=chains.get(a['symbol'][:-1],{})).get('sha256') and
            str(record.get('observed_at','')).startswith(expected+'T'))]
        if absent:missing.append('当日分月行情凭据不全：'+','.join(absent))
    if h.get('updated_at')!=p.get('updated_at') or official!=expected:missing.append('择优组合账本未核齐')
    b=h.get('portfolio_book',{}); solo=h.get('individual_books',{})
    if continuous:
        ac=h.get('individual_forced',{}).get('accounts',[])
        if (h.get('phase')!=p['phase'] or h.get('book_day')!=expected or p.get('book_day')!=expected or
             (h.get('daily_history') or [{}])[-1].get('date')!=expected or len(ac)!=len(ids) or
             {v['asset_id'] for v in ac}!=ids or any(v.get('confirmed_date')!=expected for v in ac)):
            missing.append('原盘或逐品种账户未处理当日' if expected>='2026-12-15' else '21 个主连账户未全部处理当日')
    elif b.get('last_day')!=expected or set(solo)!={a['symbol'][:-1] for a in config['assets']} or any(v.get('last_day')!=expected for v in solo.values()):
        missing.append('21 个账户未全部处理当日')
    if (obs.get('snapshot')!=market.get('generated_at') or set(rows)!=ids or any(
        r.get('date')!=expected or not r.get('action') or len((r.get('main') or {}).get('votes',[]))!=4 or
        (i in pool and (not continuous or expected!=p.get('phase_date')) and ((r.get('official') or (continuous and r.get('rule_replay')) or {}).get('date')!=expected or (not continuous and len((r.get('month') or {}).get('votes',[]))!=4)))
        for i,r in rows.items())):missing.append('当日总览研究或正式方向未齐')
    # Historical omissions remain visible even after the latest close catches up.
    start=p.get('phase_date'); gaps=[]
    if start:
        d=datetime.fromisoformat(start).date()
        archived={x['date'] for x in (h.get('daily_history',[]) if continuous else b.get('curve',[]))}
        while d.isoformat()<=expected:
            if trading(d) and d.isoformat() not in archived:gaps.append(d.isoformat())
            d+=timedelta(days=1)
    pending=[x for x in p.get('positions',[]) if x.get('frozen_plan')]
    slots=opening_coverage(month,expected,config['assets']) if not continuous and start and expected>start else {}
    receipt=account_receipt(p,expected,pool,ids,h) if continuous and expected>'2026-12-10' else None
    if receipt and receipt['marked']!=receipt['accounts']:
        missing.append(f"盯市核对未齐：{receipt['marked']}/{receipt['accounts']}")
    return dict(schema=1,run=run,snapshot=market['generated_at'],expected=expected,
                sha256={f:hashlib.sha256((site/f).read_bytes()).hexdigest() for f in PAYLOADS},
                market_day=market_day,month_day=report.get('asof'),book_day=official,missing=missing,
                close_complete=not missing,missing_book_days=gaps,account_receipt=receipt,
                freeze_complete=receipt['frozen']==receipt['targets'] if receipt else None,
                opening_missing=slots,ledger_mode=p.get('phase'),month_archived=continuous,
                missing_prior_target_date=p.get('missing_prior_target_date'),freeze_status=p.get('freeze_status'),
                pending=len(pending),changes=sum(x['signed_lots']!=x['frozen_plan']['target_lots'] for x in pending),
                unmapped=sum(bool(x.get('carry_unmapped')) for x in p['positions']))

def main():
    mode=sys.argv[1];now=datetime.now(TZ)
    if mode=='route':
        sch=os.environ.get('SCHEDULE','');task=os.environ.get('TASK') or 'auto'
        if sch in OPENS and os.environ.get('OPEN_OWNER')=='host':
            # Activated only after the independent real-time clock has been commissioned.
            # The close receipt still audits the archived opening for each instrument.
            with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
                print('month=none\nsite=no\npartial=no\nday='+now.date().isoformat(),file=f)
            print('开盘取证已交给独立采集器；云端收盘仍核验凭据');return
        proof=live_status() if not outside_slot(now,sch) and sch not in OPENS and task in ('auto','oi-only','oi-early','research-only') else {}
        result=route(now,sch,task,proof);print(result)
        from refresh_cadence import oi_day,oi_slot
        result['oi_day']=oi_day(now) if result['site']=='yes' and task!='ledger-preview' else ''
        result['oi_slot']=oi_slot(now) if result['oi_day'] else ''
        if task=='oi-early' and result['site']=='yes':
            from tools.early_oi import slot
            result.update(oi_day=result['day'],oi_slot='early-'+slot(now))
        result['previous_issue']=issue_key(proof)
        if result['site']=='no' and result['month']=='none' and proof.get('opening_missing') and not result.get('reason'):
            state=quality_state(proof,result['previous_issue'],now)
            announce(proof,state)
            if state=='incident':raise SystemExit('::error::本交易日开盘证据有缺口，不重复发布')
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
            for k,v in result.items():print(f'{k}={v}',file=f)
    elif mode=='receipt':
        site=Path(sys.argv[2]); expected=sys.argv[4]
        doc=status(site,Path(sys.argv[3]),expected,os.environ['GITHUB_RUN_ID'])
        from site_health import audit
        doc['research']=audit(site,expected)
        from tools.decision_receipt import coverage
        doc['decision_pages']=coverage(read(site/'latest.json'),read(site/'paper-history.json'),read(site/'overview-close.json'),expected,read(Path(__file__).with_name('config.json')))
        for k,name in [('overview_missing','操作总览'),('opportunity_missing','交易机会')]:
            bad=doc['decision_pages'][k]
            if bad:
                doc['missing'].append(name+'缺同日凭据：'+','.join(bad))
                doc['close_complete']=False
        doc['oi_attempt_day']=os.environ.get('OI_CHECKPOINT_DAY','')
        doc['oi_attempt_slot']=os.environ.get('OI_CHECKPOINT_SLOT','') if doc['oi_attempt_day'] else ''
        doc['intent']=os.environ.get('REFRESH_INTENT') or 'auto'
        if not doc['research']['research_complete']:
            doc['missing'].append('研究页面缺确认收盘数据')
            doc['close_complete']=False
        (site/'refresh-status.json').write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False),encoding='utf8')
        print(doc)
    elif mode=='verify-live':
        for attempt in range(10):
            doc=live_status()
            if doc.get('schema')==1 and doc.get('run')==os.environ['GITHUB_RUN_ID'] and (
                    not os.environ.get('EXPECTED_DAY') or doc.get('expected')==os.environ['EXPECTED_DAY']):break
            if attempt<9:time.sleep(6)
        else:raise SystemExit('::error::公网未发布本次刷新回执')
        state=quality_state(doc,os.environ.get('PREVIOUS_ISSUE',''),now)
        announce(doc,state)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:print('quality='+state,file=f)
    elif mode=='watch':
        # Intended for a DIFFERENT clock. A dropped GitHub event cannot alarm on itself.
        doc=live_status(); day=expected_close(now)
        if not doc or doc.get('expected')!=day or not doc.get('close_complete') or doc.get('freeze_complete') is False or doc.get('opening_missing'):
            raise SystemExit(f'ALERT: 应有 {day} 收盘回执；现有 {doc.get("book_day")}；'+str(doc.get('missing'))+'；开盘缺口 '+str(doc.get('opening_missing')))
        print('已核齐',day)
    else:raise SystemExit('invalid action')
if __name__=='__main__':main()
