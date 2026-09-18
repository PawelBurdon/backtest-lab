"""Synthetic bars for the rigour tests.

Deliberately not built from real data: a test that only passes on the one
dataset in this repository is a description of that dataset, not a test of the
rule.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backtest_lab.data.klines import INTERVAL_MS

HOUR = pd.Timedelta(milliseconds=INTERVAL_MS["1h"])
FIRST_OPEN = pd.Timestamp("2024-03-01 00:00:00", tz="UTC")


def make_raw(
    n: int = 240,
    *,
    drop: "list[int] | None" = None,
    zero_volume: "list[int] | None" = None,
    zero_trades: "list[int] | None" = None,
    truncate: "dict[int, int] | None" = None,
    flat: "list[int] | None" = None,
    open_gap_bps: float = 0.0,
    seed: int = 7,
) -> pd.DataFrame:
    """A raw-layer frame in the shape `parse_kline_csv` produces.

    drop        : bar positions that were never published
    zero_volume : bar positions published with zero volume (D1)
    zero_trades : bar positions published with zero trade count (D1)
    truncate    : {position: milliseconds short of a full interval} (D2)
    flat        : bar positions where O == H == L == C but trading happened
    open_gap_bps: size of the jump between one bar's close and the next bar's
                  open. Zero by default, which makes the series continuous; a
                  test that needs to tell `open[i+1]` apart from `close[i]`
                  must ask for a gap, because on a continuous series they are
                  the same number and the distinction is untestable.
    """
    rng = np.random.default_rng(seed)
    open_time = pd.date_range(FIRST_OPEN, periods=n, freq=HOUR, tz="UTC")
    close_time = open_time + HOUR - pd.Timedelta(milliseconds=1)

    steps = rng.normal(0.0, 0.004, size=n)
    close = 60000.0 * np.exp(np.cumsum(steps))
    open_ = np.empty(n)
    open_[0] = 60000.0
    open_[1:] = close[:-1]
    if open_gap_bps:
        jumps = rng.choice([-1.0, 1.0], size=n) * open_gap_bps * 1e-4
        open_[1:] = close[:-1] * (1.0 + jumps[1:])
    high = np.maximum(open_, close) * (1.0 + np.abs(rng.normal(0, 0.001, n)))
    low = np.minimum(open_, close) * (1.0 - np.abs(rng.normal(0, 0.001, n)))

    df = pd.DataFrame(
        {
            "open_time": open_time,
            "close_time_reported": close_time,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": np.abs(rng.normal(1000.0, 100.0, n)),
            "quote_volume": np.abs(rng.normal(3e7, 1e6, n)),
            "taker_buy_base": np.abs(rng.normal(500.0, 50.0, n)),
            "taker_buy_quote": np.abs(rng.normal(1.5e7, 1e6, n)),
            "trades": rng.integers(1000, 5000, n).astype(np.int64),
        },
        index=pd.DatetimeIndex(close_time, name="close_time"),
    )

    for pos in flat or []:
        value = df["close"].iloc[pos]
        df.iloc[pos, df.columns.get_loc("open")] = value
        df.iloc[pos, df.columns.get_loc("high")] = value
        df.iloc[pos, df.columns.get_loc("low")] = value

    for pos in zero_volume or []:
        df.iloc[pos, df.columns.get_loc("volume")] = 0.0
    for pos in zero_trades or []:
        df.iloc[pos, df.columns.get_loc("trades")] = 0
    for pos, short_ms in (truncate or {}).items():
        df.iloc[pos, df.columns.get_loc("close_time_reported")] = (
            df.index[pos] - pd.Timedelta(milliseconds=short_ms)
        )

    if drop:
        keep = np.ones(n, dtype=bool)
        keep[list(drop)] = False
        df = df.loc[keep]
    return df
