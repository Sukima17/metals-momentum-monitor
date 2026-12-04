"""Refresh official exchange/regulator weekly positions for the standalone CTA preview."""

import argparse
import csv
import io
import json
import os
import re
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "data" / "cta-weekly.json"
SHANGHAI = timezone(timedelta(hours=8))
DAY = timedelta(days=1)
START = date(2026, 1, 1)
LME = {
    "CAD": ("ca", "copper"), "AHD": ("ah", "aluminium"), "PBD": ("pb", "lead"),
    "ZSD": ("zs", "zinc"), "NID": ("ni", "nickel"), "SND": ("sn", "tin"),
}
CFTC = {"HG": "085692", "GC": "088691", "SI": "084691"}
LME_REPORTS = "https://www.lme.com/en/Market-Data/Reports-and-data/Commitments-of-traders"
CFTC_REPORTS = "https://publicreporting.cftc.gov/stories/s/ubmb-6exi"
UK_HOLIDAYS = "https://www.gov.uk/bank-holidays.json"
SOURCES = {
    "lme": {"name": "LME COTR · Investment Funds", "url": LME_REPORTS,
            "unit": "手（含期权 Delta 等值）", "fields": "Investment Funds / Number of Positions / Total / Long, Short"},
    "cftc": {"name": "CFTC Disaggregated Futures Only · Managed Money", "url": CFTC_REPORTS,
             "unit": "张（仅期货）", "fields": "M_Money_Positions_Long_All, M_Money_Positions_Short_All",
             "schedule": "https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm"},
}


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                return response.read(), response.headers.get("Last-Modified")
        except (HTTPError, URLError, TimeoutError) as exc:
            if attempt == 2 or (isinstance(exc, HTTPError) and exc.code < 500):
                raise RuntimeError(f"{url}: {exc}") from exc
            time.sleep(1 + attempt)


def availability(raw_stamp, retrieved, generated=None):
    # A complete Shanghai day after the source file timestamp avoids same-day lookahead.
    stamp = parsedate_to_datetime(raw_stamp) if raw_stamp else retrieved
    if generated:
        stamp = max(stamp, generated)
    if stamp > retrieved + timedelta(minutes=5):
        raise ValueError(f"Source timestamp is in the future: {stamp}")
    return (stamp.astimezone(SHANGHAI).date() + DAY).isoformat(), stamp.astimezone(timezone.utc).isoformat()


