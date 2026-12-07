"""Rebuild a dated decision from archived daily-only inputs and close-cut hourly bars."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from allocation_clock import exact_bar
from close_packet import close_direction
from momentum_monitor import prepare_bars, timeframe_trend, build_operation_research_view, atomic_json
from style_model_closes import CACHE, build, decision, read_script, OUTPUT


def replay(asset, history, day, row):
    if asset.get("daily_date")!=day or asset.get("symbol")!=row["symbol"]:
        return None
    candle=exact_bar(asset,day)
    if not candle or candle["close"]!=row.get("close") or asset["daily_close"]!=candle["close"]:
        return None
    daily_methods=[m for m in asset["strategy_comparison"] if m.get("frequency")=="daily" and m.get("status")=="ok"]
    if not daily_methods or any(m.get("sample_end","")[:10]!=day for m in daily_methods):
        return None
    sel=asset["strategy_selection"].get("selected")
    if sel and not any(m["key"]==sel["key"] and m.get("latest_target")==sel.get("latest_target") for m in daily_methods):
        return None
    if asset["risk_levels"].get("entry_reference")!=candle["close"] or asset["trend_quality"].get("status")!="ok":
        return None
    close_time=day+" 15:00:00"
    bars,_=prepare_bars(history,asset,datetime.fromisoformat(close_time+"+08:00"),"hourly")
    if len(bars)<100 or bars[-1]["datetime"]!=close_time or bars[-1]["close"]!=candle["close"]:
        return None
    # The archived daily selection, 20-day trend and weekly vote all use the
    # confirmed daily series. Replace the mutable hourly vote and technical signal.
    hour=timeframe_trend(bars,"收盘小时")
    signal=close_direction(asset["daily_signal"],hour["vote"]+asset["timeframes"]["week"]["vote"])
    view=build_operation_research_view({**asset,"signal":signal,"calendar_spread":{},"trend_diagnostics":{}})
    return decision(view,candle["close"],"历史日线快照与15:00小时线复算")


def backfill(snapshot,styles,folders):
    saved=read_script(OUTPUT) if OUTPUT.exists() else {}
    for a in snapshot["assets"]:
        day=a.get("daily_date","")[:10]
        row=next((r for r in styles["rows"].get(day,[]) if r["id"]==a["id"]),None)
        if not row or a["id"] in saved.get(day,{}):continue
        for folder in folders:
            p=folder/(a["symbol"]+"_60m.json")
            if not p.is_file():continue
            h=json.loads(p.read_text(encoding="utf-8-sig"))
            if h.get("symbol")!=a["symbol"]:continue
            point=replay(a,h["bars"],day,row)
            if point:
                saved.setdefault(day,{})[a["id"]]=point
                break
    if CACHE.exists():
        for d,records in json.loads(CACHE.read_text(encoding="utf8")).items():
            saved.setdefault(d,{}).update(records)
    atomic_json(CACHE,saved)
    return build(snapshot,styles)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot",type=Path)
    parser.add_argument("styles",type=Path)
    parser.add_argument("folders",nargs="+",type=Path)
    args=parser.parse_args()
    out=backfill(json.loads(args.snapshot.read_text(encoding="utf-8-sig")),read_script(args.styles),args.folders)
    print({d:len(rows) for d,rows in sorted(out.items())})
