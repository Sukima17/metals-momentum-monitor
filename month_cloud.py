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


def close(directory, now, allow_partial=False):
    day = now.date().isoformat()
    previous = read(directory/'report.json')
    verify(previous)
    seal=ROOT/'frozen'/START/POLICY/(previous['seals'][-1][0]+'.json')
    last=read(seal)
    if last['sealed_at']!=previous['seals'][-1][1] or any(
            last['world'][acct]!=entry['books'] for acct,entry in previous['results']['strict'].items()):
        raise ValueError('stored forward checkpoint does not match public report')
    if not session_next(day) or not '15:05' <= now.strftime('%H:%M') < '20:55':
        print('Outside verified close window; keeping', previous['asof'])
        return
    if previous['asof'] == day and previous['seals'][-1][0] == day:
        print('Already sealed', day)
        return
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


def collect_open(now, hour):
    slot = opening_slot(now, hour)
    if slot is None:
        print('No verified trading session');return
    anchor,day=slot
    before=(anchor-now).total_seconds()
    if before>30*60 or before < -30:
        print('Missed opening window; no substitute quotes.');return
    sleep(max(0,before+1))
    def fetch(r):
        try:return r,capture(r,anchor,day)
        except Exception as err:return r,str(err)[:120]
    with ThreadPoolExecutor(10) as ex:
        print('Opening evidence:',list(ex.map(fetch,ASSETS)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=('close','open-day','open-night','verify'))
    p.add_argument('directory',type=Path)
    p.add_argument('--allow-partial',action='store_true')
    a=p.parse_args()
    if a.task=='verify':
        verify(read(a.directory/'report.json'))
    elif ROOT.resolve()!=(a.directory/'evidence').resolve():
        raise SystemExit('Refusing to write outside the isolated evidence checkout')
    elif a.task=='close':
        close(a.directory,datetime.now(TZ),a.allow_partial)
    else:
        collect_open(datetime.now(TZ),9 if a.task=='open-day' else 21)
