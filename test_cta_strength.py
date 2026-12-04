import math
import unittest

from cta_strength import HORIZONS, StrengthState, anchored_strength
from tools.validate_cta_strength import event


class ContinuousStrengthTests(unittest.TestCase):
    def test_warmup_and_flat_prices(self):
        state = StrengthState()
        for _ in range(127):
            self.assertIsNone(state.advance(100))
        scores = state.preview(100)
        self.assertEqual(set(scores), {"short", "medium", "long", "composite"})
        self.assertTrue(all(score == 0 for score in scores.values()))
        self.assertEqual(scores, state.advance(100))

    def test_scenarios_are_monotone_and_do_not_change_the_state(self):
        state, control = StrengthState(), StrengthState()
        for i in range(245):
            close = 75 + i*0.22 + 10*math.sin(i/9)
            self.assertEqual(state.advance(close), control.advance(close))
        scenarios = [state.preview(close * multiple) for multiple in (0.9, 0.98, 1, 1.02, 1.1)]
        for scenario, next_one in zip(scenarios, scenarios[1:]):
            for horizon in scenario:
                self.assertTrue(-100 < scenario[horizon] < next_one[horizon] < 100)
        for bad in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                state.advance(bad)
        self.assertEqual(scenarios[2], state.advance(close))
        self.assertEqual(scenarios[2], control.advance(close))

    def test_explanation_uses_lagged_risk_and_reconciles_scores(self):
        state, scaled = StrengthState(), StrengthState()
        closes = [math.exp(4 + i*0.001 + 0.015*math.sin(i/5)) for i in range(182)]
        for close in closes:
            state.advance(close)
            scaled.advance(1000*close)
        proposed = closes[-1]*1.015
        details = state.explain(proposed)
        scores = state.preview(proposed)
        scaled_scores = scaled.preview(proposed*1000)
        changes = [math.log(b/a) for a,b in zip(closes[-21:-1], closes[-20:])]
        self.assertAlmostEqual(details["riskPct"], 100*math.sqrt(sum(x*x for x in changes)/20))
        # The scale is known before the prospective close, even at an extreme candidate.
        self.assertEqual(details["riskPct"], state.explain(proposed/2)["riskPct"])
        for key, _, _, lookback in HORIZONS:
            e = details[key]
            self.assertAlmostEqual(e["momentumLogPct"], 100*math.log(proposed/closes[-lookback]))
            self.assertAlmostEqual(scores[key], (e["momentumScore"] + e["emaScore"])/2)
            self.assertAlmostEqual(scores[key], scaled_scores[key], places=8)
        self.assertEqual(scores, state.advance(proposed))

    def test_anchor_clips_the_total_move_and_can_leave_a_position_limit(self):
        self.assertEqual(anchored_strength(90, 30, 60, 1), 100)
        self.assertEqual(anchored_strength(90, 30, 35, 1), 95)
        self.assertEqual(anchored_strength(-90, 30, -20, 1), -100)
        self.assertEqual(anchored_strength(-20, 30, 30, 1.5), -20)

    def test_event_classes_exhaust_all_sign_combinations_and_deadband_edges(self):
        self.assertEqual(event(4.5, 9), "hit")
        self.assertEqual(event(4.4999, 9), "miss")
        self.assertEqual(event(-4.5, 9), "opposite")
        self.assertEqual(event(-4.5, 0), "falseAlarm")
        self.assertEqual(event(2, -2), "bothFlat")


if __name__ == "__main__":
    unittest.main()
