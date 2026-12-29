"""Read-only, end-of-session research observations. Never returns a trading target."""
from datetime import datetime, timedelta
import math
from statistics import fmean, pstdev

from allocation_clock import session_next
from domestic_sessions import DAY_ONLY, NIGHT_MINUTES, night_day


def valid(b):
    try:
        o,h,l,c = [float(b[k]) for k in ("open","high","low","close")]
        return all(math.isfinite(v) for v in (o,h,l,c)) and 0 < l <= min(o,c) <= max(o,c) <= h
    except (KeyError, ValueError, TypeError):
        return False


def squeeze(bars):
    if len(bars) < 140 or not all(map(valid,bars[-140:])):
        return {"state":"待核","why":"不足140根有效确认日K，不能计算完整历史分位。"}
    c=[b["close"] for b in bars[-140:]]
    widths=[4*pstdev(c[j-19:j+1])/fmean(c[j-19:j+1]) for j in range(19,140)]
    percentile=sum(x<=widths[-1] for x in widths[:-1])/120*100
    atr=fmean(max(bars[i]["high"]-bars[i]["low"],abs(bars[i]["high"]-bars[i-1]["close"]),
                  abs(bars[i]["low"]-bars[i-1]["close"])) for i in range(-14,0))
    if not atr: return {"state":"待核","why":"真实波幅为零，距离没有可比性。"}
    lo=min(b["low"] for b in bars[-21:-1]); hi=max(b["high"] for b in bars[-21:-1])
    inside=lo<=c[-1]<=hi
    near=min(abs(c[-1]-lo),abs(hi-c[-1]))/atr
    edge="上沿" if abs(hi-c[-1])<=abs(c[-1]-lo) else "下沿"
    active=percentile<=20 and inside and near<1
    return {"state":"蓄势临界" if active else "未达临界","active":active,"pct":percentile,
            "distance":near,"atr":atr,"high":hi,"low":lo,"edge":edge,"inside":inside,
            "why":f"布林带宽位于近120日第{percentile:.1f}百分位；"
                  +(f"距前20日{edge} {near:.2f} ATR。" if inside else "收盘已在此前20日区间外，不再标为蓄势。")}


def expected_ends(prev, today, family):
    """Five-minute END stamps for adjacent, calendar-verified trading dates."""
    if not today or session_next(prev) != today: return set()
    d=datetime.fromisoformat(today); p=datetime.fromisoformat(prev)
    def at(day,h,m):return day.replace(hour=h,minute=m,second=0)
    spans=[(at(d,9,0),at(d,10,15)),(at(d,10,30),at(d,11,30)),(at(d,13,30),at(d,15,0))]
    if family not in DAY_ONLY:
        if family not in NIGHT_MINUTES: return set()
        if night_day(p.date()) == today:
            start = at(p,21,0)
            spans.append((start, start + timedelta(minutes=NIGHT_MINUTES[family])))
    return { (start+timedelta(minutes=i)).isoformat(sep=" ") for start,end in spans
             for i in range(5,int((end-start).total_seconds()/60)+1,5)}


def excursion(prev, last, minute, family):
    b=prev["close"]; up=100*(last["high"]/b-1); down=100*(last["low"]/b-1)
    hit_u=up>=5-1e-9; hit_d=down<=-5+1e-9; ret=100*(last["close"]/b-1)
    outcome="收盘仍达上侧阈值" if ret>=5-1e-9 else "收盘仍达下侧阈值" if ret<=-5+1e-9 else "收盘回到阈内" if hit_u or hit_d else "收盘未达阈值"
    ends=expected_ends(prev["datetime"],last["datetime"],family)
    selected=[x for x in minute if x["datetime"] in ends and valid(x)]
    selected.sort(key=lambda x:x["datetime"])
    times=[x["datetime"] for x in selected]
    match=lambda x,y: math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-8)
    coverage=bool(ends and set(times)==ends and len(times)==len(ends)
                  and match(selected[0]["open"],last["open"]) and match(selected[-1]["close"],last["close"])
                  and match(max(x["high"] for x in selected),last["high"]) and match(min(x["low"] for x in selected),last["low"]))
    first={}
    for kind,hit,test in (("上",hit_u,lambda x:x["high"]/b>=1.05-1e-12),
                           ("下",hit_d,lambda x:x["low"]/b<=.95+1e-12)):
        if not hit:continue
        stamp=next((x["datetime"] for x in selected if test(x)),None)
        if stamp:
            end=datetime.fromisoformat(stamp);begin=end-timedelta(minutes=5)
            interval=f"{begin:%m-%d %H:%M}–{end:%H:%M}"
            first[kind]=interval+"（5分钟）" if coverage else "待核；分钟数据最早可见 "+interval+"，不保证是首次"
        else:first[kind]="时段待核（日K已确认触及）"
    return {"state":"双向已触及" if hit_u and hit_d else "向上已触及" if hit_u else "向下已触及" if hit_d else "未触及",
            "active":hit_u or hit_d,"up":up,"down":down,"ret":ret,"outcome":outcome,
            "base":b,"high":last["high"],"low":last["low"],"close":last["close"],"first":first,
            "time_verified":coverage}


def inspect(daily, minute, day, family):
    rows=sorted((b for b in daily if b["datetime"]<=day),key=lambda b:b["datetime"])
    if len(rows)<2 or rows[-1]["datetime"]!=day or not all(map(valid,rows[-2:])) or len({b["datetime"] for b in rows})!=len(rows):
        why={"state":"待核","why":"未取得指定交易日及其前收的有效、无重复日K。"}
        return {"setup":why,"move":why}
    return {"setup":squeeze(rows),"move":excursion(rows[-2],rows[-1],minute,family)}


def forming_move(prior, minute, trade_day, family, cutoff):
    """Observed intraday range, never a closing print. A gap cannot prove a non-hit."""
    expected=expected_ends(prior["datetime"],trade_day,family)
    rows=sorted((b for b in minute if b["datetime"] in expected and b["datetime"]<=cutoff and valid(b)),key=lambda b:b["datetime"])
    if not rows:
        return {"state":"待核","why":"新交易日缺少可核的同分月5分钟行情；未使用上一日结果。"}
    last={"datetime":trade_day,"open":rows[0]["open"],"high":max(b["high"] for b in rows),"low":min(b["low"] for b in rows),"close":rows[-1]["close"]}
    result=excursion(prior,last,rows,family)
    result.update(provisional=True,as_of=rows[-1]["datetime"],outcome="盘中观测 · 尚未确认收盘")
    if not result["active"]:
        result["state"]="暂未观测到"
    return result
