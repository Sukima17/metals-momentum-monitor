"""Two independent challengers beside the unmodified incumbent; no broker orders."""
import gzip,json,math
from datetime import date,datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from allocation_clock import session_next
import overview_reader as overview
import selective_start as launch

HOME=launch.HOME
FOUR=launch.FOUR
CAPITAL=launch.CAPITAL
EARLIEST='2026-12-14'
TZ=ZoneInfo('Asia/Shanghai')
TITLE={HOME:'操作总览适配择优盘',FOUR:'四法趋势共识择优盘'}
NOTE='仅前向模拟，未通过20%实盘回撤门槛。配置分不再除末项波动率；保留趋势强度、噪音、ATR仓控、收盘止损和次期开盘执行。'
def allowed(day,cfg):
    stamp=cfg.get('trio_forward_approved_at')
    if not stamp or day<EARLIEST:return False
    enabled=datetime.fromisoformat(stamp)
    if enabled.tzinfo is None:raise ValueError('发布生效时间必须有时区')
    return enabled<=datetime.fromisoformat(day+'T15:00:00+08:00')

def method_proof(view,day):
    side=view['side'];name=view['method'];key=view['key']
    if key=='risk_adjusted_trend' or (key is None and side is not None) or (key and (type(side)!=int or side not in (-1,0,1) or not name)):
        raise ValueError('适配读数不一致')
    return dict(model=HOME,day=day,side=side or 0,key=key,label=name or '无合格方法',basis='confirmed_main')

def four_proof(view,day):
    v=view['votes']
    if view['date']!=day or len(v)!=4 or any(type(k)!=int or k not in (-1,0,1) for k in v):raise ValueError('缺同日四法票')
    side=int(v.count(1)>=3)-int(v.count(-1)>=3)
    return dict(model=FOUR,day=day,side=side,components=v,label=f"四法：{v.count(1)}多/{v.count(-1)}空/{v.count(0)}中",basis='confirmed_main')

def enrich(assets,day,cfg,raw):
    """Use the exact reader used to render the home page, never its stale published file."""
    try:seed=json.loads(gzip.decompress((overview.ROOT/'state/overview-history-v1.json.gz').read_bytes()))['main']
    except (OSError,KeyError,ValueError):seed={}
    out=[]
    for a in assets:
        proofs={};out.append(dict(a,_forward_readings=proofs))
        if a['id'] not in cfg['paper_asset_ids']:continue
        try:
            if a['daily_date']!=day:raise ValueError('非同日')
            bars=overview.main_bars(seed[a['id']],a,raw)
            if bars[-1]['datetime']!=day:raise ValueError('研究数据日期错位')
        except (*overview.UNKNOWN,OSError):continue
        try:proofs[HOME]=method_proof(overview.describe(a,bars),day)
        except (*overview.UNKNOWN,OSError):pass
        try:proofs[FOUR]=four_proof(overview.consensus(bars,a['tick'],day),day)
        except (*overview.UNKNOWN,OSError):pass
    return out

def coverage(assets,ids,model,day):
    return [a['symbol'] for a in assets if a['id'] in ids and (a.get('_forward_readings',{}).get(model) or {}).get('day')!=day]

def turnover_legs(events,start,day):
    """Old pre-comparison events have a timestamp, not a verified execution day."""
    for e in events:
        executed=e.get('execution_date')
        if not executed:
            stamp=datetime.fromisoformat(e.get('time') or '')
            if stamp.tzinfo and stamp.astimezone(TZ).date().isoformat()<start:
                continue
            raise ValueError('比较期流水缺少执行日，不能略过')
        if date.fromisoformat(executed).isoformat()!=executed or executed>day:
            raise ValueError('执行日期不符')
        if executed==day:yield e

