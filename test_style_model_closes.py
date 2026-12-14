import unittest
from datetime import datetime
from unittest.mock import patch

from style_model_closes import confirmed_view, update


DAY = "2026-12-07"
VIEW = {"action": "观察偏空", "entry_ready": False, "entry_blocks": {"technical": {"label": "技术仅观察，强度不足"}}}


class StyleModelCloses(unittest.TestCase):
    def test_research_only_close_packet_can_supply_night_review_not_a_frozen_order(self):
        from close_packet import for_freeze
        a=dict(self.asset, daily_open=89900, daily_candles=[dict(date=DAY,open=89900,close=90000,low=89800,high=90100)])
        a['research_close_inputs']=dict(symbol='CU0',asof=DAY,hour_asof=DAY+' 15:00:00',price=90000,signal='neutral',
            risk_levels={'source_date':DAY},factor_dates={k:DAY for k in ('technical','method','trend','volatility','stops')},
            strategy_selection={'selected':None},strategy_comparison=[],trend_quality={},volatility_control={},calendar_spread={})
        self.assertIsNone(for_freeze(a,DAY))
        view,source=confirmed_view(a,DAY,datetime.fromisoformat(DAY+'T22:50:00+08:00'))
        self.assertIsNotNone(view)
        self.assertIn('仅研究',source)
    def setUp(self):
        self.asset = {"id": "copper", "symbol": "CU0", "daily_date": DAY, "daily_close": 90000,
                      "bar_time": DAY+" 15:00:00", "operation_view": VIEW,
                      "live_daily": {"date": DAY, "confirmed_date": DAY, "provisional": False, "status": "closed"}}
        self.record = {"id": "copper", "symbol": "CU0", "close": 90000}

    @patch("style_model_closes.for_freeze", return_value=None)
    def test_unfrozen_view_only_during_same_day_close_window(self, _):
        def at(stamp):
            return confirmed_view(self.asset, DAY, datetime.fromisoformat(stamp+"+08:00"))[0]
        self.assertEqual(at(DAY+"T15:05"), VIEW)
        for stamp in (DAY+"T15:04", DAY+"T21:00", "2026-12-08T16:00"):
            self.assertIsNone(at(stamp))
        self.asset["live_daily"]["provisional"] = True
        self.assertIsNone(at(DAY+"T16:00"))

    @patch("style_model_closes.for_freeze", return_value=None)
    def test_entry_is_independent_and_incomplete_prices_are_rejected(self, _):
        latest = {"assets": [self.asset], "generated_at": DAY+"T16:00:00+08:00"}
        styles = {"rows": {DAY: [self.record]}}
        point = update({}, latest, styles)[DAY]["copper"]
        self.assertEqual(point["side"], -1)
        self.assertFalse(point["ready"])
        for wrong in (89000, None):
            self.record["close"] = wrong
            if wrong is None:
                self.asset["daily_close"] = None
            self.assertEqual(update({}, latest, styles), {})
