"""The three declared strategies. Path A: nothing here is fitted.

Every parameter comes from the declared list in `config.py` and every lookback
goes through the one frozen translation, `lookback_bars = lookback_days * 24`.
There is no number in this file that was chosen by looking at the data.

One ambiguity had to be resolved, and it is recorded rather than quietly
settled. "Donchian channel breakout, 20/55" names two lengths, and the Turtle
rules use them as the entry lengths of two SEPARATE systems (20-day entry with
a 10-day exit; 55-day entry with a 20-day exit) rather than as an entry and an
exit of one. The reading implemented is System 2, the one published rule that
uses both numbers as a single long/flat strategy: enter on a 55-day breakout,
exit on a 20-day low. It also matches the 55-day lookback already declared.
The resolution was made before any result existed.

All three are long or flat at full notional, per the frozen sizing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .engine.strategy import Intent, StrategyState
from .eval.window import lookback_bars


class MovingAverageCrossover:
    """Long while the fast average is above the slow one.

    Brock, Lakonishok and LeBaron (1992). 50 and 200 days, translated to bars.
    """

    name = "ma-50-200"
    lookback_days = 200

    fast_days = 50
    slow_days = 200

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        close = df["close"]
        fast = close.rolling(lookback_bars(self.fast_days)).mean()
        slow = close.rolling(lookback_bars(self.slow_days)).mean()
        # NaN during warm-up becomes 0.0, which is flat: the strategy does not
        # exist yet, and those days are outside the evaluation window anyway.
        signal = np.array((fast > slow).astype(np.float64).to_numpy(), copy=True)
        signal[slow.isna().to_numpy()] = 0.0
        return signal.reshape(-1, 1)

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        return Intent.LONG if features_row[0] > 0.5 else Intent.FLAT


class DonchianBreakout:
    """Turtle System 2: enter on a 55-day high, exit on a 20-day low.

    The channels exclude the current bar. A breakout measured against a channel
    that already contains the bar breaking out is not a breakout.
    """

    name = "donchian-20-55"
    lookback_days = 55

    entry_days = 55
    exit_days = 20

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        entry_window = lookback_bars(self.entry_days)
        exit_window = lookback_bars(self.exit_days)
        upper = df["high"].rolling(entry_window).max().shift(1)
        lower = df["low"].rolling(exit_window).min().shift(1)
        close = df["close"]

        breakout = np.array((close > upper).astype(np.float64).to_numpy(), copy=True)
        breakdown = np.array((close < lower).astype(np.float64).to_numpy(), copy=True)
        breakout[upper.isna().to_numpy()] = 0.0
        breakdown[lower.isna().to_numpy()] = 0.0
        return np.column_stack([breakout, breakdown])

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        if state.position == 0:
            return Intent.LONG if features_row[0] > 0.5 else Intent.FLAT
        return Intent.FLAT if features_row[1] > 0.5 else Intent.LONG


class RsiReversion:
    """Wilder's RSI(14): enter below 30, exit above 70.

    Wilder's own smoothing, not a simple average: `avg = (avg * (n - 1) + x) / n`
    seeded with the first simple mean. The recursion runs forward from the start
    of the series, so it is causal and a prefix reproduces the full computation
    exactly - which the causality check verifies rather than assumes.
    """

    name = "rsi-14-30-70"
    lookback_days = 14

    period_days = 14
    entry_level = 30.0
    exit_level = 70.0

    def precompute(self, df: pd.DataFrame) -> np.ndarray:
        period = lookback_bars(self.period_days)
        close = df["close"].to_numpy(dtype=np.float64)
        delta = np.diff(close, prepend=close[0])
        gain = np.where(delta > 0.0, delta, 0.0)
        loss = np.where(delta < 0.0, -delta, 0.0)

        rsi = np.full(close.size, np.nan, dtype=np.float64)
        if close.size <= period:
            return rsi.reshape(-1, 1)

        avg_gain = gain[1:period + 1].mean()
        avg_loss = loss[1:period + 1].mean()
        rsi[period] = _rsi_from(avg_gain, avg_loss)
        for i in range(period + 1, close.size):
            avg_gain = (avg_gain * (period - 1) + gain[i]) / period
            avg_loss = (avg_loss * (period - 1) + loss[i]) / period
            rsi[i] = _rsi_from(avg_gain, avg_loss)
        return rsi.reshape(-1, 1)

    def on_bar(self, i: int, features_row: np.ndarray, state: StrategyState) -> Intent:
        value = features_row[0]
        if np.isnan(value):
            return Intent.FLAT
        if state.position == 0:
            return Intent.LONG if value < self.entry_level else Intent.FLAT
        return Intent.FLAT if value > self.exit_level else Intent.LONG


def _rsi_from(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


DECLARED = (MovingAverageCrossover, DonchianBreakout, RsiReversion)
