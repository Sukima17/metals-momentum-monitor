"""Research-summary regression checks; no market requests or paper-ledger writes."""
import unittest

from momentum_monitor import build_operation_research_view as view


class OperationAuditTests(unittest.TestCase):
    def setUp(self):
        self.asset = {
            "daily_date": "2026-09-16", "signal": "long",
            "strategy_selection": {"selected": {"name": "趋势", "key": "risk_adjusted_trend",
                                                "latest_target": 1, "sharpe": 0.6, "trades": 15}},
            "trend_quality": {"risk_adjusted_trend": 0.25},
            "volatility_control": {"position_multiplier": 0.35, "regime_text": "波动飙升"},
            "returns": {"month": 3.0}, "capital_bucket": "trend_long",
            "calendar_spread": {"status": "ok", "structure": "contango", "structure_side": -1},
            "trend_diagnostics": {
                "date": "2026-09-16", "pband": 1.1, "oi_week_pct": 2.0,
                "momentum": {"value": "上行动能减弱", "note": "三日柱值连续回落", "alert": True},
                "positioning": {"value": "上轨外增仓", "note": "%B 1.1", "alert": True},
            },
        }

    def test_non_voting_alerts(self):
        report = view(self.asset)
        self.assertEqual([r["status"] for r in report["risk_checks"].values()], ["alert", "alert"])
        self.assertTrue(report["entry_ready"])
        self.assertEqual(report["position_multiplier"], 0.35)
        self.assertEqual(report["action"], "顺势做多")
        self.assertIn("共用", report["votes"]["method"]["detail"])
        for name in ("momentum", "positioning"):
            self.asset["trend_diagnostics"][name]["alert"] = False
        cleared = view(self.asset)
        self.assertEqual([r["status"] for r in cleared["risk_checks"].values()], ["clear", "clear"])
        self.assertEqual((cleared["action"], cleared["conflicts"]), (report["action"], []))

    def test_unconfirmed_observations_do_not_replace_missing_data(self):
        self.asset["live_daily"] = {"provisional": True, "date": "2026-09-17"}
        self.asset["trend_diagnostics"]["date"] = "2026-09-17"
        report = view(self.asset)
        self.assertTrue(all(r["status"] == "unavailable" for r in report["risk_checks"].values()))
        self.assertEqual(report["capital_alignment"], "待核")
        self.assertTrue(report["entry_ready"])

    def test_missing_oi_is_not_confirmation(self):
        self.asset["trend_diagnostics"].update(oi_week_pct=None, positioning={
            "alert": False, "value": "上轨外 · 持仓待核", "note": "仅主连"})
        report = view(self.asset)
        self.assertEqual(report["risk_checks"]["positioning"]["status"], "unavailable")
        self.assertEqual(report["capital_alignment"], "待核")
        self.assertEqual(report["risk_checks"]["momentum"]["status"], "alert")

    def test_watch_is_not_entry(self):
        report = view(dict(self.asset, signal="watch_long"))
        self.assertTrue(report["aligned"])
        self.assertFalse(report["entry_ready"])
        self.assertTrue(any("观察级" in c for c in report["conflicts"]))

    def test_every_missing_gate_reported(self):
        for quality in ({}, {"risk_adjusted_trend": 0.0, "volatility_20d_pct": 0}):
            report = view({"trend_quality": quality})
            self.assertFalse(report["entry_ready"])
            self.assertEqual(len(report["conflicts"]), 4)
            self.assertEqual(report["votes"]["trend"]["label"], "待核")

    def test_opposite_and_short_cases(self):
        self.asset.update(signal="short", trend_quality={"risk_adjusted_trend": -0.25})
        self.assertEqual(view(self.asset)["action"], "暂缓开仓")
        self.asset["strategy_selection"]["selected"]["latest_target"] = -1
        self.assertEqual(view(self.asset)["action"], "顺势做空")
        self.assertFalse(view(dict(self.asset, volatility_control={}))["entry_ready"])

    def test_compact_reasons_cover_each_block_without_counting_observations(self):
        self.asset.update(signal="watch_long", trend_quality={"risk_adjusted_trend": -0.2})
        self.asset["strategy_selection"]["selected"]["latest_target"] = -1
        report = view(self.asset)
        blocks = report["entry_blocks"]
        self.assertEqual([b["detail"] for b in blocks.values()], report["conflicts"])
        self.assertEqual(list(blocks), ["technical", "method", "trend"])
        self.assertIn("方法偏空，与技术偏多相反", blocks["method"]["label"])
        self.assertIn("不足0.25", blocks["trend"]["label"])
        self.assertTrue(report["risk_warnings"])
        self.asset["trend_quality"]["risk_adjusted_trend"] = -0.25
        self.assertIn("与技术反向", view(self.asset)["entry_blocks"]["trend"]["label"])
        self.assertFalse(view(dict(self.asset, signal="short"))["entry_blocks"])


if __name__ == "__main__":
    unittest.main()
