"""The sole funded writer after the continuous-price restoration. Delivery-month state is read-only."""
import argparse, gzip, hashlib, json, math, subprocess, tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import momentum_monitor as m
from allocation_clock import exact_bar, freeze_timely, session_next
from close_packet import for_freeze
from tools.verify_recovery_release import verify as verify_recovery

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

def write_close(folder,src,stamp,prev,day,snap,cfg,audit,no_next,site):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);state=tmp/'state.json';public=tmp/'public.json';vault('open',src,state,stamp)
        before=read(state);check_orders(before,cfg,prev,day)
        saved=m.PAPER_PATH,m.PAPER_REPORT_PATH
        try:
            m.PAPER_PATH,m.PAPER_REPORT_PATH=state,public
            paper=m.update_allocation_paper_portfolio(snap['assets'],datetime.fromisoformat(snap['generated_at']),
                dict(cfg,_continuous_official=True,_no_new_targets=no_next),{})
        finally:m.PAPER_PATH,m.PAPER_REPORT_PATH=saved
        after=read(state);hist=read(public)
        legs=assert_post(before,after,snap,day,cfg,no_next)
        port,accounts=schema(after,cfg)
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
                     dict(target_lots=n,signal_date=day,execution_date=due,reason=raw.get('pending_reason')))
            if n is None:a['pending_lots']=a['pending_side']=None
        meta=dict(phase=MODE,phase_date=SEED,accounting_basis='主连模拟 · 收盘确认 / 下一交易日主连开盘；不是可交易分月成交',
                  month_archive_date=BASE,missing_prior_target_date=GAP,book_day=day)
        paper.update(meta);hist.update(meta);hist['individual_forced']=paper['individual_forced']
        hist['history_count']=paper['history_count'];hist['history_url']='paper-history.json'
        # The screenshot's historical portfolio was not a new account: preserve its lifetime NAV and original start.
        check(paper['started_at']==port['started_at'] and len(hist['daily_history'])>1 and hist['daily_history'][-1]['date']==day,'历史权益链缺失')
        if not no_next:
            check(due and set(port['pending_targets'])=={a['symbol'] for a in cfg['assets'] if a['id'] in cfg['paper_asset_ids']}
                  and all(a.get('pending_signal_date')==day for a in accounts.values()),'非全池冻结，保留上次账本等待重试')
        # A retried or slow scan cannot issue backdated plans after the opening deadline.
        if not no_next:check(freeze_timely(day,due,datetime.now(TZ),snap['assets']),'计算过程中越过冻结截止时间')
        folder.mkdir(exist_ok=True);archive=folder/'days';archive.mkdir(exist_ok=True)
        dst=archive/(day+'.bin');check(not dst.exists() and not (archive/(day+'.json')).exists(),'禁止重复封存')
        vault('seal',state,dst,ds)
        m.atomic_json(folder/'paper.json',paper);m.atomic_json(folder/'history.json',hist)
        receipt=dict(day=day,stamp=ds,previous=prev,previous_state_sha=sha(src),state_sha=sha(dst),
                     history_sha=sha(folder/'history.json'),paper_sha=sha(folder/'paper.json'),inputs_sha=fingerprint(snap['assets']),
                     frozen_portfolio=len(port['pending_targets']),portfolio_fills=len(legs),recovered=day==SEED,
                     note='事后复核已冻结目标；不创建 12/10 指令' if day==SEED else '缺前一日目标：连续持仓盯市，无开盘调仓' if day==GAP else '按封存目标执行')
        unique_file(archive/(day+'.json'),receipt)
        m.atomic_json(folder/'head.json',receipt)

def validate_head(folder):
    x=read(folder/'head.json');day=x['day']
    check(read(folder/'days'/(day+'.json'))==x and sha(folder/'days'/(day+'.bin'))==x['state_sha']
          and sha(folder/'history.json')==x['history_sha'] and sha(folder/'paper.json')==x['paper_sha'],'主连账本指纹不匹配')
    files=sorted((folder/'days').glob('*.json'));check(files and files[-1].stem==day and files[0].stem==SEED,'禁止回滚已封存日期')
    prev=BASE;prior=None
    for f in files:
        z=read(f);check(z['previous']==prev and session_next(prev)==z['day']==f.stem and (prior is None or z['previous_state_sha']==prior)
                        and sha(f.with_suffix('.bin'))==z['state_sha'],'断裂的账本日期或父指纹');prev=z['day'];prior=z['state_sha']
    return x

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
    market=read(site/'latest.json');day=now.date().isoformat();snap_time=datetime.fromisoformat(market['generated_at'])
    if not read_only and day>head['day'] and session_next(day) and snap_time.date()==now.date() and freeze_timely(day,session_next(day),now,market['assets']):
        if session_next(head['day'])!=day:print('::warning::前一交易日未封存，禁止跨日跳记')
        elif validate_bars(market,day,cfg) and freeze_timely(day,session_next(day),snap_time,market['assets']):
            write_close(book,book/'days'/(head['day']+'.bin'),head['stamp'],head['day'],day,market,cfg,audit,False,site)
            head=validate_head(book)
        else:print('::notice::全品种已确认收盘行情/指标仍待齐备，保留最后账本')
    market['paper_trading']=read(book/'paper.json')
    m.atomic_json(site/'latest.json',market)
    (site/'paper-history.json').write_bytes((book/'history.json').read_bytes())
    (site/'paper-history-legacy.json').write_bytes((boundary/'paper-history.json').read_bytes())
    m.atomic_json(site/'phase-audit.json',dict(status='active',phase=MODE,head=head,month_archive_date=BASE))
    print('Official continuous close',head['day'],'from',head['previous'],'orders',head['frozen_portfolio'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('site',type=Path);p.add_argument('--read-only',action='store_true');a=p.parse_args()
    refresh(a.data.resolve(),a.site.resolve(),datetime.now(TZ),read_only=a.read_only)
