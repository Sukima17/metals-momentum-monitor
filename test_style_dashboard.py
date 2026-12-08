import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import momentum_monitor
import style_curves as curves
from style_dashboard import closing_prints, curve_points, metrics


class StyleCloseTests(unittest.TestCase):
    def test_observed_price_requires_exact_session_symbol_and_postclose_scan(self):
        day="2026-12-08"
        models={"CU0":{"id":"copper"}}
        asset=dict(id="copper",symbol="CU0",bar_time=day+" 15:00:00",price=94220)
        def prints(asset, timestamp=day+"T16:20:00+08:00"):
            return closing_prints(dict(generated_at=timestamp,assets=[asset]),day,models)
        self.assertEqual(prints(asset),{("CU0",day):94220})
        for changes in [dict(id="aluminium"),dict(bar_time=day+" 14:55:00"),
                        dict(bar_time=day+" 21:00:00"),dict(price=None),dict(price=0)]:
            self.assertEqual(prints({**asset,**changes}),{})
        self.assertEqual(prints(asset,day+"T14:59:00+08:00"),{})
        self.assertEqual(prints({**asset,"bar_time":"2026-12-07 15:00:00"}),{("CU0","2026-12-07"):94220})

    def test_postclose_reuses_both_traded_legs_only_on_their_own_day(self):
        day = "2026-12-04"
        morning = datetime.fromisoformat(day+"T10:00:00+08:00")
        close = datetime.fromisoformat(day+"T15:05:00+08:00")
        self.assertEqual(curves.close_cutoff(morning), "2026-12-03")
        self.assertEqual(curves.close_cutoff(close), day)
        calendar = ["2026-12-03", day]
        wanted = {"CU0": calendar}
        bars = [{"datetime": d, "close": 12., "volume": v} for d,v in zip(calendar,[0,8])]
        with TemporaryDirectory() as tmp, patch.object(momentum_monitor,"STATE_DIR", Path(tmp)), \
             patch.object(curves,"CACHE",Path(tmp)/"raw/style-legs"), patch.object(curves,"fetch_sina_daily_bars") as fetch:
            for code in ("CU2612","CU2701"):
                momentum_monitor.cache_style_leg(code,bars,morning)
            self.assertEqual(curves.collect_pairs(wanted,{"CU0":"SHFE"},calendar,morning,True), {})
            for code in ("CU2612","CU2701"):
                momentum_monitor.cache_style_leg(code,bars,close)
            pairs=curves.collect_pairs(wanted,{"CU0":"SHFE"},calendar,close)
            self.assertEqual(pairs, {("CU0",day):["CU2612","CU2701",12.,12.]})
            fetch.assert_not_called()

    def test_calendar_roll_uses_exchange_sessions_and_changes_year(self):
        start=date(2026,12,1)
        days=[(start+timedelta(days=n)).isoformat() for n in range(25) if (start+timedelta(days=n)).weekday()<5]
        for venue,old,last in [("DCE",days[9],days[10]),("SHFE","2026-12-15","2026-12-16")]:
            self.assertEqual(curves.pair_for_day("CU0",venue,old,days), ["CU2612","CU2701"])
            self.assertEqual(curves.pair_for_day("CU0",venue,last,days), ["CU2701","CU2702"])

    def test_ranks_use_only_earlier_valid_curves_and_ignore_stale_legs(self):
        seed={"through":"2026-12-01","assets":{"CU0":{"baseline":[1]*252,
              "ends":[["2026-11-30",10,9],["2026-12-01",10,11]]}}}
        ledger={"CU0":{"2026-12-02":["a","b",10,3],"2026-12-03":["a","b",12,11]}}
        pts=curve_points(seed,ledger)
        self.assertIsNone(pts["CU0","2026-12-02"]["rank"])
        self.assertEqual(pts["CU0","2026-12-03"]["rank"],50)
        ledger["CU0"]["2026-12-04"]=["a","b",30,10]
        self.assertEqual(curve_points(seed,ledger)["CU0","2026-12-03"],pts["CU0","2026-12-03"])

    def test_tail_is_available_after_720_bars_and_ignores_future_data(self):
        start=date(2021,1,1)
        ds=[(start+timedelta(days=i)).isoformat() for i in range(721)]
        bars={d:(100.,100.+((i//5)%13-6)) for i,d in enumerate(ds)}
        self.assertNotIn("up",metrics(ds[718],bars,ds))
        self.assertEqual(metrics(ds[718],bars,ds)["tailGap"],"shortHistory")
        self.assertEqual(metrics(ds[719],{**bars,ds[0]:(None,100)},ds)["tailGap"],"incompleteBars")
        point=metrics(ds[719],bars,ds)
        self.assertIn("up",point)
        self.assertIn("down",point)
        self.assertEqual(point,metrics(ds[719],bars,ds[:-1]))
