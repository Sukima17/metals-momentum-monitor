"""Regression coverage for extending both paper universes without inventing past fills."""
import copy
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import json
import momentum_monitor as m


def bar(spec, day, price):
    return dict(spec, price=price, daily_date=day, daily_open=price, daily_close=price,
                daily_settle=price, bar_time=day+" 15:00:00", signal="long",
                risk_levels={"entry_reference":price,"long_atr_stop":price-8,"short_atr_stop":price+8},
                strategy_comparison=[{"key":"m","latest_target":1}],
                strategy_selection={"selected":{"key":"m","name":"test","latest_target":1}},
                volatility_control={"position_multiplier":1},
                trend_quality={"risk_adjusted_trend":1,"noise_ratio":.2,"volatility_20d_pct":4},
                live_daily={"date":day,"status":"closed","close":price,"high":price,"low":price})


class Admission(unittest.TestCase):
    def test_forward_only_and_same_close_idempotent(self):
        cfg=m.load_config();s={}; spec=next(a for a in cfg["assets"] if a["id"]=="platinum")
        day="2026-12-03"; at=datetime.fromisoformat(day+"T16:00:00+08:00")
        def scan(day,price,at):
            return m.update_individual_forced_books(s,[bar(spec,day,price)],at,cfg)["accounts"][0]
        r=scan(day,335,at)
        self.assertEqual((r["lots"],r["historical_pnl_cny"],r["trades"],r["equity"],r["stop_price"]),(0,0,0,1e6,None))
        plan=r["pending_lots"]; self.assertGreater(plan,0)
        self.assertEqual(scan(day,335,at)["trades"],0)
        r=scan("2026-12-04",339,datetime.fromisoformat("2026-12-04T16:00:00+08:00"))
        self.assertEqual((r["trades"],r["entry_price"],r["lots"]),(1,339,plan))
        self.assertEqual(r["stop_events"],[])
        self.assertAlmostEqual(r["total_costs"],plan*(339*1_000*.00012+50))

    def test_alumina_first_open_is_not_backfilled_after_the_night_open(self):
        cfg=m.load_config();spec=next(a for a in cfg["assets"] if a["id"]=="alumina");s={}
        def scan(day, previous, at):
            a=bar(spec,day,2700)
            a["daily_candles"]=[{"date":previous},{"date":day}]
            return m.update_individual_forced_books(s,[a],datetime.fromisoformat(at),cfg)["accounts"][0]
        self.assertEqual(scan("2026-12-03","2026-12-02","2026-12-04T00:10:00+08:00")["lots"],0)
        self.assertEqual(scan("2026-12-04","2026-12-03","2026-12-04T16:00:00+08:00")["lots"],0)
        self.assertGreater(scan("2026-12-07","2026-12-04","2026-12-07T16:00:00+08:00")["lots"],0)

    def test_existing_portfolio_is_not_reseeded_or_rewritten(self):
        cfg=m.load_config(); before={**cfg,"paper_asset_ids":[i for i in cfg["paper_asset_ids"] if i not in cfg["forward_onboarding_ids"]]}
        originals=[bar(a,"2026-12-03",200) for a in cfg["assets"] if a["id"] not in cfg["forward_onboarding_ids"]]
        extras=[bar(a,"2026-12-03",200) for a in cfg["assets"] if a["id"] in cfg["forward_onboarding_ids"]]
        at=datetime.fromisoformat("2026-12-03T16:00:00+08:00")
        with tempfile.TemporaryDirectory() as t,patch.object(m,"PAPER_PATH",Path(t)/"state.json"),patch.object(m,"PAPER_REPORT_PATH",Path(t)/"report.json"):
            m.update_allocation_paper_portfolio(originals,at,before,{})
            old=json.loads(m.PAPER_PATH.read_text(encoding="utf8"));frozen=copy.deepcopy(old["allocation_portfolio_v1"]["pending_targets"])
            published=m.update_allocation_paper_portfolio(originals+extras,at,cfg,{})
            new=json.loads(m.PAPER_PATH.read_text(encoding="utf8"))
            self.assertEqual(len(published["scope"]),13);self.assertEqual(len(published["individual_forced"]["accounts"]),20)
            for k in ("positions","equity","trades"):
                self.assertEqual(old["allocation_portfolio_v1"][k],new["allocation_portfolio_v1"][k])
            self.assertEqual(frozen,new["allocation_portfolio_v1"]["pending_targets"])
            for k,v in old["individual_forced_v1"]["accounts"].items():
                self.assertEqual(v["history"],new["individual_forced_v1"]["accounts"][k]["history"])
