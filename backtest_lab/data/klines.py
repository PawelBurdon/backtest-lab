"""Parsing and normalisation of Binance spot kline records.

Everything in this module exists to enforce two rules that the rest of the
project depends on:

1. The frame is indexed by CLOSE time, never by open time. A candle is only
   known once it has closed; indexing by open time makes every bar appear to be
   available one interval earlier than it really is. That is the single most
   common source of one-bar look-ahead in a backtest.

2. A candle whose close time has not passed yet is not data. It is dropped,
   always, with no option to keep it.

Binance reports close_time as `open_time + interval - 1 tick`, where the tick is
one millisecond in files before 2025-01-01 and one microsecond in files from
2025-01-01 onwards. Rather than inherit that inconsistency into the index, the
canonical close time is derived from open_time and the interval, and the
reported close time is then checked against it. The derived value is used; the
check is what makes trusting it legitimate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Only the intervals the project actually uses. Adding one means deciding what
# it means, not just adding a number.
INTERVAL_MS: dict[str, int] = {
    "1h": 60 * 60 * 1000,
}

# Column order of the Binance kline CSV dumps and of the REST API response.
# There is no header row in the dumps; this list is the schema.
RAW_COLUMNS: tuple[str, ...] = (
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_base",
    "taker_buy_quote",
    "ignore",
)

_FLOAT_COLUMNS = ("open", "high", "low", "close", "volume", "quote_volume",
                  "taker_buy_base", "taker_buy_quote")

# Epoch-integer magnitude bands. A 2001-2286 timestamp is 1e12..1e13 in
# milliseconds and 1e15..1e16 in microseconds; the bands do not overlap, so the
# unit can be recovered from the data instead of assumed from the file date.
_MS_MIN, _MS_MAX = 1_000_000_000_000, 10_000_000_000_000
_US_MIN, _US_MAX = 1_000_000_000_000_000, 10_000_000_000_000_000


class KlineSchemaError(ValueError):
    """The input does not look like the kline schema this project expects."""


def detect_time_unit(values: np.ndarray) -> str:
    """Return 'ms' or 'us' for an array of raw epoch integers.

    Raises if the array straddles both bands: a file with mixed units is a
    corrupt file, and silently picking one unit would bury the corruption.
    """
    if values.size == 0:
        raise KlineSchemaError("cannot detect a time unit from an empty array")
    lo, hi = int(values.min()), int(values.max())
    if _MS_MIN <= lo and hi < _MS_MAX:
        return "ms"
    if _US_MIN <= lo and hi < _US_MAX:
        return "us"
    raise KlineSchemaError(
        f"epoch integers span {lo}..{hi}, which is neither a pure millisecond "
        f"nor a pure microsecond range"
    )


def _to_utc_index(values: np.ndarray, unit: str) -> pd.DatetimeIndex:
    """Epoch integers to UTC timestamps, always at nanosecond resolution.

    pandas keeps the resolution implied by `unit`, so a 2024 file would come
    back as datetime64[ms] and a 2025 file as datetime64[us]. Concatenating
    those produces a frame whose dtype depends on which months were requested,
    which is exactly the kind of invisible difference that makes two runs
    disagree for no visible reason. Pinned to nanoseconds here, once.
    """
    return pd.to_datetime(values, unit=unit, utc=True).as_unit("ns")


def parse_kline_csv(
    text: str,
    interval: str = "1h",
    *,
    close_time_tolerance_ms: int = 1,
) -> pd.DataFrame:
    """Parse a headerless Binance kline CSV into a close-time indexed frame.

    The frame is sorted by close time, typed, and validated. It is NOT gap
    filled, NOT deduplicated and NOT cleaned in any other way: that is the
    completeness report's job to describe and the contract's job to decide.
    """
    if interval not in INTERVAL_MS:
        raise KlineSchemaError(f"unsupported interval {interval!r}")
    interval_ms = INTERVAL_MS[interval]

    from io import StringIO

    # The dumps carry no header row, but Binance has changed such details
    # before. Detect rather than assume: if field 0 of line 0 is not an
    # integer, treat that line as a header and skip it.
    first_field = text.lstrip().split(",", 1)[0].strip()
    skiprows = 0 if first_field.lstrip("-").isdigit() else 1

    df = pd.read_csv(
        StringIO(text),
        header=None,
        names=list(RAW_COLUMNS),
        skiprows=skiprows,
        dtype=str,
    )
    if df.empty:
        raise KlineSchemaError("no kline rows parsed")

    open_raw = df["open_time"].to_numpy(dtype=np.int64)
    close_raw = df["close_time"].to_numpy(dtype=np.int64)
    unit = detect_time_unit(np.concatenate([open_raw, close_raw]))
    per_ms = 1 if unit == "ms" else 1000

    open_time = _to_utc_index(open_raw, unit)
    reported_close = _to_utc_index(close_raw, unit)

    # Canonical close time: the instant the candle is actually complete,
    # derived from open time so that the index grid is exactly uniform in both
    # the millisecond era and the microsecond era.
    canonical_close = open_time + pd.Timedelta(milliseconds=interval_ms - 1)

    # Trust, then verify — but only in the direction that can cause harm.
    #
    # The exchange sometimes publishes a bar that closed EARLY: during the
    # trading halt of 2023-03-24 the 12:00 bar is stamped as closing at
    # 12:39:41.646 with zero volume and zero trades. That is real published
    # data, not corruption, so it is not grounds for refusing the file.
    #
    # A bar stamped as closing LATE than open + interval is a different animal:
    # it would mean the bar was still open at the instant this module claims it
    # was available, which is look-ahead. That still raises.
    #
    # Such bars keep the canonical label, which is never earlier than their
    # reported close, so no bar is ever treated as known before it was. Their
    # reported close time is preserved in `close_time_reported`, and the
    # completeness report counts them. What to DO about them is a decision for
    # the contract, not for the parser.
    drift_ms = (close_raw - (open_raw + interval_ms * per_ms - 1)) / per_ms
    late = drift_ms > close_time_tolerance_ms
    if late.any():
        worst = int(np.argmax(drift_ms))
        raise KlineSchemaError(
            f"reported close_time is {drift_ms[worst]:.3f} ms LATER than "
            f"open_time + interval at row {worst} "
            f"({open_time[worst].isoformat()}): the bar was still open when "
            f"this index claims it had closed"
        )

    out = pd.DataFrame(index=pd.DatetimeIndex(canonical_close, name="close_time"))
    out["open_time"] = open_time.to_numpy()
    out["close_time_reported"] = reported_close.to_numpy()
    for col in _FLOAT_COLUMNS:
        out[col] = df[col].to_numpy(dtype=np.float64)
    out["trades"] = df["trades"].to_numpy(dtype=np.int64)

    out = out.sort_index(kind="stable")
    _validate(out, interval_ms)
    return out


def _validate(df: pd.DataFrame, interval_ms: int) -> None:
    """Structural checks that must hold for any frame leaving this module."""
    if df.index.tz is None or str(df.index.tz) != "UTC":
        raise KlineSchemaError("index must be tz-aware UTC")
    if not df.index.is_monotonic_increasing:
        raise KlineSchemaError("index is not sorted")
    # The whole point of the module: every label is strictly after the open of
    # the bar it labels, by one interval minus one millisecond.
    delta = df.index - pd.DatetimeIndex(df["open_time"])
    expected = pd.Timedelta(milliseconds=interval_ms - 1)
    if not (delta == expected).all():
        raise KlineSchemaError("index is not open_time + interval - 1ms")


def drop_unclosed(
    df: pd.DataFrame, now: pd.Timestamp | None = None
) -> tuple[pd.DataFrame, int]:
    """Drop every bar that has not finished closing as of `now`.

    Applied unconditionally on every path that produces data, including paths
    where it is expected to be a no-op. A rule that is only applied where it
    seems necessary is a rule that will eventually be skipped where it was.
    """
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    else:
        now = now.tz_convert("UTC")
    keep = df.index <= now
    return df.loc[keep], int((~keep).sum())
