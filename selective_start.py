"""One disclosed initial balance for the two simulated challengers only."""
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path

from allocation_clock import exact_bar

SIGNAL = '2026-12-14'
DAY = '2026-12-15'
PARENT = '13e7ffb50b8bbf60996f7fc7d6ed1bf7c9d3b8a9eb55da7b554278f77f30bfa4'
HISTORY = 'b80e60f5c17b59215b3bbec56cecbb59dc516dcb5bdfc1fdb65113c927297284'
MARKET = 'dfb626bc33805d72443b39840afc9c3ac254358bafb40af7e4ceb10460c04f5a'
OVERVIEW = '80561ad781161fca42be27aff83281b0109d82fe304ab308cc2fc69f0291bc7e'
NIGHT = {'CU0': 90910, 'AL0': 18740, 'ZN0': 23050}
PRICES = {**NIGHT, 'LC0': 84940, 'PT0': 315.80}
MATCH = {'CU0':'CU2701','AL0':'AL2702','ZN0':'ZN2701','LC0':'LC2705','PT0':'PT2702'}
VERIFIED = DAY+'T09:09:26+08:00'
HOME = 'overview_method_v1'
FOUR = 'overview_four_v1'
CAPITAL = 10_000_000
LOTS = {HOME: {'CU0': -12, 'AL0': -51, 'ZN0': -54, 'LC0': -23, 'PT0': -8},
        FOUR: {'CU0': -16, 'AL0': -81, 'ZN0': -72}}
INPUT_SHA = '9360af2c04295119787176e9d7c4a14e90e6850bed8b77bde3a750c2f87c12fe'


