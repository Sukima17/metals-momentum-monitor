import unittest

from momentum_monitor import run_backtest


class QuickExecution(unittest.TestCase):
    def result(self, opens, scores, hold=10, reverse=False, closes=None):
        bars = [dict(open=p, close=c, high=1e8, low=1) for p, c in zip(opens, closes or opens)]
        direction = "short" if reverse else "long"
        signals = [dict(score=v, signal=direction if i==1 else "neutral") for i,v in enumerate(scores)]
        return run_backtest(bars, signals, {"tick":1}, {"max_holding_bars":hold,"commission_per_side_bps":1.2})

    def test_reversal_known_at_close_only_fills_next_open(self):
        for side in (1,-1):
            scores=[0,0,-40*side,0]
            expected=100*(side*(80-100)-2-(100+80)*0.00012)/100
            for closes in ([99,94,198,120],[50,90,70,95]):
                r=self.result([60,80,100,80], scores, reverse=side<0, closes=closes)
                self.assertEqual(r["trades"],1)
                self.assertAlmostEqual(r["net_return_pct"],expected)
            self.assertEqual(self.result([60,80,100], scores[:-1], reverse=side<0)["trades"],0)

    def test_time_exit_no_artificial_liquidation_on_last_close(self):
        self.assertEqual(self.result([99,99,100,110], [0]*4, hold=2)["trades"],0)
        r=self.result([99,99,100,110,120],[0]*5,hold=2)
        self.assertAlmostEqual(r["net_return_pct"],20-2-220*.00012)
