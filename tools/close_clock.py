"""Cloud heartbeat; the existing official workflow is still the only account writer."""
import base64,json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from refresh_control import TZ,trading,live_status,prioritize_interest,sealed_account_gap
from allocation_clock import session_next,freeze_timely
from refresh_cadence import quote_session
from tools.refresh_watchdog import REPO,parse,runs,quote_decision,close_quotes_due

def decide(now,r,source_ready):
    day=now.date().isoformat()
    if not trading(now.date()) or now.strftime('%H:%M')<'15:05':return 'idle'
    if not r:return 'unverified'
    h=r.get('research') or {};mods=h.get('modules') or {}
    same=r.get('expected')==day
    book=mods.get('择优组合＋逐品种账户') or {}
    mark=same and r.get('book_day')==day and not book.get('missing')
    research=same and h.get('research_complete') is True and r.get('market_day')==day
    timely=freeze_timely(day,session_next(day),now,[{'exchange':'SHFE'}])
    if prioritize_interest(now,r):return 'oi-only'
    if sealed_account_gap(r,day):return 'account-review'
    if not mark or (timely and r.get('freeze_complete') is not True):
        return 'auto' if source_ready else 'await-source'
    pages=r.get('decision_pages') or {}
    if not research or pages.get('overview_missing') or pages.get('opportunity_missing'):
        return 'research-only' if source_ready else 'await-source'
    return 'sealed' if r.get('freeze_complete') is True else 'marked-deadline-passed'

def daily_verified(receipt,now,count):
    r=receipt or {}
    modules=(r.get('research') or {}).get('modules') or {}
    bars=modules.get('确认日K与品种研究') or {}
    return (r.get('expected')==r.get('market_day')==r.get('book_day')==now.date().isoformat()
            and not (modules.get('择优组合＋逐品种账户') or {}).get('missing')
            and bars.get('ready')==count and not bars.get('missing'))

def ready(cfg,now,*,tail=False):
    from momentum_monitor import fetch_sina_daily_bars
    from tools import close_batch
    day=now.date().isoformat()
    acquired=[]
    def one(a):
        s=a['symbol']
        try:
            if close_batch.cached(s,now):return ''
            bars=fetch_sina_daily_bars(s,now,60 if close_batch.path(s,now) else 1)
            why=close_batch.reason(bars,day)
            if not why:
                close_batch.save(s,now,bars)
                acquired.append(s)
            return why
        except OSError as exc:
            return '接口超时' if isinstance(getattr(exc,'reason',exc),TimeoutError) else '行情源请求失败'
        except (TypeError,ValueError,KeyError,IndexError):return '日线格式待核'
    assets=cfg['assets']
    if not assets:raise ValueError('收盘品种列表为空')
    # Early probes are intentionally cheap; one lagging contract cannot keep
    # hiding the others for the rest of the afternoon.
    early=now.strftime('%H:%M')<'15:15'
    if early and (first:=one(assets[0])):
        print(day,assets[0]['symbol'],first,'；其余',len(assets)-1,'个未请求')
        return False
    missing=[];checked=int(early)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(checked,len(assets),4):
            batch=assets[i:i+4]
            missing.extend(a['symbol']+' '+err for a,err in zip(batch,pool.map(one,batch)) if err)
            checked+=len(batch)
            if missing and early:break
    # Only the cloud clock does this; no extra retries from routine scans.
    if (tail and 0<len(missing)<=2 and len(missing)<checked and close_batch.slot(now)
            and now.hour>=16 and os.environ.get('CLOSE_BATCH_DIR')):
        for item in list(missing):
            symbol,reason=item.split(' ',1)
            if reason=='日线未到' and close_batch.retry_daily(symbol,now):
                missing.remove(item)
                acquired.append(symbol)
                print('同源日线复查通过',symbol)
    result=f"{day} 日线核齐 {checked-len(missing)}/{len(assets)}；本轮新核实 {len(acquired)}"
    if missing:result+='；'+'、'.join(missing)+f'；未请求 {len(assets)-checked}'
    print(('::warning::' if missing and not early else '')+result,flush=True)
    if os.environ.get('CLOSE_BATCH_DIR') and os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
            if acquired or not missing:print('batch_checked=yes',file=f)
            if tail and missing and (acquired or '15:15' <= now.strftime('%H:%M') < '15:30'):
                print('preview=yes',file=f)
            if not missing:print('batch='+close_batch.digest(cfg,now),file=f)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:print(result,file=f)
    return not missing

def emit(workflow,*args):
    subprocess.run(['gh','workflow','run',workflow,'-R',REPO,'--ref','main',*args],check=True)

def cooling(rs,now,minutes):
    return any(r.get('status')!='completed' or ((t:=parse(r.get('updated_at'))) and now-t<timedelta(minutes=minutes)) for r in rs)

def breadth_due(b,now):
    if not isinstance(b,dict):return True
    s=b.get('last_quote') or ''
    try:
        datepart,hm=s.split(' ');t=datetime.fromisoformat(datepart+'T'+(hm[:2]+':'+hm[2:4]+':'+hm[4:] if len(hm)==6 else hm)).replace(tzinfo=TZ)
    except (ValueError,TypeError):return True
    return now-t>timedelta(minutes=16) or t>now+timedelta(minutes=2)

