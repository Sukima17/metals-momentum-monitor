import copy
from datetime import date,timedelta
import unittest
from move_watch import inspect,squeeze,expected_ends,excursion


def bar(date,close=100,h=101,l=99):
    return dict(datetime=date,open=100,high=h,low=l,close=close)


class MoveWatchTests(unittest.TestCase):
    def test_independent_and_no_mutation(self):
        d=date(2026,1,1)
        rows=[bar(str(d+timedelta(days=i)),100+(4 if i%2 else -4) if i<120 else 100,106,94) for i in range(140)]
        rows[-1]=bar(rows[-1]["datetime"],100,107,94)
        saved=copy.deepcopy(rows)
        r=inspect(rows,[],rows[-1]["datetime"],"AG")
        self.assertTrue(r["setup"]["active"] and r["move"]["active"])
        self.assertEqual(r["move"]["state"],"双向已触及")
        self.assertEqual(r["move"]["outcome"],"收盘回到阈内")
        self.assertEqual(rows,saved)

    def test_missing_setup_does_not_hide_move_and_precise_threshold(self):
        r=inspect([bar("2026-12-02"),bar("2026-12-03",101,105,99)],[],"2026-12-03","PD")
        self.assertEqual(r["setup"]["state"],"待核");self.assertEqual(r["move"]["state"],"向上已触及")
        self.assertIn("待核",r["move"]["first"]["上"])
        self.assertFalse(inspect([bar("2026-12-02"),bar("2026-12-03",100,104.99,95.01)],[],"2026-12-03","PD")["move"]["active"])

    def test_exact_session_and_ignore_next_night(self):
        prev=bar("2026-12-02");last=bar("2026-12-03",105,106,99)
        stamps=sorted(expected_ends(prev["datetime"],last["datetime"],"AG"))
        minute=[bar(s) for s in stamps];minute[0]["high"]=106;minute[-1].update(high=105,close=105)
        minute.append(bar("2026-12-03 21:05:00",90,110,79))
        m=excursion(prev,last,minute,"AG")
        self.assertEqual(m["state"],"向上已触及")
        self.assertEqual(m["first"]["上"],"12-02 21:00–21:05（5分钟）")
        self.assertTrue(m["time_verified"])
        self.assertFalse(excursion(prev,last,minute[1:],"AG")["time_verified"])

    def test_stale_and_breakout(self):
        self.assertEqual(inspect([bar("2026-12-01"),bar("2026-12-02")],[],"2026-12-03","PD")["move"]["state"],"待核")
        rows=[bar("date") for _ in range(140)];rows[-1]=bar("date",107,108,100)
        self.assertFalse(squeeze(rows)["active"])
        self.assertEqual(inspect([bar("2026-12-03")]*2,[],"2026-12-03","PD")["setup"]["state"],"待核")


if __name__=="__main__":unittest.main()
