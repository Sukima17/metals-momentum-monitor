import unittest
from datetime import datetime
from tools.check_close_retries import classify,TZ
from tools.publish_research import latest

class ResearchRelease(unittest.TestCase):
    def test_late_scheduler_and_manual_runs(self):
        now=datetime(2026,12,10,16,5,tzinfo=TZ)
        row=dict(display_title='定时刷新 [17 7 * * 1-5]',created_at='2026-12-10T07:38:00+00:00',run_started_at='2026-12-10T07:39:00+00:00',event='schedule',status='completed')
        self.assertEqual(classify(now,[]),(['15:17'],[]))
        self.assertEqual(classify(now,[dict(row,event='workflow_dispatch'),dict(row,status='queued')]),(['15:17'],[]))
        self.assertEqual(classify(now,[row]),([],['15:17']))
        self.assertEqual(classify(datetime(2026,12,12,21,tzinfo=TZ),[]),([],[]))
    def test_unknown_not_zero(self):
        self.assertEqual(latest(dict(history=[dict(date='2026-12-09',close=10,net=0),dict(date='2026-12-10',close=11,net=None)])),'2026-12-09')
