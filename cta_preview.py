"""Build a static research preview from published closing prices, report anchors and official weekly files."""
import argparse
import json
import math
import os
import re
import tempfile
from bisect import bisect_right
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from cta_strength import StrengthState, anchored_strength
from cta_tracker import observed_closes
from cta_weekly_factor import latest_week, overlay, weekly_audit

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
DATA = ROOT / "data"
PRICE_URL = "https://sukima17.github.io/metals-momentum-monitor/cta-data.js"
STEP = 9.0
SPAN = 0.10


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def save(path, content):
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as f:
        f.write(content)
    os.replace(f.name, path)


def price_snapshot(offline):
    path = DIST / "cta-data.js"
    def parse(text):
        data = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
        if data.get("schema") != 2 or not data.get("assets"):
            raise ValueError("Unexpected public price schema")
        return data
    old = parse(path.read_text(encoding="utf8"))
    if offline:
        return old
    try:
        with urlopen(Request(PRICE_URL, headers={"User-Agent":"Metals-Research/1.0"}), timeout=30) as response:
            content = response.read().decode("utf8")
        latest = parse(content)
        if latest["built"] < old["built"] or not {a["symbol"] for a in old["assets"]} <= {a["symbol"] for a in latest["assets"]}:
            raise ValueError("Incomplete or older public snapshot")
        save(path, content)
        return latest
    except (ValueError, OSError) as exc:
        print("Retaining dated price snapshot:", exc)
        return old


def warmup_for(assets, folder):
    path = DATA / "cta-warmup.json"
    seed = load(path) if path.exists() else {}
    if folder:
        for a in assets:
            sym = a["symbol"]
            raw = folder / (sym+"_daily.json") if a["basis"]=="主连" else folder/"cta-foreign"/(sym+".json")
            if raw.exists() and a["history"]:
                first = a["history"][0]["date"]
                obs = observed_closes(load(raw), date.fromisoformat(first))
                seed[sym] = [c for d,c in obs if d<first]
        save(path, dump(seed))
    return seed


def tick_for(asset, config):
    tick = config.get(asset["symbol"])
    if tick:
        return float(tick)
    # A research quotation grid for proxies, independent of execution contract rules.
    decimals = max((-Decimal(str(r["close"])).normalize().as_tuple().exponent for r in asset["history"]), default=0)
    return 10.0 ** -min(4, max(0, decimals))


def scenarios(close, tick, today, project):
    """Find the nearest tested upper/lower close producing a material move or crossing zero."""
    base = project(close)
    def side(sign):
        if sign*today>=100-1e-8:
            return None
        threshold = today+sign*STEP
        if today*sign < -1e-8:
            threshold = min(threshold,0) if sign>0 else max(threshold,0)
        def passes(v):
            return sign*(v-threshold)>=-1e-8
        if passes(base):
            return [close,round(base,3),True]
        edge = close*(1+SPAN*sign)
        near = math.floor(close/tick+1e-7)+1 if sign>0 else math.ceil(close/tick-1e-7)-1
        far = math.floor(edge/tick+1e-7) if sign>0 else math.ceil(edge/tick-1e-7)
        n = sign*(far-near)
        if n<0:return None
        def at(k):
            p = round((near+k*sign)*tick,8)
            return p,project(p)
        if not passes(at(n)[1]):return None
        lo,hi=0,n
        while lo<hi:
            mid=(lo+hi)//2
            if passes(at(mid)[1]):hi=mid
            else:lo=mid+1
        price,level=at(lo)
        return [price,round(level,3),False]
    return [side(1),side(-1)]


def merged_reports(asset, registry):
    by_issue = {r["issue"]:r for r in asset["reports"]}
    for issue in registry:
        market=issue["markets"].get(asset["symbol"])
        if market:
            by_issue[issue["issue"]]=dict(issue=issue["issue"],**market)
    return sorted(by_issue.values(),key=lambda r:r["issue"])


