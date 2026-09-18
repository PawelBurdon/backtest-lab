"""Segmentation at X = 24 bars, and the flatten/embargo rule around holes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import SEGMENT_SPLIT_BARS
from backtest_lab.data.segments import (
    build_segments, find_holes, fold_is_within_one_segment,
)
from backtest_lab.engine.gaps import (
    apply_gap_policy, build_gap_policy, exposure_inside_holes,
)

HOUR = pd.Timedelta(hours=1)


def grid(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2024-03-01 00:59:59.999", periods=n, freq=HOUR, tz="UTC")


def usable_with_hole(n: int, start: int, length: int) -> np.ndarray:
    usable = np.ones(n, dtype=bool)
    usable[start:start + length] = False
    return usable


# --------------------------------------------------------------------------
# Segmentation
# --------------------------------------------------------------------------


def test_frozen_threshold_is_twenty_four():
    assert SEGMENT_SPLIT_BARS == 24


def test_hole_of_exactly_x_does_not_split():
    n = 200
    usable = usable_with_hole(n, 80, SEGMENT_SPLIT_BARS)
    holes = find_holes(usable, grid(n))
    assert len(holes) == 1
    assert holes[0].length == 24
    assert holes[0].splits is False
    assert len(build_segments(usable, grid(n))) == 1


def test_hole_longer_than_x_splits():
    n = 200
    usable = usable_with_hole(n, 80, SEGMENT_SPLIT_BARS + 1)
    holes = find_holes(usable, grid(n))
    assert holes[0].splits is True

    segments = build_segments(usable, grid(n))
    assert len(segments) == 2
    assert segments[0].start == 0 and segments[0].end == 79
    assert segments[1].start == 105 and segments[1].end == n - 1


def test_several_holes_are_found_separately():
    n = 300
    usable = np.ones(n, dtype=bool)
    usable[50:52] = False
    usable[100:140] = False
    usable[200:201] = False
    holes = find_holes(usable, grid(n))
    assert [h.length for h in holes] == [2, 40, 1]
    assert [h.splits for h in holes] == [False, True, False]
    assert len(build_segments(usable, grid(n))) == 2


def test_a_fold_may_not_cross_a_split():
    n = 200
    usable = usable_with_hole(n, 80, 30)
    segments = build_segments(usable, grid(n))
    assert fold_is_within_one_segment(0, 79, segments)
    assert fold_is_within_one_segment(110, 199, segments)
    assert not fold_is_within_one_segment(0, 199, segments)
    # Both ends inside the split itself belong to no segment at all.
    assert not fold_is_within_one_segment(85, 95, segments)


def test_hole_at_the_start_and_end_of_the_series():
    n = 100
    usable = np.ones(n, dtype=bool)
    usable[:30] = False
    usable[-30:] = False
    holes = find_holes(usable, grid(n))
    assert [h.length for h in holes] == [30, 30]
    segments = build_segments(usable, grid(n))
    assert len(segments) == 1
    assert segments[0].start == 30 and segments[0].end == 69


# --------------------------------------------------------------------------
# Flatten and embargo
# --------------------------------------------------------------------------


def test_always_long_strategy_holds_nothing_inside_a_hole():
    """Item 5 of the rigour family, at the level the rule is defined.

    A strategy that wants to be fully invested on every single bar is the
    hardest case for the rule: if anything survives into the hole, this catches
    it. The engine in phase 2 enforces the same permissions bar by bar and this
    assertion is re-run against its output.
    """
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)

    always_long = np.ones(n, dtype=np.float64)
    effective = apply_gap_policy(always_long, policy)

    assert exposure_inside_holes(effective, policy) == 0.0
    assert (effective[80:92] == 0.0).all()
    assert (effective[:80] == 1.0).all()
    assert (effective[92:] == 1.0).all()


def test_forced_exit_lands_on_the_last_usable_bar_before_the_hole():
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)

    assert policy.forced_exit.sum() == 1
    assert bool(policy.forced_exit[79])
    assert not bool(policy.forced_exit[80])
    # The exit executes on a bar that has a price. Nothing is ever filled at a
    # price that does not exist.
    assert bool(policy.can_fill[79])
    assert not bool(policy.can_fill[80])


def test_reentry_is_possible_only_from_the_first_usable_bar_after():
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)
    assert not policy.can_fill[80:92].any()
    assert bool(policy.can_fill[92])


def test_multiple_holes_each_get_their_own_forced_exit():
    n = 300
    usable = np.ones(n, dtype=bool)
    usable[50:55] = False
    usable[200:230] = False
    policy = build_gap_policy(usable)
    assert np.flatnonzero(policy.forced_exit).tolist() == [49, 199]


def test_position_and_policy_lengths_must_match():
    policy = build_gap_policy(np.ones(10, dtype=bool))
    with pytest.raises(ValueError):
        apply_gap_policy(np.ones(9), policy)