def workbook_cells(raw):
    if not raw.startswith(b"PK"):
        import xlrd  # Needed for legacy binary reports, even when the URL ends in .xlsx.
        sheet = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
        return {f"{chr(65 + col)}{row + 1}": sheet.cell_value(row, col)
                for row in range(sheet.nrows) for col in range(sheet.ncols)}
    # Some LME XLSX files have a separate row element per cell with the same row number.
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        sheets = [path for path in book.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", path)]
        if len(sheets) != 1:
            raise ValueError(f"Unexpected LME sheet list: {sheets}")
        root = ElementTree.fromstring(book.read(sheets[0]))
        return {cell.attrib["r"]: cell.findtext("{*}v") for cell in root.findall(".//{*}c")
                if cell.findtext("{*}v")}


def lme_observation(job):
    symbol, expected, release, retrieved = job
    code, metal = LME[symbol]
    folder = f"https://www.lme.com/-/media/files/data/cotrs/{code}-{metal}"
    url = f"{folder}/mifid-weekly-cotr-report--{code}--{release:%d%m%Y}.xlsx"
    raw, modified = fetch(url)
    cells = workbook_cells(raw)
    required = {"A2": "XLME", "A3": expected.isoformat(), "A6": code.upper(),
                "C8": "LOTS", "F8": "Investment Funds", "F9": "Long", "G9": "Short",
                "A10": "Number of Positions", "C12": "Total"}
    if any(cells.get(key) != value for key, value in required.items()):
        raise ValueError(f"Unexpected LME report content at {url}")
    long, short = (Decimal(str(cells[key])) for key in ("F12", "G12"))
    if not all(n.is_finite() and n >= 0 for n in (long, short)):
        raise ValueError(f"Invalid LME position at {url}")
    available, stamp = availability(modified, retrieved, datetime.fromisoformat(cells["A4"].replace("Z", "+00:00")))
    return symbol, {"date": expected.isoformat(), "available_from": available, "source": "lme",
                    "long": float(long), "short": float(short), "net": float(long - short),
                    "url": url, "source_updated_at": stamp}


def lme_jobs(prior, now, full):
    holiday_raw, _ = fetch(UK_HOLIDAYS)
    holidays = {date.fromisoformat(item["date"]) for item in json.loads(holiday_raw)["england-and-wales"]["events"]}
    start = START + timedelta(days=(4 - START.weekday()) % 7)
    today = now.astimezone(SHANGHAI).date()
    cutoff = today - timedelta(weeks=2)
    for friday in (start + timedelta(weeks=n) for n in range((today - start).days // 7 + 1)):
        observed = friday
        while observed in holidays or observed.weekday() > 4:
            observed -= DAY
        release = friday
        for _ in range(2):
            release += DAY
            while release in holidays or release.weekday() > 4:
                release += DAY
        # During a London publication day the file may still be in processing.
        if release >= today:
            continue
        for symbol in LME:
            if full or observed.isoformat() not in prior[symbol] or observed >= cutoff:
                yield symbol, observed, release, now


def annual_cftc(year):
    url = f"https://www.cftc.gov/files/dea/history/fut_disagg_txt_{year}.zip"
    raw, _ = fetch(url)
    names = {code: symbol for symbol, code in CFTC.items()}
    reports = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        with archive.open("f_year.txt") as member:
            for row in csv.DictReader(io.TextIOWrapper(member, encoding="latin-1")):
                code = row["CFTC_Contract_Market_Code"].strip()
                if code not in names:
                    continue
                observed = date.fromisoformat(row["Report_Date_as_YYYY-MM-DD"])
                if observed.year != year or "COMMODITY EXCHANGE INC." not in row["Market_and_Exchange_Names"]:
                    raise ValueError(f"Unexpected CFTC report for {code} on {observed}")
                values = tuple(int(row[field]) for field in ("M_Money_Positions_Long_All", "M_Money_Positions_Short_All"))
                by_symbol = reports.setdefault(observed, {})
                if names[code] in by_symbol or min(values) < 0:
                    raise ValueError(f"Invalid CFTC row for {code} on {observed}")
                by_symbol[names[code]] = values
    if not reports or any(set(values) != set(CFTC) for values in reports.values()):
        raise ValueError(f"Incomplete CFTC annual export for {year}")
    return reports


def cftc_observations(job):
    observed, expected, now = job
    url = f"https://www.cftc.gov/files/dea/cotarchives/{observed.year}/futures/other_sf{observed:%m%d%y}.htm"
    raw, modified = fetch(url)
    report = raw.decode("latin-1")
    reported_date = re.search(r"Positions as of\s+([A-Za-z]+ \d+, \d{4})", report)
    if not reported_date or datetime.strptime(reported_date[1], "%B %d, %Y").date() != observed:
        raise ValueError(f"Unexpected CFTC report date at {url}")
    if not re.search(r"Swap Dealers\s+:\s+Managed Money\s+:\s+Other Reportables", report):
        raise ValueError(f"Unexpected CFTC category columns at {url}")
    available, stamp = availability(modified, now)
    observations = []
    for symbol, code in CFTC.items():
        match = re.search(rf"CFTC Code #{code}\b[^\n]*\n\s*: Positions[^\n]*\n\s*:([\d, \t]+):", report)
        numbers = [int(s.replace(",", "")) for s in match[1].split()] if match else []
        if len(numbers) != 11 or tuple(numbers[5:7]) != expected[symbol]:
            raise ValueError(f"CFTC weekly/annual Managed Money disagreement for {symbol} at {url}")
        long, short = numbers[5:7]
        observations.append((symbol, {"date": observed.isoformat(), "available_from": available,
                                      "source": "cftc", "long": long, "short": short, "net": long - short,
                                      "url": url, "source_updated_at": stamp}))
    return observations


def merge(series, symbol, row):
    old = series[symbol].get(row["date"])
    if row["available_from"] <= row["date"]:
        raise ValueError(f"Invalid release ordering for {symbol} {row['date']}")
    if old:
        if (old["long"], old["short"]) != (row["long"], row["short"]):
            raise ValueError(f"Source revision for {symbol} {row['date']}; preserve its prior vintage before updating")
        return
    series[symbol][row["date"]] = row


def refresh(output, full=False):
    now = datetime.now(timezone.utc)
    old = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    series = {symbol: {r["date"]: r for r in old.get("assets", {}).get(symbol, [])}
              for symbol in (*LME, *CFTC)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for symbol, row in pool.map(lme_observation, lme_jobs(series, now, full)):
            merge(series, symbol, row)
        for year in range(START.year, now.year + 1):
            annual = annual_cftc(year)
            jobs = [(dt, legs, now) for dt, legs in annual.items()
                    if full or dt >= max(annual) - timedelta(weeks=1)
                    or any(dt.isoformat() not in series[symbol] for symbol in CFTC)]
            for records in pool.map(cftc_observations, jobs):
                for symbol, row in records:
                    merge(series, symbol, row)
    assets = {symbol: [rows[d] for d in sorted(rows)] for symbol, rows in series.items()}
    if not all(assets.values()):
        raise ValueError("Missing one or more complete source series")
    if old.get("assets") == assets and old.get("sources") == SOURCES:
        return old
    result = {"built": now.isoformat(timespec="seconds"), "sources": SOURCES, "assets": assets}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as tmp:
        json.dump(result, tmp, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        tmp.write("\n")
    try:
        os.replace(tmp.name, output)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--full", action="store_true", help="re-fetch and reconcile every archived observation")
    args = parser.parse_args()
    try:
        result = refresh(args.output, args.full)
    except Exception as exc:
        sys.exit(f"Weekly refresh stopped; previous JSON retained. {exc}")
    for symbol, rows in result["assets"].items():
        print(symbol, len(rows), rows[0]["date"], rows[-1]["date"], rows[-1]["net"])
