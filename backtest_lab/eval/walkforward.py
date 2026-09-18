"""Anchored walk-forward folds, frozen before any strategy exists.

    mode            anchored
    in-sample       365 days, growing; a calendar year
    out-of-sample   91-day blocks; a calendar quarter
    remainder       complete blocks only, the rest is not evaluated
    purge           the strategy's maximum feature lookback
    embargo         the strategy's label horizon, 0 without labels
    both taken      from the TRAINING side, never from out-of-sample

Anchored rather than rolling because 1,461 days do not leave enough for a
rolling window: a one-year window would fit on 365 days and throw the rest
away. The declared cost is that non-stationarity enters the training window
and never leaves it, so late folds are fitted on a mixture of regimes and the
quality of the fit is uneven across folds. The concatenated out-of-sample
series is a mixture too. Accepted, and named.

Why purge and embargo come out of training rather than out of sample: the leak
is that parameters were fitted on bars which the first out-of-sample features
summarise. Removing those bars from TRAINING removes the overlap at its
source. Taking them out of the out-of-sample block would hide the symptom and
cost T as well. So T does not fall because of purging.

Purge and embargo shave the same edge - the end of the training window - so
the binding constraint is the larger of the two, not their sum. Write t for the
last training bar and s for the first bar of the out-of-sample block:

    embargo requires   t + horizon  < s      i.e.  t < s - horizon
    purge   requires   t            < s - lookback

Both are of the form `t < s - something`, so satisfying the larger satisfies
the smaller. Summing them would remove real training data without closing any
additional overlap.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import (
    INITIAL_IN_SAMPLE_DAYS, OOS_BLOCK_DAYS, WALK_FORWARD_MODE,
)
from ..data.segments import Segment, fold_is_within_one_segment


class FoldError(ValueError):
    """The requested folds cannot be built from this index."""


@dataclass(frozen=True)
class Fold:
    """One anchored fold, as half-open bar ranges [start, end)."""

    number: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    train_first_day: pd.Timestamp
    train_last_day: pd.Timestamp
    test_first_day: pd.Timestamp
    test_last_day: pd.Timestamp
    gap_days: int

    @property
    def train_bars(self) -> int:
        return self.train_end - self.train_start

    @property
    def test_bars(self) -> int:
        return self.test_end - self.test_start

    def as_dict(self) -> dict:
        return {
            "fold": self.number,
            "train_bars": self.train_bars,
            "test_bars": self.test_bars,
            "train_first_day": self.train_first_day.strftime("%Y-%m-%d"),
            "train_last_day": self.train_last_day.strftime("%Y-%m-%d"),
            "test_first_day": self.test_first_day.strftime("%Y-%m-%d"),
            "test_last_day": self.test_last_day.strftime("%Y-%m-%d"),
            "gap_days": self.gap_days,
        }


def calendar_days(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(index).tz_convert("UTC").floor("D")


def generate_folds(
    index: pd.DatetimeIndex,
    *,
    purge_days: int = 0,
    embargo_days: int = 0,
    in_sample_days: int = INITIAL_IN_SAMPLE_DAYS,
    block_days: int = OOS_BLOCK_DAYS,
    segments: "list[Segment] | None" = None,
) -> list:
    """Build the anchored folds for a bar index.

    `purge_days` and `embargo_days` are declared by the strategy; the larger of
    the two is removed from the end of every training window.
    """
    if WALK_FORWARD_MODE != "anchored":
        raise FoldError(f"unsupported walk-forward mode {WALK_FORWARD_MODE!r}")
    if purge_days < 0 or embargo_days < 0:
        raise FoldError("purge and embargo must be non-negative")

    days = calendar_days(index)
    unique_days = pd.DatetimeIndex(days.unique()).sort_values()
    if len(unique_days) <= in_sample_days + block_days:
        raise FoldError(
            f"{len(unique_days)} days is not enough for {in_sample_days} days of "
            f"in-sample plus at least one {block_days} day block"
        )

    gap_days = max(purge_days, embargo_days)
    day_position = {day: i for i, day in enumerate(unique_days)}
    positions = np.array([day_position[d] for d in days])

    out_of_sample_days = unique_days[in_sample_days:]
    n_folds = len(out_of_sample_days) // block_days
    if n_folds < 1:
        raise FoldError("no complete out-of-sample block fits")

    folds: list = []
    for k in range(n_folds):
        block = out_of_sample_days[k * block_days:(k + 1) * block_days]
        first_day_position = day_position[block[0]]
        last_day_position = day_position[block[-1]]

        test_mask = (positions >= first_day_position) & (positions <= last_day_position)
        test_start = int(np.flatnonzero(test_mask)[0])
        test_end = int(np.flatnonzero(test_mask)[-1]) + 1

        # Anchored: training always starts at the first bar. Its end is the
        # boundary pulled back by the gap, in days.
        train_last_day_position = first_day_position - 1 - gap_days
        if train_last_day_position < 0:
            raise FoldError(
                f"purge/embargo of {gap_days} days consumes the whole training "
                f"window of fold {k + 1}"
            )
        train_mask = positions <= train_last_day_position
        train_end = int(np.flatnonzero(train_mask)[-1]) + 1

        if segments is not None:
            if not fold_is_within_one_segment(0, train_end - 1, segments):
                raise FoldError(f"fold {k + 1} training range crosses a segment split")
            if not fold_is_within_one_segment(test_start, test_end - 1, segments):
                raise FoldError(f"fold {k + 1} test range crosses a segment split")

        folds.append(
            Fold(
                number=k + 1,
                train_start=0,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                train_first_day=unique_days[0],
                train_last_day=unique_days[train_last_day_position],
                test_first_day=block[0],
                test_last_day=block[-1],
                gap_days=gap_days,
            )
        )
    return folds


def out_of_sample_bars(folds: list) -> int:
    return sum(f.test_bars for f in folds)


def out_of_sample_days(folds: list, block_days: int = OOS_BLOCK_DAYS) -> int:
    """T: the number of daily observations the estimator will see."""
    return len(folds) * block_days


def describe(folds: list) -> dict:
    """A summary for the run report. Diagnostics, not part of any verdict."""
    return {
        "mode": WALK_FORWARD_MODE,
        "folds": len(folds),
        "out_of_sample_days": out_of_sample_days(folds),
        "out_of_sample_bars": out_of_sample_bars(folds),
        "gap_days": folds[0].gap_days if folds else 0,
        "detail": [f.as_dict() for f in folds],
    }
