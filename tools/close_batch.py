"""Short-lived, per-session verified main daily observations for the close pipeline."""
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from allocation_clock import positive
from refresh_control import TZ, trading


def slot(now):
    t=now.astimezone(TZ)
    return t.date().isoformat() if trading(t.date()) and '15:05'<=t.strftime('%H:%M')<'21:00' else ''


def reason(bars,day):
    match=[b for b in bars if b['datetime']==day]
    if not match:return '日线未到'
    if len(match)!=1:return '日线重复'
    b=match[0]
    if not positive(b.get('settle')):return '结算价待核'
    if (not all(positive(b.get(k)) for k in ('open','high','low','close'))
            or not b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']):
        return '开高低收异常'
    return ''


def path(symbol,now):
    base=os.environ.get('CLOSE_BATCH_DIR')
    if base and re.fullmatch('[A-Z]+0',symbol) and (day:=slot(now)):
        return Path(base)/day/(symbol+'.json')


def validate(series,day):
    if len(series)<60 or series[-1]['datetime']!=day or reason(series,day):
        raise ValueError('日线批次不足、日期或价格不合格')


def cached(symbol,now):
    f=path(symbol,now)
    if not f or not f.is_file():return None
    try:
        rec=json.loads(f.read_bytes());observed=datetime.fromisoformat(rec['retrieved_at'])
        if (rec['symbol']!=symbol or observed.tzinfo is None or observed>now
                or slot(observed)!=slot(now) or rec['source']!='sina_daily'):return None
        validate(rec['bars'],slot(now))
        return rec
    except (OSError,ValueError,KeyError,IndexError,TypeError):return None


def save(symbol,now,series):
    f=path(symbol,now)
    if not f:return
    validate(series,slot(now))
    from momentum_monitor import atomic_json
    atomic_json(f,dict(symbol=symbol,source='sina_daily',retrieved_at=now.isoformat(timespec='seconds'),bars=series))


def retry_daily(symbol,now):
    """Try the same Sina day feed without the CDN timestamp, once per laggard."""
    from momentum_monitor import SINA_DAILY_ENDPOINT,request_text,parse_sina_rows
    from http.client import HTTPException
    if not path(symbol,now):return False
    key=now.strftime('%Y_%m_%d')
    url=SINA_DAILY_ENDPOINT.format(variable=symbol+key)+f'?symbol={symbol}&type={key}'
    try:
        series=parse_sina_rows(request_text(url,attempts=1),60,'日')
        validate(series,slot(now))
        save(symbol,now,series)
        return True
    except (OSError,HTTPException,ValueError,TypeError,KeyError,IndexError,RuntimeError):
        return False


def digest(cfg,now):
    result=hashlib.sha256()
    for a in cfg['assets']:
        symbol=a['symbol']
        rec=cached(symbol,now)
        if not rec:return ''
        result.update(json.dumps([symbol,rec['bars']],sort_keys=True,allow_nan=False).encode())
    return result.hexdigest()


def check_snapshot(assets,cfg,now):
    """Fail before saving a mixed close, not after it has reached an account."""
    by_symbol={a['symbol']:a for a in assets}
    bad=[]
    for a in cfg['assets']:
        s=a['symbol']
        rec=cached(s,now)
        actual=by_symbol.get(s,{})
        if not rec or any(actual.get('daily_'+key)!=rec['bars'][-1][field]
                          for key,field in (('date','datetime'),('open','open'),('high','high'),('low','low'),
                                            ('close','close'),('settle','settle'))):
            bad.append(s)
    if bad:raise ValueError('扫描与收盘预检不一致：'+','.join(bad))


if __name__=='__main__':
    import sys
    from momentum_monitor import load_config
    now=datetime.now(TZ)
    if sys.argv[1]=='slot':print(slot(now))
    elif sys.argv[1]=='verify':
        cfg=load_config()
        if slot(now) and not digest(cfg,now):
            from tools.close_clock import ready
            ready(cfg,now)
        if not sys.argv[2] or digest(cfg,now)!=sys.argv[2]:
            raise SystemExit('日 K 批次缺失或与预检不一致；不以旧数据重算')
        print('已核实收盘输入批次',len(cfg['assets']),slot(now))
