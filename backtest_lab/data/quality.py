"""Completeness and integrity report for a kline frame.

This module measures and describes. It does not repair anything, and it does
not decide anything: no interpolation, no forward fill, no dropping of odd
bars. Per the contract, the treatment of gaps is a decision made once, in
writing, after the numbers are on the table.

All timestamps are UTC and rendered in ISO-8601 with a trailing Z.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict

import numpy as np
import pandas as pd

from .klines import INTERVAL_MS

# Thresholds used only to BUCKET observations for the report. They are not
# filters, and nothing is removed on the basis of them.
RETURN_BUCKETS_PCT = (1.0, 2.0, 5.0, 10.0, 20.0)
TOP_N = 10


def _iso(ts) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").isoformat().replace("+00:00", "Z")


@dataclass
class Gap:
    after: str          # close time of the last bar before the gap
    before: str         # close time of the first bar after the gap
    missing_bars: int
    duration_hours: float


@dataclass
class CompletenessReport:
    symbol: str
    interval: str
    generated_at_utc: str
    first_bar: str
    last_bar: str
    bars_present: int
    bars_expected: int
    bars_missing: int
    coverage_pct: float
    gap_count: int
    gaps: list = field(default_factory=list)
    gap_length_histogram: dict = field(default_factory=dict)
    duplicate_index_count: int = 0
    duplicate_index_examples: list = field(default_factory=list)
    duplicate_open_time_count: int = 0
    zero_volume_bars: int = 0
    zero_volume_examples: list = field(default_factory=list)
    zero_trade_bars: int = 0
    flat_bars: int = 0
    nonpositive_price_bars: int = 0
    ohlc_violations: int = 0
    ohlc_violation_examples: list = field(default_factory=list)
    nan_cells: int = 0
    truncated_bars: int = 0
    truncated_bar_details: list = field(default_factory=list)
    max_abs_return_pct: float = 0.0
    return_bucket_counts: dict = field(default_factory=dict)
    largest_moves: list = field(default_factory=list)
    monthly_counts: dict = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def build_report(df: pd.DataFrame, symbol: str, interval: str) -> CompletenessReport:
    step = pd.Timedelta(milliseconds=INTERVAL_MS[interval])

    dup_mask = df.index.duplicated(keep=False)
    dup_count = int(dup_mask.sum())

    # Expected bar count over the observed window on a perfect grid.
    span = df.index[-1] - df.index[0]
    bars_expected = int(round(span / step)) + 1
    unique_index = df.index[~df.index.duplicated(keep="first")]
    bars_present = int(len(unique_index))

    deltas = unique_index.to_series().diff().dropna()
    gap_mask = deltas > step
    gaps = []
    histogram = {}
    for ts, delta in deltas[gap_mask].items():
        missing = int(round(delta / step)) - 1
        gaps.append(
            Gap(
                after=_iso(ts - delta),
                before=_iso(ts),
                missing_bars=missing,
                duration_hours=round(delta / pd.Timedelta(hours=1), 4),
            )
        )
        key = str(missing)
        histogram[key] = histogram.get(key, 0) + 1

    bars_missing = sum(g.missing_bars for g in gaps)

    close = df["close"].to_numpy(dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        rets = np.diff(close) / close[:-1] * 100.0
    rets = np.nan_to_num(rets, nan=0.0, posinf=0.0, neginf=0.0)
    abs_rets = np.abs(rets)

    buckets = {f">{b:g}%": int((abs_rets > b).sum()) for b in RETURN_BUCKETS_PCT}
    order = np.argsort(abs_rets)[::-1][:TOP_N]
    largest = [
        {
            "close_time": _iso(df.index[i + 1]),
            "return_pct": round(float(rets[i]), 4),
            "close_before": float(close[i]),
            "close_after": float(close[i + 1]),
        }
        for i in order
    ]

    highs, lows = df["high"].to_numpy(), df["low"].to_numpy()
    opens, closes = df["open"].to_numpy(), df["close"].to_numpy()
    ohlc_bad = (
        (highs < lows)
        | (opens > highs)
        | (opens < lows)
        | (closes > highs)
        | (closes < lows)
    )
    nonpositive = (opens <= 0) | (highs <= 0) | (lows <= 0) | (closes <= 0)
    zero_volume = df["volume"].to_numpy() <= 0
    flat = highs == lows

    # Bars the exchange closed EARLY: published, but covering less than a full
    # interval. Counted and described here; not removed, not repaired.
    reported = pd.DatetimeIndex(df["close_time_reported"])
    shortfall = df.index - reported
    truncated_mask = shortfall > pd.Timedelta(milliseconds=1)
    truncated = []
    for pos in np.flatnonzero(np.asarray(truncated_mask)):
        row = df.iloc[pos]
        span = reported[pos] - pd.Timestamp(row["open_time"])
        truncated.append({
            "close_time": _iso(df.index[pos]),
            "open_time": _iso(row["open_time"]),
            "reported_close_time": _iso(reported[pos]),
            "covered_minutes": round(span / pd.Timedelta(minutes=1), 4),
            "volume": float(row["volume"]),
            "trades": int(row["trades"]),
        })

    monthly = {}
    # The index is UTC, so dropping the zone before building periods is a
    # relabelling, not a conversion; doing it explicitly keeps pandas quiet
    # about it and keeps the month boundaries in UTC where the contract puts
    # them.
    months = df.index.tz_convert("UTC").tz_localize(None).to_period("M")
    for period, sub in df.groupby(months):
        start = period.start_time.tz_localize("UTC")
        end = period.end_time.tz_localize("UTC")
        expected = int((end - start) / step) + 1
        monthly[str(period)] = {
            "bars": int(len(sub)),
            "expected": expected,
            "missing": expected - int(len(sub)),
        }

    return CompletenessReport(
        symbol=symbol,
        interval=interval,
        generated_at_utc=_iso(pd.Timestamp.now(tz="UTC")),
        first_bar=_iso(df.index[0]),
        last_bar=_iso(df.index[-1]),
        bars_present=bars_present,
        bars_expected=bars_expected,
        bars_missing=bars_missing,
        coverage_pct=round(100.0 * bars_present / bars_expected, 6),
        gap_count=len(gaps),
        gaps=gaps,
        gap_length_histogram=dict(sorted(histogram.items(), key=lambda kv: int(kv[0]))),
        duplicate_index_count=dup_count,
        duplicate_index_examples=[_iso(t) for t in df.index[dup_mask][:TOP_N]],
        duplicate_open_time_count=int(df["open_time"].duplicated(keep=False).sum()),
        zero_volume_bars=int(zero_volume.sum()),
        zero_volume_examples=[_iso(t) for t in df.index[zero_volume][:TOP_N]],
        zero_trade_bars=int((df["trades"].to_numpy() == 0).sum()),
        flat_bars=int(flat.sum()),
        nonpositive_price_bars=int(nonpositive.sum()),
        ohlc_violations=int(ohlc_bad.sum()),
        ohlc_violation_examples=[_iso(t) for t in df.index[ohlc_bad][:TOP_N]],
        nan_cells=int(df.isna().to_numpy().sum()),
        truncated_bars=int(truncated_mask.sum()),
        truncated_bar_details=truncated,
        max_abs_return_pct=round(float(abs_rets.max()) if abs_rets.size else 0.0, 4),
        return_bucket_counts=buckets,
        largest_moves=largest,
        monthly_counts=monthly,
    )


def render_markdown(rep: CompletenessReport, data_sha256: str, source: str) -> str:
    lines = []
    add = lines.append

    add("# Completeness report - " + rep.symbol + " " + rep.interval)
    add("")
    add("Descriptive only. Nothing in this report has been repaired, filled or")
    add("removed. Per the contract, what to do about gaps is decided after these")
    add("numbers exist, not while producing them.")
    add("")
    add("- Source: " + source)
    add("- Raw parquet SHA-256: `" + data_sha256 + "`")
    add("- Generated (UTC): " + rep.generated_at_utc)
    add("")
    add("## Coverage")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add("| first bar (close time, UTC) | " + rep.first_bar + " |")
    add("| last bar (close time, UTC) | " + rep.last_bar + " |")
    add("| bars present | " + str(rep.bars_present) + " |")
    add("| bars expected on a perfect grid | " + str(rep.bars_expected) + " |")
    add("| bars missing | " + str(rep.bars_missing) + " |")
    add("| coverage | " + format(rep.coverage_pct, ".6f") + "% |")
    add("| number of gaps | " + str(rep.gap_count) + " |")
    add("")

    add("## Gaps")
    add("")
    if not rep.gaps:
        add("None. Every consecutive pair of bars is exactly one interval apart.")
    else:
        add("Gap length histogram (missing bars -> number of occurrences):")
        add("")
        add("| missing bars | occurrences |")
        add("|---|---|")
        for k, v in rep.gap_length_histogram.items():
            add("| " + k + " | " + str(v) + " |")
        add("")
        add("| last bar before | first bar after | missing bars | duration (h) |")
        add("|---|---|---|---|")
        for g in rep.gaps:
            add(
                "| " + g.after + " | " + g.before + " | "
                + str(g.missing_bars) + " | " + str(g.duration_hours) + " |"
            )
    add("")

    add("## Duplicates")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add("| duplicated close timestamps | " + str(rep.duplicate_index_count) + " |")
    add("| duplicated open timestamps | " + str(rep.duplicate_open_time_count) + " |")
    if rep.duplicate_index_examples:
        add("")
        add("Examples: " + ", ".join(rep.duplicate_index_examples))
    add("")

    add("## Suspicious bars")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add("| zero (or negative) volume bars | " + str(rep.zero_volume_bars) + " |")
    add("| zero trade count bars | " + str(rep.zero_trade_bars) + " |")
    add("| flat bars (high == low) | " + str(rep.flat_bars) + " |")
    add("| non-positive prices | " + str(rep.nonpositive_price_bars) + " |")
    add("| OHLC ordering violations | " + str(rep.ohlc_violations) + " |")
    add("| NaN cells | " + str(rep.nan_cells) + " |")
    add("| bars closed early by the exchange | " + str(rep.truncated_bars) + " |")
    if rep.zero_volume_examples:
        add("")
        add("Zero-volume examples: " + ", ".join(rep.zero_volume_examples))
    if rep.ohlc_violation_examples:
        add("")
        add("OHLC violation examples: " + ", ".join(rep.ohlc_violation_examples))
    add("")

    add("## Bars closed early by the exchange")
    add("")
    add("Bars the exchange published with a close time earlier than")
    add("open + interval. They are kept, labelled by open + interval (which is")
    add("later than their real close, so they can never be read before they")
    add("existed), and listed here.")
    add("")
    if not rep.truncated_bar_details:
        add("None.")
    else:
        add("| close time (UTC) | reported close (UTC) | minutes covered | volume | trades |")
        add("|---|---|---|---|---|")
        for t in rep.truncated_bar_details:
            add(
                "| " + t["close_time"] + " | " + t["reported_close_time"] + " | "
                + str(t["covered_minutes"]) + " | " + str(t["volume"]) + " | "
                + str(t["trades"]) + " |"
            )
    add("")

    add("## Price moves")
    add("")
    add("Bar-to-bar close-to-close percentage changes. Buckets are descriptive;")
    add("no bar is classified as an error on the basis of them.")
    add("")
    add("| metric | value |")
    add("|---|---|")
    add("| max absolute return | " + str(rep.max_abs_return_pct) + "% |")
    for k, v in rep.return_bucket_counts.items():
        add("| bars with absolute return " + k + " | " + str(v) + " |")
    add("")
    add("| close time (UTC) | return | close before | close after |")
    add("|---|---|---|---|")
    for m in rep.largest_moves:
        add(
            "| " + m["close_time"] + " | " + str(m["return_pct"]) + "% | "
            + str(m["close_before"]) + " | " + str(m["close_after"]) + " |"
        )
    add("")

    add("## Bars per month")
    add("")
    add("| month | bars | expected | missing |")
    add("|---|---|---|---|")
    for month, c in rep.monthly_counts.items():
        add(
            "| " + month + " | " + str(c["bars"]) + " | "
            + str(c["expected"]) + " | " + str(c["missing"]) + " |"
        )
    add("")
    return "\n".join(lines)
