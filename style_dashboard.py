"""Build the style snapshot from confirmed CTA observations and dated calendar legs."""
import argparse
import json
import math
import statistics as st
from bisect import bisect_left, bisect_right
from datetime import date, datetime, timedelta
from os import replace
from tempfile import NamedTemporaryFile

from momentum_monitor import DIST, ROOT, STATE_DIR, atomic_json, load_config
from style_curves import SHANGHAI, close_cutoff, collect_pairs

STATE = STATE_DIR / "raw"
OUTPUT = DIST / "style-observations.js"
JS_PREFIX = "window.marketStyleObservations="


def read_json(path, default=None):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def read_script(path):
    text = path.read_text(encoding="utf-8-sig")
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


def market_bars(symbol, history, cutoff):
    raw = read_json(STATE/(symbol+"_daily.json"), {})
    raw_cut = min(cutoff, close_cutoff(datetime.fromisoformat(raw["retrieved_at"]))) if raw.get("retrieved_at") else ""
    bars = {}
    for b in raw.get("bars", []):
        d = b["datetime"][:10]
        if d<=raw_cut and date.fromisoformat(d).weekday()<5:
            bars[d]=(b.get("open"),b.get("close"))
    for d, r in history.items():
        if d<=cutoff:
            op,cl = bars.get(d,(None,None))
            bars[d]=(r.get("open") or (op if cl==r["close"] else None),r["close"])
    return bars


def valid(x):
    return isinstance(x,(int,float)) and math.isfinite(x) and x>0


def closing_prints(latest, cutoff, models):
    """Read the last completed 15:00 five-minute bar for display only."""
    if not latest.get("generated_at"):
        return {}
    scan = datetime.fromisoformat(latest["generated_at"]).astimezone(SHANGHAI)
    last_day = min(cutoff, close_cutoff(scan))
    result = {}
    for a in latest.get("assets", []):
        symbol = a.get("symbol")
        stamp = a.get("bar_time") or ""
        day = stamp[:10]
        if (symbol in models and a.get("id") == models[symbol]["id"] and valid(a.get("price"))
                and stamp == day+" 15:00:00" and day <= last_day and date.fromisoformat(day).weekday()<5):
            result[symbol,day] = a["price"]
    return result


def metrics(day, bars, days):
    i=bisect_left(days,day)
    if i==len(days) or days[i]!=day or not valid(bars[day][1]):
        return {}
    today=date.fromisoformat(day)
    lo,hi=[(today-timedelta(days=n)).isoformat() for n in (2009,1644)]
    anchor=[bars[d][1] for d in days[bisect_left(days,lo):bisect_right(days,hi)] if valid(bars[d][1])]
    out={"value":round(100*math.log(st.mean(anchor)/bars[day][1]),2) if len(anchor)>=180 else None}
    if i<719:
        return {**out, "tailGap":"shortHistory"}
    sample=[bars[d] for d in days[i-719:i+1]]
    if any(not valid(v) for bar in sample for v in bar):
        return {**out, "tailGap":"incompleteBars"}
    returns=[100*(sample[j+4][1]/sample[j][0]-1) for j in range(0,720,5)]
    strike=st.median(abs(x) for x in returns[:-24])
    if strike<=0:
        return {**out, "tailGap":"zeroThreshold"}
    out["strike"]=round(strike,3)
    for wing,side in (("up",1),("down",-1)):
        excess=[max(side*r-strike,0) for r in returns]
        before,after=excess[:-24],excess[-24:]
        base=st.mean(before)
        n=sum(x>0 for x in before)
        if n>=4 and base>0:
            recent=st.mean(after)
            out[wing]=[round(recent/base,4),round(recent,4),round(base,4),sum(x>0 for x in after),n]
        else:
            out["tailGap"]="fewEvents"
    return out


def curve_points(seed, ledger):
    points={}
    for sym, init in seed["assets"].items():
        prior=list(init["baseline"])
        legs=[x[1:] for x in init["ends"]]
        for d, pair in sorted(ledger.get(sym,{}).items()):
            if d<=seed["through"]:
                continue
            a,b,n,f=pair
            stale=len(legs)>=2 and any(x==y==z for x,y,z in zip([n,f],legs[-1],legs[-2]))
            s=round(n-f,6)
            rank=None
            if len(prior)>=252 and not stale:
                rank=round(100*(sum(x<abs(s) for x in prior)+.5*prior.count(abs(s)))/252,3)
            points[sym,d]={"spread":s,"rank":rank,"legs":pair,"curveStatus":"stale" if stale else "close"}
            if not stale:
                prior=(prior+[abs(s)])[-252:]
            legs=(legs+[[n,f]])[-2:]
    return points


