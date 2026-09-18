"""The frozen defect policy, rule by rule."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest_lab.data.cleaning import clean
from backtest_lab.data.defects import DefectTripwire, detect_defects
from synthetic import make_raw


def test_d1_zero_volume_is_defective():
    raw = make_raw(100, zero_volume=[40])
    flags = detect_defects(raw, "1h")
    assert flags["d1_no_price_discovery"].sum() == 1
    assert bool(flags["d1_no_price_discovery"].iloc[40])


def test_d1_zero_trades_is_defective():
    raw = make_raw(100, zero_trades=[7])
    flags = detect_defects(raw, "1h")
    assert bool(flags["d1_no_price_discovery"].iloc[7])


def test_d2_truncated_bar_is_defective():
    # 20 minutes short of a full hour: the 2023-03-24 halt shape.
    raw = make_raw(100, truncate={55: 20 * 60 * 1000})
    flags = detect_defects(raw, "1h")
    assert flags["d2_window_mismatch"].sum() == 1
    assert bool(flags["d2_window_mismatch"].iloc[55])


def test_d2_tolerates_the_microsecond_tick_convention():
    """A 2025+ archive stamps close one microsecond, not one millisecond, early.

    That is 0.999ms of difference against a 1000ms tolerance. If this test ever
    fails, every bar after 2025-01-01 is about to be declared defective.
    """
    raw = make_raw(50, truncate={10: 0.999})
    flags = detect_defects(raw, "1h")
    assert not flags["d2_window_mismatch"].any()


def test_signatures_are_logged_but_never_exclude():
    """A flat bar with real trading behind it is a quiet hour, not a defect."""
    raw = make_raw(100, flat=[30])
    flags = detect_defects(raw, "1h")
    assert bool(flags["signature_ohlc_all_equal"].iloc[30])
    assert not bool(flags["defective"].iloc[30])


def test_open_equals_previous_close_is_a_signature_not_a_defect():
    raw = make_raw(100)
    flags = detect_defects(raw, "1h")
    # The synthetic series is built with open == previous close throughout, so
    # the signature fires on almost every bar and excludes exactly none.
    assert flags["signature_open_equals_previous_close"].sum() > 50
    assert flags["defective"].sum() == 0


# --------------------------------------------------------------------------
# The cleaning layer
# --------------------------------------------------------------------------


# These tests are about what the cleaning layer produces, not about the
# tripwire, and a 240 bar grid allows 0.24 bars before the frozen 0.1% fires.
# The override is spelled out at every call site rather than hidden in a
# fixture, so that no test can accidentally run with the tripwire disabled.
NO_TRIPWIRE = 1.0


def test_missing_bars_become_empty_rows_on_the_grid():
    raw = make_raw(240, drop=[100, 101, 102])
    cleaned, summary = clean(raw, "1h", tripwire_fraction=NO_TRIPWIRE)

    assert summary.grid_bars == 240
    assert summary.raw_bars == 237
    assert summary.missing_bars == 3
    assert len(cleaned) == 240
    assert cleaned["usable"].sum() == 237
    assert cleaned["close"].iloc[100:103].isna().all()


def test_nothing_is_interpolated_or_forward_filled():
    """The core of the policy, stated as a test rather than as a promise."""
    raw = make_raw(240, drop=[100, 101, 102])
    cleaned, _ = clean(raw, "1h", tripwire_fraction=NO_TRIPWIRE)

    hole = cleaned.iloc[100:103]
    assert hole[["open", "high", "low", "close", "volume"]].isna().all().all()

    before = cleaned["close"].iloc[99]
    after = cleaned["close"].iloc[103]
    assert np.isfinite(before) and np.isfinite(after)
    # A forward fill would have made these equal; an interpolation would have
    # put something strictly between them on the empty rows.
    assert not np.isclose(before, after)


def test_defective_bars_lose_their_published_numbers():
    """A price with no trade behind it must not survive into the clean layer."""
    raw = make_raw(240, zero_volume=[50])
    cleaned, summary = clean(raw, "1h", tripwire_fraction=NO_TRIPWIRE)

    assert summary.defective_bars == 1
    assert summary.unusable_bars == 1
    assert not bool(cleaned["usable"].iloc[50])
    assert np.isnan(cleaned["close"].iloc[50])
    assert np.isfinite(raw["close"].iloc[50])


def test_tripwire_stops_the_run_instead_of_cleaning():
    raw = make_raw(240, drop=list(range(100, 110)))
    with pytest.raises(DefectTripwire, match="tripwire"):
        clean(raw, "1h")


def test_tripwire_threshold_is_the_frozen_fraction():
    # 240 bars, 0.1% is 0.24 bars, so a single unusable bar already trips it.
    raw = make_raw(240, drop=[100])
    with pytest.raises(DefectTripwire):
        clean(raw, "1h")
    # The same single bar in a 35064 bar grid is far below the limit; the
    # threshold is a fraction of the grid, not a bar count.
    raw_big = make_raw(2000, drop=[100])
    cleaned, summary = clean(raw_big, "1h")
    assert summary.unusable_bars == 1
    assert summary.unusable_fraction < summary.tripwire_fraction


def test_grid_uses_nominal_close_times():
    raw = make_raw(48, drop=[10])
    cleaned, _ = clean(raw, "1h", tripwire_fraction=NO_TRIPWIRE)
    deltas = np.diff(cleaned.index.to_numpy())
    assert (deltas == np.timedelta64(3600000, "ms")).all()
    assert cleaned.index[10] == raw.index[9] + pd.Timedelta(hours=1)
