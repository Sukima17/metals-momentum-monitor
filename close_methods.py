"""Dependency-free, no-lookahead strategy comparison for futures research."""

from __future__ import annotations

import math
import statistics
from trend_core import trend20
from datetime import datetime, timedelta
from typing import Any, Callable


SignalFn = Callable[[list[dict[str, Any]], int], int]

LOW_TURNOVER_STRATEGIES = {"ma_trend", "turtle_20_10", "ewmac_ensemble", "tsmom_ensemble"}


def _ema(values: list[float], period: int) -> list[float]:
    alpha = 2 / (period + 1)
    output = [values[0]]
    for value in values[1:]:
        output.append(alpha * value + (1 - alpha) * output[-1])
    return output


def _rsi(values: list[float], index: int, period: int = 14) -> float:
    changes = [values[j] - values[j - 1] for j in range(index - period + 1, index + 1)]
    gains = sum(max(value, 0) for value in changes) / period
    losses = sum(max(-value, 0) for value in changes) / period
    return 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)


def _atr(bars: list[dict[str, Any]], index: int, period: int = 14) -> float:
    ranges = []
    for cursor in range(index - period + 1, index + 1):
        previous = bars[cursor - 1]["close"] if cursor else bars[cursor]["close"]
        bar = bars[cursor]
        ranges.append(max(bar["high"] - bar["low"], abs(bar["high"] - previous), abs(bar["low"] - previous)))
    return statistics.fmean(ranges)


def _daily_four_factor(bars: list[dict[str, Any]], index: int) -> int:
    if index < 21:
        return 0
    closes = [bar["close"] for bar in bars]
    close = closes[index]
    prior = bars[index - 20 : index]
    rsi = _rsi(closes, index)
    long_count = sum((close / closes[index - 5] - 1 > 0.03, close > max(row["high"] for row in prior), close > statistics.fmean(closes[index - 19 : index + 1]), 50 <= rsi <= 70))
    short_count = sum((close / closes[index - 5] - 1 < -0.03, close < min(row["low"] for row in prior), close < statistics.fmean(closes[index - 19 : index + 1]), 30 <= rsi <= 50))
    return 1 if long_count >= 3 else -1 if short_count >= 3 else 0


def _ma_trend(bars: list[dict[str, Any]], index: int) -> int:
    if index < 59:
        return 0
    closes = [row["close"] for row in bars]
    ma10 = statistics.fmean(closes[index - 9 : index + 1])
    ma30 = statistics.fmean(closes[index - 29 : index + 1])
    ma60 = statistics.fmean(closes[index - 59 : index + 1])
    return 1 if ma10 > ma30 > ma60 else -1 if ma10 < ma30 < ma60 else 0


def _fibonacci_channel(bars: list[dict[str, Any]], index: int) -> int:
    if index < 55:
        return 0
    prior = bars[index - 55 : index]
    high = max(row["high"] for row in prior)
    low = min(row["low"] for row in prior)
    upper = low + (high - low) * 0.618
    lower = high - (high - low) * 0.618
    ma20 = statistics.fmean(row["close"] for row in bars[index - 19 : index + 1])
    close = bars[index]["close"]
    return 1 if close > upper and close > ma20 else -1 if close < lower and close < ma20 else 0


