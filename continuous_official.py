"""The sole funded writer after the continuous-price restoration. Delivery-month state is read-only."""
import argparse, gzip, hashlib, json, math, shutil, subprocess, tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import momentum_monitor as m
from allocation_clock import exact_bar, freeze_timely, session_next
from close_packet import for_freeze
from tools.verify_recovery_release import verify as verify_recovery
from continuous_mark import approved, authorize, mark_snapshot, verify_approved

ROOT=Path(__file__).resolve().parent
TZ=ZoneInfo('Asia/Shanghai')
BASE='2026-12-08'; SEED='2026-12-09'; GAP='2026-12-10'
MODE='continuous_main'
def check(ok,why):
    if not ok:raise ValueError(why)
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def same(a,b):return isinstance(a,(float,int)) and abs(a-float(b))<0.01
def enc(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def fingerprint(o):return hashlib.sha256(enc(o)).hexdigest()
def mark_prices(assets):
    return fingerprint(sorted((a['symbol'],a['daily_date'],float(a['daily_open']),float(a['price']),float(a['daily_settle'])) for a in assets))
def vault(mode,src,dst,stamp):
    subprocess.run(['node',str(ROOT/'tools/continuous_vault.cjs'),mode,str(src),str(dst),stamp],check=True)
def unique_file(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(enc(obj))

def schema(state,cfg):
    port=state['allocation_portfolio_v1'];accounts=state['individual_forced_v1']['accounts']
    check(set(accounts)=={a['symbol'] for a in cfg['assets']} and port['initial_cash']==10_000_000,'拒绝部分或新建账户')
    return port,accounts
def check_orders(state,cfg,prev,day):
    port,accounts=schema(state,cfg)
    check(session_next(prev)==day,'交易日不连续，停止写入')
    for s,o in port['pending_targets'].items():
        check(o['signal_date']==prev and o.get('execution_date')==day and not o.get('requires_review') and
              o.get('indicator_date')==prev and type(o['target_lots']) is int,'非当期冻结单：'+s)
    for s,a in accounts.items():
        check(a['last_confirmed_date']==prev,'独立账户日期错位：'+s)
        if a.get('pending_lots') is not None:
            check(a.get('pending_signal_date')==prev and type(a['pending_lots']) is int,'独立账户目标时点待核：'+s)
        if a.get('stop_exit_pending'):check(a['stop_exit_pending']['trigger_date']==prev,'止损时点待核')
    if day==GAP:
        check(not port['pending_targets'] and all(a.get('pending_lots') is None and not a.get('stop_exit_pending') for a in accounts.values()),'12/10 没有事前主连目标，禁止补调仓')

def validate_bars(snap,day,cfg,needs_packet=True):
    by={a['symbol']:a for a in snap['assets']}
    if len(snap['assets'])!=len(cfg['assets']) or set(by)!={a['symbol'] for a in cfg['assets']}:return False
    for a in by.values():
        if (a.get('status')=='missing' or a.get('daily_date')!=day or a.get('bar_time')!=day+' 15:00:00'
                or not exact_bar(a,day) or not all(isinstance(a.get(k),(int,float)) and math.isfinite(a[k]) and a[k]>0 for k in ('price','daily_settle','daily_open'))):return False
        if needs_packet and a['id'] in cfg['paper_asset_ids'] and not for_freeze(a,day):return False
    return True

def assert_post(before,after,snap,day,cfg,no_next):
    p0,i0=schema(before,cfg);p1,i1=schema(after,cfg)
    assets={a['symbol']:a for a in snap['assets']};fee=cfg['commission_per_side_bps']/10000;slip=cfg['slippage_ticks_per_side']
    eq=p0['equity']; pending=p0['pending_targets']; executed=[]
    for s in [a['symbol'] for a in cfg['assets'] if a['id'] in cfg['paper_asset_ids']]:
        a=assets[s];old=p0['positions'].get(s,0);new=pending.get(s,{}).get('target_lots',old);d=new-old
        check(p1['positions'].get(s,0)==new,'持仓不等于原仓加已冻结调仓：'+s)
        previous=p0['last_prices'].get(s);check(previous is not None or not old,'缺前次计价')
        eq+=((a['daily_open']-(previous or a['daily_open']))*old+(a['price']-a['daily_open'])*new)*a['multiplier']
        eq-=abs(d)*a['multiplier']*(a['daily_open']*fee+a['tick']*slip)
        if d:executed.append((s,old,new,a['daily_open']))
    h0=p0['change_history'];h1=p1['change_history']
    newlegs=[x for x in h1 if x.get('execution_date')==day]
    check(len(newlegs)==len(executed) and len({x['plan_id'] for x in newlegs})==len(newlegs) and
          sorted((x['symbol'],x['from_lots'],x['to_lots'],x['price']) for x in newlegs)==sorted(executed),'调仓未按原冻结目标执行')
    check(h1==((h0+newlegs)[-3000:]) and p1['trades']==p0['trades']+len(newlegs),'既有组合成交发生更改')
    check(same(eq,p1['equity']),'组合盯市、手续费或滑点不平')
    for s,prev in i0.items():
        a=assets[s];b=i1[s];old=prev['signed_lots'];n=prev.get('pending_lots');new=old if n is None else n
        if prev.get('stop_exit_pending'):new=0
        delta=new-old;op=a['daily_open'];mtr=a['multiplier']
        end=prev['equity']+(old*(op-prev['last_mark'])+new*(a['daily_settle']-op))*mtr-abs(delta)*mtr*(op*fee+a['tick']*slip)
        check(b['last_confirmed_date']==day and b['signed_lots']==new and same(b['equity'],end),'独立账盯市或冻结目标不符：'+s)
        added=[v for v in b['change_history'] if v.get('date')==day]
        check(len(added)==bool(delta) and (not added or (added[0]['from_lots'],added[0]['to_lots'],added[0]['price'])==(old,new,op))
              and b['change_history']==(prev['change_history']+added)[-1000:],'独立账历史或成交不符：'+s)
    if no_next:check(not p1['pending_targets'] and all(a.get('pending_lots') is None for a in i1.values()),'禁止事后补发冻结单')
    return newlegs

import dual_forward as dual
import selective_start as launch
def write_close(folder,src,stamp,prev,day,snap,cfg,audit,no_next,site,*,parent=None,prior_public=None,mark_head=None,forward_raw=None,mark_fallback=None,initial=None):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);state=tmp/'state.json';public=tmp/'public.json';vault('open',src,state,stamp)
        before=read(state);check_orders(before,cfg,prev,day)
        if day>=GAP:
            check(parent and parent['day']==prev and parent['state_sha']==sha(src),'错误的前一日状态')
            authorize(parent,*schema(before,cfg),day,cfg)
        saved=m.PAPER_PATH,m.PAPER_REPORT_PATH
        try:
            m.PAPER_PATH,m.PAPER_REPORT_PATH=state,public
            paper=m.update_allocation_paper_portfolio(snap['assets'],datetime.fromisoformat(snap['generated_at']),
                dict(cfg,_continuous_official=True,_no_new_targets=no_next),{})
        finally:m.PAPER_PATH,m.PAPER_REPORT_PATH=saved
        after=read(state);hist=read(public)
        legs=assert_post(before,after,snap,day,cfg,no_next)
        port,accounts=schema(after,cfg)
        frozen_at=None
        if not no_next:
            clock=datetime.now(TZ)
            check(mark_head and mark_head['day']==day and freeze_timely(day,session_next(day),clock,snap['assets']),'没有同日盯市或已过冻结截止时间')
            frozen_at=clock.isoformat(timespec='seconds')
            for order in port['pending_targets'].values():order['recorded_at']=frozen_at
            for raw in accounts.values():
                raw['pending_recorded_at']=frozen_at
                if raw.get('stop_exit_pending'):raw['stop_exit_pending']['frozen_at']=frozen_at
            for obj in (paper,hist):
                for row in obj['positions']:
                    if row.get('frozen_plan'):row['frozen_plan']['recorded_at']=frozen_at
            m.atomic_json(state,after)
        if day==SEED:
            check(same(port['equity'],audit['totals']['end_equity']) and len(legs)==6 and len(hist['position_changes'])==audit['historical_changes']+6,'未复现已批准的组合回放')
            baseline=read(src.parent/'paper-history.json')
            check([x for x in hist['position_changes'] if x.get('execution_date')!=SEED]==baseline['position_changes'],'恢复前已公布的逐笔成交不一致')
            check(hist['daily_history'][:-1]==baseline['daily_history'],'恢复前已公布的每日权益曲线不一致')
            for x in audit['individual']:check(same(accounts[x['symbol']]['equity'],x['end_equity']) and accounts[x['symbol']]['signed_lots']==x['target'],'独立盘与批准回放不符')
        ds=snap['generated_at'];due=session_next(day)
        for a in paper['individual_forced']['accounts']:
            s=a['symbol'];raw=accounts[s];n=raw.get('pending_lots')
            a.update(book_entry_price=a.get('entry_price'),frozen_plan=None if n is None else
                     dict(target_lots=n,signal_date=day,execution_date=due,reason=raw.get('pending_reason'),recorded_at=frozen_at))
            if n is None:a['pending_lots']=a['pending_side']=None
        meta=dict(phase=MODE,phase_date=SEED,accounting_basis='主连模拟 · 收盘确认 / 下一交易日主连开盘；不是可交易分月成交',
                  month_archive_date=BASE,missing_prior_target_date=GAP,book_day=day)
        paper.update(meta);hist.update(meta);hist['individual_forced']=paper['individual_forced']
        hist['history_count']=paper['history_count'];hist['history_url']='paper-history.json'
        booked=mark_head['recorded_at'] if mark_head else datetime.now(TZ).isoformat(timespec='seconds')
        if day>=GAP:
            for obj in (hist,paper):
                obj.update(mark_day=day,mark_recorded_at=booked,freeze_status='frozen' if frozen_at else 'no_frozen_target',frozen_at=frozen_at,next_session=due)
                if no_next:
                    for row in obj['positions']:
                        row.update(trial_target_lots=None,trial_margin_pct=None,trial_reason='仅作盯市，未在本步计算下期目标')
            if day==GAP:
                check(no_next and prior_public and sha(prior_public)==approved()['base_history_sha'],'非批准的12/9原账或试图补冻')
                verify_approved(read(prior_public),hist,paper)
        # The screenshot's historical portfolio was not a new account: preserve its lifetime NAV and original start.
        check(paper['started_at']==port['started_at'] and len(hist['daily_history'])>1 and hist['daily_history'][-1]['date']==day,'历史权益链缺失')
        if not no_next:
            check(due and set(port['pending_targets'])=={a['symbol'] for a in cfg['assets'] if a['id'] in cfg['paper_asset_ids']}
                  and all(a.get('pending_signal_date')==day for a in accounts.values()),'非全池冻结，保留上次账本等待重试')
        # A retried or slow scan cannot issue backdated plans after the opening deadline.
        if not no_next:check(freeze_timely(day,due,datetime.now(TZ),snap['assets']),'计算过程中越过冻结截止时间')
        family=before.get('selective_challengers_v1')
        if initial and (family or day!=launch.DAY or not dual.allowed(day,cfg)):
            raise ValueError('起始登记不可覆盖已有模拟账户')
        if initial or family or (frozen_at and dual.allowed(day,cfg)):
            # Children cannot change the incumbent's input, wallet, freeze or 20 individual books.
            try:
                if family and family['day']!=prev:raise ValueError('新盘账期不连续；保留上次核实状态，不重置')
                aa=dual.enrich(snap['assets'],day,cfg,forward_raw) if frozen_at else snap['assets']
                if not family and not no_next and any(dual.coverage(aa,cfg['paper_asset_ids'],k,day) for k in (dual.HOME,dual.FOUR)):
                    raise ValueError('首次同日两套研究证据未齐，不启动新盘')
                boundary=family['boundary'] if family else dict(day=day,equity=port['equity'],first_execution=due,approved_at=cfg['trio_forward_approved_at'])
                books={};pubs={}
                for k in (dual.HOME,dual.FOUR):
                    books[k],pubs[k]=dual.apply_child(m,k,family['books'][k] if family else None,aa,datetime.fromisoformat(ds),
                        dict(cfg,_continuous_official=True,_no_new_targets=no_next),tmp,day,parent,frozen_at,
                        initial=initial,posted_at=booked)
                if initial:
                    boundary.update(initial_period={k:wallet['initial_period'] for k,wallet in books.items()},
                                    registration_sha=fingerprint(initial))
                if not family and not no_next and any(len(x['pending_targets'])!=len(cfg['paper_asset_ids']) for x in books.values()):raise ValueError('初次目标未完整，不起账')
                if mark_fallback:
                    for k,u in mark_fallback[1].get('selective_challengers',{}).items():
                        check(pubs[k]['book_day']==u['book_day'] and pubs[k]['equity']==u['equity'] and
                              pubs[k]['position_changes']==u['position_changes'],'新盘冻结与同日盯市不一致')
                stats=dual.summary(boundary,port,books,day,family['stats'] if family else None,cfg)
                after['selective_challengers_v1']=dict(boundary=boundary,books=books,day=day,stats=stats)
                m.atomic_json(state,after)
                for obj in (hist,paper):obj.update(selective_challengers=pubs,forward_segments=stats)
            except (KeyError,TypeError,ValueError,OSError,IndexError,ArithmeticError) as err:
                if initial and not mark_fallback:
                    raise ValueError('起始仓核对未通过，保留原封存点等待重试') from err
                if mark_fallback and mark_fallback[1].get('selective_challengers'):
                    # Keep the independently sealed same-day mark, without freezing child orders.
                    cached=tmp/'marked-only.json';vault('open',mark_fallback[0],cached,mark_head['stamp'])
                    after['selective_challengers_v1']=read(cached)['selective_challengers_v1'];m.atomic_json(state,after)
                    for obj in (hist,paper):
                        for k in ('selective_challengers','forward_segments'):obj[k]=mark_fallback[1][k]
                for obj in (hist,paper):obj['challengers_pending']=str(err)
                print('::warning::新盘待核，原盘及逐品种盘继续：',err)
        folder.mkdir(exist_ok=True);archive=folder/'days';archive.mkdir(exist_ok=True)
        dst=archive/(day+'.bin');check(not dst.exists() and not (archive/(day+'.json')).exists(),'禁止重复封存')
        vault('seal',state,dst,ds)
        m.atomic_json(folder/'paper.json',paper);m.atomic_json(folder/'history.json',hist)
        receipt=dict(day=day,stamp=ds,previous=prev,previous_state_sha=sha(src),state_sha=sha(dst),
                     history_sha=sha(folder/'history.json'),paper_sha=sha(folder/'paper.json'),inputs_sha=fingerprint(snap['assets']),
                     frozen_portfolio=len(port['pending_targets']),portfolio_fills=len(legs),recovered=day==SEED,
                     note='事后复核已冻结目标；不创建 12/10 指令' if day==SEED else '缺前一日目标：连续持仓盯市，无开盘调仓' if day==GAP else '按封存目标执行')
        if day>=GAP:
            if initial:
                receipt['selective_start_sha']=fingerprint(initial)
            receipt.update(stage='frozen' if frozen_at else 'marked',frozen_at=frozen_at,recorded_at=booked,valuation_sha=mark_prices(snap['assets']),
                           prices_observed_at=snap.get('prices_observed_at'),note='盯市已核齐，下一时段仅执行按时封存的目标' if frozen_at else '已确认盯市；无下期冻结目标，保留原仓')
            if mark_head:receipt['mark_state_sha']=mark_head['state_sha']
            receipt['close_differences']=(mark_head or {}).get('close_differences', {
                a['symbol']:{'daily_close':a['daily_close'],'last_5m_close':a['last_5m_close']}
                for a in snap['assets'] if a.get('last_5m_close',a['daily_close'])!=a['daily_close']})
        unique_file(archive/(day+'.json'),receipt)
        m.atomic_json(folder/'head.json',receipt)

def sealed_state(folder,day):
    overlay=folder/'freezes'/(day+'.json')
    return (overlay if overlay.is_file() else folder/'days'/(day+'.json'))

def day_state(folder,day):
    path=folder/'corrections'/(day+'.json')
    return path if path.is_file() else sealed_state(folder,day)

def checked_revision(path,original):
    from restore_dec16 import DAY,ORIGINAL,HISTORY
    updated=read(path)
    check(path.stem==original['day']==DAY and original['state_sha']==ORIGINAL and
          original['history_sha']==HISTORY and updated.get('revision_of')==ORIGINAL and
          updated.get('reason')=='restore_verified_children_no_freeze' and
          all(updated.get(k)==v for k,v in original.items() if k not in ('state_sha','paper_sha','history_sha'))
          and updated['state_sha']!=ORIGINAL and sha(path.with_suffix('.bin'))==updated['state_sha'],
          '未经确认的账本更正或父指纹不符')
    return updated

def validate_head(folder):
    x=read(folder/'head.json');day=x['day']
    effective=day_state(folder,day)
    check(read(effective)==x and sha(effective.with_suffix('.bin'))==x['state_sha']
          and sha(folder/'history.json')==x['history_sha'] and sha(folder/'paper.json')==x['paper_sha'],'主连账本指纹不匹配')
    files=sorted((folder/'days').glob('*.json'));check(files and files[-1].stem==day and files[0].stem==SEED,'禁止回滚已封存日期')
    prev=BASE;prior=None
    check(all(p.stem in {f.stem for f in files} for p in (folder/'freezes').glob('*.json')),'存在无估值的冻结单')
    check(all((folder/'freezes'/p.name).is_file() for p in (folder/'corrections').glob('*.json')),'更正缺原冻结记录')
    for f in files:
        z=read(f);check(z['previous']==prev and session_next(prev)==z['day']==f.stem and (prior is None or z['previous_state_sha']==prior)
                        and sha(f.with_suffix('.bin'))==z['state_sha'],'断裂的账本日期或父指纹');prev=z['day'];prior=z['state_sha']
        overlay=sealed_state(folder,prev)
        if overlay!=f:
            fr=read(overlay)
            check(fr['day']==prev and fr['stage']=='frozen' and fr['mark_state_sha']==prior and fr['previous_state_sha']==z['previous_state_sha']
                  and fr['previous']==z['previous'] and fr['state_sha']==sha(overlay.with_suffix('.bin'))
                  and freeze_timely(prev,session_next(prev),datetime.fromisoformat(fr['frozen_at']),[{'exchange':'SHFE'}]),'冻结指纹或时点不符')
            prior=fr['state_sha']
            effective=day_state(folder,prev)
            if effective!=overlay:prior=checked_revision(effective,fr)['state_sha']
    return x

def economics(hist):
    return (hist['daily_history'],hist['position_changes'],hist['history_count'],
            sorted((p['symbol'],p['signed_lots'],p['current_price']) for p in hist['positions']),
            sorted((a['symbol'],a['signed_lots'],a['equity'],a['trades'],a['total_costs'],a['mark_price'],
                    [(p['date'],p['equity'],p['daily_pnl'],p['costs'],p['lots'],p['side']) for p in a['history']])
                   for a in hist['individual_forced']['accounts']))

def advance(book,market,now,cfg,audit,site,raw):
    from refresh_control import expected_close
    head=validate_head(book);end=expected_close(now)
    initial=None
    if head['day']==launch.SIGNAL and head['state_sha']==launch.PARENT:
        initial=launch.prepare(book,head,cfg,now)
    while head['day']<end:
        prev=head['day'];day=session_next(prev)
        check(day and day<=end,'无法核对下一个交易日')
        try:snap=mark_snapshot(day,cfg,market,raw,now)
        except (ValueError,KeyError,FileNotFoundError) as err:
            print('::warning::盯市行情未核齐，保留上一日，不跳记：',day,err);break
        check(validate_bars(snap,day,cfg,False),'盯市价格无效')
        write_close(book,day_state(book,prev).with_suffix('.bin'),head['stamp'],prev,day,snap,cfg,audit,True,site,
                    parent=head,prior_public=book/'history.json',initial=initial if day==launch.DAY else None)
        head=validate_head(book)
    # A completed mark is permanent. A subsequent scan may freeze once within the window,
    # from the same opening state, provided that replay reproduces every financial result.
    day=head['day'];due=session_next(day);captured=datetime.fromisoformat(market['generated_at'])
    if (day<=GAP or head.get('stage')!='marked' or day!=now.date().isoformat() or not due or captured>now
        or not freeze_timely(day,due,now,cfg['assets']) or not freeze_timely(day,due,captured,cfg['assets'])
        or not validate_bars(market,day,cfg,True)):return head
    # Keep the research snapshot's intraday quote intact. Replay the books and size the
    # next orders on the very same confirmed daily closes used for the sealed mark.
    market=dict(market,assets=[dict(a,price=exact_bar(a,day)['close']) for a in market['assets']])
    if head['valuation_sha']!=mark_prices(market['assets']):
        print('::warning::冻结所用收盘/开盘/结算价与已核盯市不一致；保留盯市，不冻结');return head
    if any(not (a.get('risk_levels',{}).get('source_date')==day and a.get('volatility_control',{}).get('regime') not in (None,'unknown')
                and isinstance(a.get('signal'),str) and a['signal']!='missing') for a in market['assets']):return head
    prev=head['previous'];parent=read(day_state(book,prev));base=read(book/'history.json')
    if head.get('selective_start_sha'):
        initial=launch.prepare(book,parent,cfg,now,read_only=True)
        check(initial and fingerprint(initial)==head['selective_start_sha'],'盯市之后起始登记不一致')
    with tempfile.TemporaryDirectory() as td:
        stage=Path(td)
        try:
            write_close(stage,day_state(book,prev).with_suffix('.bin'),parent['stamp'],prev,day,
                        dict(market,generated_at=head['stamp'],prices_observed_at=market['generated_at']),cfg,audit,False,site,
                        parent=parent,mark_head=head,forward_raw=raw,mark_fallback=(day_state(book,day).with_suffix('.bin'),base),
                        initial=initial if day==launch.DAY else None)
            check(economics(read(stage/'history.json'))==economics(base),'冻结重算改变盯市、持仓或历史成交')
            check(freeze_timely(day,due,datetime.now(TZ),cfg['assets']),'封存时已超过截止时间')
        except (ValueError,KeyError,TypeError,ArithmeticError) as err:
            print('::warning::冻结失败，本次仍保留已核实的盯市，稍后在窗口内重试：',err);return head
        target=book/'freezes';target.mkdir(exist_ok=True)
        for ext in ('.bin','.json'):
            name=day+ext
            with (target/name).open('xb') as f:f.write((stage/'days'/name).read_bytes())
        for name in ('paper.json','history.json','head.json'):shutil.copyfile(stage/name,book/name)
    return validate_head(book)

def refresh(data,site,now,*,read_only=False):
    verify_recovery(site); audit=read(site/'recovery/continuous-20261209/audit.json');original=data/'official'
    boundary=original/'boundary';cfg=read(ROOT/'config.json');book=data/'continuous'
    active=read(original/'active.json')
    check(active['day']==BASE and sha(boundary/'paper-history.json')==audit['snapshot_hashes']['paper-history.json'],'错误的承接源')
    if not book.exists():
        check(not read_only,'只读刷新缺少现有主连账本，不得初始化')
        check(read(site/'latest.json').get('paper_trading',{}).get('phase')!=MODE,'已有主连账本，不可重建起点')
        cached=ROOT/'state/paper_portfolio.json'
        if cached.is_file():
            prior=read(cached)
            cp=prior.get('allocation_portfolio_v1',{}); ci=prior.get('individual_forced_v1',{}).get('accounts',{})
            check(not any(o.get('signal_date')==SEED for o in cp.get('pending_targets',{}).values())
                  and not any(a.get('pending_signal_date')==SEED for a in ci.values()),
                  '缓存有另一份 12/9 主连计划，需核对事前时点，暂停切换')
            print('Recovered legacy cache watermark:',prior.get('updated_at'),'no 12/9 native plan')
        seed=ROOT/'data/continuous-seed-20261209.json.gz'
        check(sha(seed)=='2d975738bddc351d4f10342ef3443701e1f6f3b92fc45afc8759c8948892d6fe','错误的主连收盘来源')
        j=json.loads(gzip.decompress(seed.read_bytes()));check(validate_bars(j,SEED,cfg,False),'恢复行情不全')
        write_close(book,boundary/'private-legacy.bin',active['source_time'],BASE,SEED,j,cfg,audit,True,site)
    head=validate_head(book)
    check(read(book/'days'/(SEED+'.json'))['previous_state_sha']==sha(boundary/'private-legacy.bin'),'承接起点与原账不一致')
    market=read(site/'latest.json')
    if not read_only:
        if head['day']==SEED:
            with tempfile.TemporaryDirectory() as td:
                trial=Path(td)/'continuous';shutil.copytree(book,trial)
                snap=mark_snapshot(GAP,cfg,market,None,now)
                write_close(trial,day_state(trial,SEED).with_suffix('.bin'),head['stamp'],SEED,GAP,snap,cfg,audit,True,site,
                            parent=head,prior_public=trial/'history.json')
                check(validate_head(trial)['day']==GAP,'实际加密账本副本演练失败')
                print('Approved 21-account rehearsal passed on an isolated copy; no new fills, fees or targets.')
        head=advance(book,market,now,cfg,audit,site,m.STATE_DIR/'raw')
    market['paper_trading']=read(book/'paper.json')
    if cfg.get('trio_forward_approved_at'):
        registered=launch.prepare(book,head,cfg,now,read_only=True) if head['state_sha']==launch.PARENT else None
        m.atomic_json(site/'selective-forward.json',dual.projection(read(book/'history.json'),cfg,registered))
    m.atomic_json(site/'latest.json',market)
    (site/'paper-history.json').write_bytes((book/'history.json').read_bytes())
    (site/'paper-history-legacy.json').write_bytes((boundary/'paper-history.json').read_bytes())
    m.atomic_json(site/'phase-audit.json',dict(status='active',phase=MODE,head=head,month_archive_date=BASE))
    print('Official continuous close',head['day'],'from',head['previous'],'orders',head['frozen_portfolio'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('site',type=Path);p.add_argument('--read-only',action='store_true');a=p.parse_args()
    refresh(a.data.resolve(),a.site.resolve(),datetime.now(TZ),read_only=a.read_only)
