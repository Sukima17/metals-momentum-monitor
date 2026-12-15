"""Build the read-only, all-month open-interest history for the style page."""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from cta_preview import DIST, dump, save
from momentum_monitor import EASTMONEY_KLINE_ENDPOINT, EASTMONEY_WEIGHTED_CODES

OUTPUT = DIST / "style-interest-data.js"


def read_script(path):
    text = path.read_text(encoding="utf8")
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


def parse(payload, code, through):
    data = payload.get("data") or {}
    if data.get("code", "").lower() != code.lower():
        raise ValueError("unexpected security code")
    rows = {}
    for row in data.get("klines", []):
        fields = row.split(",")
        day = date.fromisoformat(fields[0])
        if day > through or day.weekday() >= 5:
            continue
        value = float(fields[12])
        if not value.is_integer() or value < 0:
            raise ValueError("invalid open interest")
        if day.isoformat() in rows:
            raise ValueError("duplicate trade date")
        rows[day.isoformat()] = int(value)
    if not rows:
        raise ValueError("no completed rows")
    return rows


def fetch(code, day):
    query = urlencode(dict(secid="159."+code, klt="101", fqt="1", lmt="500",
                           end="20500000", iscca="1", fields1="f1,f2,f3,f4,f5,f6,f7,f8",
                           fields2=",".join(f"f{i}" for i in range(51,65)),
                           ut="7eea3edcaed734bea9cbfc24409ed989", forcect=1))
    req = Request(EASTMONEY_KLINE_ENDPOINT+"?"+query,
                  headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                           "Referer":"https://quote.eastmoney.com/"})
    with urlopen(req, timeout=9) as response:
        return parse(json.load(response), code, day)


def monthly_close(record, symbol, day):
    """Only accept a complete, dated variety snapshot from the existing collector."""
    if record.get("mode") != "aggregate_all_contracts" or record.get("as_of") != day:
        return None
    legs = record.get("constituents") or []
    if (record.get("coverage_pct") != 100 or len(legs) < 2
            or len(legs) != record.get("contract_count")):
        return None
    names = set()
    total = 0
    for leg in legs:
        name, value = leg.get("symbol") or "", leg.get("latest_hold")
        suffix = name[len(symbol)-1:]
        if (name in names or not name.startswith(symbol[:-1]) or not suffix.isdigit()
                or len(suffix) not in (3, 4) or leg.get("as_of") != day
                or not isinstance(value, (int, float)) or value < 0 or not float(value).is_integer()):
            return None
        names.add(name)
        total += int(value)
    return total


def build(force=False, site=DIST):
    target = site / OUTPUT.name
    obs = read_script(site / "style-observations.js")
    day = date.fromisoformat(obs["date"])
    assets = read_script(target)["assets"] if target.exists() else {}
    snapshot = site / "latest.json"
    monthly = {a["symbol"]:monthly_close(a.get("position_changes") or {}, a["symbol"], obs["date"])
               for a in read_script(snapshot).get("assets", [])} if snapshot.exists() else {}
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    if day > now.date() or (day == now.date() and now.strftime("%H:%M") < "15:05"):
        print("Waiting for completed domestic daily bars")
        return
    def update(sym):
        code = EASTMONEY_WEIGHTED_CODES[sym]
        old = assets.get(sym, {})
        existing = dict(old.get("rows", [])) if old.get("code") == code else {}
        if not force and day.isoformat() in existing:
            return sym, old
        try:
            for attempt in range(3):
                try:
                    values = fetch(code, day)
                    break
                except (OSError, ValueError):
                    if attempt == 2:
                        raise
                    time.sleep(1.5 * (attempt+1))
            if max(values) < max(existing, default=""):
                raise ValueError("source is older than local snapshot")
            # Preserve flagged archive provenance until the vendor supplies
            # the entire overlapping interval. Never silently fill a vendor hole.
            fallback = old.get("shfeThrough") or old.get("sinaThrough")
            combined = existing | values
            source = {}
            if fallback:
                if min(values) <= min(existing) and set(existing) <= values.keys():
                    combined = values
                else:
                    combined = existing | {d:v for d,v in values.items() if d > fallback}
                    source = {k:old[k] for k in ("shfeThrough","sinaThrough") if k in old}
            extra = set(old.get("monthlyDays", [])) - values.keys()
            if obs["date"] not in combined and monthly.get(sym) is not None:
                combined[obs["date"]] = monthly[sym]
                extra.add(obs["date"])
            if extra:
                source["monthlyDays"] = sorted(extra)[-800:]
            return sym, dict(code=code, retrieved=now.isoformat(timespec="seconds"),
                             rows=sorted(combined.items())[-800:], **source)
        except (OSError, ValueError, TypeError, IndexError, KeyError) as err:
            if monthly.get(sym) is not None and obs["date"] not in existing:
                existing[obs["date"]] = monthly[sym]
                days = sorted(set(old.get("monthlyDays", [])) | {obs["date"]})
                return sym, dict(old, code=code, monthlyDays=days[-800:],
                                 retrieved=now.isoformat(timespec="seconds"),
                                 rows=sorted(existing.items())[-800:])
            print(sym, "unavailable, keeping last verified rows:", str(err)[:95])
            return sym, old
    symbols = sorted({r["symbol"] for r in obs["rows"][obs["date"]]})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(update, symbols))
    ready = sum(obs["date"] in dict(r.get("rows", [])) for r in results.values())
    save(target, "window.styleOpenInterest="+dump({"assets":results})+";\n")
    print(f"Open interest through {day}: {ready}/{len(symbols)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--site", type=Path, default=DIST)
    args = parser.parse_args()
    build(args.force, args.site)
