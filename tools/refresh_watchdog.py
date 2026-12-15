"""An independent clock. No account access, synthetic timestamps, or replay of missed targets."""
import argparse,json,os,subprocess,sys,time
from datetime import datetime,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from allocation_clock import book_lock
from refresh_control import BASE,TZ,live_status,trading
from refresh_cadence import quote_session,oi_slot
from tools.check_close_retries import REPO

def parse(value):
    try:
        date=datetime.fromisoformat(value)
        return date.astimezone(TZ) if date.tzinfo else date.replace(tzinfo=TZ)
    except (TypeError,ValueError):return None

def json_url(url):
    with urlopen(Request(url+'?audit='+str(time.time_ns()),headers={'Cache-Control':'no-cache'}),timeout=20) as r:return json.load(r)

def close_quotes_due(now):
    return trading(now.date()) and '15:04'<=now.strftime('%H:%M')<'16:05'

def quote_decision(now,symbols,rows,runs,state,published_run=None):
    closing=close_quotes_due(now)
    if closing:
        eligible=dict.fromkeys(symbols,now.replace(hour=15,minute=0,second=0,microsecond=0))
    else:
        eligible={s:v+timedelta(minutes=5) for s in symbols if (v:=quote_session(now,s)) and now-v>=timedelta(minutes=6)}
    missing=sorted(s for s,v in eligible.items() if not ((t:=parse((rows.get(s) or {}).get('bar_time'))) and
        (t==v if closing else v<=t<=now and now-t<=timedelta(minutes=20))))
    key='quote/'+min((v.isoformat() for v in eligible.values()),default='inactive')
    recent=[r for r in runs if (t:=parse(r.get('created_at'))) and now-t<timedelta(minutes=25)]
    reason='无近期启动记录' if not recent else '任务已启动，但未见成功发布'
    if recent and recent[0].get('conclusion')=='success':
        reason='已发布，行情源报价仍旧' if str(recent[0].get('id'))==str(published_run) else '任务已结束，公网尚未见对应发布'
    action=('idle' if not eligible else 'fresh' if not missing else 'running' if any(r.get('status')!='completed' for r in runs)
            else 'alert' if key in state else 'dispatch')
    return dict(key=key,action=action,missing=missing,reason=reason if missing else '',eligible=len(eligible))

def runs(name):
    return json.loads(subprocess.check_output(['gh','api',f'repos/{REPO}/actions/workflows/{name}/runs?branch=main&per_page=30']))['workflow_runs']

def act(path,state,result,workflow,args,allow):
    print(json.dumps(result,ensure_ascii=False))
    key=result['key']
    if result['action']=='fresh' and key in state and allow:
        del state[key];save(path,state)
    if result['action']!='dispatch' or not allow:return
    # Reserve before dispatch. An ambiguous network response must not enqueue twice.
    state[key]=datetime.now(TZ).isoformat();save(path,state)
    subprocess.run(['gh','workflow','run',workflow,'--repo',REPO,'--ref','main',*args],check=True)

def save(path,state):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(state),encoding='utf8');temp.replace(path)

def close_decision(now,doc,active,state):
    day=now.date().isoformat();key='research/'+day
    h=doc.get('research') or {}; gaps=set(h.get('source_gaps') or {})
    same=doc.get('expected')==day
    research=same and h.get('expected')==day and h.get('research_complete') is True
    oi=same and '品种总持仓' in gaps and oi_slot(now)
    need='research-only' if not research or gaps-{'品种总持仓'} else 'oi-only' if oi else ''
    if need=='oi-only':key='oi/'+day+'/'+oi_slot(now)
    accounts='已盯市' if same and doc.get('book_day')==day and not any('账户' in x or '账本' in x for x in doc.get('missing',[])) else '盯市未齐'
    freeze='已冻结' if same and doc.get('freeze_complete') is True else '冻结未核齐；不补录'
    if not doc:action='alert'
    elif active:action='running'
    elif not need:action='fresh'
    elif key in state or (need=='oi-only' and doc.get('oi_attempt_slot')==oi_slot(now)):action='alert'
    else:action='dispatch'
    return dict(key=key,action=action,task=need,accounts=accounts,freeze=freeze,missing=sorted(gaps))

def main():
    p=argparse.ArgumentParser();p.add_argument('--repair',action='store_true');p.add_argument('--state',type=Path)
    a=p.parse_args();now=datetime.now(TZ);day=now.date().isoformat()
    symbols=[r['symbol'] for r in json.loads((ROOT/'config.json').read_bytes())['assets']]
    price=any(quote_session(now,s) and now-quote_session(now,s)>=timedelta(minutes=20) for s in symbols)
    close=trading(now.date()) and '15:20'<=now.strftime('%H:%M')<'20:56'
    if not (price or close):print('休市或开市宽限期；无网络请求');return
    path=a.state or Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.cache')))/'metals-momentum-monitor'/'watchdog.json'
    with book_lock(path):
        state=json.loads(path.read_bytes()) if path.exists() else {}
        # The server-side clock is the repair owner; desktop is a read-only safety net while it is armed.
        if a.repair and any(r.get('status')!='completed' for r in runs('market-clock.yml')):
            print('云端接力已布防，本机本轮只核验');a.repair=False
        if price:
            feed=json_url('https://raw.githubusercontent.com/'+REPO+'/codex/intraday-prices/quotes.json')
            # A newer verified site snapshot may already have the required prices.
            base=json_url(BASE+'latest.json');rows=dict(feed['rows'])
            for r in base['assets']:
                if str(r.get('bar_time') or '')>str((rows.get(r['symbol']) or {}).get('bar_time') or ''):rows[r['symbol']]=r
            q=quote_decision(now,symbols,rows,runs('intraday-prices.yml'),state,feed.get('run'))
            act(path,state,q,'intraday-prices.yml',['-f','symbols='+','.join(q['missing'])],a.repair)
        if close:
            rs=runs('pages.yml');doc=live_status()
            c=close_decision(now,doc,any(r['status']!='completed' for r in rs),state)
            from tools.check_close_retries import classify
            absent,_=classify(now,rs);c['overdue_scheduled_slots']=absent
            if c['action']=='dispatch' and any((t:=parse(r.get('updated_at'))) and now-t<timedelta(minutes=20) for r in rs):
                c['action']='backoff'
            act(path,state,c,'pages.yml',['-f','task='+c['task']],a.repair)
if __name__=='__main__':main()