def _fdt_channel_baseline(bars: list[dict[str, Any]], index: int) -> int:
    """Adapted research baseline from FDT's independently described trend sub-signals."""
    if index < 60:
        return 0
    closes = [row["close"] for row in bars[: index + 1]]
    close = closes[-1]
    votes = []
    for window, upper_cut, lower_cut in ((20, 0.95, 0.05), (55, 0.80, 0.20)):
        sample = bars[index - window + 1 : index + 1]
        high, low = max(row["high"] for row in sample), min(row["low"] for row in sample)
        position = 0.5 if high == low else (close - low) / (high - low)
        votes.append(1 if position > upper_cut else -1 if position < lower_cut else 0)
    sample20 = closes[-20:]
    mean20, deviation = statistics.fmean(sample20), statistics.pstdev(sample20)
    percent_b = 0.5 if deviation == 0 else (close - (mean20 - 2 * deviation)) / (4 * deviation)
    votes.append(1 if percent_b > 0.95 else -1 if percent_b < 0.05 else 0)
    fast, slow = _ema(closes, 12), _ema(closes, 26)
    macd = [left - right for left, right in zip(fast, slow)]
    signal = _ema(macd, 9)
    votes.append(1 if macd[-1] > signal[-1] else -1)
    return 1 if sum(value > 0 for value in votes) >= 3 else -1 if sum(value < 0 for value in votes) >= 3 else 0


def _make_turtle_signal(entry_window: int = 20, exit_window: int = 10) -> SignalFn:
    """VeighNa-style Turtle 20/10 channel state, evaluated sequentially."""
    position = 0

    def signal(bars: list[dict[str, Any]], index: int) -> int:
        nonlocal position
        if index < entry_window:
            return 0
        close = bars[index]["close"]
        entry_sample = bars[index - entry_window : index]
        exit_sample = bars[index - exit_window : index]
        if position > 0 and close < min(row["low"] for row in exit_sample):
            position = 0
        elif position < 0 and close > max(row["high"] for row in exit_sample):
            position = 0
        if position == 0:
            if close > max(row["high"] for row in entry_sample):
                position = 1
            elif close < min(row["low"] for row in entry_sample):
                position = -1
        return position

    return signal


def _make_bollinger_cci_signal(window: int = 20, deviation: float = 2.0) -> SignalFn:
    """Persistent Bollinger breakout gated by CCI; exits at the middle band."""
    position = 0

    def signal(bars: list[dict[str, Any]], index: int) -> int:
        nonlocal position
        if index < window:
            return 0
        sample = bars[index - window + 1 : index + 1]
        closes = [row["close"] for row in sample]
        typical = [(row["high"] + row["low"] + row["close"]) / 3 for row in sample]
        middle = statistics.fmean(closes)
        std = statistics.pstdev(closes)
        typical_mean = statistics.fmean(typical)
        mean_deviation = statistics.fmean(abs(value - typical_mean) for value in typical)
        cci = 0.0 if mean_deviation == 0 else (typical[-1] - typical_mean) / (0.015 * mean_deviation)
        close = closes[-1]
        if position > 0 and close < middle:
            position = 0
        elif position < 0 and close > middle:
            position = 0
        if position == 0 and std > 0:
            if close > middle + deviation * std and cci > 0:
                position = 1
            elif close < middle - deviation * std and cci < 0:
                position = -1
        return position

    return signal


def _ewmac_ensemble(bars: list[dict[str, Any]], index: int) -> int:
    """Multi-speed EWMAC vote inspired by volatility-scaled managed-futures systems."""
    if index < 192:
        return 0
    closes = [row["close"] for row in bars[: index + 1]]
    votes = []
    for fast_period, slow_period in ((16, 48), (32, 96), (64, 192)):
        fast = _ema(closes, fast_period)[-1]
        slow = _ema(closes, slow_period)[-1]
        votes.append(1 if fast > slow else -1 if fast < slow else 0)
    score = sum(votes)
    return 1 if score > 0 else -1 if score < 0 else 0


def _tsmom_ensemble(bars: list[dict[str, Any]], index: int) -> int:
    """Time-series momentum vote across 20/60/120 trading-day horizons."""
    if index < 120:
        return 0
    close = bars[index]["close"]
    votes = [1 if close > bars[index - lag]["close"] else -1 if close < bars[index - lag]["close"] else 0 for lag in (20, 60, 120)]
    score = sum(votes)
    return 1 if score > 0 else -1 if score < 0 else 0


