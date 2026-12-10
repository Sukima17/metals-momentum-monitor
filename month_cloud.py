"""Isolated forward book publisher. A missed opening is never replayed from late quotes."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from time import sleep

from allocation_clock import session_next
from month_data import ASSETS, CFG, ROOT, TZ, live_chain, write_once
from month_open_capture import capture
from month_shadow import run

BASE = '2026-12-08'
START = '2026-11-09'
POLICY = 'eff64daace15a72d'  # policy of the already frozen, reviewed first close


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def verify(report, previous=None):
    if report['policy'] != POLICY or not report['seals'] or report['seals'][0][0] != BASE:
        raise ValueError('missing original forward checkpoint or changed policy')
    if set(report['roots']) != set(ASSETS) or len(report['pool']) != len(CFG['paper_asset_ids']):
        raise ValueError('incomplete account coverage')
    if previous and (report['asof'] < previous['asof'] or report['seals'][:len(previous['seals'])] != previous['seals']):
        raise ValueError('refusing to rewind confirmed forward book')
    for mode, entries in report['results'].items():
        if set(entries) != {'portfolio', *ASSETS}:
            raise ValueError('missing account')
        for acct, entry in entries.items():
            for side, book in entry['books'].items():
                if mode != 'strict':
                    continue
                ids = [leg['id'] for leg in book['fills']]
                if len(set(ids)) != len(ids):
                    raise ValueError('duplicate fill')
                if previous:
                    prior = previous['results'][mode][acct]['books'][side]['fills']
                    if book['fills'][:len(prior)] != prior:
                        raise ValueError('sealed fills changed')
    if set(report['results']) != {'indicative','strict'}:
        raise ValueError('missing ledger mode')


def close(directory, now, allow_partial=False, expected_day=None):
    day = now.date().isoformat()
    previous = read(directory/'report.json')
    verify(previous)
    seal=ROOT/'frozen'/START/POLICY/(previous['seals'][-1][0]+'.json')
    last=read(seal)
    if last['sealed_at']!=previous['seals'][-1][1] or any(
            last['world'][acct]!=entry['books'] for acct,entry in previous['results']['strict'].items()):
        raise ValueError('stored forward checkpoint does not match public report')
    if expected_day and expected_day!=day:
        raise RuntimeError('错过指定交易日的收盘窗口；不回填冻结单：'+expected_day)
    if previous['asof'] == day and previous['seals'][-1][0] == day:
        print('Already sealed', day)
        return
    if not session_next(day) or not '15:05' <= now.strftime('%H:%M') < '20:55':
        raise RuntimeError('不在可核实收盘窗口；仍为 '+previous['asof'])
    def fetch(r):
        try: return r, live_chain(r, day, now)
        except Exception as err: return r, str(err)[:120]
    with ThreadPoolExecutor(3) as ex:
        print(list(ex.map(fetch, ASSETS)), flush=True)
    args = argparse.Namespace(asof=day,vintage=day,start=START,quotes=None,caps=None,archive=directory/'archive',
                              fetch=True,fetch_from=day,seal=True,require_complete=not allow_partial)
    if not (ROOT/'chains'/day).is_dir():
        raise ValueError('No current dated chain; retaining last published close')
    os.environ['MONTH_SHADOW_REQUIRE_FRESH']='1'
    result = run(args)
    verify(result,previous)
    if result['asof'] != day or result['seals'][-1][0] != day:
        raise ValueError('No confirmed close for this session')
    path=directory/'report.json'
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
    tmp.replace(path)
    print('Confirmed:',day,'seals:',len(result['seals']),'accounts:',len(result['results']['strict']))


def opening_slot(now, hour):
    anchor=now.replace(hour=hour,minute=0,second=0,microsecond=0)
    day=anchor.date().isoformat()
    due=session_next(day)
    if not due:
        return None
    if hour==21:
        after=anchor.date()+timedelta(days=1)
        while after.weekday()>4: after+=timedelta(days=1)
        if after.isoformat()!=due: return None  # no assumed night before a holiday
    return anchor, due if hour==21 else day


def collect_open(now, hour, expected_day=None, directory=None):
    from refresh_control import trading
    if trading(now.date()) and not session_next(now.date().isoformat()):
        raise RuntimeError('下一个交易日尚未核实，不能把开盘取证标记为完成')
    if expected_day and expected_day!=now.date().isoformat():
        raise RuntimeError('错过指定日期的开盘窗口，不转用次日行情')
    slot = opening_slot(now, hour)
    if slot is None:
        print('No verified trading session');return
    anchor,day=slot
    folder=ROOT/'opening'/day
    legs={}
    official=directory/'official/public-paper.json' if directory else None
    if official and official.is_file():
        paper=read(official)
        for a in paper['positions']+paper['individual_forced']['accounts']:
            order=a.get('frozen_plan')
            if order and order.get('execution_date','9999')<=day:
                root=a['symbol'][:-1]
                legs.setdefault(root,set()).update(s for s in (a.get('contract'),order.get('contract')) if s)
    def saved(r):
        path=folder/(r+'-'+anchor.strftime('%Y%m%d%H%M')+'.json')
        if not path.is_file():return False
        syms={q.get('contract') for q in read(path).get('quotes',[]) if q.get('trade_date')==day and
              q.get('event')=='session_open' and q.get('timestamp','')[:16]==anchor.isoformat()[:16]}
        return bool(syms) and legs.get(r,set())<=syms
    from move_watch import expected_ends
    # Same product/session calendar as the existing intraday monitor. A real quote
    # for another month of the same root is not coverage for the frozen contract.
    night_bar=(anchor+timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')
    required={r for r in ASSETS if hour==9 or night_bar in expected_ends(anchor.date().isoformat(),day,r)}
    if required and all(saved(r) for r in required):
        print('Opening already archived:',day,hour);return
    before=(anchor-now).total_seconds()
    if before>30*60 or before < -30:
        raise RuntimeError('错过开盘窗口；未以迟到报价代替：'+anchor.isoformat())
    sleep(max(0,before+1))
    def fetch(r):
        try:return r,capture(r,anchor,day)
        except Exception as err:return r,str(err)[:120]
    with ThreadPoolExecutor(len(ASSETS)) as ex:
        result=list(ex.map(fetch,ASSETS))
    missing=sorted(r for r in required if not saved(r))
    print('Opening evidence:',result,flush=True)
    if missing:raise RuntimeError('开盘取证不完整；已取得的证据保留，缺：'+','.join(missing))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=('close','open-day','open-night','verify'))
    p.add_argument('directory',type=Path)
    p.add_argument('--allow-partial',action='store_true')
    p.add_argument('--expected-day',help='Intended Shanghai calendar date, not a later retry date')
    a=p.parse_args()
    if a.task=='verify':
        verify(read(a.directory/'report.json'))
    elif ROOT.resolve()!=(a.directory/'evidence').resolve():
        raise SystemExit('Refusing to write outside the isolated evidence checkout')
    elif a.task=='close':
        close(a.directory,datetime.now(TZ),a.allow_partial,a.expected_day)
    else:
        collect_open(datetime.now(TZ),9 if a.task=='open-day' else 21,a.expected_day,a.directory)
