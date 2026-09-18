"""Defect detection, exactly as the frozen policy states it.

A bar is defective if it satisfies D1 or D2:

    D1 (no price discovery):  trades == 0 OR volume == 0
    D2 (window != interval):  |(close_time - open_time + 1ms) - interval| > 1s

A defective bar is treated as missing data.

`O == H == L == C` and `open == previous_close` are SIGNATURES. They are
logged, and they are never exclusion criteria. The distinction is the whole
point: a flat bar can be a genuine quiet hour, and excluding bars because they
look boring would quietly delete real observations. A bar with zero trades
cannot be a quiet hour: nothing happened because nothing could happen.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import D2_TOLERANCE_MS
from .klines import INTERVAL_MS


class DefectTripwire(RuntimeError):
    """Too many defective bars. A human decides, not the code."""


def detect_d1(df: pd.DataFrame) -> np.ndarray:
    """No price discovery: nothing traded during the bar."""
    trades = df["trades"].to_numpy()
    volume = df["volume"].to_numpy()
    return (trades == 0) | (volume == 0)


def detect_d2(df: pd.DataFrame, interval: str) -> np.ndarray:
    """Observed window differs from the nominal interval.

    The observed window is `close_time_reported - open_time + 1ms`, because the
    exchange stamps a bar as closing one tick before the next one opens.
    """
    interval_ms = INTERVAL_MS[interval]
    open_time = pd.DatetimeIndex(df["open_time"])
    reported = pd.DatetimeIndex(df["close_time_reported"])
    observed_ms = (
        (reported - open_time).to_numpy().astype("timedelta64[ns]").astype(np.int64)
        / 1_000_000.0
    ) + 1.0
    return np.abs(observed_ms - interval_ms) > D2_TOLERANCE_MS


def detect_signatures(df: pd.DataFrame) -> dict:
    """Logged, never used to exclude anything."""
    o = df["open"].to_numpy()
    h = df["high"].to_numpy()
    low = df["low"].to_numpy()
    c = df["close"].to_numpy()

    ohlc_equal = (o == h) & (h == low) & (low == c)

    previous_close = np.empty_like(c)
    previous_close[0] = np.nan
    previous_close[1:] = c[:-1]
    open_equals_previous_close = o == previous_close

    return {
        "ohlc_all_equal": ohlc_equal,
        "open_equals_previous_close": open_equals_previous_close,
    }


def detect_defects(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    """Per-bar defect flags plus the logged signatures, aligned to `df`."""
    d1 = detect_d1(df)
    d2 = detect_d2(df, interval)
    signatures = detect_signatures(df)
    out = pd.DataFrame(index=df.index)
    out["d1_no_price_discovery"] = d1
    out["d2_window_mismatch"] = d2
    out["defective"] = d1 | d2
    for name, values in signatures.items():
        out[f"signature_{name}"] = values
    return out


def check_tripwire(defect_count: int, grid_size: int, fraction: float) -> None:
    """Stop the run if defects exceed the frozen fraction of the grid."""
    limit = fraction * grid_size
    if defect_count > limit:
        raise DefectTripwire(
            f"{defect_count} defective or missing bars exceed the tripwire of "
            f"{fraction:.4%} of a {grid_size} bar grid ({limit:.1f} bars). "
            f"This is a decision for a human, not for the cleaning layer."
        )
