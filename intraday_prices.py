"""Public price-only feed. No import or call to any portfolio writer or OI collector."""
import base64,json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from urllib.request import Request,urlopen
from refresh_control import BASE,TZ,trading
from refresh_cadence import quote_window,quote_session
from allocation_clock import session_next,positive
from market_universe import fetch_market_breadth
from momentum_monitor import fetch_sina_minute_bars,daily_four_factor,load_config

REF='codex/intraday-prices'
def trade_day(t):
    d=t.date()
    if t.hour>=21 or t.hour<3:
        start=d if t.hour>=21 else d-timedelta(days=1)
        if not quote_window(t):return None
        return session_next(start.isoformat())
    hm=t.strftime('%H:%M')
    if trading(d) and ('09:00'<=hm<='10:15' or '10:30'<=hm<='11:30' or '13:30'<=hm<='15:00'):return d.isoformat()

def bar_quote(asset,prior,cfg,now,fetch):
    rows={}; duplicates=set()
    for b in fetch(asset['symbol'],'5'):
        t=datetime.fromisoformat(b['datetime']).replace(tzinfo=TZ)
        if t<=now and all(positive(b.get(k)) for k in ('low','high','open','close')) and b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']:
            day=trade_day(t)
            if not day and t.weekday()==0 and t.strftime('%H:%M:%S')=='00:00:00':
                # Sunday has no night session; keep this stamp only to check the alias below.
                if t.date()!=now.date() or now.hour<9:continue
                day=t.date().isoformat()
            if day:
                if t in rows:duplicates.add(t)
                rows[t]=(day,b)
    if not rows:return None
    ts=max(rows);day,last=rows[ts]
    out=dict(price=last['close'],bar_time=last['datetime'])
    if day>prior.get('daily_date','') and prior.get('daily_candles'):
        if any(rows[t][0]==day for t in duplicates):return out
        bars={b['datetime']:b for d,b in rows.values() if d==day}
        # If the response starts mid-session, don't invent an opening price or a day range.
        from move_watch import expected_ends
        ends=expected_ends(prior['daily_date'],day,asset['symbol'][:-1])
        expected={s for s in ends if s<=last['datetime']}
        # Sina can label Friday's midnight bar with Monday's trading date.
        # Accept only that single alias in an otherwise complete, unique session.
        midnight=datetime.fromisoformat(prior['daily_date'])+timedelta(days=1)
        canonical=midnight.isoformat(sep=' ')
        alias=day+' 00:00:00'
        if (midnight.weekday()==5 and (datetime.fromisoformat(day)-midnight).days==2
                and expected-bars.keys()=={canonical} and bars.keys()-expected=={alias}
                and (midnight+timedelta(minutes=5)).isoformat(sep=' ') in bars):
            bars[canonical]=bars.pop(alias)
        if not ends or bars.keys()!=expected:return out
        bars=[bars[t] for t in sorted(bars)]
        ohlc=dict(open=bars[0]['open'],high=max(x['high'] for x in bars),low=min(x['low'] for x in bars),close=last['close'])
        hist=prior['daily_candles']+[ohlc];f=daily_four_factor(hist,len(hist)-1,cfg)
        if f:
            closing=ts.strftime('%H:%M')=='15:00'
            out['live_daily']=dict(ohlc,**f,rsi14=f['rsi'],date=day,confirmed_date=prior['daily_date'],provisional=True,
                                   status='close_observed' if closing else 'forming',status_text='收盘观测 · 待确认' if closing else '当日日K形成中',
                                   as_of=last['datetime'],source_mode='derived_from_real_5m',observations=len(bars))
    return out

