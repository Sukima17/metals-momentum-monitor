"""One-time curve warmup at the last legacy snapshot; run with the local Wind cache."""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from style_curves import SHANGHAI, collect_pairs
from momentum_monitor import cache_style_leg

WIND = dict(CU0="copper", AL0="aluminium", PB0="lead", ZN0="zinc", NI0="nickel",
            LC0="lithium", SN0="tin", SS0="stainless", AU0="gold", AG0="silver")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("wind", type=Path)
    parser.add_argument("--through", default="2026-12-01")
    parser.add_argument("--contract-dir", type=Path, action="append", default=[])
    args = parser.parse_args()
    dump = args.wind.read_text(encoding="utf-8-sig")
    wind = json.JSONDecoder().raw_decode(dump[dump.index("{"):])[0]
    dashboard = json.loads((ROOT/"dist/latest.json").read_text(encoding="utf8"))
    venues = {a["symbol"]:a["exchange"] for a in dashboard["assets"]}
    bars = json.loads((ROOT/"state/raw/CU0_daily.json").read_text(encoding="utf8"))["bars"]
    calendar = sorted({r["datetime"][:10] for r in bars if r["datetime"][:10]<=args.through
                       and date.fromisoformat(r["datetime"][:10]).weekday()<5})
    for folder in args.contract_dir:
        for path in folder.glob("*.json"):
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            if obj.get("symbol")==path.stem and obj.get("bars"):
                last = max(b["datetime"][:10] for b in obj["bars"])
                cache_style_leg(path.stem,obj["bars"],datetime.fromisoformat(last+"T16:00:00+08:00"))
    wanted = {sym:calendar[-550:] for sym in venues if sym not in WIND}
    extra = collect_pairs(wanted, venues, calendar, datetime.now(SHANGHAI))
    seeds = {}
    for sym in venues:
        if sym in WIND:
            market = wind["spread"][WIND[sym]]
            left,right = [{r["date"]:r["value"] for r in market[k]["observations"]} for k in ("m0_price","m1_price")]
            history = [(d,left[d],right[d]) for d in sorted(left.keys() & right.keys())
                       if d<=args.through and left[d] and right[d] and min(left[d],right[d])>0]
        else:
            history = [(d,*extra[sym,d][2:]) for d in wanted[sym] if (sym,d) in extra]
        spreads,ends = [],[]
        for day,n,f in history:
            stale = len(ends)>=2 and any(x==y==z for x,y,z in zip([n,f],ends[-1][1:],ends[-2][1:]))
            if not stale:
                spreads.append(round(abs(n-f),6))
            ends.append([day,n,f])
        seeds[sym]={"baseline":spreads[-252:],"ends":ends[-2:],
                    "source":"terminal close cache" if sym in WIND else "Sina dated contract closes"}
        print(sym,len(spreads),ends[-1:] if ends else [],flush=True)
    (ROOT/"data/style-curve-seed.json").write_text(json.dumps(
        {"through":args.through,"assets":seeds},separators=(",",":"))+"\n",encoding="utf8")

if __name__ == "__main__":
    main()