def _risk_adjusted_trend_signal(bars: list[dict[str, Any]], index: int) -> int:
    """20-day trend divided by 20-day horizon volatility, filtered by 3-day noise."""
    q = trend20([row["close"] for row in bars[max(0,index-20):index+1]])
    if q is None or abs(q[3]) < .5 or q[4] > .75:
        return 0
    return 1 if q[3] > 0 else -1


def _five_minute_momentum(bars: list[dict[str, Any]], index: int) -> int:
    if index < 22:
        return 0
    closes = [row["close"] for row in bars]
    close = closes[index]
    atr = _atr(bars, index)
    threshold = max(0.0008, 0.85 * atr / close * math.sqrt(6))
    momentum = close / closes[index - 6] - 1
    ema8, ema21 = _ema(closes[: index + 1], 8)[-1], _ema(closes[: index + 1], 21)[-1]
    rsi = _rsi(closes, index)
    prior = bars[index - 20 : index]
    long_count = sum((momentum > threshold, close > max(row["high"] for row in prior), close > ema8 > ema21, 55 <= rsi <= 75))
    short_count = sum((momentum < -threshold, close < min(row["low"] for row in prior), close < ema8 < ema21, 25 <= rsi <= 45))
    return 1 if long_count >= 3 else -1 if short_count >= 3 else 0


def run_strategy(
    bars: list[dict[str, Any]], signal_fn: SignalFn, tick: float, frequency: str,
    fee_per_side: float = 0.00012, slippage_ticks: float = 1.0, warmup: int = 60,
    evaluation_start: str | None = None,
) -> dict[str, Any]:
    """Signal at close[i], execute at open[i+1]; every side pays fee and one tick."""
    if len(bars) < warmup + 5:
        return {"status": "insufficient", "frequency": frequency, "trades": 0, "net_return_pct": None}
    targets = [0] * len(bars)
    for index in range(warmup, len(bars) - 1):
        targets[index + 1] = signal_fn(bars, index)
    # Stateful signal factories advance exactly once on each confirmed bar.
    close_signal = signal_fn(bars, len(bars)-1)

    evaluation_index = warmup + 1
    if evaluation_start:
        evaluation_index = max(evaluation_index, next((index for index, row in enumerate(bars) if row["datetime"] >= evaluation_start), len(bars) - 1))
    equity, peak, max_drawdown = 1.0, 1.0, 0.0
    interval_returns: list[float] = []
    return_series: list[dict[str, Any]] = []
    previous_target = 0
    for index in range(evaluation_index, len(bars) - 1):
        price = bars[index]["open"]
        next_price = bars[index + 1]["open"]
        target = targets[index]
        turnover = abs(target - previous_target)
        friction = turnover * (fee_per_side + slippage_ticks * tick / price) if price > 0 else 0.0
        period_return = target * (next_price / price - 1) - friction
        interval_returns.append(period_return)
        if frequency == "daily":
            return_series.append({"date": bars[index + 1]["datetime"][:10], "return": period_return})
        equity *= 1 + period_return
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity / peak - 1)
        previous_target = target

    trades: list[float] = []
    entry_price: float | None = None
    entry_cost = 0.0
    side = 0

    def side_cost(price: float) -> float:
        return fee_per_side + slippage_ticks * tick / price if price > 0 else 0.0

    for index in range(evaluation_index, len(bars)):
        target = targets[index]
        execution = bars[index]["open"]
        if target == side:
            continue
        if side and entry_price:
            trades.append(side * (execution / entry_price - 1) - entry_cost - side_cost(execution))
        entry_price = execution if target else None
        entry_cost = side_cost(execution) if target else 0.0
        side = target

    # An open position is not a completed round trip.  Keep its mark-to-market
    # separate so it cannot inflate trade count or win rate.
    open_trade_unrealized_pct = None
    if side and entry_price:
        open_trade_unrealized_pct = (
            side * (float(bars[-1]["close"]) / entry_price - 1) - entry_cost
        ) * 100

    positive = sum(value > 0 for value in trades)
    gross_profit = sum(value for value in trades if value > 0)
    gross_loss = abs(sum(value for value in trades if value < 0))
    bars_per_year = 252
    if frequency == "5m":
        counts: dict[str, int] = {}
        for row in bars:
            day = row["datetime"][:10]
            counts[day] = counts.get(day, 0) + 1
        bars_per_year = 252 * max(1, round(statistics.median(counts.values())))
    mean_return = statistics.fmean(interval_returns) if interval_returns else 0.0
    volatility = statistics.stdev(interval_returns) if len(interval_returns) > 1 else 0.0
    sharpe = mean_return / volatility * math.sqrt(bars_per_year) if volatility > 0 else 0.0
    return {
        "status": "ok", "frequency": frequency, "trades": len(trades),
        "win_rate_pct": positive / len(trades) * 100 if trades else None,
        "net_return_pct": (equity - 1) * 100,
        "annual_return_pct": (equity ** (bars_per_year / max(1, len(interval_returns))) - 1) * 100 if equity > 0 else -100.0,
        "max_drawdown_pct": max_drawdown * 100, "sharpe": sharpe,
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else None,
        "avg_trade_pct": statistics.fmean(trades) * 100 if trades else None,
        "positive_trades": positive, "latest_target": close_signal,
        "latest_close_signal": close_signal, "next_method_target": close_signal,
        "signal_asof": bars[-1]["datetime"], "last_open_target": targets[-1],
        "sample_start": bars[evaluation_index]["datetime"], "sample_end": bars[-1]["datetime"],
        "observations": len(interval_returns), "return_series": return_series,
        "open_position": side, "open_trade_unrealized_pct": open_trade_unrealized_pct,
        "trade_definition": "仅统计已平仓往返交易；未平仓浮盈亏单列，不计入交易数或胜率。",
    }


