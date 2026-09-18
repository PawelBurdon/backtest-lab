"""Segmentation at X = 24 bars, and the embargo rule around holes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import SEGMENT_SPLIT_BARS
from backtest_lab.data.segments import (
    build_segments, find_holes, fold_is_within_one_segment,
)
from backtest_lab.engine import gaps as gaps_module
from backtest_lab.engine.gaps import (
    apply_gap_policy, build_gap_policy, position_changes_inside_embargo,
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
# The embargo, and the flatten rule that was removed
# --------------------------------------------------------------------------


def test_no_fills_inside_a_hole():
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)
    assert not policy.can_fill[80:92].any()


def test_embargo_covers_the_first_fully_observed_bar_after_the_hole():
    """j may not execute; the earliest fill is j+1, from an intent at close(j).

    A fill on j would come from an intent generated at close(j-1), the last bar
    before the halt. That intent was priced on pre-halt information and would
    execute after the gap, systematically on the wrong side of it.
    """
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)

    j = 92
    assert bool(policy.usable[j])
    assert bool(policy.first_after_hole[j])
    assert not bool(policy.can_fill[j])
    assert bool(policy.can_fill[j + 1])


def test_position_rides_through_the_hole():
    """The consequence of removing flatten, stated as a test.

    An always-invested strategy stays invested across the hole and realises the
    move on the far side. That P&L is real and belongs in total return and max
    drawdown; it stays out of the SR series only because the whole day is
    already excluded.
    """
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)

    always_long = np.ones(n, dtype=np.float64)
    effective = apply_gap_policy(always_long, policy)

    assert (effective[79:93] == 1.0).all()
    assert position_changes_inside_embargo(effective, policy) == 0


def test_flatten_must_not_come_back():
    """Negative test. Flatten was removed on 2026-09-18 as a look-ahead defect.

    Closing a position on the last bar before a hole requires knowing the hole
    is coming, which a live system does not. The bias also ran in the
    flattering direction: it spared the strategy a move it would really have
    taken. If anybody reintroduces it as an improvement, this fails.
    """
    n = 200
    hole_start = 80
    usable = usable_with_hole(n, hole_start, 12)
    policy = build_gap_policy(usable)

    # The policy exposes no notion of a forced exit.
    assert not hasattr(policy, "forced_exit")
    assert not hasattr(gaps_module, "exposure_inside_holes")

    # And an invested position is not closed on the bar before the hole.
    effective = apply_gap_policy(np.ones(n, dtype=np.float64), policy)
    assert effective[hole_start - 1] == 1.0
    assert effective[hole_start] == 1.0


def test_an_intent_to_exit_cannot_execute_during_the_embargo():
    n = 200
    usable = usable_with_hole(n, 80, 12)
    policy = build_gap_policy(usable)

    # Long until the hole, wants out from the first bar of the hole onwards.
    intended = np.ones(n, dtype=np.float64)
    intended[80:] = 0.0
    effective = apply_gap_policy(intended, policy)

    assert (effective[80:93] == 1.0).all()   # carried through hole and through j
    assert effective[93] == 0.0              # first legal fill
    assert position_changes_inside_embargo(effective, policy) == 0


def test_each_hole_gets_its_own_embargo_bar():
    n = 300
    usable = np.ones(n, dtype=bool)
    usable[50:55] = False
    usable[200:230] = False
    policy = build_gap_policy(usable)
    assert np.flatnonzero(policy.first_after_hole).tolist() == [55, 230]
    assert not policy.can_fill[55]
    assert not policy.can_fill[230]


def test_a_series_that_starts_usable_has_no_embargo_on_bar_zero():
    policy = build_gap_policy(np.ones(10, dtype=bool))
    assert not policy.first_after_hole.any()
    assert policy.can_fill.all()


def test_a_series_that_starts_inside_a_hole_embargoes_its_first_usable_bar():
    usable = np.ones(10, dtype=bool)
    usable[:3] = False
    policy = build_gap_policy(usable)
    assert bool(policy.first_after_hole[3])
    assert not bool(policy.can_fill[3])
    assert bool(policy.can_fill[4])


def test_position_and_policy_lengths_must_match():
    policy = build_gap_policy(np.ones(10, dtype=bool))
    with pytest.raises(ValueError):
        apply_gap_policy(np.ones(9), policy)
