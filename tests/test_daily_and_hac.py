"""Daily aggregation, the excluded-day rule, and the HAC lag as a rule."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import HAC_LAG_RULE, frozen_rules, newey_west_lag
from backtest_lab.eval.daily import aggregate_daily, calendar_days, excluded_days

HOUR = pd.Timedelta(hours=1)


def grid(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2024-03-01 00:59:59.999", periods=n, freq=HOUR, tz="UTC")


# --------------------------------------------------------------------------
# The HAC lag is a rule, not a number
# --------------------------------------------------------------------------


def test_lag_function_matches_the_rule_text():
    """The text in the config is the specification, so evaluate it.

    If the two ever diverge, the config is decoration and the manifest records
    a formula the code does not use.
    """
    for t in (100, 250, 500, 1000, 1200, 1460, 5000):
        expected = eval(  # noqa: S307 - evaluating the frozen rule is the test
            HAC_LAG_RULE, {"floor": math.floor, "T": t}
        )
        assert newey_west_lag(t) == expected


def test_lag_at_the_sample_sizes_this_project_will_see():
    assert newey_west_lag(1000) == 6
    assert newey_west_lag(1460) == 7


def test_lag_moves_when_the_sample_moves():
    """A hardcoded integer would not. That is the point of storing the rule."""
    assert newey_west_lag(200) < newey_west_lag(2000)


def test_manifest_records_the_rule_not_the_result():
    rules = frozen_rules()
    assert rules["hac_lag_rule"] == HAC_LAG_RULE
    assert "T" in rules["hac_lag_rule"]
    assert not rules["hac_lag_rule"].strip().isdigit()


def test_lag_rejects_an_empty_sample():
    with pytest.raises(ValueError):
        newey_west_lag(0)


# --------------------------------------------------------------------------
# Calendar days and the exclusion rule
# --------------------------------------------------------------------------


def test_close_time_labels_land_on_the_right_day():
    """The last bar of a day closes at 23:59:59.999 and belongs to that day."""
    index = grid(48)
    days = calendar_days(index)
    assert str(days[23].date()) == "2024-03-01"
    assert str(days[24].date()) == "2024-03-02"


def test_a_day_with_one_unusable_bar_is_excluded_whole():
    n = 72
    index = grid(n)
    usable = np.ones(n, dtype=bool)
    usable[30] = False  # 2024-03-02
    dropped = excluded_days(usable, index)
    assert len(dropped) == 1
    assert str(dropped[0].date()) == "2024-03-02"


def test_excluded_day_leaves_the_estimator_but_stays_in_the_full_series():
    """The rule that will otherwise look like a bug when SR and equity differ."""
    n = 72
    index = grid(n)
    usable = np.ones(n, dtype=bool)
    usable[30:33] = False

    returns = pd.Series(np.zeros(n), index=index)
    returns.iloc[25] = 0.10          # a real gain on the excluded day
    returns.iloc[50] = 0.01
    returns.iloc[30:33] = np.nan     # no return while flat inside the hole

    daily = aggregate_daily(returns, usable)

    assert len(daily.full) == 3
    assert len(daily.for_estimator) == 2
    assert len(daily.excluded_days) == 1

    # The P&L of the excluded day is still in the full series, which is what
    # total return and max drawdown are computed from.
    excluded = daily.excluded_days[0]
    assert excluded in daily.full.index
    assert excluded not in daily.for_estimator.index
    assert daily.full.loc[excluded] == pytest.approx(0.10)


def test_daily_returns_compound_within_the_day():
    n = 24
    index = grid(n)
    usable = np.ones(n, dtype=bool)
    returns = pd.Series(np.zeros(n), index=index)
    returns.iloc[0] = 0.10
    returns.iloc[1] = 0.10
    daily = aggregate_daily(returns, usable)
    assert daily.full.iloc[0] == pytest.approx(1.10 * 1.10 - 1.0)


def test_t_and_lag_come_from_the_estimator_series():
    n = 24 * 400
    index = grid(n)
    usable = np.ones(n, dtype=bool)
    usable[24 * 5] = False
    returns = pd.Series(np.zeros(n), index=index)
    returns.iloc[24 * 5] = np.nan

    daily = aggregate_daily(returns, usable)
    assert daily.t_observations == 399
    assert daily.hac_lag == newey_west_lag(399)


def test_nan_return_on_a_usable_bar_is_an_error():
    n = 24
    index = grid(n)
    usable = np.ones(n, dtype=bool)
    returns = pd.Series(np.zeros(n), index=index)
    returns.iloc[5] = np.nan
    with pytest.raises(ValueError, match="NaN on a usable bar"):
        aggregate_daily(returns, usable)