def run_four_factor_fib_atr(
    bars: list[dict[str, Any]], tick: float, frequency: str = "daily",
    fee_per_side: float = 0.00012, slippage_ticks: float = 1.0,
    warmup: int = 60, evaluation_start: str | None = None,
) -> dict[str, Any]:
    """Four-factor entries with persistent ATR stop and lagged 0.618 trailing exit.

    Signals are observed at close[i-1] and executed at open[i].  A zero score
    holds the existing position rather than forcing an exit.  The trailing
    level used inside bar[i] is based only on completed bars through i-1; bar
    i's high/low can update the level for the following bar, never itself.
    """
    if len(bars) < warmup + 5:
        return {"status": "insufficient", "frequency": frequency, "trades": 0, "net_return_pct": None}
    evaluation_index = warmup + 1
    if evaluation_start:
        evaluation_index = max(
            evaluation_index,
            next((index for index, row in enumerate(bars) if row["datetime"] >= evaluation_start), len(bars) - 1),
        )
    equity, peak, max_drawdown = 1.0, 1.0, 0.0
    position = 0
    entry_price: float | None = None
    entry_atr = 0.0
    run_extreme: float | None = None
    trailing_level: float | None = None
    trade_cost = 0.0
    trades: list[float] = []
    interval_returns: list[float] = []
    return_series: list[dict[str, Any]] = []
    stop_exits = 0
    reversal_exits = 0

    def side_cost(price: float) -> float:
        return fee_per_side + slippage_ticks * tick / price if price > 0 else 0.0

    def close_trade(exit_price: float, reason: str) -> None:
        nonlocal position, entry_price, entry_atr, run_extreme, trailing_level, trade_cost, stop_exits, reversal_exits
        if position and entry_price:
            exit_cost = side_cost(exit_price)
            trades.append(position * (exit_price / entry_price - 1) - trade_cost - exit_cost)
            if reason == "stop":
                stop_exits += 1
            elif reason == "reversal":
                reversal_exits += 1
        position = 0
        entry_price = None
        entry_atr = 0.0
        run_extreme = None
        trailing_level = None
        trade_cost = 0.0

    for index in range(evaluation_index, len(bars) - 1):
        bar = bars[index]
        opening = float(bar["open"])
        next_open = float(bars[index + 1]["open"])
        desired = _daily_four_factor(bars, index - 1)
        period_return = 0.0

        if desired and desired != position:
            if position:
                period_return -= side_cost(opening)
                close_trade(opening, "reversal")
            position = desired
            entry_price = opening
            entry_atr = _atr(bars, index - 1)
            run_extreme = opening
            trailing_level = None
            trade_cost = side_cost(opening)
            period_return -= trade_cost

        exited = False
        if position and entry_price:
            fixed_stop = entry_price - 2 * entry_atr if position > 0 else entry_price + 2 * entry_atr
            active_stop = fixed_stop
            if trailing_level is not None:
                active_stop = max(active_stop, trailing_level) if position > 0 else min(active_stop, trailing_level)
            if position > 0 and opening <= active_stop:
                exit_price = opening
                exited = True
            elif position < 0 and opening >= active_stop:
                exit_price = opening
                exited = True
            elif position > 0 and float(bar["low"]) <= active_stop:
                exit_price = active_stop
                exited = True
            elif position < 0 and float(bar["high"]) >= active_stop:
                exit_price = active_stop
                exited = True
            if exited:
                period_return += position * (exit_price / opening - 1) - side_cost(exit_price)
                close_trade(exit_price, "stop")
            else:
                period_return += position * (next_open / opening - 1)
                if position > 0:
                    run_extreme = max(float(run_extreme or entry_price), float(bar["high"]))
                    if run_extreme >= entry_price * 1.002:
                        trailing_level = entry_price + (run_extreme - entry_price) * 0.618
                else:
                    run_extreme = min(float(run_extreme or entry_price), float(bar["low"]))
                    if run_extreme <= entry_price * 0.998:
                        trailing_level = entry_price - (entry_price - run_extreme) * 0.618

        interval_returns.append(period_return)
        return_series.append({"date": bars[index + 1]["datetime"][:10], "return": period_return})
        equity *= 1 + period_return
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity / peak - 1)

    latest_signal = _daily_four_factor(bars, len(bars) - 1)
    # Compute final-bar method state separately. Historical return intervals end at
    # the last open; later observations must not leak into those metrics.
    old_decision = _daily_four_factor(bars, len(bars)-2)
    last_open = old_decision or position
    final_bar = bars[-1]
    if old_decision and old_decision != position:
        cost_basis = float(final_bar["open"])
        guard = cost_basis - old_decision * 2 * _atr(bars,len(bars)-2)
    elif position and entry_price is not None:
        guard = entry_price-position*2*entry_atr
        if trailing_level is not None:
            guard = max(guard,trailing_level) if position>0 else min(guard,trailing_level)
    else:
        guard = None
    touched = guard is not None and ((last_open>0 and final_bar["low"]<=guard) or (last_open<0 and final_bar["high"]>=guard))
    close_inventory = 0 if touched else last_open
    latest_target = latest_signal or close_inventory
    unrealized_trade_pct = None
    if position and entry_price:
        unrealized_trade_pct = (
            position * (float(bars[-1]["close"]) / entry_price - 1) - trade_cost
        ) * 100
    positive = sum(value > 0 for value in trades)
    gross_profit = sum(value for value in trades if value > 0)
    gross_loss = abs(sum(value for value in trades if value < 0))
    mean_return = statistics.fmean(interval_returns) if interval_returns else 0.0
    volatility = statistics.stdev(interval_returns) if len(interval_returns) > 1 else 0.0
    sharpe = mean_return / volatility * math.sqrt(252) if volatility > 0 else 0.0
    return {
        "status": "ok", "frequency": frequency, "trades": len(trades),
        "win_rate_pct": positive / len(trades) * 100 if trades else None,
        "net_return_pct": (equity - 1) * 100,
        "annual_return_pct": (equity ** (252 / max(1, len(interval_returns))) - 1) * 100 if equity > 0 else -100.0,
        "max_drawdown_pct": max_drawdown * 100, "sharpe": sharpe,
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else None,
        "avg_trade_pct": statistics.fmean(trades) * 100 if trades else None,
        "positive_trades": positive, "latest_target": latest_target,
        "latest_close_signal": latest_signal, "next_method_target": latest_target,
        "signal_asof": bars[-1]["datetime"], "last_open_target": last_open,
        "method_held_after_last_bar": close_inventory, "method_stop_on_last_bar": touched,
        "sample_start": bars[evaluation_index]["datetime"], "sample_end": bars[-1]["datetime"],
        "observations": len(interval_returns), "return_series": return_series,
        "open_position": position, "open_trade_unrealized_pct": unrealized_trade_pct,
        "stop_exits": stop_exits, "reversal_exits": reversal_exits,
        "trade_definition": "仅统计已平仓往返交易；零评分保持原仓；未平仓浮盈亏单列，不计胜率。",
        "execution_note": "收盘信号次日开盘执行；2×ATR固定止损；0.618追踪线仅用前一日已完成高低点，跳空按开盘不利成交。",
    }


