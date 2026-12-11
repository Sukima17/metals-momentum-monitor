"""Public price-only feed. No import or call to any portfolio writer or OI collector."""
import base64,json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from urllib.request import Request,urlopen
from refresh_control import BASE,TZ,trading
from refresh_cadence import quote_window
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
    rows={}
    for b in fetch(asset['symbol'],'5'):
        t=datetime.fromisoformat(b['datetime']).replace(tzinfo=TZ)
        if t<=now and all(positive(b.get(k)) for k in ('low','high','open','close')) and b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']:
            day=trade_day(t)
            if day:rows[t]=(day,b)
    if not rows:return None
    ts=max(rows);day,last=rows[ts]
    out=dict(price=last['close'],bar_time=last['datetime'])
    if day>prior.get('daily_date','') and prior.get('daily_candles'):
        bars=[rows[t][1] for t in sorted(rows) if rows[t][0]==day]
        # If the response starts mid-session, don't invent an opening price or a day range.
        from move_watch import expected_ends
        ends=expected_ends(prior['daily_date'],day,asset['symbol'][:-1])
        if not ends or {x['datetime'] for x in bars}!={s for s in ends if s<=last['datetime']}:return out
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
    def one(a):
        try:return a['symbol'],bar_quote(a,prev[a['symbol']],cfg,now,fetch_sina_minute_bars)
        except (OSError,ValueError,KeyError,TypeError) as e:
            print('::warning::缺少5分钟报价',a['symbol'],str(e)[:140]);return a['symbol'],None
    with ThreadPoolExecutor(max_workers=4) as pool:
        batch=pool.submit(fetch_market_breadth,now)
        rows={s:q for s,q in pool.map(one,cfg['assets']) if q}
        try:breadth=batch.result()
        except (OSError,ValueError):breadth=None
    if not rows and not (breadth or {}).get('valid'):raise ValueError('源无有效价格，不覆盖上一批')
    return dict(schema=1,observed_at=now.isoformat(timespec='seconds'),run=os.environ.get('GITHUB_RUN_ID'),
                base_snapshot=source['generated_at'],rows=rows,breadth=breadth)

def publish(data):
    # Write a single file on the dedicated quote ref using optimistic SHA matching.
    repo=os.environ['GITHUB_REPOSITORY'];path=f'repos/{repo}/contents/quotes.json'
    query=subprocess.run(['gh','api',path+'?ref='+REF,'--jq','.sha'],capture_output=True,text=True)
    if query.returncode and 'HTTP 404' not in query.stderr:raise RuntimeError(query.stderr)
    body=dict(branch=REF,message='Refresh observed prices only',content=base64.b64encode(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).decode())
    if not query.returncode:body['sha']=query.stdout.strip()
    subprocess.run(['gh','api','-X','PUT',path,'--input','-','--silent'],input=json.dumps(body).encode(),check=True)

if __name__=='__main__':
    now=datetime.now(TZ)
    if '--manual' in sys.argv or quote_window(now):
        q=build(now);print('5分钟报价',len(q['rows']),'市场报价',(q['breadth'] or {}).get('valid'))
        if '--publish' in sys.argv:publish(q)
    else:print('休市，不采集')
