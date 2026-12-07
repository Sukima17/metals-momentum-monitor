"""Confirmed outright closes for the style dashboard's nearby calendar spread."""
import json
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo

from momentum_monitor import STATE_DIR, atomic_json, cache_style_leg, fetch_sina_daily_bars

CACHE = STATE_DIR / "raw/style-legs"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def close_cutoff(now):
    local = now.astimezone(SHANGHAI)
    today = local.date()
    if (local.hour, local.minute) < (15, 5):
        today = date.fromordinal(today.toordinal() - 1)
    return today.isoformat()


def pair_for_day(symbol, exchange, day, calendar):
    # SHFE contracts normally expire on the 15th (rolled forward to a session).
    # DCE, CZCE and GFEX contracts in this universe expire on session ten.
    start = bisect_left(calendar, day[:7] + "-01")
    before = calendar[start:bisect_left(calendar, day)]
    rolled = any(d[-2:] >= "15" for d in before) if exchange == "SHFE" else len(before) >= 10
    y, m = int(day[:4]), int(day[5:7])
    offset = 12*y + m-1 + int(rolled)
    def contract(n):
        year, month = divmod(n, 12)
        return f"{symbol[:-1]}{year%100:02}{month+1:02}"
    return [contract(offset), contract(offset+1)]


def contract_closes(required, now, offline):
    def load(item):
        code, days = item
        path = CACHE / (code + ".json")
        data = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
        previous = datetime.fromisoformat(data["_checked"]) if "_checked" in data else None
        fresh = previous and close_cutoff(previous)==close_cutoff(now) and (now-previous).total_seconds()<3600
        if not offline and not fresh and any(d not in data for d in days):
            try:
                bars = fetch_sina_daily_bars(code, now, minimum=1)
                cache_style_leg(code, bars, now)
                if path.exists():
                    data = json.loads(path.read_text(encoding="utf8"))
                observed = sorted(b["datetime"][:10] for b in bars)
                # An interior session absent from a mature contract tape has no
                # qualifying close. A recent or trailing gap stays retryable.
                for d in days:
                    if d not in data and observed[0]<=d<observed[-1] and (now.date()-date.fromisoformat(d)).days>7:
                        data[d] = None
                atomic_json(path,data)
            except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
                print(f"{code} close request: {exc}", flush=True)
        return code, data
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(load, sorted(required.items())))


def collect_pairs(wanted, venues, calendar, now, offline=False):
    required = defaultdict(set)
    pairs = {}
    for sym, days in wanted.items():
        for day in days:
            pair = pair_for_day(sym, venues[sym], day, calendar)
            pairs[sym, day] = pair
            for code in pair:
                required[code].add(day)
    closes = contract_closes(required, now, offline)
    result = {}
    for (sym, day), (a,b) in pairs.items():
        n, f = closes[a].get(day), closes[b].get(day)
        if n is not None and f is not None:
            result[sym,day] = [a,b,n,f]
    return result