def _extended_horizon_result(
    bars: list[dict[str, Any]], signal_factory: Callable[[], SignalFn], tick: float,
    fee: float, slip: float, warmup: int,
) -> dict[str, Any]:
    """Use the longest fully covered 5y/3y window; never synthesize missing history."""
    if not bars:
        return {"status": "insufficient", "window_label": "长周期数据不足", "selection_role": "context_only"}
    latest = datetime.fromisoformat(bars[-1]["datetime"])
    parsed = [datetime.fromisoformat(row["datetime"]) for row in bars]
    for years in (5, 3):
        evaluation_start = latest - timedelta(days=round(365.25 * years))
        evaluation_index = next((index for index, value in enumerate(parsed) if value >= evaluation_start), len(bars))
        if evaluation_index < warmup + 1 or len(bars) - evaluation_index < 200 * years:
            continue
        scoped = bars[max(0, evaluation_index - warmup - 5) :]
        result = run_strategy(
            scoped, signal_factory(), tick, "daily", fee, slip, warmup,
            evaluation_start.isoformat(sep=" "),
        )
        result.pop("return_series", None)
        return {
            **result,
            "window_years": years,
            "window_label": f"{years}年",
            "selection_role": "context_only",
            "source_mode": "同一行情源的主力连续日线（真实历史，未补造）",
            "note": "仅用于低换手方法的长期稳定性核验，不替代最近一年门槛，也不直接触发方法切换。",
        }
    return {
        "status": "insufficient", "window_label": "长周期数据不足", "selection_role": "context_only",
        "available_start": bars[0]["datetime"], "available_end": bars[-1]["datetime"],
        "note": "真实日线覆盖不足3年，未补造历史。",
    }


