"""Read-only, date-scoped overview. Only the quotes ref may receive this file."""
import base64
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import momentum_monitor as monitor
import overview_reader as research
from allocation_clock import positive, session_next
from intraday_prices import REF, TZ
from move_watch import expected_ends
from tools import close_batch

FILE = 'overview-stage.json'


def choose(symbol, now, raw, quote):
    """Choose an actual daily close, else an independently verified session aggregate."""
    day = close_batch.slot(now)
    if not day:
        return None
    before = [b for b in raw if b['datetime'] < day]
    if not before or session_next(before[-1]['datetime']) != day:
        return None
    previous = before[-1]['datetime']
    if now.astimezone(TZ).strftime('%H:%M') >= '15:15' and not close_batch.reason(raw, day):
        return 'individual', before + [next(b for b in raw if b['datetime'] == day)]
    v = quote.get('live_daily') or {}
    end = day + ' 15:00:00'
    count = len(expected_ends(previous, day, symbol[:-1]))
    if not (v.get('status') == 'close_observed' and v.get('provisional') is True
            and v.get('source_mode') == 'derived_from_real_5m' and v.get('date') == day
            and v.get('confirmed_date') == previous and quote.get('bar_time') == v.get('as_of') == end
            and count and v.get('observations') == count and quote.get('price') == v.get('close')
            and all(positive(v.get(k)) for k in research.KEYS)
            and v['low'] <= min(v['open'], v['close']) <= max(v['open'], v['close']) <= v['high']):
        return None
    return 'provisional', before + [dict(datetime=day, **{k: v[k] for k in research.KEYS})]


def project(asset, cfg, now, kind, bars):
    history, quality = monitor.prepare_bars(bars, asset, now, 'daily')
    if quality['duplicate_bars_removed'] or len(history) < 205:
        raise ValueError('历史重复或预热不足')
    daily = history[-600:]
    day = daily[-1]['datetime']
    if day != close_batch.slot(now):
        raise ValueError('非本日收盘')
    strategies = monitor.compare_strategies(daily, [], asset, cfg, extended_daily=history)
    selected = monitor.select_asset_strategy(strategies, cfg)
    ff = monitor.daily_four_factor(daily, len(daily)-1, cfg)
    vol = monitor.volatility_position_control(daily, int(cfg['atr_period']))
    model = dict(asset, daily_date=day, long_count=ff['long_count'], short_count=ff['short_count'],
                 strategy_selection=selected, trend_quality=monitor.trend_quality_snapshot(daily),
                 volatility_control=vol)
    result = research.describe(model, daily)
    result.update(stage=kind, date=day, symbol=asset['symbol'], close=daily[-1]['close'],
                  main=research.consensus(daily, asset['tick'], day), note=vol.get('note'))
    return result

def build(cfg, now, quotes, previous):
    day = close_batch.slot(now)
    if not day:
        raise ValueError('非日盘收盘窗口')
    prior = previous.get('rows', {}) if previous.get('day') == day and previous.get('schema') == 1 else {}

    def one(asset):
        key, symbol = asset['id'], asset['symbol']
        old = prior.get(key)
        if old and (old.get('date') != day or old.get('symbol') != symbol):
            old = None
        if old and old['stage'] == 'individual':
            return key, old
        try:
            rec = close_batch.cached(symbol, now)
            q = quotes.get(symbol, {})
            if rec:
                raw = rec['bars']
            elif old or (q.get('live_daily') or {}).get('date') != day:
                return key, old
            else:
                # One warmup per new 15:00 candle. Never write to the official input cache.
                raw = monitor.fetch_sina_daily_bars(symbol, now)
            chosen = choose(symbol, now, raw, q)
            if chosen and (not old or chosen[0] == 'individual'):
                return key, project(asset, cfg, now, *chosen)
        except (OSError, RuntimeError, *research.UNKNOWN) as exc:
            print('::warning::单品种研究未就绪', symbol, type(exc).__name__, str(exc)[:100])
        return key, old

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = {k: v for k, v in pool.map(one, cfg['assets']) if v}
    return dict(schema=1, day=day, rows=rows)


def read(name):
    path = f'repos/{os.environ["GITHUB_REPOSITORY"]}/contents/{name}'
    result = subprocess.run(['gh', 'api', path + '?ref=' + REF], capture_output=True)
    if result.returncode and name == FILE and b'HTTP 404' in result.stderr:
        return {}, None
    result.check_returncode()
    obj = json.loads(result.stdout)
    return json.loads(base64.b64decode(obj['content'])), obj['sha']


def publish(now):
    if not close_batch.slot(now):
        return
    previous, sha = read(FILE)
    quotes, _ = read('quotes.json')
    data = build(monitor.load_config(), now, quotes['rows'], previous)
    rows = data['rows']
    n = sum(r['stage'] == 'individual' for r in rows.values())
    print(data['day'], '单品种确认', n, '收盘初判', len(rows)-n, '仅供研究')
    if not rows or (previous.get('day') == data['day'] and previous.get('rows') == rows) or previous.get('day', '') > data['day']:
        return
    data['published_at'] = datetime.now(TZ).isoformat(timespec='seconds')
    body = dict(branch=REF, message='Refresh research observations only [skip ci]',
                content=base64.b64encode(json.dumps(data, ensure_ascii=False, allow_nan=False).encode()).decode())
    if sha:
        body['sha'] = sha
    subprocess.run(['gh', 'api', '-X', 'PUT', f'repos/{os.environ["GITHUB_REPOSITORY"]}/contents/{FILE}',
                    '--input', '-', '--silent'], input=json.dumps(body).encode(), check=True)


if __name__ == '__main__':
    publish(datetime.now(TZ))