def registration(stamp, cfg):
    import momentum_monitor as engine
    reviewed = json.loads((Path(__file__).parent / 'data/selective-start-20261215.json').read_bytes())
    content = json.dumps(reviewed, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    if hashlib.sha256(content).hexdigest() != INPUT_SHA:
        raise ValueError('12/14 收盘定仓输入校验失败')
    if cfg['commission_per_side_bps'] != 1.2 or cfg['slippage_ticks_per_side'] != 1:
        raise ValueError('起始仓成本参数不符')
    specs = {item['symbol']: item for item in cfg['assets'] if item['id'] in cfg['paper_asset_ids']}
    for model, entries in reviewed.items():
        if {symbol: row['target_lots'] for symbol, row in entries.items()} != LOTS[model]:
            raise ValueError('起始仓与已核准手数不符')
        for symbol, row in entries.items():
            spec = specs[symbol]
            night = symbol in NIGHT
            if spec['exchange'] != ('SHFE' if night else 'GFEX'):
                raise ValueError('交易时段不符 '+symbol)
            row.update(signal_date=SIGNAL, indicator_date=SIGNAL, execution_date=DAY,
                       plan_id=f'initial:{model}:{DAY}:{symbol}', registered_at=stamp,
                       symbol=symbol, asset=spec['name'], asset_id=spec['id'], multiplier=spec['multiplier'],
                       tick=spec['tick'], margin_rate=engine.simulation_margin_rate(spec),
                       reference_at=SIGNAL+'T21:00:00+08:00' if night else DAY+'T09:00:00+08:00',
                       fill_basis='retrospective_open' if night else 'initial_day_open',
                       price_source='新浪主连 nf_ 开盘字段；新浪分月表 open 同源交叉核对',
                       checked_contract=MATCH[symbol], quote_at=DAY+'T09:08:39+08:00',
                       table_at=DAY+'T09:09:25+08:00' if symbol=='PT0' else VERIFIED)
            if not night:
                row['reason']='日盘模拟起始仓 · 事后补录 · '+row['votes']['label']
            price_leg(row, PRICES[symbol])
    books = {model: opening_wallet(model, reviewed[model], stamp) for model in LOTS}
    return dict(trading_day=DAY, parent_sha=PARENT, registered_at=stamp, signal_day=SIGNAL,
                market_sha=MARKET, overview_sha=OVERVIEW, input_sha=INPUT_SHA, accounts=reviewed, books=books)


def price_leg(row, price):
    if price<=0 or not math.isclose(price/row['tick'],round(price/row['tick']),rel_tol=0,abs_tol=1e-7):
        raise ValueError('起始开盘价不符合跳动单位 '+row['symbol'])
    units = abs(row['target_lots']) * row['multiplier']
    row.update(price=price, commission=units * price * .00012, slippage=units * row['tick'])
    row['costs_cny'] = row['commission'] + row['slippage']


def opening_wallet(model, entries, stamp):
    """Opening positions, not retroactive instructions. The normal engine next marks these to close."""
    name = {HOME:'操作总览适配择优盘',FOUR:'四法趋势共识择优盘'}[model]
    costs = sum(row['costs_cny'] for row in entries.values())
    prices = {s:r['price'] for s,r in entries.items()}
    times = {s:r['reference_at'] for s,r in entries.items()}
    fills, lines, ledgers = [], [], {}
    for s, row in entries.items():
        n, cost = row['target_lots'], row['costs_cny']
        fills.append(dict(row, time=stamp, strategy_key='allocation_portfolio_v1', strategy=name,
                          from_lots=0,to_lots=n,from_position=0,to_position=n,bar_time=times[s],
                          target_weight_pct=row['target_weight']*100,price_source_date=DAY,
                          reason='initial_balance',initial_balance=True,allocation_reason=row['reason'],
                          strategy_votes=row['votes'],stop_before_fill=None,stop_after_fill=row['stop_price']))
        lines.append(dict(symbol=s,date=DAY,time=stamp,kind='initial',side=-1,previous=None,
                          price=row['stop_price'],basis=row['stop_basis']))
        ledgers[s]=dict(asset=row['asset'],asset_id=row['asset_id'],symbol=s,started_at=stamp,
                        cumulative_pnl=-cost,history=[dict(time=stamp,date=DAY,bar_time=times[s],pnl=-cost,cumulative_pnl=-cost)])
    return dict(name=name,initial_cash=CAPITAL,equity=CAPITAL-costs,started_at=stamp,positions=LOTS[model].copy(),
                last_prices=prices,last_bars=times,entry_prices=prices.copy(),entry_times=times.copy(),
                history=[dict(time=stamp,equity=CAPITAL-costs,pnl=0.,costs=costs,confirmed_date=DAY,initial_balance=True)],
                change_history=fills,trades=len(fills),active_stops={s:r['stop_price'] for s,r in entries.items()},
                stop_set_dates={s:SIGNAL for s in entries},stop_line_history=lines,asset_ledgers=ledgers,
                position_reasons=entries,pending_targets={},rule_version='margin_budget_v3',
                stop_confirmation_version='daily_close_next_open_v1')


def resolve(record, model, assets):
    by_symbol = {item['symbol']: item for item in assets}
    for symbol in record['accounts'][model]:
        asset = by_symbol[symbol]
        bar = exact_bar(asset, DAY)
        if not bar or asset['daily_date'] != DAY or asset['daily_open'] != bar['open'] or asset['price'] != bar['close']:
            raise ValueError('缺少 12/15 确认日线 '+symbol)
    return record['books'][model]


def prepare(folder, head, cfg, now, read_only=False):
    path = folder / 'starts' / (DAY + '.json')
    if head['day'] != SIGNAL or not cfg.get('trio_forward_approved_at'):
        return None
    if (head['state_sha'] != PARENT or head['history_sha'] != HISTORY or head['stage'] != 'marked'
            or head.get('frozen_at') or head.get('frozen_portfolio') != 0):
        raise ValueError('起始仓未匹配已核验的 12/14 盯市回执')
    if not path.exists() and read_only:
        return None
    existing = json.loads(path.read_bytes()) if path.exists() else None
    stamp = existing['registered_at'] if existing else now.isoformat(timespec='seconds')
    if not datetime.fromisoformat(VERIFIED) <= datetime.fromisoformat(stamp) <= now:
        raise ValueError('起始仓登记时间异常')
    record = registration(stamp, cfg)
    if existing is not None:
        if existing != record:
            raise ValueError('起始仓登记内容被改动，禁止重置')
    else:
        path.parent.mkdir(exist_ok=True)
        with path.open('x', encoding='utf8') as stream:
            json.dump(record, stream, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
    return record
