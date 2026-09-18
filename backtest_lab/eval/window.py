"""The shared evaluation window, derived from the declared list.

Warm-up is excluded and the window is GLOBAL. It begins after the maximum
lookback on the whole declared strategy list, computed from that list rather
than written down, so that changing the list or the day-to-hour rule moves the
window by itself and fails the consistency test against the README instead of
leaving a stale number in it.

Why warm-up is excluded at all. A bar inside a strategy's warm-up is not the
strategy choosing to be out of the market; the strategy does not exist yet.
Counting those days as flat feeds zero returns into the estimator, which
understates the variance and the mean at once, and mixes a measurement of a
signal with a measurement of its absence. It is the same error as writing zero
instead of NaN on a bar with no published price, which the defect policy
rejected in phase 2, and that is the precedent this follows.

Why it is global rather than per strategy. A per-strategy window gives each
strategy its own T, its own HAC lag from the frozen rule and therefore its own
threshold: thirty different criteria and no comparability between them. It
would also break the shared evaluation calendar frozen for the baselines.

The cost, paid knowingly: RSI(14) needs 14 days and loses 186 more through no
fault of its own. Excluding warm-up is not free, it is asymmetric.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import BARS_PER_DAY, DECLARED_STRATEGIES


def lookback_bars(lookback_days: int) -> int:
    """The one frozen translation: `lookback_bars = lookback_days * 24`."""
    return int(lookback_days) * BARS_PER_DAY


def max_lookback_days(strategies=DECLARED_STRATEGIES) -> int:
    """The longest lookback on the declared list. Derived, never written down."""
    if not strategies:
        raise ValueError("the declared strategy list is empty")
    return max(int(s["lookback_days"]) for s in strategies)


@dataclass(frozen=True)
class EvaluationWindow:
    start_bar: int
    start_day: pd.Timestamp
    end_day: pd.Timestamp
    warmup_days: int
    calendar_days: int
    t_observations: int
    excluded_days: tuple

    def as_dict(self) -> dict:
        return {
            "start_bar": self.start_bar,
            "start_day": self.start_day.strftime("%Y-%m-%d"),
            "end_day": self.end_day.strftime("%Y-%m-%d"),
            "warmup_days": self.warmup_days,
            "calendar_days": self.calendar_days,
            "t_observations": self.t_observations,
            "excluded_days": [d.strftime("%Y-%m-%d") for d in self.excluded_days],
        }


def evaluation_window(
    index: pd.DatetimeIndex,
    usable: np.ndarray,
    strategies=DECLARED_STRATEGIES,
) -> EvaluationWindow:
    """Where every strategy and every baseline is evaluated.

    The window starts on the day after the warm-up rather than at the first bar
    whose indicator is complete. The last warm-up bar produces an intent that
    fills on the next bar, so the first day on which a position can be HELD is
    one day later, and that is the first day worth evaluating.
    """
    index = pd.DatetimeIndex(index)
    days = index.tz_convert("UTC").floor("D")
    unique_days = pd.DatetimeIndex(days.unique()).sort_values()

    warmup = max_lookback_days(strategies)
    if len(unique_days) <= warmup:
        raise ValueError(
            f"{len(unique_days)} days is not enough for a {warmup} day warm-up"
        )

    start_day = unique_days[warmup]
    start_bar = int(np.flatnonzero(days >= start_day)[0])

    evaluated = unique_days[warmup:]
    usable = np.asarray(usable, dtype=bool)
    excluded = pd.DatetimeIndex(days[~usable]).unique()
    excluded_inside = tuple(sorted(d for d in excluded if d >= start_day))

    return EvaluationWindow(
        start_bar=start_bar,
        start_day=start_day,
        end_day=unique_days[-1],
        warmup_days=warmup,
        calendar_days=int(len(evaluated)),
        t_observations=int(len(evaluated) - len(excluded_inside)),
        excluded_days=excluded_inside,
    )
