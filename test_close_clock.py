import unittest
from datetime import datetime
from tools.close_clock import decide,pace
from refresh_control import TZ

class CloseClock(unittest.TestCase):
    def test_ready_bars_promote_unmarked_account_without_waiting_for_oi(self):
        stamp=datetime(2026,12,14,17,13,tzinfo=TZ)
        receipt={'expected':'2026-12-14','market_day':'2026-12-11','book_day':'2026-12-11',
                 'freeze_complete':False,'research':{'research_complete':False}}
        self.assertEqual(decide(stamp,receipt,True),'auto')
        self.assertEqual(decide(stamp,receipt,False),'await-source')
    def test_night_does_not_retry_missed_targets_when_account_is_current(self):
        stamp=datetime(2026,12,14,22,50,tzinfo=TZ)
        r={'expected':'2026-12-14','market_day':'2026-12-14','book_day':'2026-12-14',
           'freeze_complete':False,'research':{'research_complete':True}}
        self.assertEqual(decide(stamp,r,True),'marked-deadline-passed')
        self.assertEqual(decide(stamp,dict(r,book_day='2026-12-11'),True),'auto')
        self.assertEqual(pace(stamp),'12m')
