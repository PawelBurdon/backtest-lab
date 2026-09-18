"""Tests for the two data rules the whole project rests on.

Rule 1: the frame is indexed by close time, never by open time.
Rule 2: a bar that has not closed yet is never data.

These are not style preferences. Indexing by open time makes every bar look
available one full interval before it exists, which silently turns any
backtest into a forecast of the past. Keeping an unclosed bar does the same
thing for exactly one bar, which is usually the most recent and most exciting
one.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtest_lab.data.klines import (
    INTERVAL_MS,
    KlineSchemaError,
    detect_time_unit,
    drop_unclosed,
    parse_kline_csv,
)

HOUR_MS = INTERVAL_MS["1h"]
# 2024-03-01 00:00:00 UTC
FIRST_OPEN_MS = 1_709_251_200_000


def make_csv(
    n: int = 5,
    *,
    first_open_ms: int = FIRST_OPEN_MS,
    unit: str = "ms",
    header: bool = False,
    close_time_offset: int = 0,
) -> str:
    """Build a Binance-shaped kline CSV.

    `close_time_offset` is expressed in the file's own time unit and is used to
    inject the exact corruption the parser is supposed to catch.
    """
    mult = 1 if unit == "ms" else 1000
    lines = []
    if header:
        lines.append(
            "open_time,open,high,low,close,volume,close_time,quote_volume,"
            "count,taker_buy_base,taker_buy_quote,ignore"
        )
    for i in range(n):
        open_ms = first_open_ms + i * HOUR_MS
        open_t = open_ms * mult
        close_t = (open_ms + HOUR_MS) * mult - 1 + close_time_offset
        price = 60000.0 + i
        lines.append(
            f"{open_t},{price:.8f},{price + 10:.8f},{price - 10:.8f},"
            f"{price + 5:.8f},{1.5 + i:.8f},{close_t},{1000.0 + i:.8f},"
            f"{100 + i},{0.5:.8f},{500.0:.8f},0"
        )
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Rule 1: close-time indexing
# --------------------------------------------------------------------------


def test_index_is_close_time_not_open_time():
    df = parse_kline_csv(make_csv(3), "1h")

    first_open = pd.Timestamp(FIRST_OPEN_MS, unit="ms", tz="UTC")
    assert df["open_time"].iloc[0] == first_open

    # The label of a bar is the moment the bar finished, not the moment it
    # started. If this assertion is ever relaxed, every backtest in the repo
    # gains one hour of free foresight.
    assert df.index[0] == first_open + pd.Timedelta(milliseconds=HOUR_MS - 1)
    assert df.index[0] != first_open
    assert (df.index > pd.DatetimeIndex(df["open_time"])).all()


def test_every_label_is_within_the_bar_it_describes():
    """A label must be inside (open, open + interval]: known, but not late."""
    df = parse_kline_csv(make_csv(24), "1h")
    opens = pd.DatetimeIndex(df["open_time"])
    assert (df.index > opens).all()
    assert (df.index <= opens + pd.Timedelta(milliseconds=HOUR_MS)).all()


def test_bar_at_label_describes_the_hour_that_just_ended():
    """Concrete restatement of rule 1, in the form a strategy would use it."""
    df = parse_kline_csv(make_csv(24), "1h")
    label = pd.Timestamp("2024-03-01 05:59:59.999", tz="UTC")
    assert label in df.index
    row = df.loc[label]
    assert row["open_time"] == pd.Timestamp("2024-03-01 05:00:00", tz="UTC")


def test_index_spacing_is_exactly_one_interval():
    df = parse_kline_csv(make_csv(48), "1h")
    deltas = np.diff(df.index.to_numpy())
    assert (deltas == np.timedelta64(HOUR_MS, "ms")).all()


def test_close_time_later_than_the_interval_is_rejected():
    """A bar still open at its own label would be look-ahead. Refuse the file."""
    bad = make_csv(3, close_time_offset=1000)
    with pytest.raises(KlineSchemaError, match="LATER"):
        parse_kline_csv(bad, "1h")


def test_early_close_time_is_preserved_not_rejected():
    """The 2023-03-24 halt shape: a bar the exchange closed early.

    Real published data. It keeps the canonical label - which is later than
    its real close, so it can never be used before it existed - and its
    reported close time survives in its own column for the report to count.
    """
    early = make_csv(3, close_time_offset=-1_218_353)
    df = parse_kline_csv(early, "1h")
    assert len(df) == 3
    assert (df["close_time_reported"] <= df.index).all()
    assert (df.index - pd.DatetimeIndex(df["close_time_reported"])).max() == (
        pd.Timedelta(milliseconds=1_218_353)
    )


# --------------------------------------------------------------------------
# Timestamp units: milliseconds before 2025-01-01, microseconds after
# --------------------------------------------------------------------------


def test_microsecond_files_parse_to_the_same_instants():
    """The 2025 unit change must not move a single bar.

    The one thing it legitimately does move is the exchange's own reported
    close time, which is `open + interval - 1 tick` and the tick changed from
    a millisecond to a microsecond. That difference is sub-millisecond and it
    never reaches the index, which is derived from open time.
    """
    ms = parse_kline_csv(make_csv(10, unit="ms"), "1h")
    us = parse_kline_csv(make_csv(10, unit="us"), "1h")
    pd.testing.assert_index_equal(ms.index, us.index)

    reported_delta = (
        pd.DatetimeIndex(us["close_time_reported"])
        - pd.DatetimeIndex(ms["close_time_reported"])
    )
    assert (np.abs(reported_delta.to_numpy()) < np.timedelta64(1, "ms")).all()

    cols = [c for c in ms.columns if c != "close_time_reported"]
    pd.testing.assert_frame_equal(ms[cols], us[cols])


def test_detect_time_unit_bands():
    assert detect_time_unit(np.array([FIRST_OPEN_MS], dtype=np.int64)) == "ms"
    assert detect_time_unit(np.array([FIRST_OPEN_MS * 1000], dtype=np.int64)) == "us"


def test_mixed_units_are_rejected():
    mixed = np.array([FIRST_OPEN_MS, FIRST_OPEN_MS * 1000], dtype=np.int64)
    with pytest.raises(KlineSchemaError):
        detect_time_unit(mixed)


def test_header_row_is_detected_not_assumed():
    with_header = parse_kline_csv(make_csv(4, header=True), "1h")
    without = parse_kline_csv(make_csv(4, header=False), "1h")
    pd.testing.assert_frame_equal(with_header, without)


# --------------------------------------------------------------------------
# Rule 2: the unclosed bar
# --------------------------------------------------------------------------


def test_unclosed_bar_is_dropped():
    df = parse_kline_csv(make_csv(5), "1h")
    # Halfway through the hour that the last bar belongs to.
    now = df["open_time"].iloc[-1] + pd.Timedelta(minutes=30)
    kept, dropped = drop_unclosed(df, now)
    assert dropped == 1
    assert len(kept) == 4
    assert kept.index[-1] < now


def test_closed_bars_are_kept():
    df = parse_kline_csv(make_csv(5), "1h")
    now = df.index[-1] + pd.Timedelta(milliseconds=1)
    kept, dropped = drop_unclosed(df, now)
    assert dropped == 0
    assert len(kept) == 5


def test_drop_unclosed_accepts_naive_now_as_utc():
    df = parse_kline_csv(make_csv(5), "1h")
    naive = df["open_time"].iloc[-1].tz_localize(None) + pd.Timedelta(minutes=30)
    kept, dropped = drop_unclosed(df, naive)
    assert dropped == 1
    assert len(kept) == 4


# --------------------------------------------------------------------------
# Structural guarantees
# --------------------------------------------------------------------------


def test_index_is_utc_and_sorted():
    df = parse_kline_csv(make_csv(6), "1h")
    assert str(df.index.tz) == "UTC"
    assert df.index.is_monotonic_increasing
    assert df.index.name == "close_time"


def test_unsupported_interval_is_refused():
    with pytest.raises(KlineSchemaError):
        parse_kline_csv(make_csv(2), "5m")


def test_no_nan_cells_in_a_clean_file():
    df = parse_kline_csv(make_csv(20), "1h")
    assert not df.isna().to_numpy().any()
