"""Daily aggregation, and the one place where two return series diverge.

The frozen policy drops the calendar day containing a hole from the daily
return series that feeds the Sharpe ratio and the HAC variance. It does NOT
drop that day's P&L from total return or from max drawdown: the money was
either made or lost, and pretending otherwise would flatter the equity curve.

That means the project deliberately carries two daily series:

    full          - every day. Feeds total return and max drawdown.
    for_estimator - excluded days removed. Feeds SR, the HAC variance and the
                    hypothesis test.

They will not agree, and the disagreement is the policy working rather than a
bug. Both are named for what they feed, because a reader who finds `daily` and
`daily_clean` will eventually pass the wrong one to the wrong function.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import newey_west_lag


@dataclass
class DailySeries:
    full: pd.Series
    for_estimator: pd.Series
    excluded_days: pd.DatetimeIndex

    @property
    def t_observations(self) -> int:
        """T in the frozen HAC lag rule: daily OOS observations actually used."""
        return int(len(self.for_estimator))

    @property
    def hac_lag(self) -> int:
        return newey_west_lag(self.t_observations)


def calendar_days(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The UTC calendar day each bar belongs to.

    Bars are labelled by close time, `open + interval - 1ms`, so the last bar
    of a day carries 23:59:59.999 and floors to the correct day. Labelling by
    the next open would have pushed it into the following day.
    """
    return pd.DatetimeIndex(index).tz_convert("UTC").floor("D")


def excluded_days(usable: np.ndarray, index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Calendar days containing at least one unusable bar."""
    usable = np.asarray(usable, dtype=bool)
    days = calendar_days(index)
    bad = pd.DatetimeIndex(days[~usable]).unique().sort_values()
    return bad


def aggregate_daily(
    bar_returns: pd.Series, usable: np.ndarray
) -> DailySeries:
    """Compound bar returns into daily returns and split off the estimator set.

    Compounding rather than summing: the daily return is what the equity curve
    actually did over the day, and the SR in the contract is computed on those
    daily returns.
    """
    if len(bar_returns) != len(usable):
        raise ValueError("returns and usable mask have different lengths")

    index = pd.DatetimeIndex(bar_returns.index)
    days = calendar_days(index)

    # A NaN on a usable bar is a bug in whatever produced the series, not
    # something to paper over.
    values = bar_returns.to_numpy(dtype=np.float64)
    bad = np.isnan(values) & np.asarray(usable, dtype=bool)
    if bad.any():
        first = index[np.flatnonzero(bad)[0]]
        raise ValueError(f"return is NaN on a usable bar at {first.isoformat()}")

    # A NaN on an unusable bar is zero return, because the gap policy holds no
    # position there. Whether the buy-and-hold baseline is subject to the same
    # policy is a phase 4 question and is deliberately not answered here.
    filled = bar_returns.fillna(0.0)

    full = (1.0 + filled).groupby(days).prod() - 1.0
    full.index = pd.DatetimeIndex(full.index, name="day")

    dropped = excluded_days(usable, index)
    for_estimator = full.drop(index=dropped, errors="ignore")

    return DailySeries(
        full=full,
        for_estimator=for_estimator,
        excluded_days=dropped,
    )
