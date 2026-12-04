"""Build the close-only CTA research page from the monitor cache and Sina CFD quotes."""

import argparse
import json
import math
import os
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from momentum_monitor import DIST, STATE_DIR, atomic_json, ema, load_config, request_text


SHANGHAI = ZoneInfo("Asia/Shanghai")
GLOBAL_API = "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_S{key}=/GlobalFuturesService.getGlobalFuturesDailyKLine"
FOREIGN = (
    ("CAD", "伦铜", "LME"), ("AHD", "伦铝", "LME"), ("PBD", "伦铅", "LME"),
    ("ZSD", "伦锌", "LME"), ("NID", "伦镍", "LME"), ("SND", "伦锡", "LME"),
    ("HG", "美铜", "COMEX"), ("GC", "纽约金", "COMEX"), ("SI", "纽约银", "COMEX"),
    ("XPT", "纽约铂", "NYMEX"), ("XPD", "纽约钯", "NYMEX"),
)
EMA_SPANS = ((8, 32), (16, 64), (32, 128))
MOMENTUM_WINDOWS = (20, 60, 120)
CHANNEL_WINDOWS = ((20, 10), (55, 20))
RULES = ([f"均线 {a}/{b}" for a, b in EMA_SPANS]
         + [f"动量 {n}日" for n in MOMENTUM_WINDOWS]
         + [f"通道 {a}/{b}" for a, b in CHANNEL_WINDOWS])
HISTORY = 126


def market_registry():
    assets = [{k: a[k] for k in ("symbol", "name", "exchange", "sector", "unit")}
              for a in load_config()["assets"] if a["provider"] == "sina"]
    for a in assets:
        a.update(basis="主连", zone="Asia/Shanghai")
    for symbol, name, venue in FOREIGN:
        precious = symbol in {"GC", "SI", "XPT", "XPD"}
        assets.append(dict(symbol=symbol, name=name, exchange=venue, basis="CFD",
                           sector="precious" if precious else "nonferrous",
                           unit="美元/盎司" if precious else "美分/磅" if symbol == "HG" else "美元/吨",
                           zone="Europe/London" if venue == "LME" else "America/New_York"))
    assets.extend([
        dict(symbol="FEF",name="新交所铁矿石",exchange="SGX",basis="境外连续报价",sector="ferrous",unit="美元/吨",zone="Asia/Singapore"),
        dict(symbol="HRC",name="美国热卷",exchange="COMEX",basis="期货连续",sector="ferrous",unit="美元/短吨",zone="America/New_York"),
    ])
    return assets


def closed_through(asset, timestamp):
    local = timestamp.astimezone(ZoneInfo(asset["zone"]))
    if asset["basis"] == "主连" and local.time() >= time(15, 5):
        return local.date()
    # Keep a buffer after the NY futures session and wait for midnight in London.
    if asset["zone"] == "America/New_York" and local.time() >= time(18):
        return local.date()
    return local.date() - timedelta(days=1)