def build(now):
    with urlopen(Request(BASE+'latest.json?price_base='+str(int(now.timestamp())),headers={'Cache-Control':'no-cache'}),timeout=20) as res:
        source=json.load(res)
    cfg=load_config();prev={a['symbol']:a for a in source['assets']}
    wanted=set(filter(None,os.environ.get('QUOTE_SYMBOLS','').split(',')))
    if wanted-set(prev):raise ValueError('未知品种')
    assets=[a for a in cfg['assets'] if not wanted or a['symbol'] in wanted]
    if quote_window(now):
        assets=[a for a in assets if quote_session(now,a['symbol']) or now.strftime('%H:%M') in ('15:01','15:02','15:03')]
    def one(a):
        try:return a['symbol'],bar_quote(a,prev[a['symbol']],cfg,now,fetch_sina_minute_bars)
        except (OSError,ValueError,KeyError,TypeError) as e:
            print('::warning::缺少5分钟报价',a['symbol'],str(e)[:140]);return a['symbol'],None
    with ThreadPoolExecutor(max_workers=4) as pool:
        batch=None if wanted else pool.submit(fetch_market_breadth,now)
        rows={s:q for s,q in pool.map(one,assets) if q}
        try:breadth=batch.result() if batch else None
        except (OSError,ValueError):breadth=None
    if not rows and not (breadth or {}).get('valid'):raise ValueError('源无有效价格，不覆盖上一批')
    stale=[]
    for a in assets:
        s=a['symbol'];start=quote_session(now,s)
        if not start or now-start<timedelta(minutes=6):continue
        ts=rows.get(s,{}).get('bar_time')
        if not ts or datetime.fromisoformat(ts).replace(tzinfo=TZ)<max(start,now-timedelta(minutes=20)):stale.append(s)
    if stale:print('::warning::任务已启动，但以下在市品种缺少20分钟内的实际报价：'+','.join(stale))
    return dict(schema=1,observed_at=now.isoformat(timespec='seconds'),run=os.environ.get('GITHUB_RUN_ID'),checked_symbols=[a['symbol'] for a in assets],
                stale_active_symbols=stale,base_snapshot=source['generated_at'],rows=rows,breadth=breadth)

def combine(previous,data):
    rows=dict(previous.get('rows') or {})
    for s,q in data['rows'].items():
        if q['bar_time']>=rows.get(s,{}).get('bar_time',''):rows[s]=q
    # A carried live_daily must never be attached to a different base snapshot.
    if previous.get('base_snapshot')!=data['base_snapshot']:
        rows={s:({k:v for k,v in q.items() if k!='live_daily'} if q is not data['rows'].get(s) else q) for s,q in rows.items()}
    return dict(data,rows=rows,latest_bar=max((q['bar_time'] for q in rows.values()),default=None),
                breadth=data.get('breadth') or previous.get('breadth'))

def publish(data):
    # Write a single file on the dedicated quote ref using optimistic SHA matching.
    repo=os.environ['GITHUB_REPOSITORY'];path=f'repos/{repo}/contents/quotes.json'
    query=subprocess.run(['gh','api',path+'?ref='+REF],capture_output=True)
    if query.returncode and b'HTTP 404' not in query.stderr:raise RuntimeError(query.stderr)
    obj=json.loads(query.stdout) if not query.returncode else {}
    data=combine(json.loads(base64.b64decode(obj['content'])) if obj else {},data)
    body=dict(branch=REF,message='Refresh observed prices only',content=base64.b64encode(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).decode())
    if obj:body['sha']=obj['sha']
    subprocess.run(['gh','api','-X','PUT',path,'--input','-','--silent'],input=json.dumps(body).encode(),check=True)

if __name__=='__main__':
    now=datetime.now(TZ)
    from tools.refresh_watchdog import close_quotes_due
    due = os.getenv('CLOSE_SLOT') == 'true' and close_quotes_due(now)
    if '--manual' in sys.argv or quote_window(now) or due:
        q=build(now);print('5分钟报价',len(q['rows']),'市场报价',(q['breadth'] or {}).get('valid'))
        if '--publish' in sys.argv:publish(q)
    else:print('休市，不采集')
