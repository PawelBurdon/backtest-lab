"""The shared evaluation window, and the fact that it is derived."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest_lab.config import (
    BARS_PER_DAY, DECLARED_STRATEGIES, newey_west_lag,
)
from backtest_lab.eval.window import (
    evaluation_window, lookback_bars, max_lookback_days,
)

HOUR = pd.Timedelta(hours=1)


def hourly_index(days: int) -> pd.DatetimeIndex:
    return pd.date_range(
        "2022-09-01 00:59:59.999", periods=days * 24, freq=HOUR, tz="UTC"
    )


def test_the_translation_rule():
    assert BARS_PER_DAY == 24
    assert lookback_bars(200) == 4800
    assert lookback_bars(14) == 336


def test_the_warmup_comes_from_the_list_not_from_a_constant():
    assert max_lookback_days() == 200
    assert max_lookback_days() == max(
        s["lookback_days"] for s in DECLARED_STRATEGIES
    )


def test_changing_the_list_moves_the_window_by_itself():
    """The point of deriving it. A stale number in the README must fail, and
    it can only fail if nothing anywhere stores the window."""
    index = hourly_index(1461)
    usable = np.ones(len(index), dtype=bool)

    base = evaluation_window(index, usable)
    longer = evaluation_window(
        index, usable,
        strategies=list(DECLARED_STRATEGIES) + [{"lookback_days": 400}],
    )
    assert base.warmup_days == 200
    assert longer.warmup_days == 400
    assert longer.start_bar > base.start_bar
    assert longer.t_observations < base.t_observations


def test_the_window_starts_one_day_after_the_warmup_bars_are_complete():
    """The last warm-up bar produces an intent that fills on the next bar, so
    the first day a position can be HELD is the day after."""
    index = hourly_index(1461)
    usable = np.ones(len(index), dtype=bool)
    window = evaluation_window(index, usable)

    assert window.start_bar == 200 * BARS_PER_DAY
    assert window.start_day == pd.Timestamp("2023-03-20", tz="UTC")
    assert window.calendar_days == 1461 - 200


def test_too_short_a_sample_is_refused():
    with pytest.raises(ValueError, match="not enough"):
        evaluation_window(hourly_index(100), np.ones(2400, dtype=bool))


REAL_CLEAN = (
    Path(__file__).resolve().parents[1]
    / "data" / "clean" / "BTCUSDT-1h-2022-09-to-2026-08.clean.parquet"
)


@pytest.mark.skipif(
    not REAL_CLEAN.exists(),
    reason="the frozen dataset is not in git history; rebuild it with the scripts",
)
def test_t_is_1260_on_the_frozen_dataset():
    """1461 days, 200 of warm-up, and the halt lands INSIDE the window.

    The earlier finding was that 2023-03-24 sits inside the first walk-forward
    training window and therefore costs nothing. Under path A with a 200 day
    warm-up it is the other way round: the window opens on 2023-03-20 and the
    halt is four days inside it, so T is 1260 rather than 1261. The same day,
    two windows, two answers - which is why neither number is written down.
    """
    clean = pd.read_parquet(REAL_CLEAN, engine="pyarrow")
    window = evaluation_window(
        pd.DatetimeIndex(clean.index), clean["usable"].to_numpy()
    )

    assert window.start_day == pd.Timestamp("2023-03-20", tz="UTC")
    assert window.end_day == pd.Timestamp("2026-08-31", tz="UTC")
    assert window.calendar_days == 1261
    assert [d.strftime("%Y-%m-%d") for d in window.excluded_days] == ["2023-03-24"]
    assert window.t_observations == 1260
    assert newey_west_lag(window.t_observations) == 7


@pytest.mark.skipif(not REAL_CLEAN.exists(), reason="dataset not in git history")
def test_the_margin_on_that_finding_is_four_days():
    """How close it was, asserted so that nobody has to rediscover it.

    A warm-up of 205 days or more would have pushed the halt out of the window
    and T back to a full count of the evaluated days. It is 200.
    """
    clean = pd.read_parquet(REAL_CLEAN, engine="pyarrow")
    index = pd.DatetimeIndex(clean.index)
    usable = clean["usable"].to_numpy()

    inside = evaluation_window(index, usable, strategies=[{"lookback_days": 204}])
    outside = evaluation_window(index, usable, strategies=[{"lookback_days": 205}])

    assert len(inside.excluded_days) == 1
    assert len(outside.excluded_days) == 0