def summary(boundary,old,children,day,previous,cfg):
    def segment(start,finish):
        return dict(opening_equity=start,ending_equity=finish,pnl=finish-start,return_pct=(finish/start-1)*100)
    opening=boundary.get('initial_period',{})
    out=dict(mode='separate_initial_balance' if opening else 'forward_only',live_eligible=False,live_drawdown_limit_pct=20,
                boundary=boundary,book_day=day,legacy_lifetime=segment(old['initial_cash'],old['equity']),
                original=segment(boundary['equity'],old['equity']),
                **{k:segment(opening[k]['ending_equity'] if opening else CAPITAL,x['equity']) for k,x in children.items()})
    multipliers={a['symbol']:a['multiplier'] for a in cfg['assets']}
    for k,book in {'original':old,**children}.items():
        v=out[k]
        if day==boundary['day']:
            if previous or v['pnl']!=0:raise ValueError('同期首日仅设权益基准')
            v.update(peak_equity=book['equity'],max_drawdown_pct=0.,turnover_x=0.,first_breach=None,first_fill=None,turnover_notional_day=0.)
            continue
        if not previous or session_next(previous['book_day'])!=day:raise ValueError('同期指标缺上一收盘，不重置')
        pr=previous[k];peak=max(pr['peak_equity'],book['equity'])
        legs=list(turnover_legs(book['change_history'],boundary['day'],day))
        val=sum(abs(e['to_lots']-e['from_lots'])*e['price']*multipliers[e['symbol']] for e in legs)
        dd=max(0.,100*(1-book['equity']/peak))
        v.update(peak_equity=peak,max_drawdown_pct=max(pr['max_drawdown_pct'],dd),
                 first_breach=pr['first_breach'] or (day if book['equity']<=peak*.80 else None),
                 first_fill=pr['first_fill'] or (day if legs else None),turnover_notional_day=val,
                 turnover_x=pr['turnover_x']+val/pr['ending_equity'])
    return out

def projection(hist,cfg,registration=None):
    """Read-only public comparison. Never substitutes latest equity for a future common base."""
    d=hist['book_day'];cur=hist['daily_history'][-1]
    if cur['date']!=d:raise ValueError('主账户估值日不符')
    seg=hist.get('forward_segments');warning=hist.get('challengers_pending')
    models=['original',HOME,FOUR];rows={}
    for k in models:
        incumbent=k=='original';form=hist if incumbent else hist.get('selective_challengers',{}).get(k)
        rows[k]=dict(name='原规则择优盘' if incumbent else TITLE[k],principal=hist['initial_cash'] if incumbent else CAPITAL,
            current_equity=cur['equity'] if incumbent else form['equity'] if form else None if warning else CAPITAL,
            positions=[dict(symbol=a['symbol'],lots=a['signed_lots']) for a in form['positions'] if a['signed_lots']] if form else [],
            plans=[dict(symbol=a['symbol'],target=a['frozen_plan']['target_lots'],due=a['frozen_plan']['execution_date']) for a in (form or {}).get('positions',[]) if a.get('frozen_plan')],
            metrics=seg[k] if seg else None)
    extra={}
    if seg and seg['boundary'].get('initial_period'):
        extra['initial_period']=seg['boundary']['initial_period']
    if registration and d==launch.SIGNAL and not seg and not warning:
        extra['registration']={k:v for k,v in registration.items() if k!='books'}
        extra['registration']['balances']={k:{field:w[field] for field in ('positions','equity','change_history')}
                                           for k,w in registration['books'].items()}
        for k,w in registration['books'].items():
            rows[k].update(current_equity=w['equity'],as_of=launch.DAY,valuation='registered_open',
                           positions=[dict(symbol=s,lots=n) for s,n in w['positions'].items()])
        extra['initial_day']=launch.DAY
    return dict(version=1,approved_at=cfg['trio_forward_approved_at'],book_day=d,**extra,
        status='review' if warning else 'active' if seg else 'awaiting_common_close',
        warning=warning,common_start=seg['boundary']['day'] if seg else None,comparison_day=seg['book_day'] if seg else None,
        earliest_signal_day=launch.DAY if extra else EARLIEST,
        earliest_execution_day=seg['boundary']['first_execution'] if seg else session_next(launch.DAY if extra else EARLIEST),
        legacy_return_pct=100*(cur['equity']/hist['initial_cash']-1),limit_pct=20,accounts=rows)

