"""The frozen walk-forward specification, checked against the real calendar."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import (
    INITIAL_IN_SAMPLE_DAYS, OOS_BLOCK_DAYS, WALK_FORWARD_MODE, newey_west_lag,
)
from backtest_lab.data.segments import build_segments
from backtest_lab.eval.walkforward import (
    FoldError, describe, generate_folds, out_of_sample_days,
)

HOUR = pd.Timedelta(hours=1)


def hourly_index(days: int, start: str = "2022-09-01 00:59:59.999") -> pd.DatetimeIndex:
    return pd.date_range(start, periods=days * 24, freq=HOUR, tz="UTC")


# --------------------------------------------------------------------------
# The frozen numbers
# --------------------------------------------------------------------------


def test_the_specification_is_what_was_frozen():
    assert WALK_FORWARD_MODE == "anchored"
    assert INITIAL_IN_SAMPLE_DAYS == 365
    assert OOS_BLOCK_DAYS == 91


def test_twelve_folds_on_the_real_calendar():
    """1461 calendar days, 365 in sample, 91-day blocks: 12 folds, T = 1092.

    Not 1095. The remainder after twelve complete blocks is four days and the
    frozen rule does not evaluate a partial block.
    """
    folds = generate_folds(hourly_index(1461))
    assert len(folds) == 12
    assert out_of_sample_days(folds) == 1092
    assert 1461 - INITIAL_IN_SAMPLE_DAYS - 12 * OOS_BLOCK_DAYS == 4


def test_the_hac_lag_at_that_t():
    assert newey_west_lag(1092) == 6


def test_the_excluded_day_falls_inside_the_first_training_window():
    """2023-03-24 never reaches out of sample, so T is not reduced by it.

    The first in-sample window is 2022-09-01 to 2023-08-31, and the halt is in
    March 2023. Worth asserting rather than noticing: if the window length ever
    changes, the excluded day may move into an evaluated block and T would drop
    by one without anybody editing a number.
    """
    folds = generate_folds(hourly_index(1461))
    halt = pd.Timestamp("2023-03-24", tz="UTC")
    assert folds[0].train_first_day <= halt <= folds[0].train_last_day
    assert all(not (f.test_first_day <= halt <= f.test_last_day) for f in folds)


# --------------------------------------------------------------------------
# Anchored, not rolling
# --------------------------------------------------------------------------


def test_every_training_window_starts_at_the_first_bar():
    folds = generate_folds(hourly_index(1461))
    assert all(f.train_start == 0 for f in folds)


def test_training_windows_grow_and_test_blocks_do_not():
    folds = generate_folds(hourly_index(1461))
    train_sizes = [f.train_bars for f in folds]
    assert train_sizes == sorted(train_sizes)
    assert train_sizes[0] < train_sizes[-1]
    assert {f.test_bars for f in folds} == {OOS_BLOCK_DAYS * 24}


def test_training_always_ends_before_its_test_block_begins():
    folds = generate_folds(hourly_index(1461))
    for fold in folds:
        assert fold.train_end <= fold.test_start
        assert fold.train_last_day < fold.test_first_day


def test_test_blocks_are_contiguous_and_do_not_overlap():
    folds = generate_folds(hourly_index(1461))
    for earlier, later in zip(folds, folds[1:]):
        assert earlier.test_end == later.test_start
        assert earlier.test_last_day < later.test_first_day
    covered = sum(f.test_bars for f in folds)
    assert covered == 1092 * 24


# --------------------------------------------------------------------------
# Purge and embargo come out of training, never out of sample
# --------------------------------------------------------------------------


@pytest.mark.parametrize("purge, embargo", [(0, 0), (5, 0), (0, 7), (10, 3), (3, 10)])
def test_the_gap_never_touches_the_out_of_sample_blocks(purge, embargo):
    """T must not move when a strategy declares a lookback or a horizon.

    Taking the gap out of the evaluated block would hide the overlap rather
    than remove it, and would cost sample size on top.
    """
    folds = generate_folds(hourly_index(1461), purge_days=purge, embargo_days=embargo)
    assert len(folds) == 12
    assert out_of_sample_days(folds) == 1092
    assert {f.test_bars for f in folds} == {OOS_BLOCK_DAYS * 24}


def test_the_gap_shortens_the_training_window():
    plain = generate_folds(hourly_index(1461))
    gapped = generate_folds(hourly_index(1461), purge_days=10)
    for a, b in zip(plain, gapped):
        assert b.train_end < a.train_end
        assert a.train_bars - b.train_bars == 10 * 24
        assert b.test_start == a.test_start


def test_purge_and_embargo_bind_by_the_larger_of_the_two():
    """They shave the same edge, so the constraint is max, not the sum.

    A training window ending max(purge, embargo) days before the block
    satisfies both conditions at once. Summing them would remove real training
    data for no stated reason.
    """
    both = generate_folds(hourly_index(1461), purge_days=10, embargo_days=4)
    only_larger = generate_folds(hourly_index(1461), purge_days=10)
    assert [f.train_bars for f in both] == [f.train_bars for f in only_larger]
    assert both[0].gap_days == 10


def test_a_gap_that_eats_the_training_window_is_an_error():
    with pytest.raises(FoldError, match="consumes the whole training"):
        generate_folds(hourly_index(500), purge_days=400)


def test_negative_gaps_are_refused():
    with pytest.raises(FoldError):
        generate_folds(hourly_index(1461), purge_days=-1)


# --------------------------------------------------------------------------
# Segments and short samples
# --------------------------------------------------------------------------


def test_a_fold_may_not_cross_a_segment_split():
    index = hourly_index(1461)
    usable = np.ones(len(index), dtype=bool)
    usable[600 * 24:600 * 24 + 48] = False      # a 48 bar hole, longer than X = 24
    segments = build_segments(usable, index)
    assert len(segments) == 2

    with pytest.raises(FoldError, match="crosses a segment split"):
        generate_folds(index, segments=segments)


def test_a_single_segment_places_no_constraint():
    index = hourly_index(1461)
    usable = np.ones(len(index), dtype=bool)
    usable[600 * 24:600 * 24 + 12] = False      # 12 bars, below X = 24
    segments = build_segments(usable, index)
    assert len(segments) == 1
    assert len(generate_folds(index, segments=segments)) == 12


def test_too_short_a_sample_is_refused():
    with pytest.raises(FoldError, match="not enough"):
        generate_folds(hourly_index(400))


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------


def test_describe_reports_the_shape_of_the_split():
    summary = describe(generate_folds(hourly_index(1461), purge_days=30))
    assert summary["mode"] == "anchored"
    assert summary["folds"] == 12
    assert summary["out_of_sample_days"] == 1092
    assert summary["gap_days"] == 30
    assert len(summary["detail"]) == 12
    assert summary["detail"][0]["train_first_day"] == "2022-09-01"


REAL_CLEAN = (
    Path(__file__).resolve().parents[1]
    / "data" / "clean" / "BTCUSDT-1h-2022-09-to-2026-08.clean.parquet"
)


@pytest.mark.skipif(
    not REAL_CLEAN.exists(),
    reason="the frozen dataset is not in git history; rebuild it with the scripts",
)
def test_the_folds_on_the_actual_frozen_dataset():
    clean = pd.read_parquet(REAL_CLEAN, engine="pyarrow")
    usable = clean["usable"].to_numpy()
    segments = build_segments(usable, pd.DatetimeIndex(clean.index))
    folds = generate_folds(pd.DatetimeIndex(clean.index), segments=segments)

    assert len(folds) == 12
    assert out_of_sample_days(folds) == 1092
    assert folds[0].test_first_day == pd.Timestamp("2023-09-01", tz="UTC")
    assert folds[-1].test_last_day == pd.Timestamp("2026-08-27", tz="UTC")
    # The one hole is inside training, so every evaluated bar has a price.
    evaluated = np.zeros(len(clean), dtype=bool)
    for fold in folds:
        evaluated[fold.test_start:fold.test_end] = True
    assert usable[evaluated].all()