def read_quotes(asset, now, offline):
    symbol = asset["symbol"]
    if asset["basis"] == "主连":
        path = STATE_DIR / "raw" / f"{symbol}_daily.json"
        return json.loads(path.read_text(encoding="utf8")), "工作台日线缓存"
    path = STATE_DIR / "raw" / "cta-foreign" / f"{symbol}.json"
    cached = json.loads(path.read_text(encoding="utf8")) if path.exists() else None
    if cached:
        retrieved = datetime.fromisoformat(cached["retrieved_at"])
        target = closed_through(asset, now)
        latest = max((b["date"] for b in cached["bars"]), default="")
        current = closed_through(asset, retrieved) == target and latest >= target.isoformat()
        if offline or current or now - retrieved < timedelta(minutes=30):
            return cached, "外盘日线缓存"
    if offline:
        raise ValueError("缺少外盘日线缓存")
    key = f"{now.year}_{now.month}_{now.day}"
    url = GLOBAL_API.format(key=key) + "?" + urlencode(dict(symbol=symbol, _=key, source="web"))
    try:
        if symbol=="HRC":
            url="https://query1.finance.yahoo.com/v8/finance/chart/HRC%3DF?range=2y&interval=1d"
            data=json.loads(request_text(url))["chart"]["result"][0]
            if data["meta"]["symbol"]!="HRC=F":
                raise ValueError("热卷行情代码不符")
            zone=ZoneInfo(data["meta"]["exchangeTimezoneName"])
            bars=[dict(date=datetime.fromtimestamp(t,zone).date().isoformat(),close=c)
                  for t,c in zip(data["timestamp"],data["indicators"]["quote"][0]["close"],strict=True) if c is not None]
        else:
            raw = request_text(url)
            bars = json.loads(raw[raw.index("["):raw.rindex("]") + 1])
        if not bars or not any(float(row["close"] or 0) > 0 for row in bars):
            raise ValueError("外盘日线为空")
        record = dict(symbol=symbol, url=url, retrieved_at=now.isoformat(timespec="seconds"), bars=bars)
        if cached and max(b["date"] for b in bars) < max(b["date"] for b in cached["bars"]):
            return cached, "源日期回退，使用上次缓存"
        atomic_json(path, record)
        return record, "外盘日线"
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        if cached:
            return cached, "更新失败，使用上次缓存"
        raise


def observed_closes(record, cutoff):
    by_date = {}
    for row in record["bars"]:
        day = date.fromisoformat(row.get("date") or row["datetime"][:10])
        if day > cutoff or day.weekday() >= 5:
            continue
        close = float(row["close"])
        if not math.isfinite(close) or close <= 0:
            raise ValueError(f"{day} 收盘价无效")
        if day in by_date and by_date[day] != close:
            raise ValueError(f"{day} 收盘价冲突")
        by_date[day] = close
    return [(day.isoformat(), by_date[day]) for day in sorted(by_date)]


def direction(value, neutral=0):
    return int(value > neutral) - int(value < -neutral)


def positions(observations, *, history=HISTORY):
    closes = [close for _, close in observations]
    if len(closes) < 128:
        return []
    avgs = {n: ema(closes, n) for pair in EMA_SPANS for n in pair}
    changes = [b - a for a, b in zip(closes, closes[1:])]
    channel = [0] * len(CHANNEL_WINDOWS)
    rows = []
    for i, (day, close) in enumerate(observations):
        for k, (enter, leave) in enumerate(CHANNEL_WINDOWS):
            if i < enter:
                continue
            entry, exit_window = closes[i-enter:i], closes[i-leave:i]
            if close > max(entry):
                channel[k] = 1
            elif close < min(entry):
                channel[k] = -1
            elif ((channel[k] == 1 and close < min(exit_window))
                  or (channel[k] == -1 and close > max(exit_window))):
                channel[k] = 0
        if i < 127:
            continue
        deadband = 0.5 * statistics.pstdev(changes[i-20:i])
        votes = [direction(avgs[a][i] - avgs[b][i], deadband) for a, b in EMA_SPANS]
        votes.extend(direction(close - closes[i-n]) for n in MOMENTUM_WINDOWS)
        votes.extend(channel)
        net = 100 * sum(votes) / len(votes)
        rows.append(dict(date=day, close=close, net=net, votes=votes,
                         prior=rows[-1]["date"] if rows else None,
                         change=net - rows[-1]["net"] if rows else None))
    return rows if history is None else rows[-history:]


def build_asset(asset, now, offline):
    item = dict(asset, history=[], source=f"https://finance.sina.com.cn/futures/quotes/{asset['symbol']}.shtml")
    if asset["symbol"]=="HRC":
        item["source"]="https://finance.yahoo.com/quote/HRC%3DF/history/"
    try:
        record, mode = read_quotes(asset, now, offline)
        if record["symbol"] != asset["symbol"]:
            raise ValueError("行情代码不符")
        retrieved = datetime.fromisoformat(record["retrieved_at"])
        cutoff = min(closed_through(asset, now), closed_through(asset, retrieved))
        obs = observed_closes(record, cutoff)
        item.update(history=positions(obs,history=None), mode=mode, retrieved=retrieved.astimezone(SHANGHAI).isoformat(),
                    count=len(obs), last=obs[-1][0] if obs else None)
        if not item["history"]:
            item["error"] = "有效日线不足 128 根"
    except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
        item["error"] = f"日线待核（{type(exc).__name__}）"
        print(f"{asset['symbol']}: {exc}")
    return item