def build(offline=False, now=None):
    now=now or datetime.now(SHANGHAI)
    cutoff=close_cutoff(now)
    seed=read_json(ROOT/"data/style-curve-seed.json")
    frozen=read_script(OUTPUT)
    last=read_json(STATE/"style-last.json",{})
    archive={**frozen["rows"],**last.get("rows",{})}
    models={a["symbol"]:a for a in load_config()["assets"]}
    symbols=list(seed["assets"])
    latest=read_json(DIST/"latest.json", {})
    prints=closing_prints(latest,cutoff,models)
    cta=read_script(DIST/"cta-data.js")
    assets={a["symbol"]:a for a in cta["assets"] if a["symbol"] in symbols}
    history={s:{r["date"]:r for r in assets.get(s,{}).get("history",[]) if r["date"]<=cutoff
                and date.fromisoformat(r["date"]).weekday()<5 and valid(r.get("close"))} for s in symbols}
    sessions=sorted(set().union(*(h.keys() for h in history.values())) | {d for s,d in prints if s in symbols})
    if not sessions:
        raise ValueError("CTA 没有已确认的国内收盘日")
    calendar=sorted(set(sessions)|{d for d in archive if d<=cutoff})
    view=[d for d in calendar if d in archive or d>seed["through"]]
    venues={s:models[s]["exchange"] for s in symbols}
    ledger=read_json(STATE/"style-curve-days.json",{})
    for d,rows in archive.items():
        for row in rows:
            if row.get("legs"):
                ledger.setdefault(row["symbol"],{}).setdefault(d,row["legs"])
    # The persisted ledger preserves every post-seed observation needed by the
    # 252-close rank, including observations outside the current CTA snapshot.
    warm_dates=[d for d in sessions if d>seed["through"]]
    wanted={s:[d for d in warm_dates if d not in ledger.get(s,{})] for s in symbols}
    pairs=collect_pairs(wanted,venues,calendar,now,offline)
    for (s,d),pair in pairs.items():
        ledger.setdefault(s,{})[d]=pair
    points=curve_points(seed,ledger)
    bars={s:market_bars(s,history[s],cutoff) for s in symbols}
    days={s:sorted(o) for s,o in bars.items()}
    names={r["symbol"]:r["name"] for r in frozen["rows"][frozen["date"]]}
    rows={}
    for d in view:
        if d<=seed["through"] and d in archive:
            rows[d]=[dict(r,close=h["close"]) if (h:=history.get(r["symbol"],{}).get(d)) else r
                     for r in archive[d]]
            continue
        prior_rows={r["symbol"]:r for r in archive.get(d,[])}
        rows[d]=[]
        for s in symbols:
            rec={"symbol":s,"name":names[s],"id":models[s]["id"]}
            h=history[s].get(d)
            old=prior_rows.get(s,{})
            if h:
                rec.update(metrics(d,bars[s],days[s]))
                votes=h.get("votes",[])
                rec.update(votes=sum(votes) if len(votes)==8 else None,prior=h.get("prior"),close=h["close"])
                if old.get("close")==h["close"] and not has_full_history(days[s],d):
                    for key in ("strike","up","down","value"):
                        if rec.get(key) is None and old.get(key) is not None:
                            rec[key]=old[key]
            elif old.get("close") is not None:
                rec.update(old)
            else:
                rec.update(close=None,votes=None,value=None,prior=None)
                observed=prints.get((s,d),old.get("observed1500"))
                if valid(observed):
                    rec["observed1500"]=observed
            rec.update(points.get((s,d),{"rank":None,"spread":None,"curveStatus":"missing"}))
            rows[d].append(rec)
    prior_days={d:calendar[i-1] for i,d in enumerate(calendar) if i and d in rows}
    payload={"date":view[-1],"rows":rows,"priorDays":prior_days,"ctaBuilt":cta["built"]}
    with NamedTemporaryFile("w",encoding="utf8",dir=DIST,delete=False) as tmp:
        tmp.write(JS_PREFIX+json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False)+";\n")
    atomic_json(STATE/"style-curve-days.json",ledger)
    atomic_json(STATE/"style-last.json",payload)
    replace(tmp.name,OUTPUT)
    print(f"Style close {view[-1]}: {len(rows[view[-1]])} markets. Ranked curves: "
          f"{sum(r.get('rank') is not None for r in rows[view[-1]])}.")
    from style_model_closes import build as build_model_closes
    build_model_closes(latest=latest,styles=payload)
    return payload


def has_full_history(days, day):
    return bisect_right(days,day)>=720 and days[0] <= (date.fromisoformat(day)-timedelta(days=2009)).isoformat()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--offline",action="store_true")
    build(parser.parse_args().offline)