def asset_results(asset, reports, peers, seeds, ticks, audit, weekly_rows=(), projection_seed=None):
    rows=asset["history"]
    days=[r["date"] for r in rows]
    weeks={d:latest_week(weekly_rows,d) for d in days} if weekly_rows else {}
    issues=[r["issue"] for r in reports]
    levels={}
    state=StrengthState()
    for c in seeds:
        state.advance(c)
    if projection_seed is not None:
        # A compact state before the first visible close. Each as-of replay
        # appends only observations through the selected session.
        projection_seed.update(logs=list(state._logs), ema=dict(state._ema))
    prior_smooth=None
    previous_day=None
    entries={}
    gap_index=-1
    for i,r in enumerate(rows):
        day,price=r["date"],r["close"]
        info=state.explain(price)
        scores=state.advance(price)
        if i and (r["prior"]!=previous_day or r["change"] is None):
            gap_index=i
        comparable=i>0 and gap_index!=i
        previous_day=day
        if scores is None or r["net"] is None:
            continue
        smooth=scores["composite"]
        levels[day]=smooth
        change=smooth-prior_smooth if comparable and prior_smooth is not None else None
        issue_index=bisect_right(issues,day)-1
        report=reports[issue_index] if issue_index>=0 else None
        anchor=None
        if report:
            j=bisect_right(days,report["end"])-1
            if j>=0 and j>=gap_index and days[j] in levels and bisect_right(peers,report["end"])==bisect_right(peers,days[j]):
                anchor=(report["net"],levels[days[j]])
        gain=audit["gain"] if day>=audit["trainEnd"] else 1.
        represent=lambda s:anchored_strength(*anchor,s,gain) if anchor else s
        value=represent(smooth)
        dvalue=(value-represent(prior_smooth) if comparable and prior_smooth is not None and (not anchor or j<i) else None)
        primary_projection=lambda p:represent(state.preview(p)["composite"])
        continuous_projection=lambda p:state.preview(p)["composite"]
        raw_triggers=scenarios(price,ticks,smooth,continuous_projection)
        triggered=scenarios(price,ticks,value,primary_projection) if anchor else raw_triggers
        entries[day]={"h":[round(scores[k],3) for k in ("short","medium","long")],
                      "parts":[[round(info[h][k],2) for k in ("emaScore","momentumScore")] for h in ("short","medium","long")],
                      "raw":round(smooth,3),"rawD":round(change,3) if change is not None else None,
                      "p":round(value,3),"d":round(dvalue,3) if dvalue is not None else None,
                      "anchor":report["issue"] if anchor else None,"u":triggered[0],"l":triggered[1],
                      "ru":raw_triggers[0],"rl":raw_triggers[1]}
        if anchor:
            # Keep the offset before clipping: Net minus raw loses it at the caps.
            entries[day]["baseOffset"] = anchor[0] - gain * anchor[1]
        if anchor and weeks:
            initial, current = weeks[days[j]], weeks[day]
            shift = overlay(initial, current)
            if shift is not None:
                def adjusted(score, offset=shift):
                    return anchored_strength(anchor[0] + offset, anchor[1], score, gain)
                pos = adjusted(smooth)
                delta = None
                if dvalue is not None:
                    prior_shift = overlay(initial, weeks[days[i-1]])
                    if prior_shift is not None:
                        delta = round(pos - adjusted(prior_smooth, prior_shift), 3)
                upper, lower = triggered if shift == 0 else scenarios(
                    price, ticks, pos, lambda p: adjusted(continuous_projection(p)))
                entries[day]["w"] = dict(p=round(pos,3), d=delta, u=upper, l=lower,
                                         impact=round(pos-value,3), offset=shift, week=current["date"],
                                         available=current["available_from"], startWeek=initial["date"])
        prior_smooth=smooth
    return entries


def later_reports(snapshot, books, audit):
    """Score newly supplied reports independently of the frozen holdout."""
    cutoff=max(audit["holdoutIssues"])
    result=[]
    for asset in snapshot["assets"]:
        sym=asset["symbol"]
        if sym not in audit["bySymbol"]:continue
        book=books[sym]
        market=asset["history"]
        index={r["date"]:i for i,r in enumerate(market)}
        for first,last in zip(book["reports"],book["reports"][1:]):
            if last["issue"]<=cutoff:continue
            start,end=first["end"],last["end"]
            record={"issue":last["issue"],"symbol":sym,"ref":last["net"],"model":None,"old":None}
            result.append(record)
            if first["issue"]>end or start not in index or end not in index or index[start]>=index[end]:continue
            obs=market[index[start]+1:index[end]+1]
            if any(r["change"] is None for r in obs):continue
            scores=book["rows"]
            if start not in scores or end not in scores:continue
            record["model"]=round(anchored_strength(first["net"],scores[start]["raw"],scores[end]["raw"],audit["gain"]),3)
            pos=first["net"]
            for r in obs:pos=max(-100,min(100,pos+r["change"]))
            record["old"]=round(pos,3)
    return result


def portable_page():
    html=(DIST/"cta.html").read_text(encoding="utf8")
    def embed(match):
        css,script=match.groups()
        name=css or script
        content=(DIST/name.split("?")[0]).read_text(encoding="utf8")
        if css:return "<style>"+content+"</style>"
        return "<script>"+content.replace("</script",r"<\/script")+"</script>"
    html=re.sub(r'<link rel="stylesheet" href="([^"]+)">|<script src="([^"]+)"></script>',embed,html)
    html=html.replace('href="cta-review/index.html"','href="https://sukima17.github.io/metals-momentum-monitor/cta-review/index.html"')
    save(DIST/"cta-preview.html",html)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--raw-dir",type=Path,help="Optional one-time source for pre-2026 warm-up series")
    args=parser.parse_args()
    snapshot=price_snapshot(args.offline)
    seed=warmup_for(snapshot["assets"],args.raw_dir)
    audit=load(DATA/"cta-model-validation.json")
    weekly=load(DATA/"cta-weekly.json")
    registry=load(DATA/"cta-reports.json")
    config={a["symbol"]:a.get("tick") for a in load(ROOT/"config.json")["assets"]}
    calendars={}
    for a in snapshot["assets"]:
        key=(a["exchange"],a["basis"])
        calendars.setdefault(key,set()).update(r["date"] for r in a["history"])
    assets={}
    for a in snapshot["assets"]:
        tick=tick_for(a,config)
        reports=merged_reports(a,registry)
        peer=sorted(calendars[a["exchange"],a["basis"]])
        initial = {}
        assets[a["symbol"]]={"start":initial,"tick":tick,"reports":reports,"rows":asset_results(a,reports,peer,seed.get(a["symbol"],[]),tick,audit,weekly["assets"].get(a["symbol"],()),initial)}
    result=dict(priceBuilt=snapshot["built"],step=STEP,span=SPAN,assets=assets,audit=audit,weekly=weekly,subsequent=later_reports(snapshot,assets,audit))
    result["weeklyTrial"]=weekly_audit(audit,weekly)
    save(DIST/"cta-insights-data.js","window.CTA_SNAPSHOT = "+dump(snapshot)+";\nwindow.CTA_RESEARCH = "+dump(result)+";\n")
    portable_page()
    print(f"Built {len(assets)} markets and {sum(len(a['rows']) for a in assets.values())} daily estimates.")

if __name__=="__main__":
    main()