def check_prior_sessions(assets):
    # An instrument missing a session printed by a peer cannot claim a one-day change.
    calendars = {}
    for a in assets:
        days = calendars.setdefault((a["exchange"],a.get("basis")), set())
        days.update(row["date"] for row in a["history"])
    prior = {}
    for venue, days in calendars.items():
        ordered = sorted(days)
        prior[venue] = dict(zip(ordered[1:], ordered))
    for a in assets:
        for row in a["history"]:
            expected = prior[(a["exchange"],a.get("basis"))].get(row["date"])
            if expected and row["prior"] != expected:
                row["change"] = None


def apply_anchor(rows, anchor):
    value = None
    for row in rows:
        if row["date"] == anchor["end"]:
            value = anchor["net"]
            row.update(tracked=value, trackedChange=None)
        elif value is not None and row["date"] > anchor["end"]:
            if row["change"] is None:
                break
            next_value = max(-100, min(100, value + row["change"]))
            row.update(tracked=next_value, trackedChange=next_value-value)
            value = next_value


def build(offline=False, portable=None):
    now = datetime.now(SHANGHAI)
    anchor=json.loads((Path(__file__).parent/"data"/"cta-anchor.json").read_text("utf8"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        assets = list(pool.map(lambda a: build_asset(a, now, offline), market_registry()))
    check_prior_sessions(assets)
    cache=STATE_DIR/"raw"/"cta-last-good.json"
    if cache.exists():
        previous=json.loads(cache.read_text("utf8"))
    elif (DIST/"cta-data.js").exists():
        prior_text=(DIST/"cta-data.js").read_text("utf8")
        previous=json.loads(prior_text.split("=",1)[1].strip().rstrip(";"))
    else:
        previous={}
    saved={a["symbol"]:a for a in previous.get("assets",[]) if a.get("history")}
    for i,a in enumerate(assets):
        sym=a["symbol"]
        if sym in anchor["markets"]:
            apply_anchor(a["history"],anchor["markets"][sym])
        a["history"]=a["history"][-HISTORY:]
        old=saved.get(sym)
        if old and previous.get("anchor")==anchor and (not a["history"] or a["last"]<old["last"]):
            assets[i]=dict(old,mode="沿用最近有效行情快照")
    if not any(a["history"] for a in assets):
        raise RuntimeError("全部日线不可用，保留上一版")
    payload = dict(built=now.isoformat(timespec="seconds"), rules=RULES, assets=assets, anchor=anchor)
    atomic_json(cache,payload)
    script = "window.CTA_SNAPSHOT = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n"
    with NamedTemporaryFile("w", encoding="utf8", dir=DIST, delete=False) as out:
        out.write(script)
    os.replace(out.name, DIST / "cta-data.js")
    if portable:
        html = (DIST / "cta.html").read_text(encoding="utf8")
        html = html.replace('<link rel="stylesheet" href="cta.css">', "<style>" + (DIST / "cta.css").read_text(encoding="utf8") + "</style>")
        html = html.replace('<script src="cta-data.js"></script>', "<script>" + script + "</script>")
        html = html.replace('<script src="cta.js"></script>', "<script>" + (DIST / "cta.js").read_text(encoding="utf8") + "</script>")
        html = html.replace('href="index.html"', 'href="https://sukima17.github.io/metals-momentum-monitor/"')
        portable.parent.mkdir(parents=True, exist_ok=True)
        portable.write_text(html, encoding="utf8")
    print(f"{sum(bool(a['history']) for a in assets)}/{len(assets)} markets, built {payload['built']}")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="仅使用已经保存的终端或接口行情")
    parser.add_argument("--portable", type=Path, help="输出可直接打开的单文件审阅页")
    args = parser.parse_args()
    build(args.offline, args.portable)