def _extended_managed_horizon_result(
    bars: list[dict[str, Any]], tick: float, fee: float, slip: float, warmup: int = 60,
) -> dict[str, Any]:
    """Long-window verification for the managed four-factor strategy."""
    if not bars:
        return {"status": "insufficient", "window_label": "长周期数据不足", "selection_role": "context_only"}
    latest = datetime.fromisoformat(bars[-1]["datetime"])
    parsed = [datetime.fromisoformat(row["datetime"]) for row in bars]
    for years in (5, 3):
        evaluation_start = latest - timedelta(days=round(365.25 * years))
        evaluation_index = next((index for index, value in enumerate(parsed) if value >= evaluation_start), len(bars))
        if evaluation_index < warmup + 1 or len(bars) - evaluation_index < 200 * years:
            continue
        scoped = bars[max(0, evaluation_index - warmup - 5) :]
        result = run_four_factor_fib_atr(
            scoped, tick, "daily", fee, slip, warmup, evaluation_start.isoformat(sep=" "),
        )
        result.pop("return_series", None)
        return {
            **result, "window_years": years, "window_label": f"{years}年",
            "selection_role": "context_only",
            "source_mode": "同一行情源的主力连续日线（真实历史，未补造）",
            "note": "固定参数长期核验；不因焦煤近期结果调参，也不替代最近一年硬门槛。",
        }
    return {
        "status": "insufficient", "window_label": "长周期数据不足", "selection_role": "context_only",
        "available_start": bars[0]["datetime"], "available_end": bars[-1]["datetime"],
        "note": "真实日线覆盖不足3年，未补造历史。",
    }


