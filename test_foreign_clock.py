import unittest
from datetime import datetime
from refresh_control import TZ
from tools.close_clock import foreign_due
class ForeignClock(unittest.TestCase):
    def test_no_request_before_market_specific_window(self):
        self.assertFalse(foreign_due(datetime(2026,12,14,23,15,tzinfo=TZ),{'FEF':{'latest':'2026-12-11'}}))
    def test_only_singapore_due_after_midnight(self):
        now=datetime(2026,12,15,0,40,tzinfo=TZ)
        self.assertEqual(foreign_due(now,{'FEF':{'latest':'2026-12-11'},'HG':{'latest':'2026-12-11'}}),['FEF'])
        self.assertFalse(foreign_due(now,{'FEF':{'latest':'2026-12-14'}}))