def apply_child(m,model,before,assets,when,config,tmp,day,head,stamp,*,initial=None,posted_at=None):
    """Reuse the portfolio engine on an isolated wallet. Never pass it the 20 solo accounts."""
    from continuous_mark import authorize
    from allocation_clock import exact_bar
    prefix={HOME:'home',FOUR:'four'}[model]
    wallet=before
    if initial is not None:
        if (before is not None or day!=launch.DAY or head['state_sha']!=launch.PARENT or head['day']!=launch.SIGNAL
                or head.get('frozen_at') or not posted_at or initial!=launch.registration(initial['registered_at'],config)):
            raise ValueError('拒绝重复开户或非指定起始仓')
        wallet=launch.resolve(initial,model,assets)
    if before:
        for sym,o in before['pending_targets'].items():
            if o['execution_date']!=day or o['signal_date']!=head['day'] or o.get('plan_id')!=f"{prefix}:{sym}:{head['day']}:{day}" or o.get('requires_review') or type(o['target_lots'])!=int:raise ValueError('独立盘旧单日期错位 '+sym)
        authorize(head,before,{},day,config)
    private=tmp/(prefix+'-wallet.json');report=tmp/(prefix+'-report.json')
    if wallet:m.atomic_json(private,{'allocation_portfolio_v1':wallet})
    prev=m.PAPER_PATH,m.PAPER_REPORT_PATH
    try:
        m.PAPER_PATH,m.PAPER_REPORT_PATH=private,report
        m.update_allocation_paper_portfolio(assets,when,dict(config,_selective_model=model,_independent_selective_only=True,
            initial_paper_cash=CAPITAL),{})
    finally:m.PAPER_PATH,m.PAPER_REPORT_PATH=prev
    wr=json.loads(private.read_bytes());assert 'individual_forced_v1' not in wr
    b=wr['allocation_portfolio_v1'];h=json.loads(report.read_bytes())
    eq=before['equity'] if before else CAPITAL
    old=before or {'positions':{},'pending_targets':{},'last_prices':{},'change_history':[]}
    legs=[]
    for a in assets:
        if a['id'] not in config['paper_asset_ids']:continue
        s=a['symbol'];q=old['positions'].get(s,0);n=old['pending_targets'].get(s,{}).get('target_lots',q)
        op=exact_bar(a,day)['open']
        if initial and s in launch.LOTS[model]:
            n=launch.LOTS[model][s];op=launch.PRICES[s]
        dx=n-q
        if b['positions'].get(s,0)!=n:raise ValueError('共识盘成交与原冻结手数不符')
        eq+=(q*(op-old['last_prices'].get(s,op))+n*(a['price']-op))*a['multiplier']
        eq-=abs(dx)*a['multiplier']*(op*config['commission_per_side_bps']/10000+a['tick']*config['slippage_ticks_per_side'])
        if dx:legs.append((s,q,n,op))
    fills=[v for v in b['change_history'] if v['execution_date']==day]
    if initial:
        entries=initial['accounts'][model]
        if fills!=wallet['change_history']:raise ValueError('起始仓流水发生变化')
        if len(entries)!=len(fills) or any(not v.get('initial_balance') or not math.isclose(v['costs_cny'],entries[v['symbol']]['costs_cny']) for v in fills):
            raise ValueError('起始仓笔数或成本不符')
        b['initial_period']=dict(day=day,opening_equity=CAPITAL,ending_equity=b['equity'],pnl=b['equity']-CAPITAL,
            return_pct=(b['equity']/CAPITAL-1)*100,commission=sum(v['commission'] for v in fills),
            slippage=sum(v['slippage'] for v in fills),costs=sum(v['costs_cny'] for v in fills),
            registered_at=initial['registered_at'],posted_at=posted_at,entries=fills)
    if (not math.isclose(eq,b['equity'],abs_tol=.001,rel_tol=0) or
        sorted(legs)!=sorted((v['symbol'],v['from_lots'],v['to_lots'],v['price']) for v in fills)
        or b['change_history']!=(old['change_history']+fills)[-3000:]):raise ValueError('共识盘独立复核失败')
    for order in b['pending_targets'].values():
        if not stamp or order['signal_date']!=day or order['execution_date']!=session_next(day):raise ValueError('新目标不在窗口')
        order['recorded_at']=stamp
    for v in h['positions']:
        if v.get('frozen_plan'):v['frozen_plan']['recorded_at']=stamp
    b['name']=TITLE[model]
    return b,dict(name=TITLE[model],initial_cash=CAPITAL,book_day=day,equity=b['equity'],positions=h['positions'],
                  daily_history=h['daily_history'],position_changes=h['position_changes'],history_count=len(h['position_changes']),
                  stop_events=h['stop_events'],stop_line_history=h['stop_line_history'],
                  frozen_at=stamp if b['pending_targets'] else None,next_session=session_next(day))
