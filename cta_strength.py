"""Continuous close-only trend strength and a report-anchored position estimate."""

from collections import deque
from math import hypot, isfinite, log, sqrt


HORIZONS = (("short", 8, 32, 20), ("medium", 16, 64, 60), ("long", 32, 128, 120))
WARMUP = 128
RISK_WINDOW = 20


def _ema_noise(fast, slow):
    """RMS spread of two price EMAs under independent unit-variance increments."""
    a = 1 - 2 / (fast + 1)
    b = 1 - 2 / (slow + 1)
    return sqrt(a*a / (1-a*a) + b*b / (1-b*b) - 2*a*b / (1-a*b))


_EMA_SCALES = {name: _ema_noise(fast, slow) for name, fast, slow, _ in HORIZONS}
_ALPHAS = {span: 2 / (span + 1) for _, fast, slow, _ in HORIZONS for span in (fast, slow)}


class StrengthState:
    """One state per instrument. Advance observed closes; preview one hypothetical close."""

    def __init__(self):
        self._logs = deque(maxlen=WARMUP)
        self._return_squares = deque(maxlen=RISK_WINDOW)
        self._ema = {}

    def _step(self, close, *, commit=False, explain=False):
        if not isfinite(close) or close <= 0:
            raise ValueError("close must be positive and finite")
        price = log(close)
        averages = {span: self._ema[span] + alpha * (price - self._ema[span])
                    if self._ema else price for span, alpha in _ALPHAS.items()}
        output = None
        if len(self._logs) >= WARMUP - 1:
            risk = max(1e-6, sqrt(sum(self._return_squares) / RISK_WINDOW))
            scores = {}
            evidence = {"riskPct": 100 * risk} if explain else None
            for name, fast, slow, lookback in HORIZONS:
                gap = averages[fast] - averages[slow]
                log_return = price - self._logs[-lookback]
                spread = gap / (risk * _EMA_SCALES[name])
                momentum = log_return / (risk * sqrt(lookback))
                ema_score = 100 * spread / hypot(1, spread)
                momentum_score = 100 * momentum / hypot(1, momentum)
                scores[name] = (ema_score + momentum_score) / 2
                if explain:
                    evidence[name] = dict(emaLogPct=100*gap, momentumLogPct=100*log_return,
                                          emaZ=spread, momentumZ=momentum,
                                          emaScore=ema_score, momentumScore=momentum_score)
            scores["composite"] = sum(scores.values()) / len(HORIZONS)
            output = evidence if explain else scores
        if commit:
            if self._logs:
                self._return_squares.append((price - self._logs[-1])**2)
            self._logs.append(price)
            self._ema = averages
        return output

    def advance(self, close):
        return self._step(close, commit=True)

    def preview(self, close):
        return self._step(close)

    def explain(self, close):
        """Show the lagged daily risk, log-price inputs, z-scores and bounded component scores."""
        return self._step(close, explain=True)


def anchored_strength(anchor, base_composite, current_composite, gain):
    """Anchor once at the report cutoff. Scale cumulative model change in percentage points."""
    return max(-100, min(100, anchor + gain * (current_composite - base_composite)))
