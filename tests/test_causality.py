"""The causality check, proved against four indicators that are known to lie.

A test for a test needs negative controls. Each of the four below is a real
mistake that reads as ordinary pandas, produces a plausible looking feature,
and quietly makes future information available at bar i. If the checker ever
stops catching one of them, this file fails rather than the research.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest_lab.testing.causality import (
    CausalityViolation, assert_causal, find_causality_violations,
)
from synthetic import make_raw

DF = make_raw(300)


# --- honest features -----------------------------------------------------


def causal_sma(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"sma": df["close"].rolling(20).mean()}, index=df.index)


def causal_multi(df: pd.DataFrame) -> pd.DataFrame:
    close = df["close"]
    return pd.DataFrame(
        {
            "ret": close.pct_change(),
            "ema": close.ewm(span=24, adjust=False).mean(),
            "vol": close.pct_change().rolling(48).std(),
            "range": (df["high"] - df["low"]) / df["close"],
        },
        index=df.index,
    )


def causal_shifted(df: pd.DataFrame) -> pd.DataFrame:
    """Uses the previous bar only, which is even more conservative."""
    return pd.DataFrame({"prev_close": df["close"].shift(1)}, index=df.index)


# --- features that look forward ------------------------------------------


def centered_rolling(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {"sma": df["close"].rolling(21, center=True).mean()}, index=df.index
    )


def backfilled(df: pd.DataFrame) -> pd.DataFrame:
    sparse = df["close"].where(np.arange(len(df)) % 5 == 0)
    return pd.DataFrame({"filled": sparse.bfill()}, index=df.index)


def full_sample_normalised(df: pd.DataFrame) -> pd.DataFrame:
    close = df["close"]
    return pd.DataFrame(
        {"z": (close - close.mean()) / close.std()}, index=df.index
    )


def resampled_with_wrong_label(df: pd.DataFrame) -> pd.DataFrame:
    """Daily mean stamped with the START of the day it summarises.

    Every bar of the day then reads a number that is only complete at the end
    of the day. This is the mistake that survives review most often, because
    the resample call itself looks completely ordinary.
    """
    daily = df["close"].resample("1D", label="left", closed="left").mean()
    return pd.DataFrame(
        {"daily_mean": daily.reindex(df.index, method="ffill")}, index=df.index
    )


def peeks_one_bar_ahead(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"next_close": df["close"].shift(-1)}, index=df.index)


# --- the checker passes honest features ----------------------------------


@pytest.mark.parametrize(
    "precompute", [causal_sma, causal_multi, causal_shifted],
    ids=["sma", "multi", "shifted"],
)
def test_causal_features_pass(precompute):
    assert_causal(precompute, DF, n_ks=15, min_k=60)


def test_warmup_nans_count_as_equal():
    """A prefix shorter than the window is all NaN on both sides."""
    violations = find_causality_violations(causal_sma, DF, ks=[5, 10, 15], min_k=2)
    assert violations == []


# --- the checker catches the four named mistakes -------------------------


@pytest.mark.parametrize(
    "precompute",
    [centered_rolling, backfilled, full_sample_normalised,
     resampled_with_wrong_label, peeks_one_bar_ahead],
    ids=["centered_rolling", "bfill", "full_sample_normalisation",
         "resample_wrong_label", "shift_minus_one"],
)
def test_forward_looking_features_are_caught(precompute):
    with pytest.raises(CausalityViolation):
        assert_causal(precompute, DF, n_ks=15, min_k=60)


def test_violation_message_points_at_the_column_and_row():
    violations = find_causality_violations(
        peeks_one_bar_ahead, DF, ks=[100], min_k=2
    )
    assert len(violations) == 1
    assert violations[0].column == "next_close"
    # The prefix cannot know the bar after its own end, so the disagreement is
    # on the last row of the prefix.
    assert violations[0].position == 99


def test_frame_too_short_is_an_error_not_a_pass():
    with pytest.raises(ValueError):
        assert_causal(causal_sma, DF.iloc[:2], min_k=2)


# --- the new columns are covered by the same generic check ---------------


def causal_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Features over the whole bar. All of it is known at that bar's close."""
    return pd.DataFrame(
        {
            "range": (df["high"] - df["low"]) / df["close"],
            "close_position": (df["close"] - df["low"]) / (df["high"] - df["low"]),
            "volume_z": (
                df["volume"] - df["volume"].rolling(48).mean()
            ) / df["volume"].rolling(48).std(),
            "gap": df["open"] / df["close"].shift(1) - 1.0,
        },
        index=df.index,
    )


def peeks_at_tomorrows_high(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"next_high": df["high"].shift(-1)}, index=df.index)


def normalises_volume_over_the_full_sample(df: pd.DataFrame) -> pd.DataFrame:
    v = df["volume"]
    return pd.DataFrame({"v": (v - v.mean()) / v.std()}, index=df.index)


def test_whole_bar_features_pass():
    assert_causal(causal_ohlcv, DF, n_ks=15, min_k=60)


@pytest.mark.parametrize(
    "precompute",
    [peeks_at_tomorrows_high, normalises_volume_over_the_full_sample],
    ids=["next_high", "full_sample_volume_normalisation"],
)
def test_forward_looking_features_on_the_new_columns_are_caught(precompute):
    with pytest.raises(CausalityViolation):
        assert_causal(precompute, DF, n_ks=15, min_k=60)