def compare_strategies(
    daily: list[dict[str, Any]], five: list[dict[str, Any]], asset: dict[str, Any], config: dict[str, Any],
    extended_daily: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    fee = float(config.get("commission_per_side_bps", 1.2)) / 10000
    slip = float(config.get("slippage_ticks_per_side", 1))
    latest_daily = datetime.fromisoformat(daily[-1]["datetime"])
    evaluation_start = (latest_daily - timedelta(days=int(config.get("backtest_calendar_days", 365)))).isoformat(sep=" ")
    definitions: list[tuple[str, str, list[dict[str, Any]], Callable[[], SignalFn], str, int]] = [
        ("daily_four_factor", "日线四因子", daily, lambda: _daily_four_factor, "daily", 60),
        ("ma_trend", "移动均线10/30/60", daily, lambda: _ma_trend, "daily", 60),
        ("fibonacci_0618", "斐波那契0.618通道", daily, lambda: _fibonacci_channel, "daily", 60),
        ("fdt_channel", "FDT启发通道共振", daily, lambda: _fdt_channel_baseline, "daily", 60),
        ("turtle_20_10", "Turtle 20/10通道", daily, lambda: _make_turtle_signal(), "daily", 60),
        ("bollinger_cci", "布林突破 + CCI", daily, lambda: _make_bollinger_cci_signal(), "daily", 60),
        ("ewmac_ensemble", "多周期EWMAC", daily, lambda: _ewmac_ensemble, "daily", 200),
        ("tsmom_ensemble", "TSMOM 20/60/120", daily, lambda: _tsmom_ensemble, "daily", 130),
        ("risk_adjusted_trend", "20日风险调整趋势", daily, lambda: _risk_adjusted_trend_signal, "daily", 60),
        ("five_minute_momentum", "5分钟动量", five, lambda: _five_minute_momentum, "5m", 60),
    ]
    output = []
    minimum_trades = int(config.get("minimum_asset_strategy_trades", 8))
    history = extended_daily or daily
    for key, name, bars, signal_factory, frequency, warmup in definitions:
        result = run_strategy(bars, signal_factory(), float(asset["tick"]), frequency, fee, slip, warmup, evaluation_start if frequency == "daily" else None)
        low_turnover = frequency == "daily" and (key in LOW_TURNOVER_STRATEGIES or int(result.get("trades") or 0) < minimum_trades)
        row = {"key": key, "name": name, "ranking_eligible": frequency == "daily", "low_turnover": low_turnover, **result}
        if low_turnover:
            row["long_horizon"] = _extended_horizon_result(history, signal_factory, float(asset["tick"]), fee, slip, warmup)
        output.append(row)
    managed = run_four_factor_fib_atr(
        daily, float(asset["tick"]), "daily", fee, slip, 60, evaluation_start,
    )
    managed_row = {
        "key": "four_factor_fib_atr", "name": "四因子入场 + 0.618/ATR持仓管理",
        "ranking_eligible": True,
        "low_turnover": int(managed.get("trades") or 0) < minimum_trades,
        **managed,
    }
    managed_row["long_horizon"] = _extended_managed_horizon_result(
        history, float(asset["tick"]), fee, slip, 60,
    )
    output.append(managed_row)
    return output
