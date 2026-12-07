import unittest
from datetime import datetime
from unittest.mock import patch

from style_model_closes import confirmed_view, update


DAY = "2026-12-07"
VIEW = {"action": "观察偏空", "entry_ready": False, "entry_blocks": {"technical": {"label": "技术仅观察，强度不足"}}}


class StyleModelCloses(unittest.TestCase):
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