def pace(now):
    # Never take a long break that would cross a trading session or domestic close.
    for i in range(92):
        t=now+timedelta(minutes=i)
        if quote_session(t,'AG0') or (trading(t.date()) and '15:00'<=t.strftime('%H:%M')<'21:00'):return '12m'
        if 1<=t.weekday()<=5 and t.strftime('%H:%M') in ('00:35','06:35','07:35','08:35'):return '12m'
    return '90m'

def foreign_due(now,observations):
    from cta_tracker import market_registry,closed_through,ZoneInfo
    missing=[]
    for a in market_registry():
        k=a['symbol']
        if a['basis']=='主连' or k not in observations:continue
        here=now.astimezone(ZoneInfo(a['zone']))
        minutes=here.hour*60+here.minute-(18*60 if a['zone']=='America/New_York' else 0)
        if not 30<=minutes<155:continue
        due=closed_through(a,now)
        if due.weekday()<5 and (observations[k].get('latest') or '')<due.isoformat():missing.append(k)
    return missing

def foreign_tick(now):
    from tools.refresh_watchdog import json_url
    from refresh_control import BASE
    # Only check during the exchange-local observation window. Do not poll weeklies intraday.
    all_rows={a:{} for a in ('CAD','HG','FEF')}
    if not foreign_due(now,all_rows):return
    seen=json_url(BASE+'site-audit.json')['foreign']
    missing=foreign_due(now,seen)
    if not missing:return
    rs=runs('research-pages.yml')
    if cooling(rs,now,40):return
    recent=[r for r in rs if (t:=parse(r.get('created_at'))) and now-t<timedelta(hours=2)]
    if len(recent)>=2:
        print('::warning::海外来源仍缺（不补造价格）：'+','.join(missing));return
    if any(v.get('status')!='completed' for v in runs('pages.yml')):return
    print('仅补各自收盘已到的海外研究批次',missing);emit('research-pages.yml','-f','task=research')

def late_source(now,action):
    # A wait is normal until the last OI/recovery window. A missed close is not.
    if action!='await-source' or now.strftime('%H:%M')<'20:20':return False
    deadline=now.replace(hour=20,minute=20,second=0,microsecond=0)
    return not any(v.get('conclusion')=='failure' and (t:=parse(v.get('updated_at'))) and t>=deadline
                   for v in runs('market-clock.yml'))

def tick(now):
    cfg=json.loads((ROOT/'config.json').read_bytes());syms=[a['symbol'] for a in cfg['assets']]
    if trading(now.date()) and now.strftime('%H:%M')>='15:05':
        rs=runs('pages.yml')
        if not cooling(rs,now,9):
            r=live_status()
            if not r:
                # A Pages rollout can expose two batches briefly. Never accept mixed hashes.
                r=live_status()
            action=decide(now,r,True)
            if action in ('auto','research-only') and not daily_verified(r,now,len(syms)):
                action=decide(now,r,ready(cfg,now,tail=True))
            # Persistent build/validation errors: back off instead of retrying every clock tick.
            attempts=[v for v in rs if v.get('display_title')=='云端收盘接力：'+action and
                      (t:=parse(v.get('created_at'))) and now-t<timedelta(hours=1)]
            print('收盘',action,'正式账日',r.get('book_day'),'冻结',r.get('freeze_complete'),flush=True)
            if action=='sealed' and os.environ.get('DEFER_CLOSE')=='1' and now.hour in (16,17):
                from tools.early_oi import can_overlay
                sent=[v for v in rs if v.get('display_title')=='云端收盘接力：oi-early' and
                      (t:=parse(v.get('created_at'))) and t.astimezone(TZ).date()==now.date()]
                if can_overlay(now,r) and len(sent)<2:
                    gaps=set(r['research']['source_gaps']['品种总持仓'])
                    ids=[a['id'] for a in cfg['assets'] if a['id'] in gaps]
                    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
                        print('oi_missing='+','.join(ids),file=f)
            if action in ('auto','research-only','oi-only') and len(attempts)<3:
                if os.environ.get('DEFER_CLOSE')=='1':
                    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:print('dispatch='+action,file=f)
                else:emit('pages.yml','-f','task='+action,'-f','from_clock=true')
            if action=='unverified':raise RuntimeError('公网回执校验未通过；不调账户任务')
            if late_source(now,action):raise RuntimeError('20:20 后仍缺正式收盘数据，未整站刷新；继续等源，不补造目标')
    closing=close_quotes_due(now)
    if not closing and not any((s:=quote_session(now,k)) and now-s>=timedelta(minutes=6) for k in syms):return
    rs=runs('intraday-prices.yml')
    if cooling(rs,now,7):return
    # Read the branch blob itself, bypassing a stale raw CDN response.
    obj=json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/contents/quotes.json?ref=codex/intraday-prices']))
    feed=json.loads(base64.b64decode(obj['content']))
    q=quote_decision(now,syms,feed['rows'],rs,{},feed.get('run'))
    print('在市行情',q)
    if not closing and breadth_due(feed.get('breadth'),now):
        print('全市场报价批次已旧；走独立行情通道，不扫账本与总持仓。');emit('intraday-prices.yml')
    elif q['action']=='dispatch':emit('intraday-prices.yml','-f','symbols='+','.join(q['missing']))

if __name__=='__main__':
    now=datetime.now(TZ)
    if sys.argv[1:] == ['pace']:print(pace(now))
    elif sys.argv[1:] == ['foreign']:foreign_tick(now)
    else:tick(now)
