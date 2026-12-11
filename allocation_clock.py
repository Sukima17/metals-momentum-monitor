"""Date-safe order processing helpers, for the selective book only."""
from datetime import date,timedelta
from contextlib import contextmanager
import math,os
# SHFE/GFEX domestic trading calendar, weekends including make-up working weekends are closed.
# Closed business dates; no guessed new-year session. See README for annual maintenance.
HOLIDAYS={2026:{'01-01','01-02','02-16','02-17','02-18','02-19','02-20','02-23','04-06','05-01','05-04','05-05','06-19','09-25','10-01','10-02','10-05','10-06','10-07'}}
# Standard weekday sessions per SHFE trading rules, subject to special exchange notices:
# https://www.shfe.cn/regulation/exchangerules/rules/202606/t20260603_831934.html
# 2027 national closure dates (weekend make-up workdays remain closed):
# https://www.forestry.gov.cn/lyj/1/szxx/20261105/695102.html
HOLIDAYS[2027]={'01-01','02-05','02-08','02-09','02-10','02-11','02-12',
                '04-05','05-03','05-04','05-05','06-09','09-15','10-01','10-04','10-05','10-06','10-07'}
def session_next(signal):
    try:d=date.fromisoformat(signal)
    except (ValueError,TypeError):return None
    if d.year not in HOLIDAYS or d.weekday()>4 or d.isoformat()[5:] in HOLIDAYS[d.year]:return None
    while True:
        d+=timedelta(days=1)
        if d.year not in HOLIDAYS:return None
        if d.weekday()<5 and d.isoformat()[5:] not in HOLIDAYS[d.year]:return d.isoformat()
def close_available(day,when):
    if not day:return False
    from datetime import datetime
    from zoneinfo import ZoneInfo
    local=ZoneInfo('Asia/Shanghai')
    stamp=when.replace(tzinfo=local) if when.tzinfo is None else when.astimezone(local)
    return stamp>=datetime.fromisoformat(day+'T15:05:00').replace(tzinfo=local)
def freeze_timely(day,due,when,assets):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz=ZoneInfo("Asia/Shanghai")
    now=when.replace(tzinfo=tz) if when.tzinfo is None else when.astimezone(tz)
    # Never reconstruct a NEW portfolio intention after the next open. Existing
    # previously frozen lots can be matched later against their exact dated bar.
    # All SHFE metals here have night trading; before a holiday the night is closed.
    d=date.fromisoformat(day);n=d+timedelta(days=1)
    while n.weekday()>4:n+=timedelta(days=1)
    has_night=any(a.get('exchange')=='SHFE' for a in assets)
    stamp=day+'T21:00' if has_night and n.isoformat()==due else due+'T09:00'
    return close_available(day,when) and now<datetime.fromisoformat(stamp).replace(tzinfo=tz)
def positive(v):
    try:return not isinstance(v,bool) and math.isfinite(float(v)) and float(v)>0
    except (ValueError,TypeError):return False
def exact_bar(asset,day):
    if not day or day>str(asset.get('daily_date',''))[:10]:return None
    bars=[r for r in asset.get('daily_candles',[]) if r.get('date')==day]
    if len(bars)!=1:return None
    b=bars[0]
    if not all(positive(b.get(k)) for k in ('open','high','low','close')):return None
    if not (b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']):return None
    if day==str(asset.get('daily_date',''))[:10]:
        for k in ('open','close'):
            if asset.get('daily_'+k) is not None and asset['daily_'+k]!=b[k]:return None
    return b
@contextmanager
def book_lock(path):
    """Cross-process guard for the read -> update -> atomic replace cycle."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.with_suffix('.allocation.lock').open('a+b') as f:
        if os.name=='nt':
            import msvcrt
            if not f.seek(0,2):f.write(b'0');f.flush()
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX)
            try:yield
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
