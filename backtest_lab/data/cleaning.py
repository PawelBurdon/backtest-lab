"""The cleaning layer: a derived series with its own hash.

The raw parquet is never modified. This module reads it and produces a second,
derived layer, hashed separately, so that "the data changed" and "the cleaning
changed" are two distinguishable events.

What the layer does:

* builds the complete nominal grid between the first and last raw bar, so that
  a missing bar is a row that exists and is empty, rather than an absence that
  nothing in the code can see;
* marks defective bars per the frozen D1/D2 rules and treats them as missing;
* leaves every missing and defective row as NaN.

What it explicitly does not do: interpolate, forward fill, or drop rows to
close a hole. Interpolation invents a price that never traded. Forward fill
additionally sets that bar's return to exactly zero, which understates the
measured variance and therefore inflates every Sharpe ratio computed from it.
The 2023-03-24 halt bar is the shape itself: the exchange published it as
`O == H == L == C == previous close` with zero volume, which is one
forward-filled bar arriving pre-made.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import DEFECT_TRIPWIRE_FRACTION, INTERVAL
from .defects import check_tripwire, detect_defects
from .klines import INTERVAL_MS

# Columns carried into the cleaned layer. `trades` becomes float because a
# missing row has no trade count and an integer column cannot say so.
VALUE_COLUMNS = (
    "open", "high", "low", "close", "volume", "quote_volume",
    "taker_buy_base", "taker_buy_quote", "trades",
)


@dataclass
class DefectSummary:
    grid_bars: int
    raw_bars: int
    missing_bars: int
    defective_bars: int
    unusable_bars: int
    unusable_fraction: float
    d1_bars: int
    d2_bars: int
    signature_ohlc_all_equal: int
    signature_open_equals_previous_close: int
    tripwire_fraction: float
    tripwire_limit_bars: float
    details: list = field(default_factory=list)


def build_grid(index: pd.DatetimeIndex, interval: str = INTERVAL) -> pd.DatetimeIndex:
    """Every nominal close time between the first and last observed bar."""
    step = pd.Timedelta(milliseconds=INTERVAL_MS[interval])
    return pd.date_range(index[0], index[-1], freq=step, tz="UTC", name="close_time")


def clean(
    raw: pd.DataFrame,
    interval: str = INTERVAL,
    *,
    tripwire_fraction: float = DEFECT_TRIPWIRE_FRACTION,
) -> tuple[pd.DataFrame, DefectSummary]:
    """Raw bars in, cleaned layer plus defect summary out.

    Raises DefectTripwire before producing anything if the unusable fraction
    exceeds the frozen threshold.
    """
    if raw.index.has_duplicates:
        raise ValueError("raw index has duplicates; refusing to guess which bar wins")

    flags = detect_defects(raw, interval)
    grid = build_grid(raw.index, interval)

    present = pd.Series(False, index=grid)
    present.loc[raw.index] = True

    defective = pd.Series(False, index=grid)
    defective.loc[raw.index] = flags["defective"].to_numpy()

    usable = present.to_numpy() & ~defective.to_numpy()
    unusable = int((~usable).sum())

    # The tripwire counts every bar the estimator cannot use: a bar that was
    # never published and a bar that was published without price discovery are
    # the same problem for a backtest.
    check_tripwire(unusable, len(grid), tripwire_fraction)

    out = pd.DataFrame(index=grid)
    out["open_time"] = grid - pd.Timedelta(milliseconds=INTERVAL_MS[interval] - 1)
    for col in VALUE_COLUMNS:
        values = np.full(len(grid), np.nan, dtype=np.float64)
        aligned = raw[col].reindex(grid)
        values[:] = aligned.to_numpy(dtype=np.float64)
        # Defective bars are missing data. Their published numbers are dropped
        # here rather than carried with a flag, so that no later code can read
        # a price that had no trade behind it.
        values[~usable] = np.nan
        out[col] = values
    out["present"] = present.to_numpy()
    out["defective"] = defective.to_numpy()
    out["usable"] = usable

    d1 = int(flags["d1_no_price_discovery"].sum())
    d2 = int(flags["d2_window_mismatch"].sum())
    details = []
    for ts in raw.index[flags["defective"].to_numpy()]:
        row = raw.loc[ts]
        flag = flags.loc[ts]
        details.append({
            "close_time": ts.isoformat().replace("+00:00", "Z"),
            "d1_no_price_discovery": bool(flag["d1_no_price_discovery"]),
            "d2_window_mismatch": bool(flag["d2_window_mismatch"]),
            "volume": float(row["volume"]),
            "trades": int(row["trades"]),
            "reported_close_time": pd.Timestamp(row["close_time_reported"])
            .isoformat().replace("+00:00", "Z"),
            "signature_ohlc_all_equal": bool(flag["signature_ohlc_all_equal"]),
            "signature_open_equals_previous_close": bool(
                flag["signature_open_equals_previous_close"]
            ),
        })

    summary = DefectSummary(
        grid_bars=len(grid),
        raw_bars=len(raw),
        missing_bars=int((~present.to_numpy()).sum()),
        defective_bars=int(defective.to_numpy().sum()),
        unusable_bars=unusable,
        unusable_fraction=unusable / len(grid),
        d1_bars=d1,
        d2_bars=d2,
        signature_ohlc_all_equal=int(flags["signature_ohlc_all_equal"].sum()),
        signature_open_equals_previous_close=int(
            flags["signature_open_equals_previous_close"].sum()
        ),
        tripwire_fraction=tripwire_fraction,
        tripwire_limit_bars=tripwire_fraction * len(grid),
        details=details,
    )
    return out, summary
